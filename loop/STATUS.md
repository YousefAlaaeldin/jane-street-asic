# Status

*Updated by run R035 on 2026-12-16. The loop rewrites this page every run.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Deadline 2027-01-18 23:59 AoE, 33 days left |
| Working on | **B1 comparison campaign** (8 of 8 steps done: UART RX, SPI slave, held-out NEC IR and PS/2 host on both designs; R036 review closes it): receive-side protocols (UART RX, SPI slave) and new held-out models on both frozen designs, no RTL change. D1 and D2 both explored with exit criteria met (R018, R026); the Converge choice between them is yours (table below). |
| `src/` (the entry) | D0 fixed UART TX: 3/3 tests. CI (e336186): 278 cells, 0.34 % of the 8x4 core, setup slack 11.4 ns, hold 0.15 ns, precheck 10/10, GL 3/3 |
| gds build time | 50, 56, 77 min for single pushes; R006-R011 pushed 6 builds within 25 min, which run at the same time, so their durations are not comparable |
| Benchmark | UART TX/RX, SPI (modes 0-3), I2C, held-out 1-Wire, WS2812, NEC IR and PS/2 host (R030); self-tests 29/29 |
| Flexibility score | **D1: 4 held-out protocols** (WS2812, 1-Wire, NEC IR, PS/2 host); **D2: 4** (WS2812, 1-Wire, NEC IR, PS/2 host); zero RTL change since each freeze; 4 of 8 held-out models written, all passed on both designs. Designed protocols from programs: D1 5 (UART TX, UART RX, SPI master and slave modes 0-3, I2C master), D2 4 (UART TX, UART RX, SPI master and slave) |
| CI on `main` | test, docs and gds green for 08c4a46 (R026's last commit) |

## Last runs
- R035 (work, B1): PS/2 host held-out on D2's frozen ISA in all 32 instructions (D1 26); D2 now 4 held-out; 25/25. B1 complete.
- R034 (work, B1): PS/2 host held-out on D1's frozen ISA (26 instructions): scan codes, LED command, echo; D1 now 4 held-out; 38/38.
- R033 (work, B1): NEC IR held-out on D2's frozen ISA in all 32 instructions (D1 22), exact to the clock; D2 now 3 held-out; 22/22.

## Next up
1. R036 (review, multiple of 6): close B1, judge what is left of Explore (15 days), add a held-out model.
2. R036 (review): add one more held-out model (DMX512, SWD, JTAG or Manchester).
3. By 2027-01-01: your choice of D1 or D2 for Converge (see the table and the timing question).

## D1 vs D2 so far (for the Converge choice, which is yours)
| | D1 pio (frozen `e1c89ef`) | D2 pru (frozen `11653de`) |
|---|---|---|
| Local area, whole design (cmos2 / MUX-aware cells) | 9177 / 4877 | 7120 / 3847 (about 78 %) |
| Core / engine alone | 7340 / 3759 | 5871 / 3102 |
| Local logic depth (generic gates) | 46 | 66 (16-bit two-register adder) |
| UART TX | 13 instructions (9 with the divider) | 14 |
| UART RX (B1) | 10, samples within 1 clock of mid-bit, glitch and framing checks | 12 (9 without right-justifying), same tests, same sampling |
| SPI master, modes 0-3 | 11, minimum half period 3 clocks | 20, minimum half period 5 clocks |
| I2C master | 23 | not written |
| SPI slave, modes 0-3 (B1) | 14 (CPHA 0) / 11 (CPHA 1); minimum half period 7 / 6 clocks | 12 in every mode; minimum half period 10 / 6 clocks |
| WS2812 (held-out) | 9, one word per LED | 22, two words per LED |
| 1-Wire master (held-out) | 21 (CRC on the host; host inverts data) | 28 of 32 (CRC on the host: on-chip CRC does not fit beside it; data not inverted) |
| NEC IR transmitter (held-out) | 22, CLKDIV = 527 (the NEC unit = 64 ticks), frame and repeat | 32 of 32 (no divider: wait loops of 273 us; 32-bit shift through two registers) |
| PS/2 host (held-out) | 26, 1 us ticks, follows the keyboard's clock with WAIT, inhibits between transactions | 32 of 32; data not inverted; must wait out the synchroniser after releasing CLK |
| Held-out protocols passed | 4 | 4 |
| Real (IHP) timing | unknown | unknown |

## Needs you
- Nothing right now. Add ideas or corrections to `loop/INBOX.md` at any time.

## Questions for you
- **Real timing for `explore/pio` and `explore/pru`.** CI builds only `src/`. D1's local depth (46 levels) and D2's
  (66) both extrapolate past 16.6 ns by D0's one calibration point, so neither can be judged on timing yet. Options, none approved today: (a) a gds workflow with
  `workflow_dispatch` only that builds an `explore/` directory (copy it into `src/` inside the CI job), which you
  trigger, or which you allow the loop to trigger with `gh workflow run`; (b) permission to push a measurement
  branch whose `src/` is D1. I suggest (a); it cannot turn `main` red because it never runs on push.
  Related: every push rebuilds the unchanged `src/` (6 builds ran at once this session). A path filter on `gds.yaml`
  (`src/**`, `info.yaml`, `test/**`) would stop that; it is a workflow change, so I have left it to you.
- B0 is done, so the GUARDRAILS rule 5 exception (benchmark additions in work runs) has ended. Six held-out models
  (PS/2, NEC IR, DMX512, SWD, JTAG, Manchester) are still to write, and held-out protocols are the top score item.
  Extend the exception for held-out models only, or keep review-only (the loop then adds one model per review)?
