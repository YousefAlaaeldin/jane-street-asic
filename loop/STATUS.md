# Status

*Updated by run R007 on 2026-12-16. The loop rewrites this page every run.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Deadline 2027-01-18 23:59 AoE, 33 days left |
| Working on | **D1 pio**, step 1 of 10 done (R007): one engine, SET/JMP/delay, 6/6 tests, 4600 local cells (~10 % of the core, mostly program memory) |
| `src/` (the entry) | D0 fixed UART TX: 3/3 tests. CI (e336186): 278 cells, 0.34 % of the 8x4 core, setup slack 11.4 ns, hold 0.15 ns, precheck 10/10, GL 3/3 |
| gds build time | 50, 56, 77 min for the last three pushes with the same RTL: noisy by about 25 min, only a sustained rise matters |
| Benchmark | UART TX/RX, SPI (modes 0-3), I2C, held-out 1-Wire and WS2812; self-tests 22/22 |
| Flexibility score | 0 held-out protocols (2 of 8 held-out models ready) |
| CI on `main` | test, docs and gds green for e336186 |

## Last runs
- R007 (work, D1): first engine in `explore/pio/` with host SPI loader, SET/JMP/delay, Python reference model
  matched clock for clock; 4/4 mutations caught; program memory in flip-flops is most of the area (candidate C1).
- R006 (review): B0 done; candidates promoted to lessons L4-L9; FUNDAMENTALS now has the bench timings in clocks
  (waits from 1 to about 540,000 clocks); D1 pio written with exit criteria that can fail at 8x4.
- R005 (inbox + work, B0): WS2812 chain model and partner driver; mutation check of the limits.

## Next up
1. D1 step 2: OUT/PULL with a shift register and a host TX FIFO; UART TX from a program against `UartSink`.
2. D1 steps 3-4: SPI master, I2C master from programs (I2C also tests `design_puller`). Watch memory area (C1).
3. Mid-D1 review: if on track, a short D2 comparison before Converge (2027-01-01).

## Needs you
- Nothing right now. Add ideas or corrections to `loop/INBOX.md` at any time.

## Questions for you
- B0 is done, so the GUARDRAILS rule 5 exception (benchmark additions in work runs) has ended. Six held-out models
  (PS/2, NEC IR, DMX512, SWD, JTAG, Manchester) are still to write, and held-out protocols are the top score item.
  Extend the exception for held-out models only, or keep review-only (the loop then adds one model per review)?
