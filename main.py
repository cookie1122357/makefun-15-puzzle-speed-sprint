#!/usr/bin/env python3
"""Optimal 15-puzzle solver: canonical shortest sequence, D < L < R < U.

IDA* with bound estimate max(Manhattan + linear conflicts, walking
distance). Conflicts update incrementally: a tile sliding along its row
cannot change that row's conflict order (it only crosses the blank),
and likewise down a column, so conflicts change only when the tile
enters/leaves its home row (vertical) or home column (horizontal) --
at most three pairs, scored by one bitmask AND + popcount. Walking
distance counts, per axis, the minimum moves along that axis needed to
bring every tile to its home line, ignoring the other axis; both axes
share one table, built lazily by partial BFS only when the input looks
heavy enough, and each move updates one abstraction key by a
precomputed integer delta. Move tables are pre-filtered by the banned
reverse move and pack per-tile deltas into one tuple. Moves run in
D, L, R, U order with the reverse move banned, so the first solution
at the optimal bound is the canonical lexicographically first shortest
sequence. Unsolvable boards are rejected by parity before any search.
"""
import os
import sys

GOAL = (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 0)
HOME_ROW = [0] + [(t - 1) // 4 for t in range(1, 16)]
HOME_COL = [0] + [(t - 1) % 4 for t in range(1, 16)]


def _md(tile, pos):
    return abs(pos // 4 - HOME_ROW[tile]) + abs(pos % 4 - HOME_COL[tile])


def _make_scan(add_cells, rem_cells, positions, tile_pos,
               add_qualifying, rem_qualifying, home_pos):
    # Conflict masks: masks(qualifying)[tile] is a 48-bit int whose bit
    # 16*i + t is set when tile t in the i-th scanned cell would form a
    # linear-conflict pair with the moved tile. Scanned cells are the
    # three other cells of the line the tile enters (add) or leaves
    # (rem); qualifying lists that line's tiles by home position.
    def masks(qualifying):
        # Depends on the moved tile only through th, its home position
        # along the line; only qualifying tiles can conflict.
        by_th = []
        for th in range(4):
            m = 0
            for i, pos in enumerate(positions):
                before = pos < tile_pos
                for hp, other in enumerate(qualifying):
                    if before != (hp < th):
                        m |= 1 << (16 * i + other)
            by_th.append(m)
        return tuple(by_th[home_pos[t]] for t in range(16))
    return (add_cells, rem_cells, masks(add_qualifying),
            masks(rem_qualifying))


# Tiles belonging to each row / column, by home position along the line.
ROW_TILES = [tuple(range(4 * line + 1, 4 * line + 5)) for line in range(4)]
COL_TILES = [tuple(line + 1 + 4 * k for k in range(4)) for line in range(4)]

# Raw moves per blank cell, D, L, R, U order: (dest, letter, index,
# undo_index, scan, is_vertical, blank_line, dest_line). blank_line /
# dest_line are the row (vertical) or column (horizontal) the blank
# leaves/enters; per-tile deltas are derived from them below.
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
        if _dr:  # vertical: tile changes row, column conflicts unchanged
            _scan = _make_scan(
                tuple(_br * 4 + k for k in range(4) if k != _bc),
                tuple(_r * 4 + k for k in range(4) if k != _bc),
                tuple(k for k in range(4) if k != _bc),
                _bc, ROW_TILES[_br], ROW_TILES[_r], HOME_COL)
        else:  # horizontal: tile changes column, row conflicts unchanged
            _scan = _make_scan(
                tuple(_bc + 4 * k for k in range(4) if k != _br),
                tuple(_c + 4 * k for k in range(4) if k != _br),
                tuple(k for k in range(4) if k != _br),
                _br, COL_TILES[_bc], COL_TILES[_c], HOME_ROW)
        _opts.append((_dest, _letter, _idx, (3, 2, 1, 0)[_idx], _scan,
                      bool(_dr), _br if _dr else _bc,
                      _r if _dr else _c))
    MOVES.append(tuple(_opts))


def _entries(scan, vert, blank_line, dest_line, wd_deltas=None):
    # Per-tile packed entry, one unpack in the search loop:
    # (md_delta, lc_code * 2, conflict_mask, cell0, cell1, cell2
    # [, wd_delta]). md_delta: Manhattan change as the tile slides into
    # the blank (only the line coordinate changes). lc_code: +1 tile
    # enters its home line, -1 leaves it, 0 conflicts cannot change
    # (mask 0, cells unused).
    add_cells, rem_cells, add_masks, rem_masks = scan
    home = HOME_ROW if vert else HOME_COL
    out = []
    for tile in range(16):
        if tile:
            h = home[tile]
            delta = abs(blank_line - h) - abs(dest_line - h)
            code = 1 if h == blank_line else -1 if h == dest_line else 0
        else:
            delta = code = 0
        if code > 0:
            c0, c1, c2 = add_cells
            entry = (delta, 2, add_masks[tile], c0, c1, c2)
        elif code < 0:
            c0, c1, c2 = rem_cells
            entry = (delta, -2, rem_masks[tile], c0, c1, c2)
        else:
            entry = (delta, 0, 0, 0, 0, 0)
        out.append(entry + (wd_deltas[tile],)
                   if wd_deltas is not None else entry)
    return tuple(out)


# Plain move table pre-filtered by banned reverse move:
# MOVES2P[blank][banned + 1], D, L, R, U order, banned move removed.
# Entries built once per move, shared across the lists.
_PLAIN = [[(dest, letter, undo,
            _entries(scan, vert, blank_line, dest_line), idx)
           for dest, letter, idx, undo, scan, vert,
           blank_line, dest_line in opts] for opts in MOVES]
MOVES2P = [tuple(
    tuple((dest, letter, undo, entries)
          for dest, letter, undo, entries, idx in opts if idx != banned)
    for banned in (-1, 0, 1, 2, 3)) for opts in _PLAIN]

# Walking-distance move table, built lazily with the distance table.
MOVES2 = None


def _build_moves_wd():
    global MOVES2
    if MOVES2 is not None:
        return
    table = []
    for opts in MOVES:
        built = []
        for (dest, letter, idx, undo, scan, vert,
             blank_line, dest_line) in opts:
            # WD key delta per tile. Key = (counts_code << 2) |
            # blank_line; counts_code packs the 4x4 count matrix
            # (tiles per line by goal line, blank as goal line 3) at
            # 3 bits per entry, position line * 4 + goal_line. Tile
            # with goal line j moves dest_line -> blank_line: +1 at
            # (blank_line, j), -1 at (dest_line, j), blank -1 at
            # (blank_line, 3), +1 at (dest_line, 3); blank_line
            # becomes dest_line. Row key changes on vertical moves,
            # column key on horizontal moves.
            home = HOME_ROW if vert else HOME_COL
            wd_deltas = tuple(
                (((1 << (3 * (blank_line * 4 + home[t])))
                  - (1 << (3 * (dest_line * 4 + home[t])))
                  - (1 << (3 * (blank_line * 4 + 3)))
                  + (1 << (3 * (dest_line * 4 + 3)))) << 2)
                + (dest_line - blank_line)
                for t in range(16))
            built.append((dest, letter, undo,
                          _entries(scan, vert, blank_line, dest_line,
                                   wd_deltas),
                          vert, idx))
        table.append(tuple(
            tuple((dest, letter, undo, entries, vert)
                  for dest, letter, undo, entries, vert, idx in built
                  if idx != banned)
            for banned in (-1, 0, 1, 2, 3)))
    MOVES2 = table


_BIT = tuple(1 << t for t in range(16))
_BIT16 = tuple(1 << (16 + t) for t in range(16))
_BIT32 = tuple(1 << (32 + t) for t in range(16))

_CACHE = {}
_PRE = {}  # board -> (blank, initial heuristic), filled by main()

# WD table, built lazily by main() when the workload estimate pays for
# it. Partial BFS to _WD_CAP: deeper states are absent, lookup falls
# back to _WD_CAP + 1, still admissible. Cap 16 matched the full
# 24964-state table's node counts locally at a fifth of the build cost.
_WD_CAP = 16
_WD = None


def _build_wd():
    trans = []
    for br in range(4):
        opts = []
        for nbr in (br - 1, br + 1):
            if not 0 <= nbr < 4:
                continue
            for j in range(4):
                dcode = (1 << (3 * (br * 4 + j))) \
                    - (1 << (3 * (nbr * 4 + j))) \
                    - (1 << (3 * (br * 4 + 3))) \
                    + (1 << (3 * (nbr * 4 + 3)))
                opts.append(((dcode << 2) + (nbr - br),
                             3 * (nbr * 4 + j) + 2))
        trans.append(tuple(opts))
    goal = 0
    for i in range(4):
        goal |= 4 << (3 * (i * 4 + i))
    start = (goal << 2) | 3
    dist = {start: 0}
    level = [start]
    d = 0
    while level and d < _WD_CAP:
        d += 1
        nxt = []
        for key in level:
            for delta, shift in trans[key & 3]:
                if (key >> shift) & 7:
                    nkey = key + delta
                    if nkey not in dist:
                        dist[nkey] = d
                        nxt.append(nkey)
        level = nxt
    return dist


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


def _blank_if_solvable(board):
    # Blank position or -1. Parity: inversions (seen-bitmask popcount)
    # + blank row from bottom must be odd.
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
    return blank if parity ^ ((4 - blank // 4) & 1) else -1


def solve_one(board):
    cached = _CACHE.get(board, False)
    if cached is not False:
        return cached
    if board == GOAL:
        _CACHE[board] = ""
        return ""
    pre = _PRE.get(board)
    if pre is None:
        blank = _blank_if_solvable(board)
        if blank < 0:
            _CACHE[board] = None
            return None
        heur = _initial_heur(list(board))
    else:
        blank, heur = pre

    cells = list(board)
    path = []
    wd = _WD if heur >= 14 else None
    if wd is not None:
        _build_moves_wd()
        row_counts = [0] * 16
        col_counts = [0] * 16
        brow = bcol = 0
        for pos in range(16):
            tile = cells[pos]
            r, c = divmod(pos, 4)
            if tile:
                gr, gc = HOME_ROW[tile], HOME_COL[tile]
            else:
                gr = gc = 3
                brow, bcol = r, c
            row_counts[r * 4 + gr] += 1
            col_counts[c * 4 + gc] += 1
        row_key = brow
        col_key = bcol
        for i in range(16):
            row_key |= row_counts[i] << (3 * i + 2)
            col_key |= col_counts[i] << (3 * i + 2)
        wd_r = wd.get(row_key, _WD_CAP + 1)
        wd_c = wd.get(col_key, _WD_CAP + 1)
        eff0 = heur if heur >= wd_r + wd_c else wd_r + wd_c
    else:
        row_key = col_key = wd_r = wd_c = 0
        eff0 = heur

    if wd is None:
        def search(depth, bound, blank, heur, banned,
                   cells=cells, path=path, moves=MOVES2P):
            nxt = 1 << 30
            nd = depth + 1
            for dest, letter, undo, entries in moves[blank][banned + 1]:
                tile = cells[dest]
                delta, code2, mask, c0, c1, c2 = entries[tile]
                new_heur = heur + delta
                if mask:
                    present = _BIT[cells[c0]] | _BIT16[cells[c1]] \
                        | _BIT32[cells[c2]]
                    new_heur += code2 * (present & mask).bit_count()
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
    else:
        def search(depth, bound, blank, heur, banned, row_key, col_key,
                   wd_r, wd_c, cells=cells, path=path, moves=MOVES2,
                   wd_get=wd.get, cap1=_WD_CAP + 1):
            nxt = 1 << 30
            nd = depth + 1
            for dest, letter, undo, entries, vert in moves[blank][banned + 1]:
                tile = cells[dest]
                delta, code2, mask, c0, c1, c2, wd_delta = entries[tile]
                new_heur = heur + delta
                if mask:
                    present = _BIT[cells[c0]] | _BIT16[cells[c1]] \
                        | _BIT32[cells[c2]]
                    new_heur += code2 * (present & mask).bit_count()
                if vert:
                    nrow_key = row_key + wd_delta
                    nwd_r = wd_get(nrow_key, cap1)
                    ncol_key = col_key
                    nwd_c = wd_c
                    wsum = nwd_r + wd_c
                else:
                    ncol_key = col_key + wd_delta
                    nwd_c = wd_get(ncol_key, cap1)
                    nrow_key = row_key
                    nwd_r = wd_r
                    wsum = wd_r + nwd_c
                f = nd + (new_heur if new_heur >= wsum else wsum)
                if f > bound:
                    if f < nxt:
                        nxt = f
                    continue
                path.append(letter)
                if new_heur == 0:
                    return -1
                cells[blank] = tile
                cells[dest] = 0
                got = search(nd, bound, dest, new_heur, undo,
                             nrow_key, ncol_key, nwd_r, nwd_c)
                if got == -1:
                    return -1
                if got < nxt:
                    nxt = got
                cells[dest] = tile
                cells[blank] = 0
                path.pop()
            return nxt

    bound = eff0
    while True:
        if wd is None:
            got = search(0, bound, blank, heur, -1)
        else:
            got = search(0, bound, blank, heur, -1,
                         row_key, col_key, wd_r, wd_c)
        if got == -1:
            answer = bytes(path).decode()
            _CACHE[board] = answer
            return answer
        if got >= 1 << 30:
            _CACHE[board] = None
            return None
        bound = got


def main():
    global _WD
    if len(sys.argv) >= 3:
        in_path, out_path = sys.argv[1], sys.argv[2]
    else:
        names = sorted(n for n in os.listdir("/input") if n.endswith(".in"))
        in_path = "/input/" + names[0]
        out_path = "/output/" + names[0][:-3] + ".out"
    with open(in_path, "rb") as fh:
        nums = list(map(int, fh.read().split()))
    boards = [tuple(nums[1 + 16 * i:17 + 16 * i]) for i in range(nums[0])]
    # Build the WD table only when estimated work (sum of
    # 1.35 ** initial heuristic over solvable boards, calibrated on
    # local batches) clearly outweighs the few-ms build. The estimate
    # pass also fills _PRE so solve_one does not recompute it.
    work = 0.0
    for board in boards:
        if board == GOAL:
            continue
        blank = _blank_if_solvable(board)
        if blank >= 0:
            heur = _initial_heur(list(board))
            _PRE[board] = (blank, heur)
            work += 1.35 ** heur
    if work >= 18000:
        _WD = _build_wd()
    lines = []
    for board in boards:
        answer = solve_one(board)
        lines.append("unsolvable" if answer is None else answer)
    with open(out_path, "w") as fh:
        fh.write("\n".join(lines))
        if lines:
            fh.write("\n")
    fh.close()
    os._exit(0)


if __name__ == "__main__":
    main()
