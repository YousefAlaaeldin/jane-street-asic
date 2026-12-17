# Status

*Updated by run R080 on 2026-12-17. The loop rewrites this page every run.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Deadline 2027-01-18 23:59 AoE, 32 days left |
| Working on | **B4 held-out breadth, second round** (extended in R076 by 3 steps for a third model, **all 11 used**: the next step is a review): one new held-out model per review, tried on both frozen designs with no RTL change. CAN 2.0A transmit passes on both (R067, R068); **MDIO** (clause 22 station, model R072) passes on both, chip-handled (D1 R073, 26 instructions; D2 R074, 32 of 32). CAN receive measured (R071) but not a benchmark role (R072). Third model, **I2S** controller (R076): the first stream with no idle state; passes on both, chip-handled (D1 R077/R080, 17 instructions, can start before the host writes; D2 R079, 25, needs its first frame preloaded), every bit clock exact; the host port sets the fastest gap-free rate, about 2.2x slower on D2 (two 16-bit words per frame). B4 has met its "done when" (3 models on both designs). |
| `src/` (the entry) | D0 fixed UART TX: 3/3 tests. CI (e84fa6b = R065): 278 cells, 0.34 % of the 8x4 core, setup slack 11.4 ns, hold 0.15 ns, precheck 10/10, GL 3/3 |
| gds build time | 49-71 min for R047-R056 with up to 10 queued at once (every push rebuilds the unchanged `src/`) |
| Benchmark | UART TX/RX, SPI (modes 0-3), I2C; held-out 1-Wire, WS2812, NEC IR, PS/2 host, Manchester, SWD host, JTAG host, DMX512, CAN 2.0A transmit (R066), MDIO station (R072), I2S controller (R076); SWD/JTAG targets (R057) and the SPI slave (R060) take an output delay; self-tests 62/62; open-drain discipline enforced by the bench itself (R078) |
| Flexibility score | **D1: 11 held-out, all chip-handled** (CAN 2.0A transmit R067, MDIO station R073, I2S controller R077); **D2: 11 = 9 chip-handled + 2 host-assisted** (SWD, JTAG as bit engines; CAN R068 and MDIO R074, each 32 of 32 words; I2S R079, 25); zero RTL change since each freeze. Designed protocols from programs: D1 5 (UART TX, UART RX, SPI master and slave modes 0-3, I2C master), D2 4 (no I2C) |
| CI on `main` | green on every `test` and `docs` run this session; gds: every run through R065 passed (278 cells, slack 11.379 ns, precheck 10/10, GL 3/3; src/ unchanged) |

## Last runs
- R080 (work, B4 spare): I2S started with an empty FIFO failed on both (lead before the first PULL); D1 fixed by pulling first (17 instructions), D2's fix is about 33 words, so its host must preload (tested); explore/pio 81/81, explore/pru 58/58.
- R079 (work, B4): I2S controller on D2, 25 instructions, chip-handled: data and the WS pattern each shifted as a 32-bit register; gap-free down to 22 clocks per bit clock batched (26 unbatched), about 2.2x D1; explore/pru 57/57, no RTL change.
- R078 (review): B4 continues (9 of 11); the open-drain check moved into the bench's `design_puller`, and the open-drain line fixed to ask the design while a device pulls (the check had never run in that case); C25; all suites pass in full.
- R077 (work, B4): I2S controller on D1, 14 instructions, every bit clock exactly 2h; gap-free down to 10 clocks per bit clock with batched host writes (12 unbatched; the port binds, the program runs at 6); explore/pio 80/80, no RTL change.
- R076 (review): B4 extended by 3 steps for I2S (`bench/protocols/i2s.py`: every bit clock period must equal the first; 3 self-tests, 4 mutations); L18 and L25 gain evidence; R075's mutation claim now holds on D1 too; FUNDAMENTALS reviewed.
- R075 (work, B4 spare): start-up check (L25) of CAN and MDIO on both designs: TX recessive and MDC low from the first driven clock; 4 of 4 pass, each seen to fail under a mutation; explore/pio 76/76, explore/pru 53/53.
- R074 (work, B4): MDIO station on D2 from a program alone, chip-handled, 32 of 32 instructions: one bit loop shifts r1:r3 as a 32-bit register while it samples the line (a write reads itself back), read/write decided from what is left of the header word; 2 words each way per frame; read margin 20 clocks (D1 21); explore/pru 52/52, no RTL change.
- R073 (work, B4): MDIO station on D1 from a program alone: 26 instructions, 2.5 MHz MDC, reads and writes judged by the bench PHY; read margin measured (PHY 21 clocks late passes, 22 fails); explore/pio 75/75, no RTL change.
- R072 (review): B4 continues (5 of 8 steps used); MDIO model (`bench/protocols/mdio.py`, 4 self-tests, 4 mutation checks); C24 -> L27, C23 -> L28; CAN receive stays a measurement, not a benchmark role; FUNDAMENTALS: where 32-word programs stop (counters on D1, words on D2).
- R071 (work, B4, measurement): CAN listen-only receiver on D1, 31 instructions, destuffing on the chip; hard sync only: 0.5 % rate tolerance (0.7 % fails). Not a held-out pass.
- R068-R070: CAN 2.0A transmit on D2 (32 of 32, stuffing on the chip), the end-of-CRC stuff bit exact on both, CAN receive counted on paper.

## Next up
1. **R081 review** (B4's budget is used up; PROTOCOL section 3): close B4 (its "done when" is met: CAN transmit,
   MDIO and I2S on both designs) or extend it; output-delay options for the 1-Wire, PS/2 and I2C devices (deferred
   from R078); C25; and a one-page D1/D2 evidence summary for the Converge choice (due 2027-01-01).
2. R084 is a review too (a multiple of 6); plan R082-R083 in R081.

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
  chip. Counts now: D1 10 chip-handled; D2 8 chip-handled + 2 host-assisted. How much a host-assisted pass should
  count in your choice is yours.
- **Program memory for the Converge design.** D2 filled all 32 instructions four times (NEC IR, PS/2, CAN, MDIO; each only after a structural fix, L18), and R080's I2S start fix does not fit it (about 33) and cannot fit SWD
  or JTAG chip-handled; D1's largest program is 29 (SWD). Each extra 24-bit word costs about 103 cmos2 cells on D1
  (R017), so 64 words would cost about 3.3k cells (roughly a third more area). Worth deciding with D1 vs D2.
- Gate-level tests of the explore designs (verification depth): `gds_explore -f gl_test=true` runs a design's whole
  suite at gate level (65 tests on D1, about 200 s at RTL, likely hours at gate level). Not triggered. A test-filter
  input on the workflow (for example `COCOTB_TEST_FILTER`) would let the loop run a short subset; the workflow is
  yours to change.
- A path filter on `gds.yaml` (`src/**`, `info.yaml`, `test/**`) would stop every push rebuilding the unchanged
  `src/` (up to 10 builds queued at once this week). Yours.
