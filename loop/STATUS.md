# Status

*Updated by run R000 on 2026-12-14. The loop rewrites this page every run.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Deadline 2027-01-18 23:59 AoE, 35 days left |
| Working on | **B0 benchmark** (run 0 of 6), then D1 pio |
| `src/` (the entry) | D0 fixed UART TX: 3/3 tests, ~153 cells local estimate |
| Flexibility score | 0 held-out protocols |
| CI on `main` | test pass, docs pass, gds first run in progress |

## Last runs
- R000 (setup): template, UART TX baseline, loop files, benchmark skeleton with UART models.

## Next up
1. B0: SPI slave model (modes 0-3) with self-tests.
2. B0: I2C slave model with ACK/NACK and clock stretching.
3. B0: `loop/ci_metrics.py` reading real area, timing, precheck and GL results from a gds run.
4. B0: models for 2 held-out protocols.
5. First review (R006), then start D1 pio.

## Needs you
- Nothing right now. Add ideas or corrections to `loop/INBOX.md` at any time.

## Questions for you
- (none)
