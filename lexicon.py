"""Lexicon module: loads Lexique3 and builds bitset indexes for fast CSP solving."""

import csv
import unicodedata
import re

# Accent removal table (precomputed for speed)
_ACCENT_TABLE = str.maketrans(
    'àâäéèêëïîôùûüçœæÀÂÄÉÈÊËÏÎÔÙÛÜÇŒÆ',
    'aaaeeeeiioouucoeAAAEEEEIIOOUUCOE'
)


def _normalize(word: str) -> str:
    """Normalize a word: uppercase, remove accents, ASCII only."""
    w = word.upper().translate(_ACCENT_TABLE)
    # Fallback for any remaining accented chars
    nfkd = unicodedata.normalize('NFKD', w)
    return ''.join(c for c in nfkd if not unicodedata.combining(c))


class Lexicon:
    """Pre-indexed word database using bitsets for O(N/64) constraint operations.

    words[length] : list of words sorted by frequency (descending)
    index[length][position][char_idx] : bitset where bit i=1 iff words[length][i][position] == char
    """

    def __init__(self, tsv_path: str, max_length: int = 15, min_freq: float = 1.0):
        self.words: dict[int, list[str]] = {}
        self.index: dict[int, list[list[int]]] = {}
        self._load(tsv_path, max_length, min_freq)
        self._build_index()

    def _load(self, tsv_path: str, max_length: int, min_freq: float):
        word_freq: dict[str, float] = {}

        with open(tsv_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f, delimiter='\t')
            for row in reader:
                raw = row['ortho'].strip()
                word = _normalize(raw)

                if not word or len(word) < 2 or len(word) > max_length:
                    continue
                if not re.fullmatch(r'[A-Z]+', word):
                    continue

                freq = 0.0
                for col in ('freqfilms2', 'freqlivres'):
                    try:
                        freq += float(row.get(col, '0') or '0')
                    except ValueError:
                        pass

                if word not in word_freq or freq > word_freq[word]:
                    word_freq[word] = freq

        # Group by length, sort by frequency descending, apply min_freq filter
        by_length: dict[int, list[tuple[str, float]]] = {}
        for word, freq in word_freq.items():
            if freq >= min_freq:
                by_length.setdefault(len(word), []).append((word, freq))

        for L, items in by_length.items():
            items.sort(key=lambda x: -x[1])
            self.words[L] = [w for w, _ in items]

    def reorder(self, fn):
        """Re-sort words by a custom scoring function and rebuild the index.

        fn(length: int, words: list[str]) -> list[str]
        """
        for L in self.words:
            self.words[L] = fn(L, self.words[L])
        self._build_index()

    def _build_index(self):
        for L, word_list in self.words.items():
            idx = [[0] * 26 for _ in range(L)]
            for i, word in enumerate(word_list):
                bit = 1 << i
                for pos in range(L):
                    idx[pos][ord(word[pos]) - 65] |= bit
            self.index[L] = idx

    def full_domain(self, length: int) -> int:
        n = len(self.words.get(length, []))
        return (1 << n) - 1 if n else 0

    def word_at(self, length: int, idx: int) -> str:
        return self.words[length][idx]

    def count(self, length: int) -> int:
        return len(self.words.get(length, []))

    def stats(self) -> str:
        total = sum(len(v) for v in self.words.values())
        lines = [f'{total} mots indexés']
        for L in sorted(self.words):
            lines.append(f'  {L:2d} lettres : {len(self.words[L]):6d}')
        return '\n'.join(lines)
