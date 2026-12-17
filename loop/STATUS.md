# Status

*Updated by run R097 on 2026-12-18. The loop rewrites this page every run.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Deadline 2027-01-18 23:59 AoE, 31 days left |
| Working on | **V1 verification depth** (from R097, budget 6): a gate-level test subset of each explore design, run on its real netlist through `gds_explore` (the subset set in the design's own test Makefile, no workflow change), and a random-program RTL-versus-model test on both. **R097:** D1's GL subset (14 tests, one per program class) is in its test Makefile; the GL build waits for the 64-word RTL (INBOX). **B7 done (R096):** program clock recovery reaches real CAN rates on both designs (D1 3.2 % down to 20 clocks per bit, D2 down to 30; CAN 1 Mbit/s is 60), so rate needs no assist; destuffing and the ACK beside resync still need 64 words (B6). |
| `src/` (the entry) | D0 fixed UART TX: 3/3 tests. CI (9c2ab6f = R087): 278 cells, 0.34 % of the 8x4 core, setup slack 11.4 ns, hold 0.15 ns, precheck 10/10, GL 3/3 |
| gds build time | 49-71 min for R047-R056 with up to 10 queued at once (every push rebuilds the unchanged `src/`) |
| Benchmark | UART TX/RX, SPI (modes 0-3), I2C; held-out 1-Wire, WS2812, NEC IR, PS/2 host, Manchester, SWD host, JTAG host, DMX512, CAN 2.0A transmit (R066), MDIO station (R072), I2S controller (R076); SWD/JTAG targets (R057) and the SPI slave (R060) take an output delay; self-tests 64/64 (R084: a PS/2 keyboard that polls late, an I2C slave whose data appears late); explore/pio 88/88, explore/pru 64/64; open-drain discipline enforced by the bench itself (R078) |
| Flexibility score | **D1: 11 held-out, all chip-handled** (CAN 2.0A transmit R067, MDIO station R073, I2S controller R077); **D2: 11 = 9 chip-handled + 2 host-assisted** (SWD, JTAG as bit engines; CAN R068 and MDIO R074, each 32 of 32 words; I2S R079, 25); zero RTL change since each freeze. Designed protocols from programs: D1 5 (UART TX, UART RX, SPI master and slave modes 0-3, I2C master), D2 4 (no I2C) |
| CI on `main` | green on every `test` and `docs` run this session; gds: every finished run through R087 passed (278 cells, slack 11.379 ns, precheck 10/10, GL 3/3; `src/` unchanged since R056); R088-R090 builds queued or running |

## Last runs
- R097 (work, V1): D1's gate-level subset (14 model-exact tests, set in `explore/pio/test/Makefile` only for GATES=yes; 14/14 at RTL in 8 s); its GL build waits for the 64-word RTL.
- R096 (review): B7 closed with three caveats (USB = bit time only; D2's limit includes the bench host; D1's sustained host bound is arithmetic); L26 now covers receive; V1 verification depth chosen.
- R095 (work, B7): D2's R091 receiver at real rates: 3.2 % and exact down to 30 clocks per bit; from 20 the RX FIFO fills (host-bound); timing alone (one short frame) about 20. explore/pru 64/64.
- R094 (work, B7): D1's R088 receiver at CLKDIV 1: +-3.2 % down to 20 clocks per bit (CAN 1 Mbit/s = 60, USB LS = 40), lost at 16; exact rate down to 12; RX FIFO never full. explore/pio 88/88.
- R093 (review): B6 closed (done when met, 4 of 5 steps); B7 receive rate ceiling chosen and written; FUNDAMENTALS' open question updated.
- R092 (work, B6, paper count): destuffing (about 50 words) or the ACK (about 43) beside D2's resync does not fit 32; a full node about 63. B6 done when met; R093 reviews.

## Next up
1. **R098 (INBOX): D1 is the Converge design (Yousef, 2026-12-18); its program memory grows to 64 words** as one
   step: every program-address field reaches 64, every test and held-out program passes unchanged, a new ISA freeze
   recorded, then one `gds_explore -f gl_test=true` build of explore/pio (real area and slack; the GL subset from
   R097). Negative slack: stop and tell Yousef. D2 is parked (tests kept passing, no new work).
2. Then the full CAN receiver on D1 (destuff, resync and ACK), now in scope.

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
- Gate-level tests of the explore designs: V1 (from R097) tries a GL-only test subset set in each design's own test Makefile, which needs no workflow change; if the GL job overrides it, a test-filter input on `gds_explore.yaml` would be the fallback, and the workflow is yours.
- A path filter on `gds.yaml` (`src/**`, `info.yaml`, `test/**`) would stop every push rebuilding the unchanged
  `src/` (up to 10 builds queued at once this week). Yours.
