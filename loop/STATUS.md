# Status

*Updated by run R107 on 2026-12-20. The loop rewrites this page every run.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Deadline 2027-01-18 23:59 AoE, 29 days left |
| Working on | **D1 is the Converge design; D2 parked.** D1: 64 words (freeze `c09d6df`), real build meets 60 MHz (+3.63 ns, 15765 cells, 23.2 %, GL 14/14, R099). **R100:** random-program differential test (2000 programs, 0 mismatches). **R101:** random host-port frames against a port model (3000 frames, 0 mismatches) and a clock-by-clock PUSH/read race sweep; explore/pio 92/92. **R102 review:** V1 done; **P1** chosen: a full CAN receiver (destuff, resync, ACK) on D1 in the frozen ISA. **R103:** written in 53 of 64 words with no third counter (an unrolled poll chain replaces the timeout counter); on the model all 8 frames exact and ACKed at 0 and +-3.2 %. **R104:** on the RTL the same (bench `CanSender` on a shared open-drain bus): exact and ACKed from +3.5 % to -4.5 %, lost at +4 % / -5 %, matching the model point for point; P1 done-when met (no CRC check). **R105:** from reset with no host it waits and never drives; but a host later than the chunk-2 deadline (about 3000-3400 clocks at 125 kbit/s) puts the engine out of step: every later frame lost and ACK pulses outside the slot (a hazard on a real bus). **R106:** fixed for the late host in 57 words (START waits 7 recessive bits; the host stops and restarts instead of writing late): one late answer costs one frame, no pull outside a slot. **R107:** the error path fails safe in 64 words: both error exits push the word 1 and drain the host's words to the frame list's 0 (a restart does not clear the TX FIFO); 3 injected stuff errors among 8 frames at 0 and +-3.2 %: each costs only its own frame, no pull outside a slot; +5 % safe. Limit: at +6 % a misread frame with no stuff error is ACKed early (no CRC or form check). |
| `src/` (the entry) | D0 fixed UART TX: 3/3 tests. CI (9c2ab6f = R087): 278 cells, 0.34 % of the 8x4 core, setup slack 11.4 ns, hold 0.15 ns, precheck 10/10, GL 3/3 |
| gds build time | 49-71 min for R047-R056 with up to 10 queued at once (every push rebuilds the unchanged `src/`) |
| Benchmark | UART TX/RX, SPI (modes 0-3), I2C; held-out 1-Wire, WS2812, NEC IR, PS/2 host, Manchester, SWD host, JTAG host, DMX512, CAN 2.0A transmit (R066), MDIO station (R072), I2S controller (R076); SWD/JTAG targets (R057) and the SPI slave (R060) take an output delay; self-tests 64/64 (R084: a PS/2 keyboard that polls late, an I2C slave whose data appears late); explore/pio 101/101, explore/pru 64/64; open-drain discipline enforced by the bench itself (R078) |
| Flexibility score | **D1: 11 held-out, all chip-handled** (CAN 2.0A transmit R067, MDIO station R073, I2S controller R077); **D2: 11 = 9 chip-handled + 2 host-assisted** (SWD, JTAG as bit engines; CAN R068 and MDIO R074, each 32 of 32 words; I2S R079, 25); zero RTL change since each freeze. Designed protocols from programs: D1 5 (UART TX, UART RX, SPI master and slave modes 0-3, I2C master), D2 4 (no I2C) |
| CI on `main` | green on every `test` and `docs` run this session; gds: every finished run through R087 passed (278 cells, slack 11.379 ns, precheck 10/10, GL 3/3; `src/` unchanged since R056); every gds run through R098's follow-up green; R103's `test` and `docs` green (read with curl; `gh` logged out); gds_explore of D1 at `c09d6df` green with GL 14/14 (R099) |

## Last runs
- R107 (work, P1): error exits push an error word and drain stale TX words (64 words); injected stuff errors and +5 %: one frame lost each, no pull outside a slot; +6 %: 2 early ACKs (no CRC check). Candidate C28. explore/pio 101/101.
- R106 (work, P1): late host fails safe: 57-word variant (idle wait at START, ACK skips it) + host stop/restart; late by 2600-12000 clocks: one frame lost, 7 exact and ACKed, no pull outside a slot. Error path at +5 % still open. explore/pio 99/99.
- R105 (work, P1): no host from reset: waits at PULL, never drives. Host deadline: 3000 clocks late fine, 3400 lost; a late host desynchronises engine and host, every later frame lost, ACK pulses outside slots. Candidate C27. explore/pio 97/97.
- R104 (work, P1): the 53-word full CAN receiver on the RTL: 8 frames exact and ACKed at 0 and +-3.2 % (+3.5 / -4.5 % in a sweep, same as the model); 5 % slow lost; ACK planted out is caught. explore/pio 95/95.
- R103 (work, P1): full CAN receiver listing, 53 words, no RTL change; model: 8 frames exact and ACKed at 0, +-1.6 %, +-3.2 % (lost at +4 %); explore/pio 93/93.
- R102 (review): V1 closed (GL subset, random programs, random host frames; 6 of 7 planted faults caught, 1 equivalent); L7 widened; P1 chosen (full CAN receiver on D1, no RTL change unless a count shows none fits).

## Next up
1. **R108 review** (a multiple of 6): close P1; which CAN program is canonical (53, or 64 with idle wait and error
   drain); whether the one spare word (63 -> 0 wrap) buys a recessive-delimiter check before the ACK.
2. Converge starts 2027-01-01: promote D1 to `src/`.

## Needs you
- **`gh` is logged out** (found 2026-12-19 after R100: `gh auth status` says the keyring token is invalid, HTTP 401). `git push` still works (its own credential helper), but reading CI and triggering gds_explore need `gh`. Please run `gh auth login -h github.com` in Git Bash. (Meanwhile the loop reads CI through the public API with curl; it cannot trigger gds_explore.)
- Nothing blocking. (Answered 2026-12-18: D1 is the Converge design; D2 parked; D1's program memory is 64 words, done in R098.)

## Questions for you
- **Held-out models in work runs (rule 5).** B4 adds new held-out models, the top score item, but since B0 ended a
  model can only be written in a review (one every 6 steps), which paces B4 at about one model per review. Extend
  the B0-era exception for held-out models only (work runs may add a model, logged in `bench/CHANGELOG.md` with its
  self-tests and mutations), or keep review-only?
- **A full CAN receiver (R089, R092).** R103/R104: it fits in 53 of 64 words with no third counter and passes on the RTL (+3.5 / -4.5 %), so there is no RTL question. It ACKs without a CRC check (D1 has no XOR), so it is not a full CAN node.
- *(Answered by Yousef 2026-12-18: 64 words for D1, done in R098: +3380 local cells.)*
- A path filter on `gds.yaml` (`src/**`, `info.yaml`, `test/**`) would stop every push rebuilding the unchanged
  `src/` (up to 10 builds queued at once this week). Yours.
