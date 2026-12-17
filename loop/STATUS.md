# Status

*Updated by run R056 on 2026-12-17. The loop rewrites this page every run.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Deadline 2027-01-18 23:59 AoE, 32 days left |
| Working on | **B2 held-out breadth campaign** (steps 1-11 of 13 done; R052 measured D1 under D2's bit-engine split: SWD 13, JTAG 8 words; JTAG host on D1 (27, R050) and D2 (14, bit engine, R051); Manchester receiver and transmitter on D1 and D2; SWD host on D1 (29 instructions, R047) and D2 (20, as a bit engine with the host deciding, R049)): every new held-out model on both frozen designs, no RTL change; Manchester first (model added in R036). B1 is done (R027-R035: UART RX, SPI slave, NEC IR and PS/2 host pass on both). The Converge choice between D1 and D2 is yours (table below). |
| `src/` (the entry) | D0 fixed UART TX: 3/3 tests. CI (b447a32 = R046, unchanged since e336186): 278 cells, 0.34 % of the 8x4 core, setup slack 11.4 ns, hold 0.15 ns, precheck 10/10, GL 3/3 |
| gds build time | 50, 56, 77 min for single pushes; this session's builds took 65-74 min, but up to 10 ran at once (every push rebuilds the unchanged `src/`), so durations are not comparable |
| Benchmark | UART TX/RX, SPI (modes 0-3), I2C; held-out 1-Wire, WS2812, NEC IR, PS/2 host (R030), Manchester (R036), SWD host (R042), JTAG host (R048), DMX512 (R054); self-tests 45/45 |
| Flexibility score | **D1: 8 held-out protocols, all chip-handled** (WS2812, 1-Wire, NEC IR, PS/2 host, Manchester, SWD host, JTAG host, DMX512); **D2: 8 = 6 chip-handled + 2 host-assisted** (DMX512 chip-handled; SWD and JTAG as bit engines with the host making the protocol decisions; counting rule in DIRECTIONS, R054); zero RTL change since each freeze; all 8 held-out models written and passed on both designs. Designed protocols from programs: D1 5 (UART TX, UART RX, SPI master and slave modes 0-3, I2C master), D2 4 (UART TX, UART RX, SPI master and slave) |
| CI on `main` | green: R046 (b447a32) passed gds, precheck 10/10, GL 3/3, same numbers; R047-R056's gds runs queued or building (up to 10 at once) |

## Last runs
- R056 (work, B2): DMX512 transmitter on D2's frozen ISA in 20 instructions, chip-handled (break and mark after break as single DELAYs); RTL = model; 36/36. Every held-out model now passes on both designs: D1 8 chip-handled, D2 6 + 2 host-assisted. R046's gds recorded (unchanged).
- R055 (work, B2): DMX512 transmitter on D1's frozen ISA in 17 instructions (one bit per instruction, break by a loop, one word per slot); the model check caught a start-up glitch (pin driven before its value was set), fixed in the program; RTL = model clock for clock; 54/54. D1 held-out 7 -> 8.
- R054 (review): B2 continues, budget 13 -> 15 (DMX512 on both); DMX512 model written (self-tests 45/45, 2 mutations caught); counting rule: chip-handled vs host-assisted held-out passes; C20 merged into L21; output-delay option for the bench targets deferred to R060. gds runs of R046-R053 still building.
- R053 (work, B2 fix): D1's JTAG program (R050) read TDO exactly 3 clocks after TCK fell, the synchroniser minimum: with a target 1 clock slower every scan read wrong. Now it reads at the rise (h - 3 clocks of margin), 26 instructions, passes 0- and 1-clock-late targets. D1's SWD (6 clocks per cycle) has the same zero margin; 8 leaves 1. D2's SWD passes a 1-clock-late target at every speed.
- R052 (work, B2 spare): D1 run as D2's SWD and JTAG bit engines (host decides): 13 and 8 instructions against D2's 20 and 14, same scripts and checks; 51/51. Under one split D1 stays about 0.6x D2 (L17); D2's extra handicap on SWD/JTAG is that only the bit-engine split fits it.
- R051 (work, B2): JTAG host on D2's frozen ISA as a 14-word bit engine; the host walks the TAP with (TMS, TDI) pairs, 7 cycles per word (walking it on the chip: about 49 words on paper); down to 9 clocks per TCK cycle; host encoding shared by model check and RTL test (C20); RTL passed at once; 33/33. D2 held-out 6 -> 7.


## Next up
1. Record the gds runs of R047-R056 (`src/` unchanged since e336186, so expect 278 cells, slack 11.379 ns).
2. A review next (R057; closing a direction is a review decision, and B2's goal is met with 1 budget step left): close B2, output-delay option for the bench targets and re-quote the rates (C21), check idle-high programs for C22's start-up glitch, plan the run-up to Converge (2027-01-01).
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
| SWD host (held-out, B2) | 29 (R047): request byte and parities built by the host; ACK pushed, JMP PIN on its first bit picks the 33-bit read; the host sends write data only after seeing OK; 1-2 host round trips per transaction; down to 6 clocks per SWCLK cycle with a zero-delay target, 8 with 1 clock of margin (R053) | 20 (R049), but only as a generic bit engine (write n bits / read n bits) with every SWD decision on the host: 4-5 round trips per transaction. D1's split counts 33-36 words on paper, over 32. Down to 6 clocks per SWCLK cycle. (D1 as the same bit engine: 13, R052) |
| JTAG host (held-out, B2) | 26 (R050, R053): the chip walks the TAP; one command word and one TDI word per scan; down to 8 clocks per TCK cycle with 1 clock of margin for the target's output delay | 14 (R051), only as a bit engine: the host walks the TAP with (TMS, TDI) pairs, 6 round trips per 32-bit scan; the chip walking it counts about 49 on paper (D1 as the same bit engine: 8, R052). Down to 9 clocks per TCK cycle |
| DMX512 transmitter (held-out, B2) | 17 (R055): one bit per instruction's delay, break by a loop, one TX word per slot | 20 (R056): 4 instructions per bit; break and mark after break as single DELAYs; chip-handled |
| Held-out protocols passed | 8 (all chip-handled) | 8 (6 chip-handled + 2 host-assisted) |
| Real (IHP) build, 8x4, 60 MHz | **meets 60 MHz**: setup slack +4.40 ns (path 12.2 ns), hold +0.056 ns; 10995 cells after P&R (8346 synth, 1436 flip-flops), 16.0 % of the core; precheck 10/10 (R046, frozen RTL). R045's depth fit predicted +5.9 ns | **meets 60 MHz**: setup slack +2.79 ns (path 13.8 ns), hold +0.115 ns; 8835 cells after P&R (6693 synth, 1241 flip-flops), 13.1 % of the core; precheck 10/10 (R045, frozen RTL) |

## Needs you
- Nothing right now. Add ideas or corrections to `loop/INBOX.md` at any time.

## Questions for you
- **Weighing host-assisted held-out passes (R054).** On SWD and JTAG, D2 passes only as a generic bit engine with
  the host making the protocol decisions (4-6 host round trips per transaction against D1's 1-2); D1 does both on the
  chip. The loop now reports both numbers (D1 7 chip-handled; D2 5 + 2 host-assisted). How much a host-assisted pass
  should count in your D1/D2 choice is yours.
- Gate-level tests of the explore designs (verification depth, scoring item 4): `gds_explore -f gl_test=true` runs
  a design's whole suite at gate level, now 51 tests on D1 (about 200 s at RTL, so likely hours at gate level). I
  have not triggered it. A test-filter input on the workflow (for example `COCOTB_TEST_FILTER`) would let the loop
  run a short gate-level subset; the workflow is yours to change.
- Real timing: answered by your gds_explore workflow (thank you). Both meet 60 MHz: D1 +4.40 ns, D2 +2.79 ns.
  Still yours: a path filter on `gds.yaml` (`src/**`, `info.yaml`, `test/**`) so pushes stop rebuilding the
  unchanged `src/`.
- B0 is done, so the GUARDRAILS rule 5 exception (benchmark additions in work runs) has ended. Six held-out models
  (PS/2, NEC IR, DMX512, SWD, JTAG, Manchester) are still to write, and held-out protocols are the top score item.
  Extend the exception for held-out models only, or keep review-only (the loop then adds one model per review)?
  (Update R048: PS/2, Manchester, SWD and JTAG are now written in reviews; only DMX512 remains, planned for R054.)
- **Program memory for the Converge design (a strategy note, your call).** After B1 both designs pass the same
  4 held-out protocols, but D2 filled all 32 instructions twice (NEC IR, PS/2) and D1's largest program is 26. Each
  extra 24-bit instruction word costs about 103 cmos2 cells on D1 (R017), so 64 words would cost about 3.3k cells
  (roughly a third more area) and remove the ceiling D2 hit. Worth deciding together with D1 vs D2.
