# Status

*Updated by run R098 on 2026-12-18. The loop rewrites this page every run.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Deadline 2027-01-18 23:59 AoE, 31 days left |
| Working on | **D1 is the Converge design (Yousef, 2026-12-18); D2 parked.** **R098:** D1's program memory is now 64 words (new ISA freeze `c09d6df`; every test and held-out program re-passes unchanged; local cells 9173 -> 12553). Next: its real build (gds_explore with the R097 GL subset), then V1 on D1 only, and the full CAN receiver on D1 (now in scope with 64 words). |
| `src/` (the entry) | D0 fixed UART TX: 3/3 tests. CI (9c2ab6f = R087): 278 cells, 0.34 % of the 8x4 core, setup slack 11.4 ns, hold 0.15 ns, precheck 10/10, GL 3/3 |
| gds build time | 49-71 min for R047-R056 with up to 10 queued at once (every push rebuilds the unchanged `src/`) |
| Benchmark | UART TX/RX, SPI (modes 0-3), I2C; held-out 1-Wire, WS2812, NEC IR, PS/2 host, Manchester, SWD host, JTAG host, DMX512, CAN 2.0A transmit (R066), MDIO station (R072), I2S controller (R076); SWD/JTAG targets (R057) and the SPI slave (R060) take an output delay; self-tests 64/64 (R084: a PS/2 keyboard that polls late, an I2C slave whose data appears late); explore/pio 88/88, explore/pru 64/64; open-drain discipline enforced by the bench itself (R078) |
| Flexibility score | **D1: 11 held-out, all chip-handled** (CAN 2.0A transmit R067, MDIO station R073, I2S controller R077); **D2: 11 = 9 chip-handled + 2 host-assisted** (SWD, JTAG as bit engines; CAN R068 and MDIO R074, each 32 of 32 words; I2S R079, 25); zero RTL change since each freeze. Designed protocols from programs: D1 5 (UART TX, UART RX, SPI master and slave modes 0-3, I2C master), D2 4 (no I2C) |
| CI on `main` | green on every `test` and `docs` run this session; gds: every finished run through R087 passed (278 cells, slack 11.379 ns, precheck 10/10, GL 3/3; `src/` unchanged since R056); R088-R090 builds queued or running |

## Last runs
- R098 (INBOX): D1 chosen (Yousef); program memory 32 -> 64 words (JMP target bit 5 in the spare operand bit 8, so old programs keep their encoding); explore/pio 89/89; new freeze; gds_explore build with the GL subset started.
- R097 (work, V1): D1's gate-level subset (14 model-exact tests, set in `explore/pio/test/Makefile` only for GATES=yes; 14/14 at RTL in 8 s); its GL build waits for the 64-word RTL.
- R096 (review): B7 closed with three caveats (USB = bit time only; D2's limit includes the bench host; D1's sustained host bound is arithmetic); L26 now covers receive; V1 verification depth chosen.
- R095 (work, B7): D2's R091 receiver at real rates: 3.2 % and exact down to 30 clocks per bit; from 20 the RX FIFO fills (host-bound); timing alone (one short frame) about 20. explore/pru 64/64.
- R094 (work, B7): D1's R088 receiver at CLKDIV 1: +-3.2 % down to 20 clocks per bit (CAN 1 Mbit/s = 60, USB LS = 40), lost at 16; exact rate down to 12; RX FIFO never full. explore/pio 88/88.
- R093 (review): B6 closed (done when met, 4 of 5 steps); B7 receive rate ceiling chosen and written; FUNDAMENTALS' open question updated.

## Next up
1. **Read the explore/pio build** started in R098 (gds_explore run 50164838288 at `c09d6df`; `python
   loop/ci_metrics.py 50164838288`): real cells, utilisation, setup and hold slack of the 64-word D1, and the GL subset
   (14 tests). Negative slack: stop and tell Yousef (his rule), do not trim the memory.
2. **V1 on D1 only:** the random-program differential test (RTL against the model). Then the full CAN receiver on
   D1 (destuff, resync and ACK; about 40-45 words, plus the third counter question: with 64 words, can a second
   copy of code replace the counter?).

## Needs you
- Nothing blocking. (Answered 2026-12-18: D1 is the Converge design; D2 parked; D1's program memory is 64 words, done in R098.)

## Questions for you
- **Held-out models in work runs (rule 5).** B4 adds new held-out models, the top score item, but since B0 ended a
  model can only be written in a review (one every 6 steps), which paces B4 at about one model per review. Extend
  the B0-era exception for held-out models only (work runs may add a model, logged in `bench/CHANGELOG.md` with its
  self-tests and mutations), or keep review-only?
- **Weighing host-assisted held-out passes (R054).** On SWD and JTAG, D2 passes only as a generic bit engine with
  the host making the protocol decisions (4-6 host round trips per transaction against D1's 1-2); D1 does both on the
  chip. Counts now: D1 10 chip-handled; D2 8 chip-handled + 2 host-assisted. How much a host-assisted pass should
  count in your choice is yours.
- **A full CAN receiver (R089, R092).** Now in scope on D1 with 64 words (Yousef). On paper it also needs a third counter on D1; the loop will first try to fit it without one (code copies, L18) and ask before proposing any RTL change.
- *(Answered by Yousef 2026-12-18: 64 words for D1, done in R098: +3380 local cells.)*
- Gate-level tests of the explore designs: V1 (from R097) tries a GL-only test subset set in each design's own test Makefile, which needs no workflow change; if the GL job overrides it, a test-filter input on `gds_explore.yaml` would be the fallback, and the workflow is yours.
- A path filter on `gds.yaml` (`src/**`, `info.yaml`, `test/**`) would stop every push rebuilding the unchanged
  `src/` (up to 10 builds queued at once this week). Yours.
