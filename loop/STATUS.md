# Status

*Updated by run R064 on 2026-12-17. The loop rewrites this page every run.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Deadline 2027-01-18 23:59 AoE, 32 days left |
| Working on | **B3 margins and start-up campaign** (all 6 steps done: R058 SWD/JTAG margins, R059 start-up levels, R061 SPI master margins, R062 SPI slave MISO, R063 host-port rate, R064 open-drain discipline, both designs; a review closes it next): run every program that reads a target-driven pin with the target 1 clock slower (`out_delay`, added R057) and check every idle-high program from reset, on both frozen designs, fixing programs only. Chosen because it pays off whichever design you pick for Converge. **B2 is done** (R057): all 8 held-out models pass on both frozen designs. |
| `src/` (the entry) | D0 fixed UART TX: 3/3 tests. CI (13f094a = R056): 278 cells, 0.34 % of the 8x4 core, setup slack 11.4 ns, hold 0.15 ns, precheck 10/10, GL 3/3 |
| gds build time | 49-71 min for R047-R056 with up to 10 queued at once (every push rebuilds the unchanged `src/`) |
| Benchmark | UART TX/RX, SPI (modes 0-3), I2C; held-out 1-Wire, WS2812, NEC IR, PS/2 host, Manchester, SWD host, JTAG host, DMX512; SWD/JTAG targets (R057) and the SPI slave (R060) take an output delay; self-tests 48/48 |
| Flexibility score | **D1: 8 held-out, all chip-handled**; **D2: 8 = 6 chip-handled + 2 host-assisted** (SWD, JTAG as bit engines); zero RTL change since each freeze. Designed protocols from programs: D1 5 (UART TX, UART RX, SPI master and slave modes 0-3, I2C master), D2 4 (no I2C) |
| CI on `main` | green: every gds run R047-R056 passed (278 cells, slack 11.379 ns, precheck 10/10, GL 3/3) |

## Last runs
- R064 (work, B3): open-drain discipline: every I2C, 1-Wire and PS/2 test on both designs now fails if a program drives an open-drain pin high (the bench's puller did not model it); none does; a new test sees the check fail. explore/pio 64 -> 65, explore/pru 43 -> 44.
- R063 (work, B3): host-port sustained rate measured on the pins of both designs: 256 clocks per word streamed in one frame (C16's ceiling, exactly), 332 one word per frame, 408 with a status poll each. So bit times per word x clocks per bit must reach 256 for an endless stream. explore/pio 63 -> 64, explore/pru 42 -> 43.
- R062 (work, B3): both SPI slave programs now leave MISO undriven from reset until first selected (reordered; same sizes and speeds; the new test fails on the old programs). Release between frames needs the host to mark each frame's last byte: written down as a limit (D1 about 15 / 20 words). explore/pio 62 -> 63, explore/pru 41 -> 42.
- R061 (work, B3): SPI master margins with the bench slave's MISO late, all 4 modes on both designs. D1: margin half - 3 clocks (none at its quoted minimum half period 3; 1 at 4, 7.5 MHz SCK). D2: 3 clocks at its minimum 5 (6 MHz). With 1 clock of margin the D1/D2 gap in SCK rate narrows from 3 vs 5 to 4 vs 5. No program change; explore/pio 61 -> 62, explore/pru 40 -> 41.
- R060 (review): B3 continues (2 of 6 steps found faults the tests had hidden). Lessons: C21 -> L24 (quote rates with a 1-clock-late device), C22 -> L25 (value before driver; check every program from reset). `SpiSlave` output-delay option (bench 48/48). Plan: R061 SPI master margins, R062 SPI slave releases MISO while deselected, R063 sustained host-port rate, R064 spare.
- R059 (work, B3): start-up check from reset on both designs' RTL (`test_startup_idle_levels`). It failed first: UART TX (both designs) drove its idle-high pin low for 1 clock at start (D1's divider version for a whole 130-clock tick), SPI master drove CS low at start (D1 1 clock, D2 2; on D2 in modes 2-3 SCK also rose inside that pulse). Fixed by reordering, no size change. explore/pio 59 -> 61, explore/pru 38 -> 40; no RTL change.
- R058 (work, B3): SWD and JTAG margins with the bench target 1-6 clocks late, 7 new tests on both designs. D1: margin h - 3 clocks everywhere (SWD 0 at 6 clocks per cycle, 1 at 8; JTAG 1 at 8). D2: SWD 2 at 6, JTAG 5 at 9. No program needed a fix; explore/pio 54 -> 59, explore/pru 36 -> 38; no RTL change.
- R057 (review): B2 closed (D1 8 chip-handled, D2 6 + 2, no RTL change); `out_delay` option on the SWD and JTAG targets with 2 self-tests that see it bite (bench 47/47; explore/pio 54/54, explore/pru 36/36, `src/` 3/3 unchanged at the default); B3 written; FUNDAMENTALS updated; gds runs R047-R056 recorded (all pass, unchanged).
- R056 (work, B2): DMX512 transmitter on D2's frozen ISA in 20 instructions, chip-handled; 36/36. Every held-out model now passes on both designs.
- R055 (work, B2): DMX512 transmitter on D1's frozen ISA in 17 instructions; the model check caught a start-up glitch (pin driven before its value was set), fixed in the program; 54/54.
- R054 (review): DMX512 model; counting rule (chip-handled vs host-assisted); C20 merged into L21.
- R053 (work, B2 fix): D1's JTAG read TDO at the synchroniser minimum and failed a 1-clock-late target; now reads at the rise, 26 instructions.

## Next up
1. R065: review (B3's budget is used up): close B3, promote C16, move the open-drain check into the bench, delay options for the 1-Wire, PS/2 and I2C models,
   and the plan for the last two weeks of Explore and the run-up to Converge.

## D1 vs D2 so far (for the Converge choice, which is yours)
| | D1 pio (frozen `e1c89ef`) | D2 pru (frozen `11653de`) |
|---|---|---|
| Local area, whole design (cmos2 / MUX-aware cells) | 9177 / 4877 | 7120 / 3847 (about 78 %) |
| Core / engine alone | 7340 / 3759 | 5871 / 3102 |
| Local logic depth (generic gates) | 46 | 66 (16-bit two-register adder) |
| UART TX | 13 instructions (9 with the divider) | 14 |
| UART RX (B1) | 10, samples within 1 clock of mid-bit, glitch and framing checks | 12 (9 without right-justifying), same tests, same sampling |
| SPI master, modes 0-3 | 11, minimum half period 3 clocks with a zero-delay slave, 4 with 1 clock of margin (R061) | 20, minimum half period 5 clocks, with 3 clocks of margin (R061) |
| I2C master | 23 | not written |
| SPI slave, modes 0-3 (B1) | 14 (CPHA 0) / 11 (CPHA 1); minimum half period 7 / 6 clocks | 12 in every mode; minimum half period 10 / 6 clocks |
| WS2812 (held-out) | 9, one word per LED | 22, two words per LED |
| 1-Wire master (held-out) | 21 (CRC on the host; host inverts data) | 28 of 32 (CRC on the host: on-chip CRC does not fit beside it; data not inverted) |
| NEC IR transmitter (held-out) | 22, CLKDIV = 527 (the NEC unit = 64 ticks), frame and repeat | 32 of 32 (no divider: wait loops of 273 us; 32-bit shift through two registers) |
| PS/2 host (held-out) | 26, 1 us ticks, follows the keyboard's clock with WAIT, inhibits between transactions | 32 of 32; data not inverted; must wait out the synchroniser after releasing CLK |
| Manchester receiver (held-out, B2) | 15 with the byte boundary compensated (R039), down to 10 clocks per bit, byte right-justified | 15; byte pushed in [15:8] (host shifts); down to 10 clocks per bit |
| Manchester transmitter (B2) | 29; every half bit exact (the 8th bit has its own copy for the byte boundary); down to 18 clocks per bit | 22 (R041), branch-free (PIN = not C, then PIN = C); every half bit exact; down to 18 clocks per bit. Shorter than D1 with one byte per word; with host-encoded half bits D1 needs 8 instructions and reaches 8 clocks per bit (R043) |
| SWD host (held-out, B2) | 29 (R047): request byte and parities built by the host; ACK pushed, JMP PIN on its first bit picks the 33-bit read; the host sends write data only after seeing OK; 1-2 host round trips per transaction; down to 6 clocks per SWCLK cycle with a zero-delay target, 8 with 1 clock of margin (R053) | 20 (R049), but only as a generic bit engine (write n bits / read n bits) with every SWD decision on the host: 4-5 round trips per transaction. D1's split counts 33-36 words on paper, over 32. Down to 6 clocks per SWCLK cycle, with 2 clocks of margin for the target's output delay (R058). (D1 as the same bit engine: 13, R052; 0 margin at 6, 1 at 8) |
| JTAG host (held-out, B2) | 26 (R050, R053): the chip walks the TAP; one command word and one TDI word per scan; down to 8 clocks per TCK cycle with 1 clock of margin for the target's output delay | 14 (R051), only as a bit engine: the host walks the TAP with (TMS, TDI) pairs, 6 round trips per 32-bit scan; the chip walking it counts about 49 on paper (D1 as the same bit engine: 8, R052). Down to 9 clocks per TCK cycle, with 5 clocks of margin (R058) |
| DMX512 transmitter (held-out, B2) | 17 (R055): one bit per instruction's delay, break by a loop, one TX word per slot | 20 (R056): 4 instructions per bit; break and mark after break as single DELAYs; chip-handled |
| Held-out protocols passed | 8 (all chip-handled) | 8 (6 chip-handled + 2 host-assisted) |
| Real (IHP) build, 8x4, 60 MHz | **meets 60 MHz**: setup slack +4.40 ns (path 12.2 ns), hold +0.056 ns; 10995 cells after P&R (8346 synth, 1436 flip-flops), 16.0 % of the core; precheck 10/10 (R046, frozen RTL). R045's depth fit predicted +5.9 ns | **meets 60 MHz**: setup slack +2.79 ns (path 13.8 ns), hold +0.115 ns; 8835 cells after P&R (6693 synth, 1241 flip-flops), 13.1 % of the core; precheck 10/10 (R045, frozen RTL) |

## Needs you
- **The Converge choice, D1 or D2, by 2027-01-01** (GUARDRAILS rule 14: it is yours). Converge starts then: promote
  one design to `src/`, the assembler, example programs. The table above and the questions below are the evidence;
  the program-memory size question goes with it. Until then the loop works only on steps that pay off either way.

## Questions for you
- **Weighing host-assisted held-out passes (R054).** On SWD and JTAG, D2 passes only as a generic bit engine with
  the host making the protocol decisions (4-6 host round trips per transaction against D1's 1-2); D1 does both on the
  chip. Counts now: D1 8 chip-handled; D2 6 chip-handled + 2 host-assisted. How much a host-assisted pass should
  count in your choice is yours.
- **Program memory for the Converge design.** D2 filled all 32 instructions twice (NEC IR, PS/2) and cannot fit SWD
  or JTAG chip-handled; D1's largest program is 29 (SWD). Each extra 24-bit word costs about 103 cmos2 cells on D1
  (R017), so 64 words would cost about 3.3k cells (roughly a third more area). Worth deciding with D1 vs D2.
- Gate-level tests of the explore designs (verification depth): `gds_explore -f gl_test=true` runs a design's whole
  suite at gate level (54 tests on D1, about 200 s at RTL, likely hours at gate level). Not triggered. A test-filter
  input on the workflow (for example `COCOTB_TEST_FILTER`) would let the loop run a short subset; the workflow is
  yours to change.
- A path filter on `gds.yaml` (`src/**`, `info.yaml`, `test/**`) would stop every push rebuilding the unchanged
  `src/` (up to 10 builds queued at once this week). Yours.
