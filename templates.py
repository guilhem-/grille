"""Template generator: creates grid topologies with minimal black squares.

Strategy: greedy iterative (add blacks at optimal positions), then improvement
via random templates with fewer blacks.
"""

import random
import sys
import time

from grid import Grid
from lexicon import Lexicon
from solver import Solver


class TemplateGenerator:
    """Generates crossword templates and solves them."""

    def __init__(self, size: int, lexicon: Lexicon, min_word_length: int = 2,
                 forced_words: list[str] | None = None):
        self.size = size
        self.lex = lexicon
        self.min_len = min_word_length
        self.forced_words = forced_words or []

    # ── Main entry point ───────────────────────────────────────────

    def solve(self, timeout: float = 60.0) -> Grid | None:
        """Generate and solve a grid. Returns filled Grid or None."""
        deadline = time.monotonic() + timeout
        N = self.size

        # Phase 1: Quick greedy search to find first solution
        self._log('  Phase 1 : recherche gloutonne...')
        phase1_budget = min(timeout * 0.4, 45.0)
        best = self._solve_greedy(time.monotonic() + phase1_budget)

        if not best:
            # Fallback to random
            remaining = deadline - time.monotonic()
            if remaining > 2:
                self._log('  Phase secours : templates aléatoires...')
                best = self._solve_random(deadline)
            return best

        best_blacks = best.count_black()
        pct = 100 * best_blacks / (N * N)
        self._log(f'  → Solution initiale : {best_blacks} noires ({pct:.1f}%)')

        # Phase 2: Try to improve with fewer blacks
        improvement_round = 0
        while time.monotonic() < deadline and best_blacks > 2:
            improvement_round += 1
            remaining = deadline - time.monotonic()
            if remaining < 3.0:
                break

            target = best_blacks - 2
            budget = min(remaining * 0.5, 20.0)
            self._log(f'  Phase 2.{improvement_round} : '
                       f'cible {target} noires (budget {budget:.0f}s)...',
                       end='')

            improved = self._try_fewer_blacks(target, time.monotonic() + budget)
            if improved:
                best = improved
                best_blacks = improved.count_black()
                pct = 100 * best_blacks / (N * N)
                self._log(f' amélioré! {best_blacks} noires ({pct:.1f}%)')
            else:
                self._log(f' pas mieux')
                break  # Can't improve further

        return best

    # ── Phase 1: Greedy ────────────────────────────────────────────

    def _init_grid(self) -> Grid:
        """Create initial grid, placing forced words if any.

        Strategy: spread words across the grid to avoid symmetry conflicts.
        H words on evenly spaced rows, V words on evenly spaced columns.
        Trailing blacks are placed only if they don't conflict.
        """
        grid = Grid(self.size)
        N = self.size
        words = self.forced_words
        if not words:
            return grid

        # Split into H and V groups
        h_words = words[::2]   # 1st, 3rd, 5th → horizontal
        v_words = words[1::2]  # 2nd, 4th, 6th → vertical

        # Compute placements spread evenly across grid
        placements: list[tuple[str, int, int, str]] = []

        if h_words:
            step = N / (len(h_words) + 1)
            for i, w in enumerate(h_words):
                row = min(round(step * (i + 1)), N - 1)
                placements.append((w, row, 0, 'H'))

        if v_words:
            step = N / (len(v_words) + 1)
            for i, w in enumerate(v_words):
                col = N - 1 - min(round(step * (i + 1)), N - 1)
                col = max(col, 0)
                placements.append((w, 0, col, 'V'))

        # Step 1: place all letters and protect cells
        for word, row, col, d in placements:
            grid.place_word(word, row, col, d)

        # Step 2: try trailing blacks (best-effort, may fail due to symmetry)
        for word, row, col, d in placements:
            if d == 'H' and col + len(word) < N:
                grid.set_black(row, col + len(word), symmetric=True)
            elif d == 'V' and row + len(word) < N:
                grid.set_black(row + len(word), col, symmetric=True)

        return grid

    def _solve_greedy(self, deadline: float) -> Grid | None:
        N = self.size
        grid = self._init_grid()
        max_blacks = N * N // 3

        attempt = 0
        while time.monotonic() < deadline and grid.count_black() < max_blacks:
            attempt += 1
            grid.extract_slots(self.min_len)

            if not grid.slots:
                break

            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break

            nb = grid.count_black()
            pct = nb / (N * N) * 100
            max_slot = max(s.length for s in grid.slots)

            # Progressive resources: harder templates get less time
            if max_slot > 10:
                bt_limit = 15_000
                solver_timeout = min(2.0, remaining / 3)
            elif max_slot > 8:
                bt_limit = 50_000
                solver_timeout = min(8.0, remaining / 3)
            else:
                bt_limit = 300_000
                solver_timeout = min(20.0, remaining / 2)

            self._log(f'    #{attempt}: {nb} noires ({pct:.0f}%) '
                       f'— {len(grid.slots)} slots (max {max_slot})...', end='')

            solver = Solver(grid, self.lex,
                            timeout=solver_timeout,
                            max_backtracks=bt_limit)

            if solver.solve():
                solver.extract_solution()
                self._log(f' OK ({solver.backtracks} bt)')
                return grid

            self._log(f' x ({solver.backtracks} bt)')

            if not self._add_best_blacks(grid):
                break

        return None

    # ── Phase 2: Improvement ───────────────────────────────────────

    def _try_fewer_blacks(self, target_blacks: int, deadline: float) -> Grid | None:
        """Try to solve with exactly target_blacks total black squares."""
        N = self.size

        for attempt in range(200):
            if time.monotonic() >= deadline:
                break

            grid = self._init_grid()
            initial_blacks = grid.count_black()
            extra = target_blacks - initial_blacks
            if extra < 0:
                return None  # Can't have fewer blacks than the initial placement
            if extra > 0 and not self._place_random_blacks(grid, extra):
                continue
            if not grid.is_valid_template(self.min_len):
                continue
            grid.extract_slots(self.min_len)
            if not self._viable(grid):
                continue

            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break

            solver = Solver(grid, self.lex,
                            timeout=min(5.0, remaining),
                            max_backtracks=200_000)
            if solver.solve():
                solver.extract_solution()
                return grid

        return None

    # ── Black square placement ─────────────────────────────────────

    def _add_best_blacks(self, grid: Grid) -> bool:
        """Add one symmetric pair of black squares at a top-scoring position."""
        N = grid.size
        candidates = []

        for r in range(N):
            for c in range(N):
                if grid.black[r][c]:
                    continue
                sr, sc = N - 1 - r, N - 1 - c
                if (r, c) > (sr, sc):
                    continue
                if grid.black[sr][sc] and (r, c) != (sr, sc):
                    continue

                if not grid.set_black(r, c, symmetric=True):
                    continue  # Protected cell, skip
                if grid.is_valid_template(self.min_len):
                    score = self._score_template(grid)
                    candidates.append((score, r, c))
                grid.clear_black(r, c, symmetric=True)

        if not candidates:
            return False

        # Pick the best position (deterministic for consistent greedy quality)
        candidates.sort(key=lambda x: x[0], reverse=True)
        _, r, c = candidates[0]
        return grid.set_black(r, c, symmetric=True)

    def _score_template(self, grid: Grid) -> float:
        lengths = grid.slot_lengths(self.min_len)
        if not lengths:
            return float('-inf')

        score = 0.0
        for L in lengths:
            count = self.lex.count(L)
            if count == 0:
                return float('-inf')
            if 4 <= L <= 8:
                score += 12
            elif 3 <= L <= 10:
                score += 6
            elif L == 2:
                score -= 25
            elif L >= 11:
                score -= 4 * (L - 10)

        score -= grid.count_black() * 1.5

        if lengths:
            avg = sum(lengths) / len(lengths)
            variance = sum((L - avg) ** 2 for L in lengths) / len(lengths)
            score -= variance * 0.5

        return score

    # ── Random template generation ─────────────────────────────────

    def _solve_random(self, deadline: float) -> Grid | None:
        N = self.size
        max_blacks = N * N // 3

        for nb_blacks in range(0, max_blacks + 1, 2):
            if time.monotonic() >= deadline:
                break

            self._log(f'    Aléatoire {nb_blacks} noires...', end='')

            for attempt in range(100):
                if time.monotonic() >= deadline:
                    break

                grid = self._init_grid()
                if not self._place_random_blacks(grid, nb_blacks):
                    continue
                if not grid.is_valid_template(self.min_len):
                    continue
                grid.extract_slots(self.min_len)
                if not self._viable(grid):
                    continue

                remaining = deadline - time.monotonic()
                solver = Solver(grid, self.lex,
                                timeout=min(10.0, remaining),
                                max_backtracks=200_000)
                if solver.solve():
                    solver.extract_solution()
                    self._log(f' OK (tentative #{attempt + 1})')
                    return grid

            self._log(' x')

        return None

    def _place_random_blacks(self, grid: Grid, count: int) -> bool:
        N = grid.size
        candidates = []
        for r in range(N):
            for c in range(N):
                sr, sc = N - 1 - r, N - 1 - c
                if (r, c) <= (sr, sc):
                    candidates.append((r, c))

        random.shuffle(candidates)

        placed = 0
        for r, c in candidates:
            if placed >= count:
                break
            sr, sc = N - 1 - r, N - 1 - c
            is_center = (r == sr and c == sc)
            cost = 1 if is_center else 2
            if placed + cost <= count:
                if grid.set_black(r, c, symmetric=not is_center):
                    placed += cost

        return placed == count

    def _viable(self, grid: Grid) -> bool:
        for s in grid.slots:
            if self.lex.count(s.length) == 0:
                return False
        return True

    def _log(self, msg: str, end: str = '\n'):
        print(msg, end=end, file=sys.stderr, flush=True)
