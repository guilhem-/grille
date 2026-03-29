#!/usr/bin/env python3
"""Grille — Générateur de mots croisés français de classe mondiale.

Génère automatiquement des grilles carrées en minimisant les cases noires.
Utilise Lexique3 comme source lexicale exclusive.
Supporte un mode thématique via word embeddings (--theme).
"""

import argparse
import os
import random
import sys
import time

from lexicon import Lexicon
from templates import TemplateGenerator


def main():
    parser = argparse.ArgumentParser(
        description='Générateur de mots croisés français',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='Exemples:\n'
               '  python main.py -s 8\n'
               '  python main.py -s 13 --seed 42\n'
               '  python main.py -s 10 --theme MER --vectors cc.fr.300.vec\n'
               '  python main.py -s 10 -t 120 -o grille.txt\n')

    parser.add_argument('-s', '--size', type=int, default=10,
                        help='Taille de la grille N×N (défaut: 10)')
    parser.add_argument('--seed', type=int, default=None,
                        help='Graine aléatoire pour reproductibilité')
    parser.add_argument('-t', '--timeout', type=float, default=120.0,
                        help='Timeout total en secondes (défaut: 120)')
    parser.add_argument('-l', '--lexicon', type=str, default='Lexique383.tsv',
                        help='Chemin vers Lexique3 TSV (défaut: Lexique383.tsv)')
    parser.add_argument('-o', '--output', type=str, default=None,
                        help='Fichier de sortie (défaut: stdout)')
    parser.add_argument('--compact', action='store_true',
                        help='Affichage compact (sans bordures)')
    parser.add_argument('-v', '--verbose', action='store_true',
                        help='Afficher les mots trouvés')
    parser.add_argument('--min-freq', type=float, default=1.0,
                        help='Fréquence minimale des mots (défaut: 1.0)')

    # Semantic theme mode
    parser.add_argument('--theme', type=str, default=None,
                        help='Mot thème pour le mode sémantique (ex: MER, CUISINE, SPORT)')
    parser.add_argument('--vectors', type=str, default=None,
                        help='Fichier de vecteurs de mots (.vec, format fastText/word2vec)')
    parser.add_argument('--theme-weight', type=float, default=0.7,
                        help='Poids sémantique vs fréquence, 0.0-1.0 (défaut: 0.7)')
    parser.add_argument('--download-vectors', action='store_true',
                        help='Télécharger les vecteurs automatiquement si absents (non interactif)')

    # Forced words
    parser.add_argument('--contains', type=str, nargs='+', default=None,
                        help='Mot(s) à inclure obligatoirement (ex: --contains PAIN VERRE)')

    # HTML output with LLM definitions
    parser.add_argument('--html', action='store_true',
                        help='Générer une page HTML interactive dans output/')
    parser.add_argument('--llm-model', type=str, default='gpt-4.1-mini',
                        help='Modèle LLM pour les définitions (défaut: gpt-4.1-mini)')
    parser.add_argument('--llm-api-key', type=str, default=None,
                        help='Clé API LLM (défaut: $OPENAI_API_KEY)')
    parser.add_argument('--llm-base-url', type=str, default=None,
                        help='URL de base de l\'API LLM (optionnel)')
    parser.add_argument('--reasoning-effort', type=str, default='medium',
                        choices=['none', 'low', 'medium', 'high', 'xhigh'],
                        help='Niveau de raisonnement du LLM (défaut: medium)')

    args = parser.parse_args()

    # Load .env file for API keys
    from definitions import load_env
    load_env(os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env'))

    # Auto-resolve vectors when --theme is used
    if args.theme and not args.vectors:
        script_dir = os.path.dirname(os.path.abspath(__file__))
        default_vec = os.path.join(script_dir, 'cc.fr.300.vec')
        default_gz = default_vec + '.gz'

        if os.path.exists(default_vec):
            args.vectors = default_vec
        elif os.path.exists(default_gz):
            args.vectors = default_gz
        else:
            # Vectors not found — download them
            if args.download_vectors:
                do_download = True
            else:
                log('Le mode thématique nécessite les vecteurs de mots (~1.3 Go à télécharger).')
                try:
                    answer = input('Télécharger maintenant ? [O/n] ').strip().lower()
                    do_download = answer in ('', 'o', 'oui', 'y', 'yes')
                except (EOFError, KeyboardInterrupt):
                    do_download = False

            if not do_download:
                log('Abandon. Lancez : python download_vectors.py')
                sys.exit(1)

            log('Téléchargement des vecteurs...')
            import subprocess
            subprocess.run([sys.executable,
                            os.path.join(script_dir, 'download_vectors.py'),
                            '-o', script_dir], check=True)

            if os.path.exists(default_vec):
                args.vectors = default_vec
            elif os.path.exists(default_gz):
                args.vectors = default_gz
            else:
                log('Erreur : téléchargement échoué.')
                sys.exit(1)

    # Normalize --contains words
    forced_words = None
    if args.contains:
        from vectors import _normalize
        forced_words = [_normalize(w) for w in args.contains]
        for w in forced_words:
            if len(w) > args.size:
                parser.error(f'Le mot "{w}" ({len(w)} lettres) '
                             f'ne tient pas dans une grille {args.size}×{args.size}')
        if not args.theme and args.vectors:
            args.theme = forced_words[0]

    if args.seed is not None:
        random.seed(args.seed)

    # ── Load lexicon ──────────────────────────────────────────────
    log(f'Chargement du lexique ({args.lexicon})...')
    t0 = time.monotonic()
    lex = Lexicon(args.lexicon, max_length=args.size, min_freq=args.min_freq)
    t1 = time.monotonic()
    log(f'  {lex.stats().splitlines()[0]} en {t1 - t0:.2f}s')

    # ── Semantic theme mode ───────────────────────────────────────
    theme_scores = None
    if args.theme:
        from vectors import load_vectors, compute_theme_scores, blend_scores

        # Collect vocabulary for vector filtering
        vocab = set()
        for word_list in lex.words.values():
            vocab.update(word_list)
        # Add the theme word itself
        from vectors import _normalize as vec_normalize
        vocab.add(vec_normalize(args.theme))

        log(f'Mode thématique : "{args.theme}"')
        t0 = time.monotonic()
        cache_dir = os.path.dirname(os.path.abspath(args.vectors))
        vectors = load_vectors(args.vectors, vocab, cache_dir=cache_dir)
        t1 = time.monotonic()
        log(f'  {len(vectors)} vecteurs chargés en {t1 - t0:.1f}s')

        try:
            theme_scores = compute_theme_scores(vectors, args.theme)
        except ValueError as e:
            log(f'Erreur : {e}')
            sys.exit(1)

        alpha = args.theme_weight

        def reorder_fn(_length: int, words: list[str]) -> list[str]:
            ranked = blend_scores(theme_scores, words, alpha=alpha)
            return [w for w, _ in ranked]

        lex.reorder(reorder_fn)
        log(f'  Lexique réordonné (poids thème: {alpha:.0%})')

    # ── Generate grid ─────────────────────────────────────────────
    label = f'{args.size}×{args.size}'
    if forced_words:
        label += f' [contient: {", ".join(forced_words)}]'
    if args.theme:
        label += f' [thème: {args.theme}]'
    log(f'Génération d\'une grille {label}...')
    gen = TemplateGenerator(args.size, lex, forced_words=forced_words)

    t_start = time.monotonic()
    grid = gen.solve(timeout=args.timeout)
    t_total = time.monotonic() - t_start

    if grid is None:
        log(f'Échec : aucune grille trouvée en {t_total:.1f}s')
        sys.exit(1)

    # ── Display results ───────────────────────────────────────────
    N = args.size
    nb = grid.count_black()
    pct = 100 * nb / (N * N)
    log(f'Grille {N}×{N} trouvée en {t_total:.1f}s — '
        f'{nb} cases noires ({pct:.1f}%), {len(grid.slots)} mots')

    display = grid.display_compact() if args.compact else grid.display()

    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(display + '\n')
        log(f'Sauvegardée dans {args.output}')
    else:
        print()
        print(display)

    # ── HTML output ────────────────────────────────────────────
    if args.html:
        from numbering import number_grid
        from definitions import generate_definitions
        from html_output import generate_html

        cell_numbers, clues = number_grid(grid)
        words = list({c.word for c in clues})

        api_key = args.llm_api_key or os.environ.get('OPENAI_API_KEY')
        if not api_key:
            log('Erreur: --llm-api-key ou $OPENAI_API_KEY requis pour --html')
            sys.exit(1)

        log('Génération des définitions via LLM...')
        defs = generate_definitions(words, args.llm_model, api_key,
                                    args.llm_base_url, args.reasoning_effort)
        log(f'  {len(defs)} définitions générées')

        html = generate_html(grid, clues, cell_numbers, defs)
        os.makedirs('output', exist_ok=True)
        html_path = os.path.join('output', 'index.html')
        with open(html_path, 'w', encoding='utf-8') as f:
            f.write(html)
        log(f'Page HTML sauvegardée dans {html_path}')

    if args.verbose:
        print()
        for slot in sorted(grid.slots, key=lambda s: (s.direction, s.cells[0])):
            word = ''.join(grid.letters[r][c] for r, c in slot.cells)
            arrow = '→' if slot.direction == 'H' else '↓'
            r, c = slot.cells[0]
            extra = ''
            if theme_scores is not None:
                sim = theme_scores.get(word)
                if sim is not None:
                    extra = f'  (sim={sim:.2f})'
            print(f'  {arrow} ({r + 1:2d},{c + 1:2d}) {word}{extra}')


def log(msg: str):
    print(msg, file=sys.stderr, flush=True)


if __name__ == '__main__':
    main()
