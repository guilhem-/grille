"""Crossword-style numbering: assigns clue numbers to slots."""

from dataclasses import dataclass
from grid import Grid


@dataclass
class NumberedClue:
    number: int
    direction: str  # 'H' or 'V'
    word: str
    row: int
    col: int


def number_grid(grid: Grid) -> tuple[dict[tuple[int, int], int], list[NumberedClue]]:
    """Assign crossword clue numbers and return (cell_numbers, clues).

    cell_numbers: maps (row, col) -> clue number for cells that start a slot.
    clues: list of NumberedClue with word text extracted from the grid.
    """
    # Build lookup: starting cell -> list of slots
    start_to_slots: dict[tuple[int, int], list] = {}
    for slot in grid.slots:
        start = slot.cells[0]
        start_to_slots.setdefault(start, []).append(slot)

    cell_numbers: dict[tuple[int, int], int] = {}
    clues: list[NumberedClue] = []
    current_number = 1

    for r in range(grid.size):
        for c in range(grid.size):
            if (r, c) not in start_to_slots:
                continue
            cell_numbers[(r, c)] = current_number
            # H before V for conventional ordering
            for slot in sorted(start_to_slots[(r, c)],
                               key=lambda s: (0 if s.direction == 'H' else 1)):
                word = ''.join(grid.letters[row][col] for row, col in slot.cells)
                clues.append(NumberedClue(
                    number=current_number,
                    direction=slot.direction,
                    word=word,
                    row=r,
                    col=c,
                ))
            current_number += 1

    return cell_numbers, clues
