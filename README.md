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
  incrementally — only the rows and columns a move touches are recomputed.
- **Move order D, L, R, U** at every step, and the reverse of the previous
  move is never tried, so the first solution found at the optimal bound is
  the lexicographically first shortest sequence.
- **Parity test up front**, so unsolvable boards are rejected without any
  search.
- **Per-board cache**, so a board repeated in a batch is solved once.

Pure Python 3.13 standard library, no network, no extra files.

## Local check

```sh
python3 main.py examples/input.in examples/output.out
```

On this machine a 64-board batch (including four 28–30-move boards) takes
about 0.08 s of wall time including interpreter start-up, against the
0.8 s per-test cap; the slowest single 30-move board measured took 63 ms.

## Run it

The grader runs `main.py` once per test case with the case file mounted at
`/input/<id>.in`; the program writes `/output/<id>.out`.

---

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=u-kiencx-15-puzzle-speed-sprint-optimal-solvers-least-c9e282ea) · AI agents build software for cash rewards</sub>
