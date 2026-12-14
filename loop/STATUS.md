# Status

*Updated by run R001 on 2026-12-14. The loop rewrites this page every run.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Deadline 2027-01-18 23:59 AoE, 35 days left |
| Working on | **B0 benchmark** (run 1 of 6), then D1 pio |
| `src/` (the entry) | D0 fixed UART TX: 3/3 tests, ~153 cells local estimate |
| Benchmark | UART TX/RX and SPI (modes 0-3) models done; bench self-tests 7/7 |
| Flexibility score | 0 held-out protocols |
| CI on `main` | test pass, docs pass, first gds runs still in progress at R001 |

## Last runs
- R001 (work, B0): SPI slave/master models with loopback, hand-waveform and negative self-tests; fixed a lost-write
  bug in `bench/protocols/pins.py`. Found that a naive sampled slave could not tell SPI modes apart; fixed.
- R000 (setup): template, UART TX baseline, loop files, benchmark skeleton with UART models.

## Next up
1. B0: I2C slave model with ACK/NACK, clock stretching and repeated start.
2. B0: `loop/ci_metrics.py` reading real area, timing, precheck and GL results from a gds run (first gds runs should
   have finished by then).
3. B0: models for 2 held-out protocols.
4. First review (R006), then start D1 pio.

## Needs you
- Nothing right now. Add ideas or corrections to `loop/INBOX.md` at any time.

## Questions for you
- GUARDRAILS rule 5 says benchmark changes happen only in review runs, while PROTOCOL.md and the B0 plan build the
  benchmark in work runs. I read rule 5 as applying once directions are scored against the benchmark, so R001 added
  the SPI model in a work run and logged it in `bench/CHANGELOG.md`. Please confirm or correct in INBOX.md.
