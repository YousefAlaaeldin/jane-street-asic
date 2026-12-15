# Status

*Updated by run R005 on 2026-12-16. The loop rewrites this page every run.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Deadline 2027-01-18 23:59 AoE, 33 days left |
| Working on | **B0 benchmark**: "done when" met in R005 (run 5 of 6); R006 is the first review, then D1 pio |
| `src/` (the entry) | D0 fixed UART TX: 3/3 tests. CI (f20d340): 278 cells, 0.34 % of the 8x4 core, setup slack 11.4 ns, hold 0.15 ns, precheck 10/10, GL 3/3 |
| gds build time | about 50 min per push (watched as the design grows, per Yousef's 8x4 note) |
| Benchmark | UART TX/RX, SPI (modes 0-3), I2C, held-out 1-Wire and WS2812; self-tests 22/22 |
| Flexibility score | 0 held-out protocols (2 of 8 held-out models ready) |
| CI on `main` | test, docs and gds green for f20d340 (the last commit before R005) |

## Last runs
- R005 (inbox + work, B0): WS2812 chain model (datasheet bands with an ambiguous zone, period and reset checks,
  pixel boundary) and partner driver; 7 broken timings plus a 23-bit frame each caught; mutation check of the limits.
- R004 (inbox + work, B0): 1-Wire device model (ROM, CRC-8, scratchpad, Search ROM) and partner master.
- R003 (work, B0): `loop/ci_metrics.py` pulls cells, utilisation, slack, precheck and GL results from a gds run.

## Next up
1. R006: first review. Mark B0 done, reread FUNDAMENTALS, judge candidates C1-C7 (rewrite C5 for the 8x4 budget),
   write D1 pio's hypothesis and exit criteria before starting it.
2. D1 pio in `explore/pio/`: first engine driving UART TX from a program, measured against the bench models.
3. Small debt: `design_puller` has no test yet; the first real design wired to it will be its test.

## Needs you
- Nothing right now. Add ideas or corrections to `loop/INBOX.md` at any time.

## Questions for you
- None open.
