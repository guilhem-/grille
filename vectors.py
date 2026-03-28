"""Word vector module: loads embeddings and computes semantic similarity.

Supports fastText/word2vec text format (.vec):
  First line: num_words num_dims
  Subsequent lines: word dim1 dim2 ... dimN

Filtered vectors are cached as pickle for fast reloads.
"""

import hashlib
import math
import os
import pickle
import sys
import unicodedata

# Same accent table as lexicon.py
_ACCENT_TABLE = str.maketrans(
    'àâäéèêëïîôùûüçœæÀÂÄÉÈÊËÏÎÔÙÛÜÇŒÆ',
    'aaaeeeeiioouucoeAAAEEEEIIOOUUCOE'
)


def _normalize(word: str) -> str:
    """Normalize to uppercase ASCII (same as lexicon)."""
    w = word.upper().translate(_ACCENT_TABLE)
    nfkd = unicodedata.normalize('NFKD', w)
    return ''.join(c for c in nfkd if not unicodedata.combining(c))


def load_vectors(vec_path: str, vocab: set[str],
                 cache_dir: str | None = None) -> dict[str, list[float]]:
    """Load word vectors filtered to vocab. Uses pickle cache for speed.

    Args:
        vec_path: Path to .vec text file (fastText/word2vec format)
        vocab: Set of normalized words to keep
        cache_dir: Directory for cache file (default: same as vec_path)

    Returns:
        dict mapping normalized word to float vector
    """
    if cache_dir is None:
        cache_dir = os.path.dirname(vec_path) or '.'

    # Cache key based on vocab content + vec file
    vocab_hash = hashlib.md5(str(sorted(vocab)).encode()).hexdigest()[:12]
    basename = os.path.splitext(os.path.basename(vec_path))[0]
    cache_path = os.path.join(cache_dir, f'{basename}.{vocab_hash}.cache.pkl')

    # Try loading from cache
    if os.path.exists(cache_path):
        try:
            vec_mtime = os.path.getmtime(vec_path)
            cache_mtime = os.path.getmtime(cache_path)
            if cache_mtime > vec_mtime:
                _log(f'  Cache trouvé : {cache_path}')
                with open(cache_path, 'rb') as f:
                    return pickle.load(f)
        except (OSError, pickle.UnpicklingError):
            pass

    # Parse full .vec file, filtering to vocab (supports .gz)
    _log(f'  Lecture de {vec_path} (filtrage {len(vocab)} mots)...')
    vectors = {}
    dims = None
    line_count = 0

    import gzip as _gzip
    import io as _io
    if vec_path.endswith('.gz'):
        _raw = _gzip.open(vec_path, 'rb')
        f = _io.TextIOWrapper(_raw, encoding='utf-8', errors='replace')
    else:
        f = open(vec_path, 'r', encoding='utf-8', errors='replace')

    try:
        first_line = f.readline().strip().split()

        # Check if first line is header
        if len(first_line) == 2 and first_line[0].isdigit() and first_line[1].isdigit():
            dims = int(first_line[1])
            total = int(first_line[0])
            _log(f'  Format: {total} mots × {dims} dimensions')
        else:
            # First line is a word vector
            _process_line(first_line, vocab, vectors, dims)

        for line in f:
            line_count += 1
            if line_count % 200_000 == 0:
                _log(f'  ... {line_count} lignes, {len(vectors)} vecteurs retenus')

            parts = line.rstrip('\n').split(' ')
            if len(parts) < 3:
                continue

            word = _normalize(parts[0])
            if word not in vocab or word in vectors:
                continue

            try:
                vec = [float(x) for x in parts[1:]]
                if dims is not None and len(vec) != dims:
                    continue
                if dims is None:
                    dims = len(vec)
                vectors[word] = vec
            except ValueError:
                continue
    finally:
        f.close()

    _log(f'  {len(vectors)} vecteurs retenus sur {line_count} lignes')

    # Save cache
    try:
        with open(cache_path, 'wb') as f_cache:
            pickle.dump(vectors, f_cache, protocol=pickle.HIGHEST_PROTOCOL)
        size_mb = os.path.getsize(cache_path) / 1_048_576
        _log(f'  Cache sauvegardé : {cache_path} ({size_mb:.0f} Mo)')
    except OSError as e:
        _log(f'  Avertissement : cache non sauvegardé ({e})')

    return vectors


def _process_line(parts: list[str], vocab: set[str],
                  vectors: dict, dims: int | None):
    """Process a single line from the .vec file."""
    if len(parts) < 3:
        return
    word = _normalize(parts[0])
    if word in vocab and word not in vectors:
        try:
            vectors[word] = [float(x) for x in parts[1:]]
        except ValueError:
            pass


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Compute cosine similarity between two vectors."""
    dot = 0.0
    norm_a = 0.0
    norm_b = 0.0
    for x, y in zip(a, b):
        dot += x * y
        norm_a += x * x
        norm_b += y * y
    denom = math.sqrt(norm_a) * math.sqrt(norm_b)
    return dot / denom if denom > 0 else 0.0


def compute_theme_scores(vectors: dict[str, list[float]],
                         theme_word: str) -> dict[str, float]:
    """Compute cosine similarity of all words to the theme word.

    Args:
        vectors: word → float vector mapping
        theme_word: the theme word (will be normalized)

    Returns:
        dict mapping word to similarity score in [-1, 1]

    Raises:
        ValueError: if theme word has no vector
    """
    theme_key = _normalize(theme_word)

    if theme_key not in vectors:
        # Find close matches for error message
        close = sorted(vectors.keys(),
                       key=lambda w: _edit_dist(w, theme_key))[:5]
        suggestions = ', '.join(close)
        raise ValueError(
            f'Le mot thème "{theme_word}" ({theme_key}) n\'a pas de vecteur. '
            f'Mots proches : {suggestions}'
        )

    theme_vec = vectors[theme_key]
    # Precompute theme norm
    theme_norm = math.sqrt(sum(x * x for x in theme_vec))
    if theme_norm == 0:
        raise ValueError(f'Le vecteur du mot thème "{theme_word}" est nul')

    scores: dict[str, float] = {}
    for word, vec in vectors.items():
        dot = sum(a * b for a, b in zip(theme_vec, vec))
        word_norm = math.sqrt(sum(x * x for x in vec))
        if word_norm > 0:
            scores[word] = dot / (theme_norm * word_norm)
        else:
            scores[word] = 0.0

    return scores


def blend_scores(theme_scores: dict[str, float],
                 words_by_freq: list[str],
                 alpha: float = 0.7) -> list[tuple[str, float]]:
    """Blend semantic similarity with frequency rank.

    Args:
        theme_scores: word → cosine similarity (from compute_theme_scores)
        words_by_freq: words in frequency-descending order (current lexicon order)
        alpha: weight for semantic similarity (0.0 = pure frequency, 1.0 = pure semantic)

    Returns:
        list of (word, blended_score) sorted by score descending
    """
    n = len(words_by_freq)
    if n == 0:
        return []

    # Normalize similarity to [0, 1]
    sims = [theme_scores.get(w, None) for w in words_by_freq]
    valid_sims = [s for s in sims if s is not None]

    if valid_sims:
        min_sim = min(valid_sims)
        max_sim = max(valid_sims)
        sim_range = max_sim - min_sim if max_sim > min_sim else 1.0
    else:
        min_sim = 0.0
        sim_range = 1.0

    result = []
    for i, word in enumerate(words_by_freq):
        # Frequency component: rank-based, 1.0 for most frequent
        freq_score = 1.0 - (i / max(n - 1, 1))

        # Similarity component
        raw_sim = theme_scores.get(word)
        if raw_sim is not None:
            sim_score = (raw_sim - min_sim) / sim_range
        else:
            sim_score = 0.0  # No vector → lowest semantic relevance

        blended = alpha * sim_score + (1.0 - alpha) * freq_score
        result.append((word, blended))

    result.sort(key=lambda x: -x[1])
    return result


def _edit_dist(a: str, b: str) -> int:
    """Simple Levenshtein distance for error suggestions."""
    if len(a) > len(b):
        a, b = b, a
    dists = list(range(len(a) + 1))
    for j, cb in enumerate(b):
        new_dists = [j + 1]
        for i, ca in enumerate(a):
            cost = 0 if ca == cb else 1
            new_dists.append(min(new_dists[i] + 1, dists[i + 1] + 1, dists[i] + cost))
        dists = new_dists
    return dists[-1]


def _log(msg: str):
    print(msg, file=sys.stderr, flush=True)
