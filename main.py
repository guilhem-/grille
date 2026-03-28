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

    # Forced words
    parser.add_argument('--contains', type=str, nargs='+', default=None,
                        help='Mot(s) à inclure obligatoirement (ex: --contains PAIN VERRE)')

    args = parser.parse_args()

    if args.theme and not args.vectors:
        parser.error('--theme nécessite --vectors (fichier de vecteurs de mots).\n'
                     'Lancez d\'abord : python download_vectors.py')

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
