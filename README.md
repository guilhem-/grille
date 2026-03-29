# Grille — Generateur de Mots Croises Francais

Generateur automatique de grilles de mots croises en francais, avec mode thematique par similarite semantique.

- Grilles carrees N x N (6 a 15) avec symetrie 180 degres
- Minimisation des cases noires (6-16% selon la taille)
- Lexique : Lexique3 (140 000+ mots francais)
- Mode thematique via word embeddings (fastText)
- Mots imposes (`--contains`)
- Solveur CSP : AC-3 + MRV + forward checking + bitsets

## Installation

```bash
git clone https://github.com/guilhem-/grille.git
cd grille

# Telecharger le lexique
curl -LO http://www.lexique.org/databases/Lexique383/Lexique383.zip
unzip Lexique383.zip Lexique383.tsv
```

Les vecteurs fastText (~1.3 Go) pour le mode thematique sont telecharges automatiquement
a la premiere utilisation de `--theme`. Vous pouvez aussi les telecharger a l'avance :

```bash
python3 download_vectors.py
```

Aucune dependance Python externe (stdlib uniquement). Necessite Python 3.10+.

## Utilisation

```bash
# Grille standard
python3 main.py -s 10

# Grille 13x13 avec graine reproductible
python3 main.py -s 13 --seed 42 -v

# Grille thematique (telecharge les vecteurs automatiquement si absents)
python3 main.py -s 10 --theme MER

# Idem, sans question interactive (pour scripts/CI)
python3 main.py -s 10 --theme MER --download-vectors

# Grille avec mots imposes + theme
python3 main.py -s 10 --contains PAIN VIN FROMAGE --theme NOURRITURE

# Sortie HTML interactive avec definitions generees par LLM
python3 main.py -s 10 --theme MER --html
```

## Options

| Option | Description |
|--------|-------------|
| `-s N` | Taille de la grille (defaut: 10) |
| `--seed N` | Graine aleatoire |
| `-t SEC` | Timeout en secondes (defaut: 120) |
| `--min-freq F` | Frequence minimale des mots (defaut: 1.0) |
| `--theme MOT` | Mot theme pour le mode semantique |
| `--vectors FILE` | Fichier de vecteurs (.vec ou .vec.gz) |
| `--download-vectors` | Telecharger les vecteurs sans confirmation |
| `--theme-weight W` | Poids semantique 0.0-1.0 (defaut: 0.7) |
| `--contains MOT...` | Mot(s) a inclure obligatoirement |
| `--html` | Generer une page HTML interactive dans output/ |
| `--llm-model MODEL` | Modele LLM pour les definitions (defaut: gpt-4.1-mini) |
| `--llm-api-key KEY` | Cle API LLM (defaut: $OPENAI_API_KEY ou .env) |
| `--reasoning-effort` | Niveau de raisonnement : none, low, medium, high, xhigh |
| `-v` | Afficher la liste des mots |
| `-o FILE` | Exporter dans un fichier |

## Exemple : grille thematique "Nourriture"

```
python3 main.py -s 10 --contains PAIN VIN FROMAGE --theme NOURRITURE --vectors cc.fr.300.vec.gz --seed 42
```

```
┌────┬────┬────┬────┬────┬────┬────┬────┬────┬────┐
│  1 │  2 │  3 │  4 │  5 │  6 │  7 │ ## │  8 │  9 │
├────┼────┼────┼────┼────┼────┼────┼────┼────┼────┤
│ ## │ 10 │    │    │    │    │    │ ## │ 11 │    │
├────┼────┼────┼────┼────┼────┼────┼────┼────┼────┤
│ ## │    │ ## │ 12 │    │    │    │    │    │    │
├────┼────┼────┼────┼────┼────┼────┼────┼────┼────┤
│ 13 │    │ 14 │    │ ## │ 15 │    │ ## │ 16 │    │
├────┼────┼────┼────┼────┼────┼────┼────┼────┼────┤
│    │ ## │    │ ## │ 17 │    │    │ 18 │    │    │
├────┼────┼────┼────┼────┼────┼────┼────┼────┼────┤
│ 19 │ 20 │    │ 21 │    │    │ ## │    │ ## │    │
├────┼────┼────┼────┼────┼────┼────┼────┼────┼────┤
│ 22 │    │ ## │ 23 │    │ ## │ 24 │    │ 25 │    │
├────┼────┼────┼────┼────┼────┼────┼────┼────┼────┤
│ 26 │    │    │    │    │ 27 │    │ ## │    │ ## │
├────┼────┼────┼────┼────┼────┼────┼────┼────┼────┤
│ 28 │    │ ## │ 29 │    │    │    │ 30 │    │ ## │
├────┼────┼────┼────┼────┼────┼────┼────┼────┼────┤
│ 31 │    │    │    │    │    │    │    │    │    │
└────┴────┴────┴────┴────┴────┴────┴────┴────┴────┘
```

### Horizontalement

 1. Quand ta maison merite un lifting complet
10. Comme le lapin, mais en adjectif
11. Ce que tu dis quand maman t'appelle
12. Dire qu'on arrete... puis recommencer lundi
13. Le meilleur ami du beurre (et du 5 vertical)
15. Ce qui sort quand on chatouille un Japonais
16. Soldat americain, ou kimono mal plie
17. Chat de gouttiere iranien
19. Comme tes ustensiles de cuisine, en principe
22. Note qui ne nourrit pas son homme
23. Carte maitresse ou aviateur
24. On les entend le 14 juillet
26. Impossible de faire un plateau-repas sans lui
28. Conjonction qui lie le 13 et le 5
29. Voleur des mers, ou de cle USB
31. Ce que le mur porte pour ne pas avoir froid

### Verticalement

 2. Vagabonda sans GPS
 3. Symbole chimique qui n'a rien a voir avec les nanas
 4. Tournoi de tennis, ou porte grande ouverte
 5. Compagnon obligatoire du 26 horizontal
 6. Tu les veneres... ou tu les kiffes grave
 7. Garder entre ses mains, comme un bon verre de 5
 8. Derniere lettre grecque, ou montre chic
 9. Elles sentent le bon et le moins bon
13. Eclater de rire au point de gonfler les joues
14. La ou tu es, exactement maintenant
17. Elle etait lourde sur la balance, jadis
18. Pronom pour nombrilistes
20. Dessert fruite qu'on renverse (tradition oblige)
21. Elle eclaire sans nourrir, dommage
24. Equipe, mais en anglais pour faire moderne
25. Trois fois rien, c'est deja trop
27. Bon gre, mal gre, on y passe
30. Pronom que le the refuse de partager

## Architecture

```
main.py          CLI et orchestration
lexicon.py       Chargement Lexique3, index bitset
solver.py        Solveur CSP (AC-3, MRV, forward checking)
templates.py     Generation de topologies, placement des noires
grid.py          Structure de grille, slots, affichage
vectors.py       Chargement word embeddings, similarite cosinus
download_vectors.py  Telechargement vecteurs fastText
```

## Performances

| Taille | Cases noires | Temps |
|--------|-------------|-------|
| 8x8 | 4 (6%) | ~20s |
| 10x10 | 12 (12%) | ~25s |
| 13x13 | 20 (12%) | ~23s |
| 15x15 | 32 (14%) | ~42s |

## Licence

Lexique3 : CC BY-SA 4.0 (Boris New, Christophe Pallier)
