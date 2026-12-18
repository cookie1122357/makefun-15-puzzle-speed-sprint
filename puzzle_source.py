#!/usr/bin/env python3
"""Optimal 15-puzzle solver: canonical shortest sequence, D < L < R < U.

IDA* with bound estimate Manhattan + linear conflicts on
final-shaped batches, plus walking distance on far heavier
inputs. Conflicts update incrementally: a tile sliding along
its row cannot change that row's conflict order (it only
crosses the blank), and likewise down a column, so conflicts
change only when the tile enters/leaves its home row
(vertical) or home column (horizontal) -- at most three
pairs, scored by one bitmask AND + popcount. Move tables are
pre-filtered by the banned reverse move and pack per-tile
deltas into one tuple. Per-board setup (parity, initial
heuristic, both walking-distance keys) is one table lookup
pass. The plain search is specialized by unrolled template
functions cloned per (blank, banned) pair (see _ST1.._ST4
below; gated on the workload estimate in main, generic search
otherwise). Walking distance (per axis, one shared partial-BFS
table) and its specialized search are kept only for inputs far
heavier than a final-shaped batch: on final-shaped batches
(at most 64 boards, optimal length at most 30, ten tests) the
table decode/build and specialized assembly cost more per
process than the node savings repay, measured locally, while
the unrolled plain search keeps the per-node saving without
that fixed cost. Moves run in D, L, R, U order with the
reverse move banned, so the first solution at the optimal
bound is the canonical lexicographically first shortest
sequence. Unsolvable boards are rejected by parity before any
search. Search functions take the remaining depth and return
either the minimum bound excess or a negative base-4 path
code; the shared cell array is updated with two stores per
move (the blank value itself is never stored).
"""
import os
import sys

GOAL = (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 0)
HOME_ROW = [0] + [(t - 1) // 4 for t in range(1, 16)]
HOME_COL = [0] + [(t - 1) % 4 for t in range(1, 16)]

# Per-board setup tables. _SET[pos * 16 + tile] packs that tile's
# Manhattan distance at that cell (low 8 bits) and its two
# walking-distance key bits (row abstraction at bit 8, column at
# bit 64; blank counts as goal line 3), so one sum over the board
# yields all three. _ROW_CODE[line][tile]: home column + 1 if the
# tile belongs to that row, else 0 (likewise _COL_CODE); a line's
# four codes in base 5 index _LC, the line's linear-conflict
# contribution 2 * (conflict pairs among its home-line tiles in
# line order).
_ROW_CODE = [[0] * 16 for _ in range(4)]
_COL_CODE = [[0] * 16 for _ in range(4)]
# _SET values baked as a literal (formula: md | 1 <<
# (3 * (pos_row * 4 + home_row) + 10) | 1 <<
# (3 * (pos_col * 4 + home_col) + 66), blank home line 3)
# so module load skips the build loop.
_SET = (
    37778931862957162233856,73786976294838207488,590295810358705652737,4722366482869645214722,
    37778931862957161710595,73786976294838214657,590295810358705659906,4722366482869645221891,
    37778931862957161717764,73786976294838272002,590295810358705717251,4722366482869645279236,
    37778931862957161775109,73786976294838730755,590295810358706176004,4722366482869645737989,
    154742504910672534362914816,302231454903657293677569,2417851639229258349413376,19342813113834066795299841,
    154742504910672534362391554,302231454903657293684738,2417851639229258349420545,19342813113834066795307010,
    154742504910672534362398723,302231454903657293742083,2417851639229258349477890,19342813113834066795364355,
    154742504910672534362456068,302231454903657294200836,2417851639229258349936643,19342813113834066795823108,
    633825300114114700748352126976,1237940039285380274899125250,9903520314283042199192994817,79228162514264337593543951360,
    633825300114114700748351603713,1237940039285380274899132419,9903520314283042199193001986,79228162514264337593543958529,
    633825300114114700748351610882,1237940039285380274899189764,9903520314283042199193059331,79228162514264337593544015874,
    633825300114114700748351668227,1237940039285380274899648517,9903520314283042199193518084,79228162514264337593544474627,
    2596148429267413814265248165134336,5070602400912917605986812822531,40564819207303340847894502573058,324518553658426726783156020577281,
    2596148429267413814265248164611072,5070602400912917605986812829700,40564819207303340847894502580227,324518553658426726783156020584450,
    2596148429267413814265248164618241,5070602400912917605986812887045,40564819207303340847894502637572,324518553658426726783156020641795,
    2596148429267413814265248164675586,5070602400912917605986813345798,40564819207303340847894503096325,324518553658426726783156021100548,
    37778931862959309193216,73786976294842400769,590295810358709846018,4722366482869649408003,
    37778931862957165903876,73786976294871760896,590295810358739206145,4722366482869678768130,
    37778931862957195264003,73786976295106641921,590295810358974087170,4722366482869913649155,
    37778931862957430145028,73786976296985690114,590295810360853135363,4722366482871792697348,
    154742504910672536509874176,302231454903657297870850,2417851639229258353606657,19342813113834066799493122,
    154742504910672534366584835,302231454903657327230977,2417851639229258382966784,19342813113834066828853249,
    154742504910672534395944962,302231454903657562112002,2417851639229258617847809,19342813113834067063734274,
    154742504910672534630825987,302231454903659441160195,2417851639229260496896002,19342813113834068942782467,
    633825300114114700750499086336,1237940039285380274903318531,9903520314283042199197188098,79228162514264337593548144641,
    633825300114114700748355796994,1237940039285380274932678658,9903520314283042199226548225,79228162514264337593577504768,
    633825300114114700748385157121,1237940039285380275167559683,9903520314283042199461429250,79228162514264337593812385793,
    633825300114114700748620038146,1237940039285380277046607876,9903520314283042201340477443,79228162514264337595691433986,
    2596148429267413814265250312093696,5070602400912917605986817015812,40564819207303340847894506766339,324518553658426726783156024770562,
    2596148429267413814265248168804353,5070602400912917605986846375939,40564819207303340847894536126466,324518553658426726783156054130689,
    2596148429267413814265248198164480,5070602400912917605987081256964,40564819207303340847894771007491,324518553658426726783156289011714,
    2596148429267413814265248433045505,5070602400912917605988960305157,40564819207303340847896650055684,324518553658426726783158168059907,
    37778931871753254731776,73786976312018075650,590295810375885520899,4722366482886825082884,
    37778931862974341578757,73786976432277159937,590295810496144605186,4722366483007084167171,
    37778931863094600663044,73786977394349834240,590295811458217279489,4722366483969156841474,
    37778931864056673337347,73786985090931228673,590295819154798673922,4722366491665738235907,
    154742504910681330455412736,302231454903674473545731,2417851639229275529281538,19342813113834083975168003,
    154742504910672551542259716,302231454903794732630018,2417851639229395788365825,19342813113834204234252290,
    154742504910672671801344003,302231454904756805304321,2417851639230357861040128,19342813113835166306926593,
    154742504910673633874018306,302231454912453386698754,2417851639238054442434561,19342813113842862888321026,
    633825300114114709544444624896,1237940039285380292078993412,9903520314283042216372862979,79228162514264337610723819522,
    633825300114114700765531471875,1237940039285380412338077699,9903520314283042336631947266,79228162514264337730982903809,
    633825300114114700885790556162,1237940039285381374410752002,9903520314283043298704621569,79228162514264338693055578112,
    633825300114114701847863230465,1237940039285389070992146435,9903520314283050995286016002,79228162514264346389636972545,
    2596148429267413814274044257632256,5070602400912917606003992690693,40564819207303340847911682441220,324518553658426726783173200445443,
    2596148429267413814265265344479234,5070602400912917606124251774980,40564819207303340848031941525507,324518553658426726783293459529730,
    2596148429267413814265385603563521,5070602400912917607086324449283,40564819207303340848994014199810,324518553658426726784255532204033,
    2596148429267413814266347676237824,5070602400912917614782905843716,40564819207303340856690595594243,324518553658426726791952113598466,
    37778967891754180673536,73787046663582384131,590295880727449829380,4722366553238389391365,
    37778931933325905887238,73787539244791627778,590296373308659073027,4722367045819598635012,
    37778932425907115130885,73791479894465576961,590300313958333022210,4722370986469272584195,
    37778936366556789080068,73823005091857170432,590331839155724615681,4722402511666664177666,
    154742504946701331381354496,302231454974026037854212,2417851639299627093590019,19342813113904435539476484,
    154742504910742903106568197,302231455466607247097859,2417851639792208302833666,19342813114397016748720131,
    154742504911235484315811844,302231459407256921047042,2417851643732857976782849,19342813118337666422669314,
    154742504915176133989761027,302231490932454312640513,2417851675258055368376320,19342813149862863814262785,
    633825300114150729545370566656,1237940039285450643643301893,9903520314283112567937171460,79228162514264407962288128003,
    633825300114114771117095780356,1237940039285943224852545540,9903520314283605149146415107,79228162514264900543497371650,
    633825300114115263698305024003,1237940039289883874526494723,9903520314287545798820364290,79228162514268841193171320833,
    633825300114119204347978973186,1237940039321409071918088194,9903520314319070996211957761,79228162514300366390562914304,
    2596148429267413850294045183574016,5070602400912917676355556999174,40564819207303340918263246749701,324518553658426726853524764753924,
    2596148429267413814335616908787715,5070602400912918168936766242821,40564819207303341410844455993348,324518553658426727346105973997571,
    2596148429267413814828198118031362,5070602400912922109586440192004,40564819207303345351494129942531,324518553658426731286755647946754,
    2596148429267413818768847791980545,5070602400912953634783831785475,40564819207303376876691521536002,324518553658426762811953039540225,
)
for _t in range(1, 16):
    _ROW_CODE[HOME_ROW[_t]][_t] = HOME_COL[_t] + 1
    _COL_CODE[HOME_COL[_t]][_t] = HOME_ROW[_t] + 1
_BIT3 = tuple(1 << (3 * i) for i in range(16))
# _LC baked as bytes: entry = 2 * (conflict pairs), index is
# the line's four codes in base 5.
_LC = b'\x00\x00\x00\x00\x00\x00\x00\x02\x02\x02\x00\x00\x00\x02\x02\x00\x00\x00\x00\x02\x00\x00\x00\x00\x00\x00\x00\x02\x02\x02\x00\x00\x04\x04\x04\x02\x02\x04\x06\x06\x02\x02\x04\x04\x06\x02\x02\x04\x04\x04\x00\x00\x00\x02\x02\x00\x00\x02\x04\x04\x00\x00\x00\x04\x04\x02\x02\x02\x04\x06\x02\x02\x02\x04\x04\x00\x00\x00\x00\x02\x00\x00\x02\x02\x04\x00\x00\x00\x02\x04\x00\x00\x00\x00\x04\x02\x02\x02\x02\x04\x00\x00\x00\x00\x00\x00\x00\x02\x02\x02\x00\x00\x00\x02\x02\x00\x00\x00\x00\x02\x00\x00\x00\x00\x00\x00\x00\x02\x02\x02\x00\x00\x04\x04\x04\x02\x02\x04\x06\x06\x02\x02\x04\x04\x06\x02\x02\x04\x04\x04\x00\x00\x04\x04\x04\x00\x00\x06\x06\x06\x04\x04\x08\n\n\x04\x04\x08\x08\n\x04\x04\x08\x08\x08\x02\x02\x04\x06\x06\x02\x02\x06\x08\x08\x04\x04\x06\n\n\x06\x06\x08\n\x0c\x06\x06\x08\n\n\x02\x02\x04\x04\x06\x02\x02\x06\x06\x08\x04\x04\x06\x08\n\x04\x04\x06\x06\n\x06\x06\x08\x08\n\x02\x02\x04\x04\x04\x02\x02\x06\x06\x06\x04\x04\x06\x08\x08\x04\x04\x06\x06\x08\x04\x04\x06\x06\x06\x00\x00\x00\x02\x02\x00\x00\x02\x04\x04\x00\x00\x00\x04\x04\x02\x02\x02\x04\x06\x02\x02\x02\x04\x04\x00\x00\x02\x04\x04\x00\x00\x04\x06\x06\x02\x02\x04\x08\x08\x04\x04\x06\x08\n\x04\x04\x06\x08\x08\x00\x00\x00\x04\x04\x00\x00\x02\x06\x06\x00\x00\x00\x06\x06\x04\x04\x04\x08\n\x04\x04\x04\x08\x08\x02\x02\x02\x04\x06\x02\x02\x04\x06\x08\x02\x02\x02\x06\x08\x04\x04\x04\x06\n\x06\x06\x06\x08\n\x02\x02\x02\x04\x04\x02\x02\x04\x06\x06\x02\x02\x02\x06\x06\x04\x04\x04\x06\x08\x04\x04\x04\x06\x06\x00\x00\x00\x00\x02\x00\x00\x02\x02\x04\x00\x00\x00\x02\x04\x00\x00\x00\x00\x04\x02\x02\x02\x02\x04\x00\x00\x02\x02\x04\x00\x00\x04\x04\x06\x02\x02\x04\x06\x08\x02\x02\x04\x04\x08\x04\x04\x06\x06\x08\x00\x00\x00\x02\x04\x00\x00\x02\x04\x06\x00\x00\x00\x04\x06\x02\x02\x02\x04\x08\x04\x04\x04\x06\x08\x00\x00\x00\x00\x04\x00\x00\x02\x02\x06\x00\x00\x00\x02\x06\x00\x00\x00\x00\x06\x04\x04\x04\x04\x08\x02\x02\x02\x02\x04\x02\x02\x04\x04\x06\x02\x02\x02\x04\x06\x02\x02\x02\x02\x06\x04\x04\x04\x04\x06\x00\x00\x00\x00\x00\x00\x00\x02\x02\x02\x00\x00\x00\x02\x02\x00\x00\x00\x00\x02\x00\x00\x00\x00\x00\x00\x00\x02\x02\x02\x00\x00\x04\x04\x04\x02\x02\x04\x06\x06\x02\x02\x04\x04\x06\x02\x02\x04\x04\x04\x00\x00\x00\x02\x02\x00\x00\x02\x04\x04\x00\x00\x00\x04\x04\x02\x02\x02\x04\x06\x02\x02\x02\x04\x04\x00\x00\x00\x00\x02\x00\x00\x02\x02\x04\x00\x00\x00\x02\x04\x00\x00\x00\x00\x04\x02\x02\x02\x02\x04\x00\x00\x00\x00\x00\x00\x00\x02\x02\x02\x00\x00\x00\x02\x02\x00\x00\x00\x00\x02\x00\x00\x00\x00\x00'


# Setup cost matters most on light batches, where it can be a
# third of pure solving time, so the per-board pass is kept to a
# single loop over the sixteen cells. Each cell contributes one
# packed integer: the tile's Manhattan distance in the low byte,
# its row walking-distance key bit above that, and its column
# key bit higher still, with field widths chosen so the three
# sums never carry into each other. The same loop maintains the
# inversion parity with a seen-tile bitmask, counting the blank
# as tile sixteen and correcting for its position afterwards;
# boards that fail parity return early and never reach search.
# Linear conflicts are added afterwards from the line table,
# eight lookups of four base-five codes each, only for solvable
# boards. The result is everything the search needs: the blank
# position, the initial Manhattan-plus-conflicts estimate, and
# both walking-distance keys with the blank line folded in.
# Results are cached by board in main, so a repeated board in a
# batch pays this pass once, and the workload estimate that
# gates the walking-distance table and the specialized search
# reuses the same initial heuristics instead of recomputing.
def _setup(board):
    """(blank, initial heuristic, row WD key, column WD key), with
    blank -1 for unsolvable boards. One pass computes inversion
    parity (seen-bitmask popcount, blank counted as tile 16 and
    corrected for; parity plus blank row from the bottom must be
    odd), Manhattan distance, and both walking-distance keys;
    linear conflicts come from the _LC line table. Unsolvable
    boards still pay the pass, but skip the conflict lookups."""
    seen = parity = packed = pos = 0
    for t in board:
        tt = t if t else 16
        parity ^= ((seen >> (tt + 1)).bit_count() & 1)
        seen |= 1 << tt
        packed += _SET[pos + t]
        pos += 16
    blank = board.index(0)
    if not (parity ^ ((15 - blank) & 1) ^ ((4 - blank // 4) & 1)):
        return (-1, 0, 0, 0)
    heur = packed & 255
    rk = (packed >> 8) & ((1 << 56) - 1)
    ck = packed >> 64
    b = board
    for line in range(4):
        rc = _ROW_CODE[line]
        cc = _COL_CODE[line]
        q = line * 4
        heur += (_LC[rc[b[q]] + 5 * rc[b[q + 1]] + 25 * rc[b[q + 2]]
                     + 125 * rc[b[q + 3]]]
                 + _LC[cc[b[line]] + 5 * cc[b[line + 4]]
                       + 25 * cc[b[line + 8]]
                       + 125 * cc[b[line + 12]]])
    return (blank, heur, rk + blank // 4, ck + blank % 4)


# Conflict masks by ((vert * 4 + line) * 4 + tile_pos) * 4 + th,
# where th is the moved tile's home position along the line: bit
# 16*i + t set when tile t in the i-th scanned cell of that line
# would form a linear-conflict pair with the moved tile.
_CM = (
    0,8590065666,146031116322,2345087926818,8738,8590074400,146031124992,2345087934464,
    572662306,9162465824,146599322112,2345589022720,37529996894754,37521406829088,37383965778432,35184908967936,
    0,17180131332,292062232644,4690175853636,17476,17180148800,292062249984,4690175868928,
    1145324612,18324931648,293198644224,4691178045440,75059993789508,75042813658176,74767931556864,70369817935872,
    0,34360262664,584124465288,9380351707272,34952,34360297600,584124499968,9380351737856,
    2290649224,36649863296,586397288448,9382356090880,150119987579016,150085627316352,149535863113728,140739635871744,
    0,68720525328,1168248930576,18760703414544,69904,68720595200,1168248999936,18760703475712,
    4581298448,73299726592,1172794576896,18764712181760,300239975158032,300171254632704,299071726227456,281479271743488,
    0,8590065666,25770196998,60130459662,30,8590065692,25770197016,60130459664,
    1966110,8591769628,25771376664,60130590736,128850984990,120260919324,103080787992,68720525328,
    0,137441050656,412323151968,962087354592,480,137441051072,412323152256,962087354624,
    31457760,137468314048,412342026624,962089451776,2061615759840,1924174709184,1649292607872,1099528405248,
    0,2199056810496,6597170431488,15393397673472,7680,2199056817152,6597170436096,15393397673984,
    503324160,2199493024768,6597472425984,15393431228416,32985852157440,30786795346944,26388681725952,17592454483968,
    0,35184908967936,105554726903808,246294362775552,122880,35184909074432,105554726977536,246294362783744,
    8053186560,35191888396288,105559558815744,246294899654656,527773634519040,492588725551104,422218907615232,281479271743488,
)

# Raw moves per blank cell, D, L, R, U order: (dest, letter, index,
# undo_index, is_vertical, blank_line, dest_line, blank). blank_line /
# dest_line are the row (vertical) or column (horizontal) the blank
# leaves/enters; per-tile deltas are derived from them below.
MOVES = []
for _blank in range(16):
    _br, _bc = divmod(_blank, 4)
    _opts = []
    for _idx, (_dr, _dc, _letter) in enumerate(
            ((1, 0, 68), (0, -1, 76), (0, 1, 82), (-1, 0, 85))):
        _r, _c = _br + _dr, _bc + _dc
        if 0 <= _r < 4 and 0 <= _c < 4:
            _opts.append((_r * 4 + _c, _letter, _idx, (3, 2, 1, 0)[_idx],
                          bool(_dr), _br if _dr else _bc,
                          _r if _dr else _c, _blank))
    MOVES.append(tuple(_opts))


def _entries(vert, blank_line, dest_line, blank, wd_deltas=None):
    # Per-tile packed entry, one unpack in the search loop:
    # (md_delta, lc_code * 2, conflict_mask, cell0, cell1, cell2
    # [, wd_delta]). md_delta: Manhattan change as the tile slides into
    # the blank (only the line coordinate changes). lc_code: +1 tile
    # enters its home line, -1 leaves it, 0 conflicts cannot change
    # (mask 0, cells unused). Conflict masks: bit 16*i + t is set when
    # tile t in the i-th scanned cell (the three other cells of the
    # line the tile enters/leaves) would form a linear-conflict pair
    # with the moved tile; only tiles belonging to that line qualify,
    # and the mask depends on the moved tile only through its home
    # position along the line, so four masks cover all tiles.
    if vert:
        bc = blank % 4
        add_cells = tuple(blank_line * 4 + k for k in range(4) if k != bc)
        rem_cells = tuple(dest_line * 4 + k for k in range(4) if k != bc)
        tile_pos = bc
        home, home_pos = HOME_ROW, HOME_COL
    else:
        br = blank // 4
        add_cells = tuple(blank_line + 4 * k for k in range(4) if k != br)
        rem_cells = tuple(dest_line + 4 * k for k in range(4) if k != br)
        tile_pos = br
        home, home_pos = HOME_COL, HOME_ROW

    add_base = ((vert * 4 + blank_line) * 4 + tile_pos) * 4
    rem_base = ((vert * 4 + dest_line) * 4 + tile_pos) * 4
    out = []
    for tile in range(16):
        if tile:
            h = home[tile]
            delta = abs(blank_line - h) - abs(dest_line - h)
            code = 1 if h == blank_line else -1 if h == dest_line else 0
        else:
            delta = code = 0
        if code > 0:
            entry = (delta, 2, _CM[add_base + home_pos[tile]]) + add_cells
        elif code < 0:
            entry = (delta, -2, _CM[rem_base + home_pos[tile]]) + rem_cells
        else:
            entry = (delta, 0, 0, 0, 0, 0)
        out.append(entry + (wd_deltas[tile],)
                   if wd_deltas is not None else entry)
    return tuple(out)


# Plain move table, built lazily on the first plain board so heavy
# WD-only inputs never pay for it: MOVES2P[blank][banned + 1],
# D, L, R, U order, banned move removed. Entries built once per
# move, shared across the lists.
MOVES2P = None


def _build_moves_plain():
    global MOVES2P
    if MOVES2P is not None:
        return
    plain = [[(dest, letter, undo,
               _entries(vert, blank_line, dest_line, blank), idx)
              for dest, letter, idx, undo, vert,
              blank_line, dest_line, blank in opts] for opts in MOVES]
    MOVES2P = [tuple(
        tuple((dest, idx, undo + 1, entries)
              for dest, letter, undo, entries, idx in opts
              if idx != banned)
        for banned in (-1, 0, 1, 2, 3)) for opts in plain]

# Walking-distance move table, built lazily with the distance table.
MOVES2 = None


def _build_moves_wd():
    global MOVES2
    if MOVES2 is not None:
        return
    table = []
    for opts in MOVES:
        built = []
        for (dest, letter, idx, undo, vert,
             blank_line, dest_line, blank) in opts:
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
                ((_BIT3[blank_line * 4 + home[t]]
                  - _BIT3[dest_line * 4 + home[t]]
                  - _BIT3[blank_line * 4 + 3]
                  + _BIT3[dest_line * 4 + 3]) << 2)
                + (dest_line - blank_line)
                for t in range(16))
            built.append((dest, letter, undo,
                          _entries(vert, blank_line, dest_line, blank,
                                   wd_deltas),
                          vert, idx))
        table.append(tuple(
            tuple((dest, idx, undo + 1, entries, vert)
                  for dest, letter, undo, entries, vert, idx in built
                  if idx != banned)
            for banned in (-1, 0, 1, 2, 3)))
    MOVES2 = table


_BIT = tuple(1 << t for t in range(16))
_BIT16 = tuple(1 << (16 + t) for t in range(16))
_BIT32 = tuple(1 << (32 + t) for t in range(16))

_CACHE = {}
_PRE = {}  # board -> _setup tuple, filled by main()

# WD table, built lazily by main() when the workload estimate pays for
# it. Partial BFS to _WD_CAP: deeper states are absent, lookup falls
# back to _WD_CAP + 1, still admissible. Cap 16 matched the full
# 24964-state table's node counts locally at a fifth of the build cost.
# Cap 16 measured best: cap 14/15 build cheaper but expand more
# nodes on deep boards, cap 18 builds slower for no node gain.
# The table holds about five thousand states at this cap; a
# lookup miss means the true walking distance exceeds the cap,
# and cap plus one is still an admissible estimate there. The
# search treats that fallback uniformly, so no special case is
# needed when a move re-enters the table from beyond the cap:
# the key is recomputed from the integer delta every move and
# the dictionary simply answers again. Building the table is a
# partial breadth-first search from the goal abstraction, with
# neighbour checks done by mask instead of shift, and it is
# only built when the batch workload estimate repays it.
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
                dcode = (_BIT3[br * 4 + j] - _BIT3[nbr * 4 + j]
                         - _BIT3[br * 4 + 3] + _BIT3[nbr * 4 + 3])
                opts.append(((dcode << 2) + (nbr - br),
                             7 << (3 * (nbr * 4 + j) + 2)))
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
        append = nxt.append
        for key in level:
            for delta, mask in trans[key & 3]:
                if key & mask:
                    nkey = key + delta
                    if nkey not in dist:
                        dist[nkey] = d
                        append(nkey)
        level = nxt
    return dist


# Specialized WD search, built only for heavy inputs (see main).
# One template function per move pattern (the sequence of vertical /
# horizontal moves for a blank cell with a banned reverse move, in
# D, L, R, U order): moves unrolled, destination cell / letter /
# blank cell as patched code constants (sentinels 10001+i, 20001+i,
# 30001 in the generated source), per-tile entries and the callee
# for each move as patched default arguments. This removes the
# move-list loop, move tuple unpack, and vertical/horizontal branch
# from the hot loop (~11% on heavy local batches); generating and
# compiling the templates costs a few ms, so main gates it on the
# workload estimate and any failure falls back to the generic
# search in solve_one. The generator code below is kept in a
# string and compiled only when the gate fires, so light inputs
# do not pay its compile time at startup; it is plain readable
# Python, exec'd into this module's globals. _CELLS is
# shared scratch, reused across boards (solving is sequential).
_CELLS = [0] * 16
_SPEC = None

_SPEC_CODE = r'''
import types


_SPEC_BLOCK = {
    "V": """
    t = _c[10001]
    dl, cd, mk, c0, c1, c2, wdd = _e0[t]
    nh = h + dl
    if mk:
        x = (_B[_c[c0]] | _B16[_c[c1]] | _B32[_c[c2]]) & mk
        if x:
            nh += cd if not (x & (x - 1)) else cd * x.bit_count()
    f = nh - r
    if f < nx:
        nk = rk + wdd
        try:
            nw = _w[nk]
        except KeyError:
            nw = CAP1
        ws = nw + wc
        if ws > nh:
            f = ws - r
        if f >= 0:
            if f < nx:
                nx = f
        else:
            if nh == 0:
                return -40001
            _c[30001] = t
            g = _n0(r - 1, nh, nk, ck,
                      nw, wc)
            _c[10001] = t
            if g < nx:
                if g < 0:
                    return g * 4 - 20001
                nx = g
""",
    "H": """
    t = _c[10001]
    dl, cd, mk, c0, c1, c2, wdd = _e0[t]
    nh = h + dl
    if mk:
        x = (_B[_c[c0]] | _B16[_c[c1]] | _B32[_c[c2]]) & mk
        if x:
            nh += cd if not (x & (x - 1)) else cd * x.bit_count()
    f = nh - r
    if f < nx:
        nk = ck + wdd
        try:
            nw = _w[nk]
        except KeyError:
            nw = CAP1
        ws = wr + nw
        if ws > nh:
            f = ws - r
        if f >= 0:
            if f < nx:
                nx = f
        else:
            if nh == 0:
                return -40001
            _c[30001] = t
            g = _n0(r - 1, nh, rk, nk,
                      wr, nw)
            _c[10001] = t
            if g < nx:
                if g < 0:
                    return g * 4 - 20001
                nx = g
""",
}


def _build_spec():
    global _SPEC
    if _SPEC is not None:
        return
    _build_moves_wd()
    templates = {}
    funcs = [None] * 80
    for blank in range(16):
        for banned in range(5):
            moves = MOVES2[blank][banned]
            pattern = tuple("V" if mv[4] else "H" for mv in moves)
            tmpl = templates.get(pattern)
            if tmpl is None:
                defaults = ",".join(
                    [f"_e{i}=None" for i in range(len(pattern))]
                    + [f"_n{i}=None" for i in range(len(pattern))]
                    + ["_c=None", "_w=None", "_B=None", "_B16=None",
                       "_B32=None"])
                body = "".join(
                    _SPEC_BLOCK[v].replace("10001", str(10001 + i))
                    .replace("20001", str(20001 + i))
                    .replace("40001", str(40001 + i))
                    .replace("_e0", f"_e{i}").replace("_n0", f"_n{i}")
                    for i, v in enumerate(pattern))
                source = (f"def tmpl(r, h, rk, ck,"
                          f" wr, wc, {defaults}):\n"
                          f"    nx = 1073741824"
                          + body.replace("CAP1", str(_WD_CAP + 1))
                          + "    return nx\n")
                namespace = {}
                exec(compile(source, "spec", "exec"), namespace)
                tmpl = namespace["tmpl"]
                templates[pattern] = tmpl
            mapping = {30001: blank}
            for i, mv in enumerate(moves):
                mapping[10001 + i] = mv[0]
                idx = mv[1]
                mapping[20001 + i] = idx
                mapping[-40001 - i] = -4 - idx
            consts = tuple(mapping.get(c, c) if type(c) is int else c
                           for c in tmpl.__code__.co_consts)
            code = tmpl.__code__.replace(co_consts=consts)
            defaults = tuple(
                [mv[3] for mv in moves] + [None] * len(moves)
                + [_CELLS, _WD, _BIT, _BIT16, _BIT32])
            funcs[blank * 5 + banned] = types.FunctionType(
                code, {}, f"spec{blank}_{banned}", defaults)
    for blank in range(16):
        for banned in range(5):
            moves = MOVES2[blank][banned]
            fn = funcs[blank * 5 + banned]
            defaults = list(fn.__defaults__)
            for i, mv in enumerate(moves):
                defaults[len(moves) + i] = funcs[mv[0] * 5 + mv[2]]
            fn.__defaults__ = tuple(defaults)
    _SPEC = funcs
'''


# Specialized plain search: unrolled template per move count
# (blank cell with a banned reverse move has 1-4 moves in
# D, L, R, U order), cloned per (blank, banned) pair with
# per-tile entries, callees, destination cells, move indexes
# and the blank cell bound as default arguments. Defaults are
# kept slim (entries, callees, dest/idx/blank only): shared
# tables (_CELLS, _BIT, _BIT16, _BIT32, _BLOOM_BITS) are read
# as module globals, the Bloom shift/mask are literals, and
# each entry carries a seventh element km = tile * key-mask so
# the child key is key ^ km with no multiply or extra lookup.
# Measured locally ~5% hot over the previous template shape at
# equal node count; two-layer inlining of the child bodies was
# tried and was slower (larger frames/bytecode working set ate
# the saved calls). Templates are
# ordinary functions in this source, so the marshal stub carries
# them precompiled and assembly is eighty function clones with
# no runtime source generation. This removes the move-list loop,
# move tuple unpack and banned-move filtering from the hot loop
# on every board, without the walking-distance table's decode
# cost; main gates assembly on the workload estimate.
_PSPEC = None
# Goal-perimeter Bloom filter: bits for every board within
# distance 17 of the goal (473,551 states in 2^20 bits,
# ~36% fill, no false negatives). The plain search probes it
# at every node with remaining depth <= 17: a clear bit proves
# distance > 17 >= remaining depth and prunes the subtree below
# (returning excess 1, i.e. the next IDA bound is at least
# bound + 2 by parity); a set bit (true member or false
# positive) simply continues the ordinary search, so the
# canonical D<L<R<U order is untouched. The packed board key
# (one nibble per cell) is carried through the templates and
# updated per move as key ^ km (km precomputed per entry, see
# _entries7). The probe shift/mask are baked into the templates
# as literals 44 and 2^20 - 1, matching this filter size; a
# different filter size must update the templates too. Bits
# are injected by the stub as _BLOOM_B64
# (base64) and decoded in main only when the workload gate
# says the saving repays the decode; without injection the
# all-ones fallback never prunes and stays correct.
_BLOOM_BITS = None
_BLOOM_SHIFT = 44
_BLOOM_MASK = (1 << 20) - 1

def _ST1(r, h, key, _e0=None,_n0=None,_d0=0,_i0=0,_b=0):
    if r <= 17:
        idx = ((key * 11400714819323198485) >> 44) & 1048575
        if not (_BLOOM_BITS[idx >> 3] >> (idx & 7)) & 1:
            return 1
    nx = 1073741824
    t = _CELLS[_d0]
    dl, cd, mk, c0, c1, c2, km = _e0[t]
    nh = h + dl
    if mk:
        x = (_BIT[_CELLS[c0]] | _BIT16[_CELLS[c1]] | _BIT32[_CELLS[c2]]) & mk
        if x:
            nh += cd if not (x & (x - 1)) else cd * x.bit_count()
    f = nh - r
    if f >= 0:
        if f < nx:
            nx = f
    elif nh == 0:
        return -4 - _i0
    else:
        _CELLS[_b] = t
        g = _n0(r - 1, nh, key ^ km)
        _CELLS[_d0] = t
        if g < nx:
            if g < 0:
                return g * 4 - _i0
            nx = g
    return nx

def _ST2(r, h, key, _e0=None,_e1=None,_n0=None,_n1=None,_d0=0,_d1=0,_i0=0,_i1=0,_b=0):
    if r <= 17:
        idx = ((key * 11400714819323198485) >> 44) & 1048575
        if not (_BLOOM_BITS[idx >> 3] >> (idx & 7)) & 1:
            return 1
    nx = 1073741824
    t = _CELLS[_d0]
    dl, cd, mk, c0, c1, c2, km = _e0[t]
    nh = h + dl
    if mk:
        x = (_BIT[_CELLS[c0]] | _BIT16[_CELLS[c1]] | _BIT32[_CELLS[c2]]) & mk
        if x:
            nh += cd if not (x & (x - 1)) else cd * x.bit_count()
    f = nh - r
    if f >= 0:
        if f < nx:
            nx = f
    elif nh == 0:
        return -4 - _i0
    else:
        _CELLS[_b] = t
        g = _n0(r - 1, nh, key ^ km)
        _CELLS[_d0] = t
        if g < nx:
            if g < 0:
                return g * 4 - _i0
            nx = g
    t = _CELLS[_d1]
    dl, cd, mk, c0, c1, c2, km = _e1[t]
    nh = h + dl
    if mk:
        x = (_BIT[_CELLS[c0]] | _BIT16[_CELLS[c1]] | _BIT32[_CELLS[c2]]) & mk
        if x:
            nh += cd if not (x & (x - 1)) else cd * x.bit_count()
    f = nh - r
    if f >= 0:
        if f < nx:
            nx = f
    elif nh == 0:
        return -4 - _i1
    else:
        _CELLS[_b] = t
        g = _n1(r - 1, nh, key ^ km)
        _CELLS[_d1] = t
        if g < nx:
            if g < 0:
                return g * 4 - _i1
            nx = g
    return nx

def _ST3(r, h, key, _e0=None,_e1=None,_e2=None,_n0=None,_n1=None,_n2=None,_d0=0,_d1=0,_d2=0,_i0=0,_i1=0,_i2=0,_b=0):
    if r <= 17:
        idx = ((key * 11400714819323198485) >> 44) & 1048575
        if not (_BLOOM_BITS[idx >> 3] >> (idx & 7)) & 1:
            return 1
    nx = 1073741824
    t = _CELLS[_d0]
    dl, cd, mk, c0, c1, c2, km = _e0[t]
    nh = h + dl
    if mk:
        x = (_BIT[_CELLS[c0]] | _BIT16[_CELLS[c1]] | _BIT32[_CELLS[c2]]) & mk
        if x:
            nh += cd if not (x & (x - 1)) else cd * x.bit_count()
    f = nh - r
    if f >= 0:
        if f < nx:
            nx = f
    elif nh == 0:
        return -4 - _i0
    else:
        _CELLS[_b] = t
        g = _n0(r - 1, nh, key ^ km)
        _CELLS[_d0] = t
        if g < nx:
            if g < 0:
                return g * 4 - _i0
            nx = g
    t = _CELLS[_d1]
    dl, cd, mk, c0, c1, c2, km = _e1[t]
    nh = h + dl
    if mk:
        x = (_BIT[_CELLS[c0]] | _BIT16[_CELLS[c1]] | _BIT32[_CELLS[c2]]) & mk
        if x:
            nh += cd if not (x & (x - 1)) else cd * x.bit_count()
    f = nh - r
    if f >= 0:
        if f < nx:
            nx = f
    elif nh == 0:
        return -4 - _i1
    else:
        _CELLS[_b] = t
        g = _n1(r - 1, nh, key ^ km)
        _CELLS[_d1] = t
        if g < nx:
            if g < 0:
                return g * 4 - _i1
            nx = g
    t = _CELLS[_d2]
    dl, cd, mk, c0, c1, c2, km = _e2[t]
    nh = h + dl
    if mk:
        x = (_BIT[_CELLS[c0]] | _BIT16[_CELLS[c1]] | _BIT32[_CELLS[c2]]) & mk
        if x:
            nh += cd if not (x & (x - 1)) else cd * x.bit_count()
    f = nh - r
    if f >= 0:
        if f < nx:
            nx = f
    elif nh == 0:
        return -4 - _i2
    else:
        _CELLS[_b] = t
        g = _n2(r - 1, nh, key ^ km)
        _CELLS[_d2] = t
        if g < nx:
            if g < 0:
                return g * 4 - _i2
            nx = g
    return nx

def _ST4(r, h, key, _e0=None,_e1=None,_e2=None,_e3=None,_n0=None,_n1=None,_n2=None,_n3=None,_d0=0,_d1=0,_d2=0,_d3=0,_i0=0,_i1=0,_i2=0,_i3=0,_b=0):
    if r <= 17:
        idx = ((key * 11400714819323198485) >> 44) & 1048575
        if not (_BLOOM_BITS[idx >> 3] >> (idx & 7)) & 1:
            return 1
    nx = 1073741824
    t = _CELLS[_d0]
    dl, cd, mk, c0, c1, c2, km = _e0[t]
    nh = h + dl
    if mk:
        x = (_BIT[_CELLS[c0]] | _BIT16[_CELLS[c1]] | _BIT32[_CELLS[c2]]) & mk
        if x:
            nh += cd if not (x & (x - 1)) else cd * x.bit_count()
    f = nh - r
    if f >= 0:
        if f < nx:
            nx = f
    elif nh == 0:
        return -4 - _i0
    else:
        _CELLS[_b] = t
        g = _n0(r - 1, nh, key ^ km)
        _CELLS[_d0] = t
        if g < nx:
            if g < 0:
                return g * 4 - _i0
            nx = g
    t = _CELLS[_d1]
    dl, cd, mk, c0, c1, c2, km = _e1[t]
    nh = h + dl
    if mk:
        x = (_BIT[_CELLS[c0]] | _BIT16[_CELLS[c1]] | _BIT32[_CELLS[c2]]) & mk
        if x:
            nh += cd if not (x & (x - 1)) else cd * x.bit_count()
    f = nh - r
    if f >= 0:
        if f < nx:
            nx = f
    elif nh == 0:
        return -4 - _i1
    else:
        _CELLS[_b] = t
        g = _n1(r - 1, nh, key ^ km)
        _CELLS[_d1] = t
        if g < nx:
            if g < 0:
                return g * 4 - _i1
            nx = g
    t = _CELLS[_d2]
    dl, cd, mk, c0, c1, c2, km = _e2[t]
    nh = h + dl
    if mk:
        x = (_BIT[_CELLS[c0]] | _BIT16[_CELLS[c1]] | _BIT32[_CELLS[c2]]) & mk
        if x:
            nh += cd if not (x & (x - 1)) else cd * x.bit_count()
    f = nh - r
    if f >= 0:
        if f < nx:
            nx = f
    elif nh == 0:
        return -4 - _i2
    else:
        _CELLS[_b] = t
        g = _n2(r - 1, nh, key ^ km)
        _CELLS[_d2] = t
        if g < nx:
            if g < 0:
                return g * 4 - _i2
            nx = g
    t = _CELLS[_d3]
    dl, cd, mk, c0, c1, c2, km = _e3[t]
    nh = h + dl
    if mk:
        x = (_BIT[_CELLS[c0]] | _BIT16[_CELLS[c1]] | _BIT32[_CELLS[c2]]) & mk
        if x:
            nh += cd if not (x & (x - 1)) else cd * x.bit_count()
    f = nh - r
    if f >= 0:
        if f < nx:
            nx = f
    elif nh == 0:
        return -4 - _i3
    else:
        _CELLS[_b] = t
        g = _n3(r - 1, nh, key ^ km)
        _CELLS[_d3] = t
        if g < nx:
            if g < 0:
                return g * 4 - _i3
            nx = g
    return nx

_STEMPLATES = (None, _ST1, _ST2, _ST3, _ST4)


def _entries7(blank, dest, entries, cache={}):
    got = cache.get((blank, dest))
    if got is None:
        m = (1 << (4 * blank)) | (1 << (4 * dest))
        got = tuple(e + (t * m,) for t, e in enumerate(entries))
        cache[(blank, dest)] = got
    return got


def _build_pspec():
    global _PSPEC, _BLOOM_BITS
    if _PSPEC is not None:
        return
    _build_moves_plain()
    if _BLOOM_BITS is None:
        _BLOOM_BITS = b"\xff" * 131072
    func_type = (lambda: 0).__class__
    globs = globals()
    funcs = [None] * 80
    for blank in range(16):
        for banned in range(5):
            moves = MOVES2P[blank][banned]
            tmpl = _STEMPLATES[len(moves)]
            defaults = tuple(
                [_entries7(blank, mv[0], mv[3]) for mv in moves]
                + [None] * len(moves)
                + [mv[0] for mv in moves] + [mv[1] for mv in moves]
                + [blank])
            funcs[blank * 5 + banned] = func_type(
                tmpl.__code__, globs, "pspec", defaults)
    for blank in range(16):
        for banned in range(5):
            moves = MOVES2P[blank][banned]
            fn = funcs[blank * 5 + banned]
            defaults = list(fn.__defaults__)
            for i, mv in enumerate(moves):
                defaults[len(moves) + i] = funcs[mv[0] * 5 + mv[2]]
            fn.__defaults__ = tuple(defaults)
    _PSPEC = funcs


def _decode(got):
    # Negative search result: -(base-4 path code), least
    # significant digit first move, sentinel 1 above the last.
    code = -got
    out = []
    while code > 1:
        code, midx = divmod(code, 4)
        out.append("DLRU"[midx])
    return "".join(out)


def solve_one(board):
    cached = _CACHE.get(board, False)
    if cached is not False:
        return cached
    if board == GOAL:
        _CACHE[board] = ""
        return ""
    pre = _PRE.get(board)
    if pre is None:
        pre = _setup(board)
    blank, heur, row_key, col_key = pre
    if blank < 0:
        _CACHE[board] = None
        return None

    cells = _CELLS
    cells[:] = board
    if _PSPEC is not None and _SPEC is None:
        root = _PSPEC[blank * 5]
        bound = heur
        key = 0
        for i, t in enumerate(board):
            key |= t << (4 * i)
        while True:
            got = root(bound, heur, key)
            if got < 0:
                answer = _decode(got)
                _CACHE[board] = answer
                return answer
            if got >= 1 << 30:
                _CACHE[board] = None
                return None
            bound += got + 1
    wd = _WD if heur >= 14 else None
    if wd is not None:
        _build_moves_wd()
        wd_r = wd.get(row_key, _WD_CAP + 1)
        wd_c = wd.get(col_key, _WD_CAP + 1)
        eff0 = heur if heur >= wd_r + wd_c else wd_r + wd_c
    else:
        _build_moves_plain()
        wd_r = wd_c = 0
        eff0 = heur

    if wd is not None and _SPEC is not None:
        root = _SPEC[blank * 5]
        bound = eff0
        while True:
            got = root(bound, heur, row_key, col_key, wd_r, wd_c)
            if got < 0:
                answer = _decode(got)
                _CACHE[board] = answer
                return answer
            if got >= 1 << 30:
                _CACHE[board] = None
                return None
            bound += got + 1

    if wd is None:
        def search(rem, blank, heur, banned,
                   cells=cells, moves=MOVES2P, B=_BIT, B16=_BIT16,
                   B32=_BIT32):
            nxt = 1 << 30
            for dest, midx, undo, entries in moves[blank][banned]:
                tile = cells[dest]
                delta, code2, mask, c0, c1, c2 = entries[tile]
                new_heur = heur + delta
                if mask:
                    present = B[cells[c0]] | B16[cells[c1]] | B32[cells[c2]]
                    new_heur += code2 * (present & mask).bit_count()
                f = new_heur - rem
                if f >= 0:
                    if f < nxt:
                        nxt = f
                    continue
                if new_heur == 0:
                    return -4 - midx
                cells[blank] = tile
                got = search(rem - 1, dest, new_heur, undo)
                cells[dest] = tile
                if got < nxt:
                    if got < 0:
                        return got * 4 - midx
                    nxt = got
            return nxt
    else:
        def search(rem, blank, heur, banned, row_key, col_key,
                   wd_r, wd_c, cells=cells, moves=MOVES2,
                   wd_get=wd, cap1=_WD_CAP + 1, B=_BIT, B16=_BIT16,
                   B32=_BIT32):
            nxt = 1 << 30
            for dest, midx, undo, entries, vert in moves[blank][banned]:
                tile = cells[dest]
                delta, code2, mask, c0, c1, c2, wd_delta = entries[tile]
                new_heur = heur + delta
                if mask:
                    present = B[cells[c0]] | B16[cells[c1]] | B32[cells[c2]]
                    new_heur += code2 * (present & mask).bit_count()
                f = new_heur - rem
                if f >= nxt:
                    continue
                if vert:
                    nrow_key = row_key + wd_delta
                    try:
                        nwd_r = wd_get[nrow_key]
                    except KeyError:
                        nwd_r = cap1
                    ncol_key = col_key
                    nwd_c = wd_c
                    wsum = nwd_r + wd_c
                else:
                    ncol_key = col_key + wd_delta
                    try:
                        nwd_c = wd_get[ncol_key]
                    except KeyError:
                        nwd_c = cap1
                    nrow_key = row_key
                    nwd_r = wd_r
                    wsum = wd_r + nwd_c
                if wsum > new_heur:
                    f = wsum - rem
                if f >= 0:
                    if f < nxt:
                        nxt = f
                    continue
                if new_heur == 0:
                    return -4 - midx
                cells[blank] = tile
                got = search(rem - 1, dest, new_heur, undo,
                             nrow_key, ncol_key, nwd_r, nwd_c)
                cells[dest] = tile
                if got < nxt:
                    if got < 0:
                        return got * 4 - midx
                    nxt = got
            return nxt

    bound = eff0
    while True:
        if wd is None:
            got = search(bound, blank, heur, 0)
        else:
            got = search(bound, blank, heur, 0,
                         row_key, col_key, wd_r, wd_c)
        if got < 0:
            answer = _decode(got)
            _CACHE[board] = answer
            return answer
        if got >= 1 << 30:
            _CACHE[board] = None
            return None
        bound += got + 1


def main():
    global _WD, MOVES2P, _PSPEC, _SPEC
    if len(sys.argv) >= 3:
        in_path, out_path = sys.argv[1], sys.argv[2]
    else:
        name = sorted(n for n in os.listdir("/input")
                      if n.endswith(".in"))[0]
        in_path = "/input/" + name
        out_path = "/output/" + name[:-3] + ".out"
    with open(in_path, "rb") as fh:
        nums = list(map(int, fh.read().split()))
    boards = [tuple(nums[1 + 16 * i:17 + 16 * i])
              for i in range(nums[0])]
    # Build the WD table only when estimated work (sum of
    # 1.35 ** initial heuristic over solvable boards, calibrated on
    # local batches) clearly outweighs the few-ms build. The estimate
    # pass also fills _PRE so solve_one does not recompute it.
    work = 0.0
    max_heur = 0
    for board in boards:
        if board == GOAL or board in _PRE:
            continue
        pre = _setup(board)
        _PRE[board] = pre
        if pre[0] >= 0:
            work += 1.35 ** pre[1]
            if pre[1] > max_heur:
                max_heur = pre[1]
    # Assemble the specialized plain search when the workload
    # estimate (sum of 1.35 ** initial heuristic, calibrated on
    # final-shaped batches: at most 64 boards, optimal length at
    # most 30) says the unrolled search repays assembly; a few
    # deep boards repay it at lower total work. The stub may
    # inject the plain move table as a compressed marshal blob
    # (_P, generated by _build_moves_plain below) so a cold start
    # skips rebuilding it; without injection the identical table
    # is built here. Any failure leaves the generic search.
    if work >= 30000:
        # Far heavier than any final-shaped batch (64 deep boards):
        # walking distance plus the specialized WD search repay
        # their build costs many times over there, so keep that
        # path for such inputs even though the final-shaped
        # batches above never reach it.
        try:
            _WD = _build_wd()
            exec(_SPEC_CODE, globals())
            _build_spec()
        except Exception:
            _WD = None
            globals()['_SPEC'] = None
    if _SPEC is None and (work >= 2000
                          or (len(boards) <= 8 and max_heur >= 20)):
        try:
            b64 = globals().get('_BLOOM_B64')
            if b64 is not None and globals().get('_BLOOM_BITS') is None:
                import binascii
                globals()['_BLOOM_BITS'] = binascii.a2b_base64(b64)
            if globals().get('_P') is not None and MOVES2P is None:
                globals()['MOVES2P'] = _marshal.loads(
                    _zlib.decompress(_P))
            _build_pspec()
        except Exception:
            globals()['_PSPEC'] = None
    lines = []
    for board in boards:
        answer = solve_one(board)
        lines.append("unsolvable" if answer is None else answer)
    with open(out_path, "w") as fh:
        fh.write("\n".join(lines))
        if lines:
            fh.write("\n")
    os._exit(0)


if __name__ == "__main__":
    main()
