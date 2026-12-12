#!/usr/bin/env python3
"""Optimal 15-puzzle solver: canonical shortest sequence, D < L < R < U.

IDA* with Manhattan distance + linear conflicts. The heuristic is updated
incrementally per move: Manhattan by a precomputed per-tile delta, and
linear conflicts by re-scoring only the pairs that involve the moved tile.
A tile sliding along its row cannot change that row's conflict order (it
only crosses the blank), and likewise down a column, so a move changes
conflicts only when the tile enters or leaves its home row (vertical
move) or home column (horizontal move) -- at most three pairs to check.
Moves are tried in D, L, R, U order and the reverse of the previous move
is banned, so the first solution at the optimal bound is the canonical
lexicographically first shortest sequence. Unsolvable boards are rejected
by the parity test before any search.
"""
import os
import sys

GOAL = (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 0)
HOME_ROW = [0] + [(t - 1) // 4 for t in range(1, 16)]
HOME_COL = [0] + [(t - 1) % 4 for t in range(1, 16)]


def _md(tile, pos):
    return abs(pos // 4 - HOME_ROW[tile]) + abs(pos % 4 - HOME_COL[tile])


# MOVES[blank] = tuple of moves in D, L, R, U order. Each move is
# (dest, letter_code, undo_index, md_deltas, lc_codes, scan) where
# md_deltas[tile] is the Manhattan change when tile slides dest -> blank,
# lc_codes[tile] is +1 when the tile enters its home line, -1 when it
# leaves it, 0 when conflicts cannot change, and scan describes the three
# other cells of the affected line for the +1 and -1 cases:
# (add_cells, rem_cells, positions, tile_pos, add_line, rem_line,
#  home_line, home_pos). positions[i] is the row/column index of the
# i-th scanned cell along the line; tile_pos is the moved tile's index
# along the line after (add) or before (rem) the move -- the same value.
MOVES = []
for _blank in range(16):
    _br, _bc = divmod(_blank, 4)
    _opts = []
    for _idx, (_dr, _dc, _letter) in enumerate(
            ((1, 0, 68), (0, -1, 76), (0, 1, 82), (-1, 0, 85))):
        _r, _c = _br + _dr, _bc + _dc
        if not (0 <= _r < 4 and 0 <= _c < 4):
            continue
        _dest = _r * 4 + _c
        _deltas = tuple(_md(t, _blank) - _md(t, _dest) if t else 0
                        for t in range(16))
        if _dr:  # vertical: tile changes row, column conflicts unchanged
            _codes = tuple(
                1 if HOME_ROW[t] == _br else -1 if HOME_ROW[t] == _r else 0
                for t in range(16))
            _scan = (
                tuple(_br * 4 + k for k in range(4) if k != _bc),
                tuple(_r * 4 + k for k in range(4) if k != _bc),
                tuple(k for k in range(4) if k != _bc),
                _bc, _br, _r, HOME_ROW, HOME_COL)
        else:  # horizontal: tile changes column, row conflicts unchanged
            _codes = tuple(
                1 if HOME_COL[t] == _bc else -1 if HOME_COL[t] == _c else 0
                for t in range(16))
            _scan = (
                tuple(_bc + 4 * k for k in range(4) if k != _br),
                tuple(_c + 4 * k for k in range(4) if k != _br),
                tuple(k for k in range(4) if k != _br),
                _br, _bc, _c, HOME_COL, HOME_ROW)
        _opts.append((_dest, _letter, _idx, (3, 2, 1, 0)[_idx], _deltas,
                      _codes, _scan))
    MOVES.append(tuple(_opts))

_CACHE = {}


def _initial_heur(cells):
    total = 0
    for pos in range(16):
        tile = cells[pos]
        if tile:
            total += _md(tile, pos)
    for line in range(4):
        seq = [HOME_COL[cells[line * 4 + k]] for k in range(4)
               if cells[line * 4 + k] and HOME_ROW[cells[line * 4 + k]] == line]
        for i in range(len(seq)):
            for j in range(i + 1, len(seq)):
                if seq[j] < seq[i]:
                    total += 2
        seq = [HOME_ROW[cells[line + 4 * k]] for k in range(4)
               if cells[line + 4 * k] and HOME_COL[cells[line + 4 * k]] == line]
        for i in range(len(seq)):
            for j in range(i + 1, len(seq)):
                if seq[j] < seq[i]:
                    total += 2
    return total


def solve_one(board):
    cached = _CACHE.get(board, False)
    if cached is not False:
        return cached
    if board == GOAL:
        _CACHE[board] = ""
        return ""
    # Parity: inversions (bitmask popcount) + blank row from bottom, odd.
    seen = 0
    parity = 0
    blank = 15
    for pos in range(16):
        tile = board[pos]
        if tile:
            parity ^= ((seen >> (tile + 1)).bit_count() & 1)
            seen |= 1 << tile
        else:
            blank = pos
    if not (parity ^ ((4 - blank // 4) & 1)):
        _CACHE[board] = None
        return None

    cells = list(board)
    heur = _initial_heur(cells)
    path = bytearray()

    def search(depth, bound, blank, heur, banned,
               cells=cells, path=path, moves=MOVES):
        nxt = 1 << 30
        nd = depth + 1
        for dest, letter, idx, undo, deltas, codes, scan in moves[blank]:
            if idx == banned:
                continue
            tile = cells[dest]
            new_heur = heur + deltas[tile]
            code = codes[tile]
            if code:
                (add_cells, rem_cells, positions, tile_pos,
                 add_line, rem_line, home_line, home_pos) = scan
                if code > 0:
                    line_cells, line = add_cells, add_line
                else:
                    line_cells, line = rem_cells, rem_line
                tile_home = home_pos[tile]
                pairs = 0
                for cell, pos in zip(line_cells, positions):
                    other = cells[cell]
                    if other and home_line[other] == line and \
                            (pos < tile_pos) != (home_pos[other] < tile_home):
                        pairs += 1
                new_heur += code * 2 * pairs
            f = nd + new_heur
            if f > bound:
                if f < nxt:
                    nxt = f
                continue
            path.append(letter)
            if new_heur == 0:
                return -1
            cells[blank] = tile
            cells[dest] = 0
            got = search(nd, bound, dest, new_heur, undo)
            if got == -1:
                return -1
            if got < nxt:
                nxt = got
            cells[dest] = tile
            cells[blank] = 0
            path.pop()
        return nxt

    bound = heur
    while True:
        got = search(0, bound, blank, heur, -1)
        if got == -1:
            answer = path.decode()
            _CACHE[board] = answer
            return answer
        if got >= 1 << 30:
            _CACHE[board] = None
            return None
        bound = got


def main():
    if len(sys.argv) >= 3:
        in_path, out_path = sys.argv[1], sys.argv[2]
    else:
        names = sorted(n for n in os.listdir("/input") if n.endswith(".in"))
        in_path = "/input/" + names[0]
        out_path = "/output/" + names[0][:-3] + ".out"
    with open(in_path, "rb") as fh:
        nums = list(map(int, fh.read().split()))
    lines = []
    for i in range(nums[0]):
        answer = solve_one(tuple(nums[1 + 16 * i:17 + 16 * i]))
        lines.append("unsolvable" if answer is None else answer)
    with open(out_path, "w") as fh:
        fh.write("\n".join(lines))
        if lines:
            fh.write("\n")
    fh.close()
    os._exit(0)


if __name__ == "__main__":
    main()
