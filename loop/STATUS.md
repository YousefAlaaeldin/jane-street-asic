# Status

*Updated by run R002 on 2026-12-15. The loop rewrites this page every run.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Deadline 2027-01-18 23:59 AoE, 34 days left |
| Working on | **B0 benchmark** (run 2 of 6), then D1 pio |
| `src/` (the entry) | D0 fixed UART TX: 3/3 tests, ~153 cells local estimate |
| Benchmark | UART TX/RX, SPI (modes 0-3) and I2C (ACK/NACK, stretching, repeated START) models done; self-tests 12/12 |
| Flexibility score | 0 held-out protocols |
| CI on `main` | test, docs and gds green for R001; R000 gds stuck "in progress" (superseded) |

## Last runs
- R002 (work, B0): I2C open-drain line, slave and master models with positive, hand-waveform and negative tests.
  Found that START/STOP happen during a clock already counted as the next byte's bit 1; fixed the slave.
- R001 (work, B0): SPI slave/master models; fixed a lost-write bug in `bench/protocols/pins.py`.
- R000 (setup): template, UART TX baseline, loop files, benchmark skeleton with UART models.

## Next up
1. B0: `loop/ci_metrics.py` reading real area, timing, precheck and GL results from a gds run; record D0's numbers.
2. B0: models for 2 held-out protocols.
   Small debts: `OpenDrainLine` needs `stop()` (stale line tasks per test); `design_puller` is untested.
3. First review (R006), then start D1 pio.

## Needs you
- Nothing right now. Add ideas or corrections to `loop/INBOX.md` at any time.

## Questions for you
- GUARDRAILS rule 5 says benchmark changes happen only in review runs, while PROTOCOL.md and the B0 plan build the
  benchmark in work runs. I read rule 5 as applying once directions are scored against the benchmark, so R001 (SPI)
  and R002 (I2C) added models in work runs, logged in `bench/CHANGELOG.md`. Please confirm or correct in INBOX.md.
