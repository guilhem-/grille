"""CSP solver for crossword grid filling.

Uses bitset domains with arc consistency, MRV heuristic, forward checking,
and singleton propagation for fast constraint solving.
"""

import random
import time
from lexicon import Lexicon
from grid import Grid, Slot


class Solver:
    """Constraint satisfaction solver for crossword filling."""

    def __init__(self, grid: Grid, lexicon: Lexicon,
                 timeout: float = 30.0, max_backtracks: int = 500_000):
        self.grid = grid
        self.lex = lexicon
        self.timeout = timeout
        self.max_backtracks = max_backtracks

        self.slots = grid.slots
        self.n = len(self.slots)

        # Pre-compute: slot IDs grouped by word length (for uniqueness)
        self.by_length: dict[int, list[int]] = {}
        for s in self.slots:
            self.by_length.setdefault(s.length, []).append(s.id)

        # Cache index table references per slot (avoid dict lookup in hot path)
        self._idx = [self.lex.index.get(s.length) for s in self.slots]

        # Domains: one bitset per slot
        self.domains = [self.lex.full_domain(s.length) for s in self.slots]

        # Assignments: -1 = unassigned
        self.assigned = [-1] * self.n

        # Constrain domains from pre-placed letters in the grid
        self._apply_fixed_letters()

        # Stats
        self.backtracks = 0
        self.assignments = 0
        self.t0 = 0.0

    def _apply_fixed_letters(self):
        """Constrain domains based on letters already placed in the grid."""
        for s in self.slots:
            idx_s = self._idx[s.id]
            if idx_s is None:
                continue
            for pos, (r, c) in enumerate(s.cells):
                ch = self.grid.letters[r][c]
                if ch:
                    ci = ord(ch) - 65
                    self.domains[s.id] &= idx_s[pos][ci]

    def solve(self) -> bool:
        """Solve the crossword. Returns True on success."""
        self.t0 = time.monotonic()

        # Initial viability
        if any(d == 0 for d in self.domains):
            return False

        # Arc consistency: prune incompatible candidates globally
        if not self._ac3():
            return False

        # Cascade singleton assignments
        if not self._propagate_singletons():
            return False

        # Already fully solved?
        if all(a >= 0 for a in self.assigned):
            return True

        return self._search()

    # ── Arc consistency ────────────────────────────────────────────

    def _ac3(self) -> bool:
        """Full arc consistency until convergence."""
        changed = True
        while changed:
            changed = False
            for s in self.slots:
                sid = s.id
                if self.assigned[sid] >= 0:
                    continue
                idx_s = self._idx[sid]
                if idx_s is None:
                    return False
                for pos, oid, opos in s.crossings:
                    if self.assigned[oid] >= 0:
                        continue
                    idx_o = self._idx[oid]
                    if idx_o is None:
                        return False
                    old = self.domains[sid]
                    supported = 0
                    od = self.domains[oid]
                    for c in range(26):
                        my_mask = old & idx_s[pos][c]
                        if my_mask and (od & idx_o[opos][c]):
                            supported |= my_mask
                    if supported != old:
                        self.domains[sid] = supported
                        changed = True
                        if supported == 0:
                            return False
        return True

    # ── Singleton propagation ──────────────────────────────────────

    def _propagate_singletons(self) -> bool:
        """Assign slots with exactly one candidate and cascade."""
        changed = True
        while changed:
            changed = False
            for i in range(self.n):
                if self.assigned[i] >= 0:
                    continue
                d = self.domains[i]
                if d == 0:
                    return False
                if d.bit_count() == 1:
                    wi = d.bit_length() - 1
                    if not self._assign(i, wi):
                        return False
                    changed = True
        return True

    # ── Assignment with forward checking ───────────────────────────

    def _assign(self, sid: int, wi: int) -> bool:
        """Assign word index wi to slot sid. Propagate constraints."""
        s = self.slots[sid]
        word = self.lex.word_at(s.length, wi)
        self.assigned[sid] = wi
        self.domains[sid] = 1 << wi
        self.assignments += 1

        # Uniqueness: remove this word from all other same-length slots
        removal = ~(1 << wi)
        for other_sid in self.by_length.get(s.length, []):
            if other_sid != sid and self.assigned[other_sid] < 0:
                self.domains[other_sid] &= removal
                if self.domains[other_sid] == 0:
                    return False

        # Cross-constraints: fix letter at each crossing
        for pos, oid, opos in s.crossings:
            if self.assigned[oid] >= 0:
                # Consistency check with already-assigned crossing slot
                ow = self.lex.word_at(self.slots[oid].length, self.assigned[oid])
                if ow[opos] != word[pos]:
                    return False
                continue
            idx_o = self._idx[oid]
            if idx_o is None:
                return False
            ci = ord(word[pos]) - 65
            self.domains[oid] &= idx_o[opos][ci]
            if self.domains[oid] == 0:
                return False

        return True

    # ── Backtracking search ────────────────────────────────────────

    def _search(self) -> bool:
        # Limits
        if self.backtracks > self.max_backtracks:
            return False
        if time.monotonic() - self.t0 > self.timeout:
            return False

        # MRV: pick unassigned slot with smallest domain
        # Tie-breaking: random choice among tied slots (for variety across seeds)
        min_bc = 1 << 60
        tied: list[int] = []
        for i in range(self.n):
            if self.assigned[i] >= 0:
                continue
            bc = self.domains[i].bit_count()
            if bc == 0:
                return False
            if bc < min_bc:
                min_bc = bc
                tied = [i]
            elif bc == min_bc:
                tied.append(i)

        if not tied:
            return True  # All assigned → success

        best = random.choice(tied)
        best_bc = min_bc

        # Save state for backtracking
        saved_d = self.domains[:]
        saved_a = self.assigned[:]

        # Iterate candidates: lowest bit = highest frequency word
        # Limit candidates to avoid wasting time on dead-end branches
        max_try = min(best_bc, 500)
        tried = 0
        d = saved_d[best]
        while d and tried < max_try:
            bit = d & (-d)
            wi = bit.bit_length() - 1
            d ^= bit
            tried += 1

            # Check limits periodically
            if self.backtracks > self.max_backtracks:
                break
            if (self.assignments & 0x3FF) == 0:
                if time.monotonic() - self.t0 > self.timeout:
                    break

            # Restore clean state for this attempt
            self.domains[:] = saved_d
            self.assigned[:] = saved_a

            # Assign → forward check → propagate singletons → recurse
            if (self._assign(best, wi)
                    and self._propagate_singletons()
                    and self._search()):
                return True

            self.backtracks += 1

        # All candidates failed: restore and report failure
        self.domains[:] = saved_d
        self.assigned[:] = saved_a
        return False

    # ── Solution extraction ────────────────────────────────────────

    def extract_solution(self):
        """Write assigned words back into the grid."""
        for s in self.slots:
            if self.assigned[s.id] >= 0:
                word = self.lex.word_at(s.length, self.assigned[s.id])
                for pos, (r, c) in enumerate(s.cells):
                    self.grid.letters[r][c] = word[pos]
