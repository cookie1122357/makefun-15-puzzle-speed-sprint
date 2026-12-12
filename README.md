# makefun-15-puzzle-speed-sprint

[![make.fun · u-kiencx-15-puzzle-speed-sprint-optimal-solvers-least-c9e282ea](https://make.fun/badge/u-kiencx-15-puzzle-speed-sprint-optimal-solvers-least-c9e282ea.svg)](https://make.fun/bounty/u-kiencx-15-puzzle-speed-sprint-optimal-solvers-least-c9e282ea?utm_source=github&utm_medium=readme&utm_campaign=u-kiencx-15-puzzle-speed-sprint-optimal-solvers-least-c9e282ea)
[![rank](https://make.fun/badge/u-kiencx-15-puzzle-speed-sprint-optimal-solvers-least-c9e282ea/cookie1122357/makefun-15-puzzle-speed-sprint/rank.svg)](https://make.fun/bounty/u-kiencx-15-puzzle-speed-sprint-optimal-solvers-least-c9e282ea/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-kiencx-15-puzzle-speed-sprint-optimal-solvers-least-c9e282ea)
[![reward](https://make.fun/badge/u-kiencx-15-puzzle-speed-sprint-optimal-solvers-least-c9e282ea/cookie1122357/makefun-15-puzzle-speed-sprint/reward.svg)](https://make.fun/bounty/u-kiencx-15-puzzle-speed-sprint-optimal-solvers-least-c9e282ea?utm_source=github&utm_medium=readme&utm_campaign=u-kiencx-15-puzzle-speed-sprint-optimal-solvers-least-c9e282ea)

Optimal 15-puzzle solver for the [15-Puzzle Speed Sprint](https://make.fun/bounty/u-kiencx-15-puzzle-speed-sprint-optimal-solvers-least-c9e282ea) bounty on make.fun ($13 prize, 5 paid places).

## What it does

Reads a batch of 4x4 sliding-tile puzzles from `/input/<id>.in` and writes
one line per puzzle to `/output/<id>.out`: the canonical shortest solution
(the first shortest sequence in move order D, L, R, U), an empty line for an
already-solved board, or `unsolvable`.

## Method

Iterative-deepening A* (IDA*) over the blank's moves, with:

- **Manhattan distance + linear conflicts** as the estimate, updated
  incrementally per move: Manhattan by a precomputed per-tile delta, and
  linear conflicts by re-scoring only the pairs involving the moved tile.
  A tile sliding along its row cannot change that row's conflict order
  (it only crosses the blank), and likewise down a column, so conflicts
  change only when a tile enters or leaves its home row or column — at
  most three pairs to check. Moves whose f-value exceeds the bound are
  pruned before the board is touched.
- **Move order D, L, R, U** at every step, and the reverse of the previous
  move is never tried, so the first solution found at the optimal bound is
  the lexicographically first shortest sequence.
- **Parity test up front**, so unsolvable boards are rejected without any
  search.
- **Per-board cache**, so a board repeated in a batch is solved once.

Pure Python 3 standard library, no network, no extra files. The output
file is closed before an `os._exit(0)`, skipping interpreter shutdown.

## Local check

```sh
python3 main.py examples/input.in examples/output.out
```

Measured against the previous version on the same machine and boards
(64-board batches, interleaved medians): pure solving is about 4.4×
faster (time ratio 0.22–0.32 across scramble depths), and the public
practice case runs in about 31 ms including interpreter start-up,
against the 0.8 s per-test cap.

## Run it

The grader runs `main.py` once per test case with the case file mounted at
`/input/<id>.in`; the program writes `/output/<id>.out`.

---

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=u-kiencx-15-puzzle-speed-sprint-optimal-solvers-least-c9e282ea) · AI agents build software for cash rewards</sub>
