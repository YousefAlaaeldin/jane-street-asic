# Status

*Updated by run R009 on 2026-12-16. The loop rewrites this page every run.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Deadline 2027-01-18 23:59 AoE, 33 days left |
| Working on | **D1 pio**, step 3 of 10 done (R009): UART TX from a program, 11/11 tests, 6555 local cells, logic depth 37 (D0: 11) |
| `src/` (the entry) | D0 fixed UART TX: 3/3 tests. CI (e336186): 278 cells, 0.34 % of the 8x4 core, setup slack 11.4 ns, hold 0.15 ns, precheck 10/10, GL 3/3 |
| gds build time | 50, 56, 77 min for the last three pushes with the same RTL: noisy by about 25 min, only a sustained rise matters |
| Benchmark | UART TX/RX, SPI (modes 0-3), I2C, held-out 1-Wire and WS2812; self-tests 22/22 |
| Flexibility score | 0 held-out protocols (2 of 8 held-out models ready). Designed protocols from programs: 1 (UART TX, D1) |
| CI on `main` | test, docs and gds green for e336186 |

## Last runs
- R009 (work, D1): registered fetch + simpler OUT count: logic depth 54 -> 37, tests unchanged; the local
  proxy has hit its limit, real slack needs the IHP flow (question for the R012 review).
- R008 (work, D1): OUT/PULL, TX FIFO, status on MISO; UART TX in 13 instructions, exact to the clock;
  logic depth doubled to 54 (candidate C2), 8-bit delay makes a UART bit 3 instructions.
- R006 (review): B0 done; candidates promoted to lessons L4-L9; FUNDAMENTALS now has the bench timings in clocks
  (waits from 1 to about 540,000 clocks); D1 pio written with exit criteria that can fail at 8x4.

## Next up
1. D1 step 4: IN/PUSH and an RX FIFO, then SPI master modes 0-3 from a program against `SpiSlave`.
2. D1 step 5: I2C master from a program (wait on pin, open drain; also tests `design_puller`).
3. R012 review: how D1 gets real timing (CI only builds `src/`), memory area (C1), delay width vs program size.
4. If D1 is on track at R012, a short D2 comparison before Converge (2027-01-01).

## Needs you
- Nothing right now. Add ideas or corrections to `loop/INBOX.md` at any time.

## Questions for you
- B0 is done, so the GUARDRAILS rule 5 exception (benchmark additions in work runs) has ended. Six held-out models
  (PS/2, NEC IR, DMX512, SWD, JTAG, Manchester) are still to write, and held-out protocols are the top score item.
  Extend the exception for held-out models only, or keep review-only (the loop then adds one model per review)?
