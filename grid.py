"""Grid module: crossword grid structure, slot extraction, and display."""

from collections import deque


class Slot:
    """A horizontal or vertical word slot in the grid."""
    __slots__ = ('id', 'length', 'cells', 'crossings', 'direction')

    def __init__(self, slot_id: int, cells: list[tuple[int, int]], direction: str):
        self.id = slot_id
        self.length = len(cells)
        self.cells = cells
        self.direction = direction  # 'H' or 'V'
        self.crossings: list[tuple[int, int, int]] = []  # (pos, other_slot_id, other_pos)

    def __repr__(self):
        r, c = self.cells[0]
        return f'Slot({self.direction} {r},{c} len={self.length})'


class Grid:
    """N×N crossword grid with black squares and letters."""

    def __init__(self, size: int):
        self.size = size
        self.black = [[False] * size for _ in range(size)]
        self.letters = [['' for _ in range(size)] for _ in range(size)]
        self.slots: list[Slot] = []
        self.protected: set[tuple[int, int]] = set()  # cells that must stay white

    def copy(self) -> 'Grid':
        g = Grid(self.size)
        for r in range(self.size):
            for c in range(self.size):
                g.black[r][c] = self.black[r][c]
                g.letters[r][c] = self.letters[r][c]
        g.protected = set(self.protected)
        return g

    def place_word(self, word: str, row: int, col: int, direction: str = 'H'):
        """Place a word and protect its cells from becoming black."""
        for i, ch in enumerate(word):
            r = row + (i if direction == 'V' else 0)
            c = col + (i if direction == 'H' else 0)
            self.letters[r][c] = ch
            self.protected.add((r, c))

    def set_black(self, row: int, col: int, symmetric: bool = True) -> bool:
        """Set a cell as black. Returns False if blocked by a protected cell."""
        sr, sc = self.size - 1 - row, self.size - 1 - col
        if (row, col) in self.protected:
            return False
        if symmetric and (sr, sc) in self.protected:
            return False
        self.black[row][col] = True
        if symmetric:
            self.black[sr][sc] = True
        return True

    def clear_black(self, row: int, col: int, symmetric: bool = True):
        self.black[row][col] = False
        if symmetric:
            self.black[self.size - 1 - row][self.size - 1 - col] = False

    def count_black(self) -> int:
        return sum(self.black[r][c] for r in range(self.size) for c in range(self.size))

    def is_connected(self) -> bool:
        N = self.size
        start = None
        white_count = 0
        for r in range(N):
            for c in range(N):
                if not self.black[r][c]:
                    white_count += 1
                    if start is None:
                        start = (r, c)
        if white_count <= 1:
            return True

        visited = set()
        queue = deque([start])
        visited.add(start)
        while queue:
            r, c = queue.popleft()
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                nr, nc = r + dr, c + dc
                if 0 <= nr < N and 0 <= nc < N and not self.black[nr][nc] and (nr, nc) not in visited:
                    visited.add((nr, nc))
                    queue.append((nr, nc))
        return len(visited) == white_count

    def extract_slots(self, min_length: int = 2) -> list[Slot]:
        N = self.size
        slots = []
        cell_to_slot: dict[tuple[int, int, str], tuple[int, int]] = {}

        # Horizontal
        for r in range(N):
            run: list[tuple[int, int]] = []
            for c in range(N + 1):
                if c < N and not self.black[r][c]:
                    run.append((r, c))
                else:
                    if len(run) >= min_length:
                        sid = len(slots)
                        slot = Slot(sid, run[:], 'H')
                        for pos, cell in enumerate(run):
                            cell_to_slot[(cell[0], cell[1], 'H')] = (sid, pos)
                        slots.append(slot)
                    run = []

        # Vertical
        for c in range(N):
            run: list[tuple[int, int]] = []
            for r in range(N + 1):
                if r < N and not self.black[r][c]:
                    run.append((r, c))
                else:
                    if len(run) >= min_length:
                        sid = len(slots)
                        slot = Slot(sid, run[:], 'V')
                        for pos, cell in enumerate(run):
                            cell_to_slot[(cell[0], cell[1], 'V')] = (sid, pos)
                        slots.append(slot)
                    run = []

        # Build crossings
        for slot in slots:
            other_dir = 'V' if slot.direction == 'H' else 'H'
            for pos, (r, c) in enumerate(slot.cells):
                key = (r, c, other_dir)
                if key in cell_to_slot:
                    other_id, other_pos = cell_to_slot[key]
                    slot.crossings.append((pos, other_id, other_pos))

        self.slots = slots
        return slots

    def slot_lengths(self, min_length: int = 2) -> list[int]:
        """Compute slot lengths without building full Slot objects."""
        N = self.size
        lengths = []
        for r in range(N):
            run = 0
            for c in range(N + 1):
                if c < N and not self.black[r][c]:
                    run += 1
                else:
                    if run >= min_length:
                        lengths.append(run)
                    run = 0
        for c in range(N):
            run = 0
            for r in range(N + 1):
                if r < N and not self.black[r][c]:
                    run += 1
                else:
                    if run >= min_length:
                        lengths.append(run)
                    run = 0
        return lengths

    def is_valid_template(self, min_length: int = 2) -> bool:
        N = self.size

        # No fully black row or column
        for r in range(N):
            if all(self.black[r][c] for c in range(N)):
                return False
        for c in range(N):
            if all(self.black[r][c] for r in range(N)):
                return False

        # Connectivity
        if not self.is_connected():
            return False

        # Every white cell must be in at least one slot of min_length
        in_h = [[False] * N for _ in range(N)]
        in_v = [[False] * N for _ in range(N)]

        for r in range(N):
            run: list[tuple[int, int]] = []
            for c in range(N + 1):
                if c < N and not self.black[r][c]:
                    run.append((r, c))
                else:
                    if len(run) >= min_length:
                        for rr, cc in run:
                            in_h[rr][cc] = True
                    run = []

        for c in range(N):
            run: list[tuple[int, int]] = []
            for r in range(N + 1):
                if r < N and not self.black[r][c]:
                    run.append((r, c))
                else:
                    if len(run) >= min_length:
                        for rr, cc in run:
                            in_v[rr][cc] = True
                    run = []

        for r in range(N):
            for c in range(N):
                if not self.black[r][c] and not in_h[r][c] and not in_v[r][c]:
                    return False

        return True

    def display(self) -> str:
        N = self.size
        top = '┌' + '┬'.join(['───'] * N) + '┐'
        mid = '├' + '┼'.join(['───'] * N) + '┤'
        bot = '└' + '┴'.join(['───'] * N) + '┘'
        lines = [top]
        for r in range(N):
            row = '│'
            for c in range(N):
                if self.black[r][c]:
                    row += ' ■ │'
                elif self.letters[r][c]:
                    row += f' {self.letters[r][c]} │'
                else:
                    row += '   │'
            lines.append(row)
            lines.append(mid if r < N - 1 else bot)
        return '\n'.join(lines)

    def display_compact(self) -> str:
        N = self.size
        lines = []
        for r in range(N):
            row = ''
            for c in range(N):
                if self.black[r][c]:
                    row += '■ '
                elif self.letters[r][c]:
                    row += self.letters[r][c] + ' '
                else:
                    row += '. '
            lines.append(row.rstrip())
        return '\n'.join(lines)
