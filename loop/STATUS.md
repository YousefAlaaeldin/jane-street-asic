# Status

*Updated by run R044 on 2026-12-17. The loop rewrites this page every run.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Deadline 2027-01-18 23:59 AoE, 32 days left |
| Working on | **B2 held-out breadth campaign** (steps 1-6 of 13 done: Manchester receiver on D1 and D2, both down to 10 clocks per bit; Manchester transmitter on D1 (29 instructions) and D2 (22)): every new held-out model on both frozen designs, no RTL change; Manchester first (model added in R036). B1 is done (R027-R035: UART RX, SPI slave, NEC IR and PS/2 host pass on both). The Converge choice between D1 and D2 is yours (table below). |
| `src/` (the entry) | D0 fixed UART TX: 3/3 tests. CI (9d90ba4, unchanged since e336186): 278 cells, 0.34 % of the 8x4 core, setup slack 11.4 ns, hold 0.15 ns, precheck 10/10, GL 3/3 |
| gds build time | 50, 56, 77 min for single pushes; this session's builds took 65-74 min, but up to 10 ran at once (every push rebuilds the unchanged `src/`), so durations are not comparable |
| Benchmark | UART TX/RX, SPI (modes 0-3), I2C; held-out 1-Wire, WS2812, NEC IR, PS/2 host (R030), Manchester (R036), SWD host (R042); self-tests 37/37 |
| Flexibility score | **D1: 5 held-out protocols** (WS2812, 1-Wire, NEC IR, PS/2 host, Manchester receiver); **D2: 5** (WS2812, 1-Wire, NEC IR, PS/2 host, Manchester receiver); zero RTL change since each freeze; 6 of 8 held-out models written; the first 5 pass on both designs, SWD is next. Designed protocols from programs: D1 5 (UART TX, UART RX, SPI master and slave modes 0-3, I2C master), D2 4 (UART TX, UART RX, SPI master and slave) |
| CI on `main` | **red, being fixed (R044)**: gds failed for R043 and Yousef's notes commit after 2 min, because the IHP PDK download timed out (infrastructure; `src/` unchanged, 3/3 locally). R044's push rebuilds it; `python loop/ci_failure.py <id>` classifies failures. test and docs green |

## Last runs
- R044 (fix, CI): gds red twice from a PDK download timeout (not the design); new `loop/ci_failure.py`, candidate C17; this push is the rebuild. `explore/pru` real build passed (metrics next step).
- R043 (work, B2): D1 Manchester transmitter as an 8-instruction serialiser of host-encoded half bits, down to 8 clocks per bit (7.5 Mbit/s); 45/45. R041's 22 vs 29 holds only with one byte per word.
- R042 (review): B2 continues, budget 8 -> 13 steps; SWD target model written (self-tests 37/37, two mutations caught); C14 -> L21; L17 gets R041's counterexample; FUNDAMENTALS primitive 10: the Manchester transmitter (18 clocks per bit) is the binding side for 10BASE-T.
- R041 (work, B2): Manchester transmitter on D2's frozen ISA in 22 instructions (D1: 29), no branch on the bit value; exact half bits, down to 18 clocks per bit; 29/29. First protocol where D2's program is shorter.
- R040 (work, B2): Manchester transmitter on D1's frozen ISA (29 instructions, every half bit exact, down to 18 clocks per bit); 43/43. Counted under the same held-out protocol as the receiver.


## Next up
0. When R044's gds passes: read the real `explore/pru` and `explore/pio` builds (INBOX), fill "Real (IHP) timing".
1. Then: SWD host on D1, then D2 (plan sizes on paper first: D2 may overflow 32 words).
2. R048 (review): JTAG or DMX512 model.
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
| Manchester receiver (held-out, B2) | 15 with the byte boundary compensated (R039), down to 10 clocks per bit, byte right-justified | 15; byte pushed in [15:8] (host shifts); down to 10 clocks per bit |
| Manchester transmitter (B2) | 29; every half bit exact (the 8th bit has its own copy for the byte boundary); down to 18 clocks per bit | 22 (R041), branch-free (PIN = not C, then PIN = C); every half bit exact; down to 18 clocks per bit. Shorter than D1 with one byte per word; with host-encoded half bits D1 needs 8 instructions and reaches 8 clocks per bit (R043) |
| Held-out protocols passed | 5 | 5 |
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
  (Update R042: PS/2, Manchester and SWD are now written in reviews; DMX512 and JTAG remain, one per review.)
- **Program memory for the Converge design (a strategy note, your call).** After B1 both designs pass the same
  4 held-out protocols, but D2 filled all 32 instructions twice (NEC IR, PS/2) and D1's largest program is 26. Each
  extra 24-bit instruction word costs about 103 cmos2 cells on D1 (R017), so 64 words would cost about 3.3k cells
  (roughly a third more area) and remove the ceiling D2 hit. Worth deciding together with D1 vs D2.
