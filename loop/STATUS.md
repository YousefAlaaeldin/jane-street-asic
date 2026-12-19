# Status

*Updated by run R102 on 2026-12-19. The loop rewrites this page every run.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Deadline 2027-01-18 23:59 AoE, 31 days left |
| Working on | **D1 is the Converge design; D2 parked.** D1: 64 words (freeze `c09d6df`), real build meets 60 MHz (+3.63 ns, 15765 cells, 23.2 %, GL 14/14, R099). **R100:** random-program differential test (2000 programs, 0 mismatches). **R101:** random host-port frames against a port model (3000 frames, 0 mismatches) and a clock-by-clock PUSH/read race sweep; explore/pio 92/92. **R102 review:** V1 done; **P1** chosen: a full CAN receiver (destuff, resync, ACK) on D1 in the frozen ISA, paper count first (R103). |
| `src/` (the entry) | D0 fixed UART TX: 3/3 tests. CI (9c2ab6f = R087): 278 cells, 0.34 % of the 8x4 core, setup slack 11.4 ns, hold 0.15 ns, precheck 10/10, GL 3/3 |
| gds build time | 49-71 min for R047-R056 with up to 10 queued at once (every push rebuilds the unchanged `src/`) |
| Benchmark | UART TX/RX, SPI (modes 0-3), I2C; held-out 1-Wire, WS2812, NEC IR, PS/2 host, Manchester, SWD host, JTAG host, DMX512, CAN 2.0A transmit (R066), MDIO station (R072), I2S controller (R076); SWD/JTAG targets (R057) and the SPI slave (R060) take an output delay; self-tests 64/64 (R084: a PS/2 keyboard that polls late, an I2C slave whose data appears late); explore/pio 92/92, explore/pru 64/64; open-drain discipline enforced by the bench itself (R078) |
| Flexibility score | **D1: 11 held-out, all chip-handled** (CAN 2.0A transmit R067, MDIO station R073, I2S controller R077); **D2: 11 = 9 chip-handled + 2 host-assisted** (SWD, JTAG as bit engines; CAN R068 and MDIO R074, each 32 of 32 words; I2S R079, 25); zero RTL change since each freeze. Designed protocols from programs: D1 5 (UART TX, UART RX, SPI master and slave modes 0-3, I2C master), D2 4 (no I2C) |
| CI on `main` | green on every `test` and `docs` run this session; gds: every finished run through R087 passed (278 cells, slack 11.379 ns, precheck 10/10, GL 3/3; `src/` unchanged since R056); every gds run through R098's follow-up green; R100's `test` and `docs` green (read with curl; `gh` logged out); gds_explore of D1 at `c09d6df` green with GL 14/14 (R099) |

## Last runs
- R102 (review): V1 closed (GL subset, random programs, random host frames; 6 of 7 planted faults caught, 1 equivalent); L7 widened; P1 chosen (full CAN receiver on D1, no RTL change unless a count shows none fits).
- R101 (work, V1): random host-port test (300 frames by default; 3000 with seed 1: 0 mismatches, coverage complete) and a read-empty/PUSH race sweep; 3 of 4 planted port faults caught, the fourth equivalent. explore/pio 92/92.
- R100 (work, V1): random-program differential test on D1 (40 per run; 2000 with seed 1: 0 mismatches; coverage gate; 3 planted faults all caught). explore/pio 90/90. The PC slept about 27 h mid-step, so it was committed 2026-12-19.
- R099 (work, V1): D1's 64-word build read: +3.63 ns setup, +0.112 ns hold, 15765 cells (23.2 %), precheck 10/10, GL 14/14 (the Makefile subset works on the real netlist). V1 now D1 only.
- R098 (INBOX): D1 chosen (Yousef); program memory 32 -> 64 words (JMP target bit 5 in the spare operand bit 8, so old programs keep their encoding); explore/pio 89/89; new freeze; gds_explore build with the GL subset started.
- R097 (work, V1): D1's gate-level subset (14 model-exact tests, set in `explore/pio/test/Makefile` only for GATES=yes; 14/14 at RTL in 8 s); its GL build waits for the 64-word RTL.

## Next up
1. **R103 (P1):** paper count (L18) of the full receiver, word by word against R071, R088 and R089's listings, with
   every path's timing: R089's ACK row (about 37) plus an unrolled edge search (two words per poll) in place of the
   timeout counter. Over 64 after structural fixes: write it up and ask about a third counter.
2. R104-R107: model first, then RTL (exact frames, rate sweep, ACK, margins and start-up); R108 review.
3. Converge starts 2027-01-01: promote D1 to `src/`.

## Needs you
- **`gh` is logged out** (found 2026-12-19 after R100: `gh auth status` says the keyring token is invalid, HTTP 401). `git push` still works (its own credential helper), but reading CI and triggering gds_explore need `gh`. Please run `gh auth login -h github.com` in Git Bash. (Meanwhile the loop reads CI through the public API with curl; it cannot trigger gds_explore.)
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
