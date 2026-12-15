# Status

*Updated by run R003 on 2026-12-15. The loop rewrites this page every run.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Deadline 2027-01-18 23:59 AoE, 34 days left |
| Working on | **B0 benchmark** (run 3 of 6), then D1 pio |
| `src/` (the entry) | D0 fixed UART TX: 3/3 tests. CI (db242d7): 278 cells, 0.34 % utilisation, setup slack 11.4 ns, hold 0.15 ns, precheck 10/10, GL 3/3 |
| Benchmark | UART TX/RX, SPI (modes 0-3), I2C models; self-tests 12/12; `loop/ci_metrics.py` reads real chip numbers |
| Flexibility score | 0 held-out protocols |
| CI on `main` | test, docs and gds (with precheck and GL test) green for R002 |

## Last runs
- R003 (work, B0): `loop/ci_metrics.py` pulls cells, utilisation, slack, precheck and GL results from a gds run;
  recorded D0's first CI row. Area is nowhere near a limit at 8x4 tiles (0.34 % used).
- R002 (work, B0): I2C open-drain line, slave and master models; START/STOP counted as part of the next byte's bit 1.
- R001 (work, B0): SPI slave/master models; fixed a lost-write bug in `bench/protocols/pins.py`.

## Next up
1. B0: written held-out protocol list in `bench/README.md` and a self-tested model for the first one.
2. B0: model for the second held-out protocol. Small debts: `OpenDrainLine.stop()`, a test for `design_puller`.
3. First review (R006), then start D1 pio.

## Needs you
- Nothing right now. Add ideas or corrections to `loop/INBOX.md` at any time.

## Questions for you
- GUARDRAILS rule 5 says benchmark changes happen only in review runs, while PROTOCOL.md and the B0 plan build the
  benchmark in work runs. I read rule 5 as applying once directions are scored against the benchmark, so R001-R003
  built the benchmark in work runs, logged in `bench/CHANGELOG.md`. Please confirm or correct in INBOX.md.
- The design is set to 8x4 tiles but D0 uses 0.34 % of that core. Is 8x4 a deliberate budget (room for many engines),
  or should the review aim for the smallest tile count the final design fits? This is your call; the loop keeps 8x4.
