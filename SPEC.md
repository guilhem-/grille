# Grille — Générateur de Mots Croisés Français

## 1. Objectif

Produire automatiquement des grilles de mots croisés carrées (N×N) en français,
en **minimisant le nombre de cases noires** et en **maximisant la vitesse** de génération.
Lexique exclusif : Lexique3 (v3.83).

---

## 2. Drivers de conception

| # | Driver | Priorité | Justification |
|---|--------|----------|---------------|
| D1 | **Minimisation des cases noires** | Critique | Objectif principal — une grille de qualité maximise la densité de lettres. Cible : ≤ 18 % de cases noires pour une 13×13. |
| D2 | **Vitesse de génération** | Critique | Génération en secondes, pas en minutes. Permet l'exploration de nombreuses topologies. |
| D3 | **Qualité lexicale** | Haute | Privilégier les mots courants (fréquence Lexique3). Éviter les mots obscurs sauf nécessité structurelle. |
| D4 | **Respect des conventions françaises** | Haute | Symétrie 180°, mots ≥ 2 lettres, zone blanche connexe, pas de doublon. |
| D5 | **Simplicité architecturale** | Moyenne | Un seul binaire Python, zéro dépendance externe (hors stdlib + Lexique3). |

---

## 3. Conventions de grille (style français)

- **Forme** : carrée N×N (tailles supportées : 8, 10, 13, 15)
- **Symétrie** : rotation 180° des cases noires (point central)
- **Longueur minimale des mots** : 2 lettres (tradition française)
- **Connexité** : toutes les cases blanches forment une composante connexe
- **Couverture** : chaque case blanche appartient à au moins un mot horizontal ET un mot vertical (mots *croisés*)
- **Unicité** : aucun mot n'apparaît deux fois dans la grille
- **Pas de rangée/colonne entièrement noire**

---

## 4. Architecture

```
┌─────────────────────────────────────────────┐
│                    CLI                       │
│  (argparse : taille, seed, timeout, export)  │
├─────────────────────────────────────────────┤
│              Orchestrateur                   │
│  Boucle : template → remplissage → scoring  │
├──────────────┬──────────────────────────────┤
│  Générateur  │        Solveur CSP           │
│  de templates│  (backtracking + AC)          │
│  (topologie) │                              │
├──────────────┴──────────────────────────────┤
│            Index lexical                     │
│  Bitset[longueur][position][lettre]          │
├─────────────────────────────────────────────┤
│          Lexique3 (fichier TSV)              │
└─────────────────────────────────────────────┘
```

### Modules

| Module | Fichier | Responsabilité |
|--------|---------|----------------|
| `lexicon` | `lexicon.py` | Chargement Lexique3, filtrage, index bitset |
| `grid` | `grid.py` | Structure de grille, slots, symétrie, connexité |
| `solver` | `solver.py` | CSP : backtracking + forward checking + AC |
| `templates` | `templates.py` | Génération de topologies à cases noires minimales |
| `main` | `main.py` | CLI, orchestration, affichage |

---

## 5. Algorithme

### 5.1 Index lexical (structure clé pour la performance)

Pour chaque longueur L de mot :
- `words[L]` : liste ordonnée par fréquence décroissante des mots de longueur L
- `index[L][pos][char]` : **bitset** (Python `int`) où le bit `i` est à 1 ssi `words[L][i][pos] == char`

**Pourquoi des bitsets ?** L'intersection de contraintes = `AND` bitwise → O(N/64) au lieu de O(N).
Pour ~5 000 mots de longueur donnée, un bitset = 625 octets. Les opérations AND/OR/popcount
sur les `int` Python sont implémentées en C pur → extrêmement rapides.

### 5.2 Représentation des slots

Un **slot** = une séquence de cases blanches consécutives (horizontale ou verticale).

```python
Slot:
  id: int
  length: int
  cells: [(row, col), ...]           # coordonnées des cases
  crossings: [(pos, other_slot_id, other_pos), ...]  # intersections
  domain: int                         # bitset des mots candidats
  assigned: int | None                # index du mot assigné
```

### 5.3 Solveur CSP — Backtracking avec propagation

```
SOLVE(slots, index):
  1. Choisir le slot S avec le plus petit domain (MRV — Minimum Remaining Values)
     → En cas d'égalité, choisir celui avec le plus de crossings (degree heuristic)
  2. Si tous les slots sont assignés → SUCCÈS
  3. Si domain(S) == 0 → ÉCHEC (backtrack)
  4. Pour chaque mot W dans domain(S), par fréquence décroissante :
     a. Assigner W à S
     b. Pour chaque crossing (pos, T, tpos) de S :
        - Lettre fixée : L = W[pos]
        - Nouveau domaine de T : domain(T) AND index[T.length][tpos][L]
     c. Propager (forward checking) :
        - Si un domaine voisin tombe à 0 → skip W
        - Si un domaine voisin tombe à 1 → propager récursivement (AC singleton)
     d. Appeler SOLVE récursivement
     e. Si succès → retourner
     f. Sinon → restaurer les domaines (backtrack)
  5. ÉCHEC
```

**Optimisations clés :**
- **Bitset domains** : toutes les opérations de filtrage = AND sur entiers Python
- **popcount** via `int.bit_count()` (Python 3.10+) pour compter les candidats
- **MRV** : O(n) sur les slots, avec cache du bit_count
- **Propagation singleton** : quand un domaine tombe à 1 mot, on fixe ce mot et on propage
- **Restauration** : sauvegarde des domaines sur la pile (copie d'int = O(1))
- **Ordering des valeurs** : mots triés par fréquence → les mots courants sont essayés en premier
- **Échec rapide** : vérification immédiate des domaines voisins avant récursion

### 5.4 Génération de templates (topologie)

Stratégie : **recherche incrémentale par nombre de cases noires croissant**.

```
GENERATE_GRID(N, lexicon):
  Pour nb_black = 0, 2, 4, 6, ... :        # par paires (symétrie 180°)
    Pour chaque template T avec nb_black cases noires :
      - Vérifier : symétrie 180°, connexité, mots ≥ 2 lettres
      - Extraire les slots
      - Initialiser les domaines (bitsets)
      - Lancer le solveur CSP avec timeout
      - Si succès → retourner la grille remplie
    (Limiter le nombre de templates testés par palier)
```

**Génération des templates :**
- Placer les cases noires par paires symétriques
- Heuristique de placement : privilégier les bords et les intersections de slots longs
  (casser les slots trop longs = difficiles à remplir)
- Validation rapide : BFS pour connexité, scan pour longueurs min

### 5.5 Scoring et sélection

Si plusieurs grilles sont produites, scorer par :
1. Nombre de cases noires (moins = mieux) — poids dominant
2. Fréquence moyenne des mots (plus = mieux)
3. Diversité des longueurs de mots

---

## 6. Préparation du lexique

### Filtrage depuis Lexique3

1. Charger `Lexique383.tsv` (colonne `ortho`)
2. Convertir en majuscules, supprimer les accents (É→E, À→A, Ç→C, etc.)
3. Filtrer :
   - Garder uniquement les mots composés de lettres A-Z (pas d'espaces, tirets, apostrophes)
   - Longueur ≥ 2 et ≤ N (taille de la grille)
   - Dédupliquer (après normalisation)
4. Trier par fréquence décroissante (`freqfilms2` + `freqlivres`)
5. Indexer par longueur → bitsets

### Taille attendue après filtrage

~25 000 – 40 000 mots uniques exploitables.

---

## 7. Interface CLI

```bash
# Génération standard
python main.py --size 13

# Avec graine reproductible
python main.py --size 13 --seed 42

# Timeout par template
python main.py --size 10 --timeout 5

# Export texte
python main.py --size 13 --output grille.txt
```

### Affichage

```
┌───┬───┬───┬───┬───┬───┬───┬───┐
│ M │ A │ R │ C │ H │ E │ R │ ■ │
├───┼───┼───┼───┼───┼───┼───┼───┤
│ O │ ■ │ E │ N │ U │ I │ ■ │ P │
├───┼───┼───┼───┼───┼───┼───┼───┤
│ T │ R │ I │ ■ │ M │ N │ E │ A │
├───┼───┼───┼───┼───┼───┼───┼───┤
...
```

---

## 8. Contraintes techniques

- **Python 3.10+** (pour `int.bit_count()`)
- **Zéro dépendance** hors stdlib (pas de numpy, pas de pip install)
- **Lexique3** téléchargé séparément (non inclus dans le repo)
- **Temps cible** : < 30s pour une 10×10, < 120s pour une 13×13
- **Mémoire** : < 500 Mo

---

## 9. Risques et mitigations

| Risque | Impact | Mitigation |
|--------|--------|------------|
| Grille infaisable avec peu de cases noires | Temps perdu | Timeout par template + incrémentation rapide |
| Lexique trop restreint après filtrage | Grilles impossibles | Garder les mots rares comme dernier recours (fréquence > 0) |
| Backtracking explosif sur grandes grilles | Timeout | Forward checking agressif + propagation singleton + limite de backtracks |
| Mots de 2 lettres trop nombreux | Qualité basse | Pénaliser les templates avec trop de slots courts |

---

## 10. Éditeur interactif (`editor.html`)

### 10.1 Vérification de faisabilité en arrière-plan (worker)

Lorsque le panneau de suggestions affiche des mots candidats pour le slot sélectionné, un **web worker** évalue en arrière-plan si chaque mot candidat permet de compléter la grille (c'est-à-dire que chaque mot croisé conserve au moins une solution valide dans le lexique).

#### Comportement visuel

| État du mot candidat | Style |
|---|---|
| En attente d'évaluation | Normal (aucun style) |
| En cours d'évaluation | *Italique* |
| Faisable (les croisements ont tous au moins 1 solution) | **Gras** |
| Infaisable (au moins un croisement sans solution) | ~~Barré~~ |

L'évaluation procède mot par mot dans l'ordre de la liste. Le mot en cours d'évaluation est affiché en italique. Une fois évalué, il passe en gras (faisable) ou barré (infaisable), puis le worker passe au mot suivant.

#### Adaptation au changement de sélection

Quand l'utilisateur change de slot sélectionné (changement de cellule focus ou de direction) :
1. Le worker en cours est **annulé** (ou son résultat ignoré).
2. Une nouvelle évaluation démarre pour la nouvelle liste de candidats.

Cela garantit que les ressources CPU sont toujours consacrées au slot actif.

#### Algorithme de vérification

Pour chaque mot candidat W du slot sélectionné S :
1. Simuler l'affectation de W à S (fixer les lettres de W dans les cellules du slot).
2. Pour chaque slot croisé T qui intersecte S :
   - Calculer le domaine de T en appliquant les contraintes de lettres déjà connues (lettres existantes + lettre imposée par W à la position de croisement).
   - Si le domaine de T est vide → W est **infaisable**, arrêter et passer au suivant.
3. Si tous les croisements conservent un domaine non-vide → W est **faisable**.

### 10.2 Génération intelligente de mots plus courts (avec cases noires)

Actuellement, les suggestions de mots plus courts proposent uniquement des mots commençant au début du slot (mot + ■) ou finissant à la fin du slot (■ + mot).

La nouvelle logique prend en compte **la position du curseur et les lettres déjà définies** pour placer la case noire de façon pertinente :

#### Principe

Au lieu de toujours proposer `MOT■` (noir à droite/en bas) et `■MOT` (noir à gauche/en haut), on identifie les **segments définis contigus autour de la position courante** du curseur.

#### Algorithme

Soit un slot de longueur L, le curseur en position `p` (0-indexed dans le slot), et les lettres connues `K[0..L-1]` (vide si non défini) :

1. **Trouver les bornes du segment défini autour de `p`** :
   - `left` = la position la plus à gauche depuis `p` telle que toutes les positions entre `left` et `p` sont soit définies (lettre existante) soit la position `p` elle-même.
   - `right` = idem vers la droite.
   - Étendre `left` et `right` pour inclure les positions consécutives déjà définies adjacentes à `p`.

2. **Générer les sous-slots candidats** :
   - Pour chaque longueur `subL` de 2 à L-1 :
     - Proposer un sous-slot uniquement si la case noire tombe sur une position **non définie** (pas de lettre existante).
     - Le sous-slot doit inclure la position courante `p` du curseur.
     - La case noire est placée juste après la dernière position du sous-slot (côté droit) ou juste avant la première position (côté gauche), à condition que cette position soit vide.

3. **Filtrer** : ne proposer que les sous-slots dont la case noire est adjacente à une zone non définie, pas au milieu de lettres existantes.

Cela évite de proposer `■MOT` quand les premières lettres du slot sont déjà remplies (car placer un noir là écraserait du contenu), et favorise les coupures aux frontières naturelles entre zones remplies et zones vides.
