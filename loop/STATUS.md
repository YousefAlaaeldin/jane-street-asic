# Status

*Updated by run R092 on 2026-12-18. The loop rewrites this page every run.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Deadline 2027-01-18 23:59 AoE, 31 days left |
| Working on | **B6 receive with clock recovery** (R088-R093; D1 done; D2 from R091): a CAN receiver that resynchronises on edges and drives the ACK slot, on both frozen designs; it decides whether the Converge design needs a line-coding assist (D4). **R088:** D1 resynchronises in 20 words (+-4.5 % relative rate offset; CAN needs about 3.2 %) by moving destuffing to the host. **R089 (paper):** D1 can have two of destuff, resync and ACK, not all three: a full node needs a third counter (an assist) and about 40-45 words (the 64-word memory). **R091:** D2 resynchronises with the same scheme in 30 words, same 4.5 %. **R092 (paper):** beside it, destuffing needs about 50 words and the ACK about 43, a full node about 63: D2 needs the 64-word memory, D1 a third counter and 64 words. B6's "done when" is met. **B5 done (R087):** 1-Wire, PS/2 (both designs) and I2C (D1) pass every spec corner with no program change; margins measured (1-Wire 5 us, I2C 2.55 / 0.85 us over the slowest slave). |
| `src/` (the entry) | D0 fixed UART TX: 3/3 tests. CI (9c2ab6f = R087): 278 cells, 0.34 % of the 8x4 core, setup slack 11.4 ns, hold 0.15 ns, precheck 10/10, GL 3/3 |
| gds build time | 49-71 min for R047-R056 with up to 10 queued at once (every push rebuilds the unchanged `src/`) |
| Benchmark | UART TX/RX, SPI (modes 0-3), I2C; held-out 1-Wire, WS2812, NEC IR, PS/2 host, Manchester, SWD host, JTAG host, DMX512, CAN 2.0A transmit (R066), MDIO station (R072), I2S controller (R076); SWD/JTAG targets (R057) and the SPI slave (R060) take an output delay; self-tests 64/64 (R084: a PS/2 keyboard that polls late, an I2C slave whose data appears late); explore/pio 87/87, explore/pru 63/63; open-drain discipline enforced by the bench itself (R078) |
| Flexibility score | **D1: 11 held-out, all chip-handled** (CAN 2.0A transmit R067, MDIO station R073, I2S controller R077); **D2: 11 = 9 chip-handled + 2 host-assisted** (SWD, JTAG as bit engines; CAN R068 and MDIO R074, each 32 of 32 words; I2S R079, 25); zero RTL change since each freeze. Designed protocols from programs: D1 5 (UART TX, UART RX, SPI master and slave modes 0-3, I2C master), D2 4 (no I2C) |
| CI on `main` | green on every `test` and `docs` run this session; gds: every finished run through R087 passed (278 cells, slack 11.379 ns, precheck 10/10, GL 3/3; `src/` unchanged since R056); R088-R090 builds queued or running |

## Last runs
- R092 (work, B6, paper count): destuffing (about 50 words) or the ACK (about 43) beside D2's resync does not fit 32; a full node about 63. B6 done when met; R093 reviews.
- R091 (work, B6): D2 CAN receiver that resynchronises on every falling edge (30 words, R088's scheme, the host destuffs): exact on 8 frames; +-4.5 % passes, +-6 % fails (+5 % fails, -5 % passes). explore/pru 63/63.
- R090 (review): B6 continues on D2 (D1 done: resync measured, ACK written up with its assist); FUNDAMENTALS' CAN rows and Converge summary updated (D1 also needs a third counter and 64 words for a full CAN node; 1.58 % restated as 2 df); gds of R087 recorded.
- R089 (work, B6, paper count): a full CAN node does not fit D1: the ACK on R071's receiver with host-fed chunk lengths counts about 37 words with no resync; resync + destuff + ACK need a third counter. Written up in DIRECTIONS with the assist; B6 moves to D2 after the review.
- R088 (work, B6): D1 CAN receiver that resynchronises on every falling edge (20 words, CLKDIV 8; Y spent on the edge search, so the host destuffs): exact on 8 frames; +-4.5 % passes on a frame with six 10-bit edge gaps, +-5 % fails. Unit fix: CAN's 1.58 % is per node, the bench measures 2 df (about 3.2 % needed). explore/pio 87/87.
- R087 (review): B5 closed (done when met, 5 of 5 steps); B6 chosen and written; FUNDAMENTALS' PS/2 and I2C rows made exact (what R085 did not check); gds of R082 recorded.

## Next up
1. **R093 review**: close B6 (done when met at R092) and choose the last Explore-phase work (Explore ends
   2026-12-31), from FUNDAMENTALS' open questions; the Converge choice stays Yousef's.

## Needs you
- **The Converge choice, D1 or D2, by 2027-01-01** (GUARDRAILS rule 14: it is yours). Converge starts then: promote
  one design to `src/`, the assembler, example programs. The evidence is summarised on one page in
  `loop/FUNDAMENTALS.md`, "For the Converge choice" (R081), with the table above and the questions below;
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
- **A full CAN receiver (R089, R092).** Destuffing, resync and the ACK at once need, on D1, a third counter (a JMP condition is free) and about 40-45 words; on D2 about 63 words (it has the registers). Either way the 64-word memory; D1 also an assist. Both designs resynchronise alone in 32 (D1 20, D2 30 words, 4.5 %). Worth weighing with the program-memory question below.
- **Program memory for the Converge design.** D2 filled all 32 instructions four times (NEC IR, PS/2, CAN, MDIO; each only after a structural fix, L18), and R080's I2S start fix does not fit it (about 33) and cannot fit SWD
  or JTAG chip-handled; D1's largest program is 29 (SWD). Each extra 24-bit word costs about 103 cmos2 cells on D1
  (R017), so 64 words would cost about 3.3k cells (roughly a third more area). Worth deciding with D1 vs D2.
- Gate-level tests of the explore designs (verification depth): `gds_explore -f gl_test=true` runs a design's whole
  suite at gate level (65 tests on D1, about 200 s at RTL, likely hours at gate level). Not triggered. A test-filter
  input on the workflow (for example `COCOTB_TEST_FILTER`) would let the loop run a short subset; the workflow is
  yours to change.
- A path filter on `gds.yaml` (`src/**`, `info.yaml`, `test/**`) would stop every push rebuilding the unchanged
  `src/` (up to 10 builds queued at once this week). Yours.
