# Status

*Updated by run R071 on 2026-12-17. The loop rewrites this page every run.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Deadline 2027-01-18 23:59 AoE, 32 days left |
| Working on | **B4 held-out breadth, second round** (from R066, 8 steps; CAN model R066; 3 work steps used: CAN on D1 (R067) and D2 (R068), both chip-handled; R069 its exact end-of-CRC check; R070 CAN receive estimated on paper; R071 a listen-only receiver on D1 measured): one new held-out model per review, each tried on both frozen designs with no RTL change; first CAN 2.0A transmit (bit stuffing, CRC-15), then MDIO, then I2S. Chosen because held-out protocols are the top score item and a pass counts whichever design you pick. **B3 is done** (R065): 7 hidden faults found and fixed in programs (2 zero-margin rates, 5 start-up pulses), 3 assumed properties now checked, no RTL change. |
| `src/` (the entry) | D0 fixed UART TX: 3/3 tests. CI (e84fa6b = R065): 278 cells, 0.34 % of the 8x4 core, setup slack 11.4 ns, hold 0.15 ns, precheck 10/10, GL 3/3 |
| gds build time | 49-71 min for R047-R056 with up to 10 queued at once (every push rebuilds the unchanged `src/`) |
| Benchmark | UART TX/RX, SPI (modes 0-3), I2C; held-out 1-Wire, WS2812, NEC IR, PS/2 host, Manchester, SWD host, JTAG host, DMX512, CAN 2.0A transmit (R066); SWD/JTAG targets (R057) and the SPI slave (R060) take an output delay; self-tests 54/54 |
| Flexibility score | **D1: 9 held-out, all chip-handled** (CAN 2.0A transmit added in R067, bit stuffing on the chip); **D2: 9 = 7 chip-handled + 2 host-assisted** (SWD, JTAG as bit engines; CAN added in R068, 32 of 32 words); zero RTL change since each freeze. Designed protocols from programs: D1 5 (UART TX, UART RX, SPI master and slave modes 0-3, I2C master), D2 4 (no I2C) |
| CI on `main` | green on every `test` and `docs` run this session; gds: every run through R065 passed (278 cells, slack 11.379 ns, precheck 10/10, GL 3/3; src/ unchanged) |

## Last runs
- R071 (work, B4, measurement): CAN listen-only receiver on D1, 31 instructions, destuffing on the chip, frame end from 6 recessive bits; exact SOF..CRC for 7 frames; hard sync only: 0.5 % rate tolerance (0.7 % fails). Not a held-out pass (CAN is a transmitter-only benchmark entry). explore/pio 71/71.
- R070 (work, B4, paper): CAN receive with an on-time ACK estimated (uncalibrated): D1 short of counters, D2 about 32-36 words; neither checks the CRC before the ACK cheaply.
- R069 (work, B4): the stuff bit after the last CRC bit checked clock for clock on both designs (new exact test each); explore/pio 69/69, explore/pru 48/48.
- R068 (work, B4): CAN 2.0A transmit on D2 from a program alone: 32 of 32 instructions, stuffing on the chip (the last bit read back from the bus, no register), every bit exactly 480 clocks; explore/pru 47/47, no RTL change.
- R067 (work, B4): CAN 2.0A transmit on D1 from a program alone: 30 instructions, bit stuffing on the chip, every bit exactly 480 clocks (pins equal the reference model), ACK read back and reported; explore/pio 68/68, no RTL change.
- R066 (review): CAN 2.0A transmit model (`bench/protocols/can.py`): online receiver that ACKs after a correct CRC, 6 self-tests (CRC two ways, hand-checked wire, stuff bit after the last CRC bit), 4 mutation checks; bench 54/54.
- R065 (review): B3 closed (6 of 6 steps); C16 -> L26 (the host port bounds sustained rates: 256 clocks per word); B4 written (new held-out models on both designs, first CAN 2.0A transmit, model in the R066 review).
- R064 (work, B3): every I2C, 1-Wire and PS/2 test on both designs now fails if a program drives an open-drain pin high; none does. explore/pio 65/65, explore/pru 44/44.
- R063 (work, B3): host-port word rate on the pins of both designs: 256 clocks per word in one frame (exactly the port's ceiling), 332 one word per frame, 408 with a status poll each (these two with the bench host's frame gap).
- R062 (work, B3): both SPI slave programs leave MISO undriven until first selected (reordered, same size and speed); release between frames written as a limit.
- R061 (work, B3): SPI master margins: D1 half - 3 clocks (none at its minimum 3, 1 at 4), D2 3 clocks at its minimum 5.
- Earlier this session: R057 review (B2 closed, `out_delay` option), R058 SWD/JTAG margins, R059 start-up pulses fixed in 5 programs, R060 review (L24, L25).

## Next up
1. **R072 review:** decide whether CAN receive becomes a benchmark role (rule 5) and what counts (listen-only vs a
   full node with ACK); weigh R070-R071 (D1's limit is counters: no resync, no on-time ACK, no CRC) against D4 and
   the 64-word question; the MDIO model; judge C23 and C24; the open-drain check into the bench's `design_puller`
   and output-delay options for 1-Wire, PS/2 and I2C (both need the explore suites rerun).

## Needs you
- **The Converge choice, D1 or D2, by 2027-01-01** (GUARDRAILS rule 14: it is yours). Converge starts then: promote
  one design to `src/`, the assembler, example programs. The table above and the questions below are the evidence;
  the program-memory size question goes with it. Until then the loop works only on steps that pay off either way.

## Questions for you
- **Held-out models in work runs (rule 5).** B4 adds new held-out models, the top score item, but since B0 ended a
  model can only be written in a review (one every 6 steps), which paces B4 at about one model per review. Extend
  the B0-era exception for held-out models only (work runs may add a model, logged in `bench/CHANGELOG.md` with its
  self-tests and mutations), or keep review-only?
- **Weighing host-assisted held-out passes (R054).** On SWD and JTAG, D2 passes only as a generic bit engine with
  the host making the protocol decisions (4-6 host round trips per transaction against D1's 1-2); D1 does both on the
  chip. Counts now: D1 8 chip-handled; D2 6 chip-handled + 2 host-assisted. How much a host-assisted pass should
  count in your choice is yours.
- **Program memory for the Converge design.** D2 filled all 32 instructions twice (NEC IR, PS/2) and cannot fit SWD
  or JTAG chip-handled; D1's largest program is 29 (SWD). Each extra 24-bit word costs about 103 cmos2 cells on D1
  (R017), so 64 words would cost about 3.3k cells (roughly a third more area). Worth deciding with D1 vs D2.
- Gate-level tests of the explore designs (verification depth): `gds_explore -f gl_test=true` runs a design's whole
  suite at gate level (65 tests on D1, about 200 s at RTL, likely hours at gate level). Not triggered. A test-filter
  input on the workflow (for example `COCOTB_TEST_FILTER`) would let the loop run a short subset; the workflow is
  yours to change.
- A path filter on `gds.yaml` (`src/**`, `info.yaml`, `test/**`) would stop every push rebuilding the unchanged
  `src/` (up to 10 builds queued at once this week). Yours.
