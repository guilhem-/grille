# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

French crossword grid generator ("mots croises"). Generates N×N grids (6-15) minimizing black squares, using Lexique3 as the word database. Supports semantic theme mode via fastText word embeddings, forced word inclusion, and interactive HTML output with LLM-generated definitions. Includes a standalone interactive editor (`editor.html`).

## Running

```bash
# Basic grid generation
python3 main.py -s 10

# With theme (downloads ~1.3GB vectors on first use)
python3 main.py -s 10 --theme MER

# Non-interactive vector download (for scripts)
python3 main.py -s 10 --theme MER --download-vectors

# Forced words + theme
python3 main.py -s 10 --contains PAIN VIN --theme NOURRITURE

# HTML output with LLM definitions (requires OPENAI_API_KEY in .env or env)
python3 main.py -s 10 --theme MER --html

# Reproducible with seed
python3 main.py -s 13 --seed 42 -v
```

No external Python dependencies (stdlib only). Requires Python 3.10+ (uses `int.bit_count()`).

## Data Files

- `Lexique383.tsv` — Lexique3 word database (must be downloaded separately, not in git)
- `cc.fr.300.vec` / `cc.fr.300.vec.gz` — fastText French word vectors (~4.5GB / ~1.3GB), auto-downloaded when `--theme` is first used
- `*.cache.pkl` — Cached filtered vectors keyed by vocab hash (auto-generated, gitignored)
- `.env` — Contains `OPENAI_API_KEY` for HTML definition generation (gitignored)

## Architecture

The pipeline is: **CLI (main.py)** -> **Template generation** -> **CSP solving** -> **Display/HTML output**.

### Core solving pipeline

1. **`lexicon.py`** — Loads Lexique3 TSV, normalizes words (uppercase ASCII, accent removal), builds bitset indexes: `index[length][position][char]` where each entry is a Python `int` bitset. Constraint intersection is a single `&` operation.

2. **`templates.py`** — Generates grid topologies (black square placement). Two-phase approach: greedy search adding black squares at scored positions, then improvement phase trying fewer blacks. Supports both symmetric (180° rotation, default) and asymmetric (`--optimal-black`) modes.

3. **`solver.py`** — CSP backtracking solver with: AC-3 arc consistency, MRV (Minimum Remaining Values) heuristic, forward checking with singleton propagation, uniqueness constraints. Forced words get priority in slot selection and candidate ordering.

4. **`grid.py`** — Grid data structure with `Slot` objects (cells, crossings, direction). Handles black square placement with 180° symmetry, connectivity validation (BFS), slot extraction, and display formatting.

### Theme & vectors

5. **`vectors.py`** — Loads fastText `.vec` files filtered to lexicon vocabulary. Caches filtered vectors as pickle (keyed by vocab hash). Computes cosine similarity scores and blends them with frequency rank via `alpha` weight.

### HTML output pipeline

6. **`numbering.py`** — Assigns crossword clue numbers to slots (H before V at each cell).
7. **`definitions.py`** — Calls OpenAI-compatible Chat Completions API to generate witty French definitions. Includes `.env` loader.
8. **`html_output.py`** — Generates self-contained interactive HTML page with grid, input navigation, solution reveal, and confetti on completion.

### Interactive editor (`editor.html`)

Self-contained single-file crossword editor. Open directly in a browser — no build step, no server.

**Features:**
- Grid editing: black cell placement (with 180° symmetry toggle), letter input, undo/redo (Ctrl+Z/Y)
- Lexicon: loads Lexique3 TSV, cached in IndexedDB for instant reload, configurable min frequency
- Suggestion panel: shows matching words for the selected slot with background feasibility check (checks crossing slots have valid completions), cursor-aware shorter-word suggestions with black cell placement
- Two solvers (both run in Web Workers for non-blocking UI):
  - **Résoudre**: fills the grid respecting the current black cell layout
  - **Résoudre + noires**: iteratively adds black cells at scored positions to find a solvable configuration
- Definition display: shows LLM-generated definition and Wiktionnaire link for the selected word
- Statistics bar: black cell density with quality rating, word count by direction, length stats
- LLM integration: generates definitions via OpenAI-compatible API (key stored in sessionStorage)
- Export: JSON (round-trip) and standalone HTML viewer

**Exported viewer (`crossword.html`):**
- Side-panel clue display showing definitions for the selected cell (current direction first)
- Direction-aware cursor: Space/click toggles H/V, arrows set direction, advance/backspace follow direction
- Undo/redo (Ctrl+Z/Y)
- Word highlighting for the active slot
- Hold-to-reveal solution, per-clue reveal buttons, confetti on completion

## Key Design Decisions

- **Bitsets as Python ints**: All domain filtering uses bitwise AND on native Python `int`s — no numpy needed. This is the core performance trick.
- **Bitsets as JS BigInts**: The editor mirrors the Python approach using native BigInt for domain filtering. The Web Worker rebuilds the BigInt index from `LEX_WORDS` on each solve to avoid serialization issues.
- **Word ordering matters**: Words sorted by frequency (or blended theme score) are tried first during search. The lexicon `reorder()` method rebuilds indexes after re-sorting.
- **Protected cells**: Forced words use `grid.protected` to prevent their cells from becoming black during template generation, but the solver independently enforces forced word placement via constraints.
- **Two-phase template search**: Phase 1 finds a valid grid greedily; Phase 2 iteratively tries fewer black squares within the remaining time budget.
- **All output goes to stderr** except the grid itself (stdout), allowing piping.
- **Inline Web Workers**: Solver code is embedded as a string array joined at runtime, turned into a Blob URL. This keeps everything in a single HTML file with no build step.

## Language

The codebase, comments, CLI messages, and definitions are in French. Variable names and docstrings use English.
