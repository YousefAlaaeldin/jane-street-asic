# Status

*Updated by run R004 on 2026-12-15. The loop rewrites this page every run.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Deadline 2027-01-18 23:59 AoE, 34 days left |
| Working on | **B0 benchmark** (run 4 of 6), then the first review (R006), then D1 pio |
| `src/` (the entry) | D0 fixed UART TX: 3/3 tests. CI (e95208e): 278 cells, 0.34 % utilisation, setup slack 11.4 ns, hold 0.15 ns, precheck 10/10, GL 3/3 |
| Benchmark | UART TX/RX, SPI (modes 0-3), I2C, and the first held-out model, 1-Wire; self-tests 18/18 |
| Flexibility score | 0 held-out protocols (1 of 8 held-out models ready) |
| CI on `main` | test, docs and gds green for R003; gds for acdd0c1 running at the start of R004 |

## Last runs
- R004 (inbox + work, B0): 1-Wire device model (ROM, CRC-8, scratchpad, Search ROM) and partner master; every slot
  judged by pulse width; six broken-master timings each caught. `OpenDrainLine.stop()` added.
- R003 (work, B0): `loop/ci_metrics.py` pulls cells, utilisation, slack, precheck and GL results from a gds run.
- R002 (work, B0): I2C open-drain line, slave and master models.

## Next up
1. B0: WS2812 model (second held-out protocol). That completes B0's "done when".
2. R006: first review (FUNDAMENTALS, LESSONS C1-C6, mark B0 done, start D1 pio with its hypothesis checked).
3. Small debt: `design_puller` has no test yet; the first real design wired to it will be its test.

## Needs you
- Nothing right now. Add ideas or corrections to `loop/INBOX.md` at any time.

## Questions for you
- The design is set to 8x4 tiles but D0 uses 0.34 % of that core. Is 8x4 a deliberate budget (room for many engines),
  or should the review aim for the smallest tile count the final design fits? This is your call; the loop keeps 8x4.
