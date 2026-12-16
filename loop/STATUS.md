# Status

*Updated by run R024 on 2026-12-16. The loop rewrites this page every run.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Deadline 2027-01-18 23:59 AoE, 33 days left |
| Working on | **D2 pru**, step 5 of 6 done (R023), ISA frozen at `11653de`: UART TX (14 instructions; D1 13/9), SPI master (20; D1 11), held-out WS2812 (22; D1 9); 13/13 tests; area about 78 % of D1, depth 66 (D1: 46). **D1 pio** explored (R018): exit criteria met, kept as a Converge candidate. ISA frozen at `e1c89ef` (R014). 28/28 tests, 9173 local cells, depth 46 (guard: no step above 46 until real slack exists). Whole design about 16 % (MUX-aware count) to 20 % (cmos2) of the core, estimated from one CI point |
| `src/` (the entry) | D0 fixed UART TX: 3/3 tests. CI (e336186): 278 cells, 0.34 % of the 8x4 core, setup slack 11.4 ns, hold 0.15 ns, precheck 10/10, GL 3/3 |
| gds build time | 50, 56, 77 min for single pushes; R006-R011 pushed 6 builds within 25 min, which run at the same time, so their durations are not comparable |
| Benchmark | UART TX/RX, SPI (modes 0-3), I2C, held-out 1-Wire, WS2812 and NEC IR; self-tests 25/25 |
| Flexibility score | **D1: 2 held-out protocols** (WS2812, 1-Wire); **D2: 1** (WS2812); zero RTL change since each freeze; 3 of 8 held-out models ready. Designed protocols from programs: 3 (UART TX, SPI master modes 0-3, I2C master) |
| CI on `main` | test, docs and gds green for e336186 |

## Last runs
- R024 (review): D1 vs D2 table written (FUNDAMENTALS, below); D2 continues to its last step; lesson L17.
- R023 (work, D2): WS2812 held-out on the frozen D2 ISA, 22 instructions (D1: 9), first run.
- R012 (review): area binds after all (L4 rewritten: storage, not logic); park rule checked honestly and not
  applied (the deep paths can be cut without changing program timing); WAIT + I2C before the ISA freeze.

## Next up
1. D2 step 6: 1-Wire master with CRC-8 checked on the chip (D2's claimed advantage).
2. Next review (R030 at the latest): the full D1/D2 comparison for Yousef's Converge choice on 2027-01-01.

## D1 vs D2 so far (for the Converge choice, which is yours)
| | D1 pio (frozen `e1c89ef`) | D2 pru (frozen `11653de`) |
|---|---|---|
| Local area, whole design (cmos2 / MUX-aware cells) | 9177 / 4877 | 7120 / 3847 (about 78 %) |
| Core / engine alone | 7340 / 3759 | 5871 / 3102 |
| Local logic depth (generic gates) | 46 | 66 (16-bit two-register adder) |
| UART TX | 13 instructions (9 with the divider) | 14 |
| SPI master, modes 0-3 | 11, minimum half period 3 clocks | 20, minimum half period 5 clocks |
| I2C master | 23 | not written |
| WS2812 (held-out) | 9, one word per LED | 22, two words per LED |
| 1-Wire master (held-out) | 21 (CRC on the host) | not yet (step 6: CRC on the chip) |
| Held-out protocols passed | 2 | 1 |
| Real (IHP) timing | unknown | unknown |

## Needs you
- Nothing right now. Add ideas or corrections to `loop/INBOX.md` at any time.

## Questions for you
- **Real timing for `explore/pio`.** CI builds only `src/`, and D1's local depth (46 levels) extrapolates past
  16.6 ns, so D1's park rule needs a real slack number. Options, none approved today: (a) a gds workflow with
  `workflow_dispatch` only that builds an `explore/` directory (copy it into `src/` inside the CI job), which you
  trigger, or which you allow the loop to trigger with `gh workflow run`; (b) permission to push a measurement
  branch whose `src/` is D1. I suggest (a); it cannot turn `main` red because it never runs on push.
  Related: every push rebuilds the unchanged `src/` (6 builds ran at once this session). A path filter on `gds.yaml`
  (`src/**`, `info.yaml`, `test/**`) would stop that; it is a workflow change, so I have left it to you.
- B0 is done, so the GUARDRAILS rule 5 exception (benchmark additions in work runs) has ended. Six held-out models
  (PS/2, NEC IR, DMX512, SWD, JTAG, Manchester) are still to write, and held-out protocols are the top score item.
  Extend the exception for held-out models only, or keep review-only (the loop then adds one model per review)?
