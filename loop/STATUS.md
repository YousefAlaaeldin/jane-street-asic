# Status

*Updated by run R008 on 2026-12-16. The loop rewrites this page every run.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Deadline 2027-01-18 23:59 AoE, 33 days left |
| Working on | **D1 pio**, step 2 of 10 done (R008): UART TX from a program, 10/10 tests, 7022 local cells, logic depth 54 (timing risk) |
| `src/` (the entry) | D0 fixed UART TX: 3/3 tests. CI (e336186): 278 cells, 0.34 % of the 8x4 core, setup slack 11.4 ns, hold 0.15 ns, precheck 10/10, GL 3/3 |
| gds build time | 50, 56, 77 min for the last three pushes with the same RTL: noisy by about 25 min, only a sustained rise matters |
| Benchmark | UART TX/RX, SPI (modes 0-3), I2C, held-out 1-Wire and WS2812; self-tests 22/22 |
| Flexibility score | 0 held-out protocols (2 of 8 held-out models ready). Designed protocols from programs: 1 (UART TX, D1) |
| CI on `main` | test, docs and gds green for e336186 |

## Last runs
- R008 (work, D1): OUT/PULL, TX FIFO, status on MISO; UART TX in 13 instructions, exact to the clock;
  logic depth doubled to 54 (candidate C2), 8-bit delay makes a UART bit 3 instructions.
- R007 (work, D1): first engine in `explore/pio/` with host SPI loader, SET/JMP/delay, Python reference model
  matched clock for clock; 4/4 mutations caught; program memory in flip-flops is most of the area (candidate C1).
- R006 (review): B0 done; candidates promoted to lessons L4-L9; FUNDAMENTALS now has the bench timings in clocks
  (waits from 1 to about 540,000 clocks); D1 pio written with exit criteria that can fail at 8x4.

## Next up
1. D1 step 3: bring logic depth back to about 30 or less with the tests unchanged (timing at 60 MHz).
2. D1 steps 4-5: SPI master, I2C master from programs (I2C also tests `design_puller`). Watch memory area (C1).
3. Mid-D1 review: if on track, a short D2 comparison before Converge (2027-01-01).

## Needs you
- Nothing right now. Add ideas or corrections to `loop/INBOX.md` at any time.

## Questions for you
- B0 is done, so the GUARDRAILS rule 5 exception (benchmark additions in work runs) has ended. Six held-out models
  (PS/2, NEC IR, DMX512, SWD, JTAG, Manchester) are still to write, and held-out protocols are the top score item.
  Extend the exception for held-out models only, or keep review-only (the loop then adds one model per review)?
