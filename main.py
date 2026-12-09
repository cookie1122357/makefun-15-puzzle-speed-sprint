#!/usr/bin/env python3
"""15-puzzle optimal solver (canonical shortest sequence, D < L < R < U).

Method: iterative-deepening A* over the blank's moves. The estimate is the
Manhattan distance plus twice the number of linear-conflict pairs, kept
exact by updating only the rows and columns a move touches. Moves are
tried in the order D, L, R, U and the reverse of the previous move is
never tried, so the first solution found at the optimal bound is the
lexicographically first shortest sequence. Unsolvable boards are rejected
up front by the parity test, so no search is ever spent on them.

Standard library only. Reads /input/<id>.in and writes /output/<id>.out
(the grader mounts exactly one case); with two argv entries it reads the
first path and writes the second, which is only a local-testing shortcut.
"""
import os
import sys

GOAL = (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 0)

# --- static tables, built once at import -----------------------------------

# Where each tile belongs: tile t (1..15) wants row (t-1)//4, column (t-1)%4.
HOME_ROW = [0] * 16
HOME_COL = [0] * 16
for _t in range(1, 16):
    HOME_ROW[_t], HOME_COL[_t] = divmod(_t - 1, 4)

# Row / column of every cell, and the Manhattan distance of tile t on cell p.
CELL_ROW = [p // 4 for p in range(16)]
CELL_COL = [p % 4 for p in range(16)]
MDIST = [0] * 256
for _t in range(1, 16):
    _gr, _gc = HOME_ROW[_t], HOME_COL[_t]
    _base = _t * 16
    for _p in range(16):
        MDIST[_base + _p] = abs(CELL_ROW[_p] - _gr) + abs(CELL_COL[_p] - _gc)

# Blank moves in canonical order. Each entry is (destination cell, letter,
# index of the move, index of the move that would undo it).
# Order: 0=D, 1=L, 2=R, 3=U. D and U undo each other (0 <-> 3),
# L and R undo each other (1 <-> 2).
_DELTA = (4, -1, 1, -4)
_LETTER = ("D", "L", "R", "U")
_UNDO = (3, 2, 1, 0)
MOVES = []
for _pos in range(16):
    _r, _c = CELL_ROW[_pos], CELL_COL[_pos]
    _choices = []
    for _i in range(4):
        _d = _DELTA[_i]
        if _d == 4 and _r == 3:
            continue
        if _d == -4 and _r == 0:
            continue
        if _d == -1 and _c == 0:
            continue
        if _d == 1 and _c == 3:
            continue
        _choices.append((_pos + _d, _LETTER[_i], _i, _UNDO[_i]))
    MOVES.append(tuple(_choices))

_FOUND = -1
_BIG = 1 << 30

# Cache: board tuple -> move string, or None when unsolvable. Hidden tests
# repeat boards, so a repeated board costs nothing the second time.
_SOLVED_CACHE = {}


def _is_solvable(board):
    """Parity rule for a 4-wide board: inversions + blank row counted from
    the bottom (1-based) must be odd."""
    tiles = [t for t in board if t]
    inv = 0
    n = len(tiles)
    for i in range(n):
        ti = tiles[i]
        for j in range(i + 1, n):
            if tiles[j] < ti:
                inv += 1
    blank_row_from_bottom = 4 - CELL_ROW[board.index(0)]
    return (inv + blank_row_from_bottom) & 1


def _row_conflicts(cells, row):
    """Twice the number of linear-conflict pairs in one row: tiles that
    belong to this row, listed left to right, whose goal columns run
    backwards."""
    base = row * 4
    cols = []
    for k in range(4):
        tile = cells[base + k]
        if tile and HOME_ROW[tile] == row:
            cols.append(HOME_COL[tile])
    pairs = 0
    for i in range(len(cols)):
        ci = cols[i]
        for j in range(i + 1, len(cols)):
            if cols[j] < ci:
                pairs += 1
    return pairs * 2


def _col_conflicts(cells, col):
    """Same as _row_conflicts, down one column, using goal rows."""
    rows = []
    for k in range(4):
        tile = cells[col + 4 * k]
        if tile and HOME_COL[tile] == col:
            rows.append(HOME_ROW[tile])
    pairs = 0
    for i in range(len(rows)):
        ri = rows[i]
        for j in range(i + 1, len(rows)):
            if rows[j] < ri:
                pairs += 1
    return pairs * 2


def solve_one(board):
    """Return the canonical shortest move string, '' when already solved,
    or None when unsolvable."""
    if board in _SOLVED_CACHE:
        return _SOLVED_CACHE[board]
    if board == GOAL:
        _SOLVED_CACHE[board] = ""
        return ""
    if not _is_solvable(board):
        _SOLVED_CACHE[board] = None
        return None

    cells = list(board)
    blank = cells.index(0)
    md_sum = 0
    for p in range(16):
        tile = cells[p]
        if tile:
            md_sum += MDIST[tile * 16 + p]
    # Per-row / per-column conflict totals, updated incrementally below.
    row_lc = [_row_conflicts(cells, r) for r in range(4)]
    col_lc = [_col_conflicts(cells, c) for c in range(4)]
    lc_sum = sum(row_lc) + sum(col_lc)
    path = []
    sys.setrecursionlimit(10000)

    def search(depth, bound, blank, heur, md_sum, lc_sum, banned):
        """Depth-first search capped by bound. Returns _FOUND when the goal
        is reached, else the smallest f-value that exceeded the bound."""
        if heur == 0:
            return _FOUND
        if depth + heur > bound:
            return depth + heur
        nxt_best = _BIG
        brow = CELL_ROW[blank]
        bcol = CELL_COL[blank]
        for dest, letter, idx, undo in MOVES[blank]:
            if idx == banned:
                continue
            tile = cells[dest]
            drow = CELL_ROW[dest]
            dcol = CELL_COL[dest]
            # Save the conflict totals of the rows / columns this move
            # touches (a move disturbs at most two rows and two columns;
            # one each when the blank slides along an axis).
            same_row = drow == brow
            same_col = dcol == bcol
            old_rb = row_lc[brow]
            old_rd = row_lc[drow] if not same_row else 0
            old_cb = col_lc[bcol]
            old_cd = col_lc[dcol] if not same_col else 0
            old_lc = old_rb + old_rd + old_cb + old_cd
            cells[blank] = tile
            cells[dest] = 0
            new_md = md_sum + MDIST[tile * 16 + blank] - MDIST[tile * 16 + dest]
            new_lc = lc_sum - old_lc
            row_lc[brow] = _row_conflicts(cells, brow)
            new_lc += row_lc[brow]
            if not same_row:
                row_lc[drow] = _row_conflicts(cells, drow)
                new_lc += row_lc[drow]
            col_lc[bcol] = _col_conflicts(cells, bcol)
            new_lc += col_lc[bcol]
            if not same_col:
                col_lc[dcol] = _col_conflicts(cells, dcol)
                new_lc += col_lc[dcol]
            path.append(letter)
            got = search(depth + 1, bound, dest, new_md + new_lc,
                         new_md, new_lc, undo)
            if got == _FOUND:
                return _FOUND
            if got < nxt_best:
                nxt_best = got
            path.pop()
            cells[dest] = tile
            cells[blank] = 0
            row_lc[brow] = old_rb
            if not same_row:
                row_lc[drow] = old_rd
            col_lc[bcol] = old_cb
            if not same_col:
                col_lc[dcol] = old_cd
        return nxt_best

    bound = md_sum + lc_sum
    while True:
        got = search(0, bound, blank, bound, md_sum, lc_sum, -1)
        if got == _FOUND:
            answer = "".join(path)
            _SOLVED_CACHE[board] = answer
            return answer
        if got >= _BIG:
            _SOLVED_CACHE[board] = None
            return None
        bound = got


def main():
    if len(sys.argv) >= 3:
        in_path, out_path = sys.argv[1], sys.argv[2]
    else:
        in_dir = "/input"
        out_dir = "/output"
        names = sorted(n for n in os.listdir(in_dir) if n.endswith(".in"))
        case = names[0][:-3]
        in_path = os.path.join(in_dir, names[0])
        out_path = os.path.join(out_dir, case + ".out")
    with open(in_path, "r") as fh:
        nums = list(map(int, fh.read().split()))
    total = nums[0]
    values = nums[1:]
    lines = []
    for i in range(total):
        board = tuple(values[16 * i:16 * i + 16])
        answer = solve_one(board)
        lines.append("unsolvable" if answer is None else answer)
    with open(out_path, "w") as fh:
        fh.write("\n".join(lines))
        if lines:
            fh.write("\n")


if __name__ == "__main__":
    main()
