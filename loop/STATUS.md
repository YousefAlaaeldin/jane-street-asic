# Status

*Updated by run R116 on 2026-12-21. The loop rewrites this page every run.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Deadline 2027-01-18 23:59 AoE, 28 days left |
| Working on | **D1 is the Converge design; D2 parked.** D1: 64 words (freeze `c09d6df`), real build meets 60 MHz (+3.63 ns, 15765 cells, 23.2 %, GL 14/14, R099). V1 done (R097-R101: GL subset, 2000 random programs, 3000 random host frames). **P1 done (R103-R108):** a full CAN receiver (destuff, resync, ACK) in 53 words with no RTL change, +3.5 / -4.5 % on the RTL; 64 words with fail-safe recovery (no host, a late host, stuff errors: one frame lost, no pull outside an ACK slot); limits: no CRC (no XOR), early ACK past +6 %. **R109:** the last word checks the CRC delimiter before the ACK (a form error after a 0 is refused). **C0 promotion readiness** from R110: `tools/promote.sh` builds and tests the promoted tree under `/tmp` (D0 kept in `explore/d0/`); checklist in `loop/PROMOTION.md`. **R111:** text assembler (`pioasm.assemble_text`, `tools/d1asm.py`): the 64-word CAN receiver as text equals the builder's words; disassemble/assemble exact on every builder program. **R112:** six example programs as `.pio` files in `explore/pio/programs/` (UART TX/RX, SPI any mode, I2C, WS2812, the CAN receiver), checked word for word against the builders; `promote.sh` copies them. **R113:** D1's datasheet draft `explore/pio/docs/info.md`, its UART listing and host frames checked by a test; `promote.sh` installs it. C0's four steps done. **R114 review: C0 done** (promotion rehearsed end to end); next direction **V2: formal checks of D1's RTL** with yosys's built-in SAT (R115-R118; feasibility probed). **R115:** first proof: FIFO bounds, pointers and status bits proven by induction on the unchanged RTL (`explore/pio/formal/run.sh`, ~1 s), 3 planted faults caught. **R116:** FIFO order and integrity proven (`order_props.sv`, a one-word scoreboard checked at the engine's input and the host's read), 3 more planted faults caught that R115's proof misses. **R117:** the engine proven alone with free inputs (`engine_props.sv`: fetch, FIFO handshakes, stall, stop, state changes only on execution); V2's done-when met. **R118:** `test_formal_proofs` runs the proofs with the suite (3.7 s) and after promotion; explore/pio 106/106. |
| `src/` (the entry) | D0 fixed UART TX: 3/3 tests. CI (9c2ab6f = R087): 278 cells, 0.34 % of the 8x4 core, setup slack 11.4 ns, hold 0.15 ns, precheck 10/10, GL 3/3 |
| gds build time | 49-71 min for R047-R056 with up to 10 queued at once (every push rebuilds the unchanged `src/`) |
| Benchmark | UART TX/RX, SPI (modes 0-3), I2C; held-out 1-Wire, WS2812, NEC IR, PS/2 host, Manchester, SWD host, JTAG host, DMX512, CAN 2.0A transmit (R066), MDIO station (R072), I2S controller (R076); SWD/JTAG targets (R057) and the SPI slave (R060) take an output delay; self-tests 64/64 (R084: a PS/2 keyboard that polls late, an I2C slave whose data appears late); explore/pio 106/106, explore/pru 64/64; open-drain discipline enforced by the bench itself (R078) |
| Flexibility score | **D1: 11 held-out, all chip-handled** (CAN 2.0A transmit R067, MDIO station R073, I2S controller R077); **D2: 11 = 9 chip-handled + 2 host-assisted** (SWD, JTAG as bit engines; CAN R068 and MDIO R074, each 32 of 32 words; I2S R079, 25); zero RTL change since each freeze. Designed protocols from programs: D1 5 (UART TX, UART RX, SPI master and slave modes 0-3, I2C master), D2 4 (no I2C) |
| CI on `main` | green on every `test` and `docs` run this session; gds: every finished run through R087 passed (278 cells, slack 11.379 ns, precheck 10/10, GL 3/3; `src/` unchanged since R056); every gds run through R098's follow-up green; R103's `test` and `docs` green (read with curl; `gh` logged out); gds_explore of D1 at `c09d6df` green with GL 14/14 (R099) |

## Last runs
- R118 (work, V2): `test_formal_proofs` runs `formal/run.sh` from the repo root (3.7 s, fails without yosys); `run.sh` finds its design from its own path; `promote.sh` copies `formal/` and adds `yowasp-yosys` to the promoted requirements. explore/pio 106/106; promoted tree GL 14/14, text+formal 4/4; the test fails on a planted fault.
- R117 (work, V2): `explore/pio/formal/engine_props.sv` on `pio_engine` with every input free: 12 assertions proven at induction length 1 (~1.6 s); 4 planted faults and 4 false variants give counterexamples from reset at depth 2-3; finding: `instr` keeps the old word for a clock after a host write to the fetched address (header comment overstates; harmless, programs load while stopped).
- R116 (work, V2): `explore/pio/formal/order_props.sv`: every word leaves each FIFO unchanged and in order (induction, ~1 s); `run.sh` flattens, maps memories, keeps exposed wires, adds `--bmc N`; 3 new planted faults caught; bounded checks from reset cannot reach a FIFO push (~85 clocks deep; 100 steps exhaust WebAssembly memory), so reachability rests on simulation.
- R115 (work, V2): `explore/pio/formal/` (`run.sh`, `fifo_props.sv`): FIFO bounds, pointer/level agreement and status bits 0-6 proven by induction (length 1, ~1 s) with `yowasp-yosys` `sat`; planted faults: push while full, RX pop while empty, status swap, all caught.
- R114 (review): C0 done (4 of 4: dry run, text assembler, program files, datasheet draft, all rehearsed in the promoted tree); C29 stays a candidate; V2 (formal checks, induction with `yowasp-yosys` `sat`, probed OK) written before starting; no held-out model this review (the next comes in R120).
- R113 (work, C0): datasheet draft `explore/pio/docs/info.md` for D1 (pins, host commands, registers, ISA and text form, UART listing, protocol table, byte-exact How to test, external hardware); `test_info_md_examples` checks the listing and frames; `promote.sh` installs it (promoted text tests 3/3). explore/pio 105/105.

## Next up
1. **R119** (V2 spare): verification-depth summary for the write-up, or an early review; **R120 review**: close V2
   (all 4 steps done), judge candidates C30-C33, add a held-out model.
2. Converge starts 2027-01-01: promote D1 to `src/`.

## Needs you
- **`gh` is logged out** (found 2026-12-19 after R100: `gh auth status` says the keyring token is invalid, HTTP 401). `git push` still works (its own credential helper), but reading CI and triggering gds_explore need `gh`. Please run `gh auth login -h github.com` in Git Bash. (Meanwhile the loop reads CI through the public API with curl; it cannot trigger gds_explore.)
- Nothing blocking. (Answered 2026-12-18: D1 is the Converge design; D2 parked; D1's program memory is 64 words, done in R098.)

## Questions for you
- **After promotion (R110, `loop/PROMOTION.md`):** GUARDRAILS rule 6's `<rtl dir>` becomes `src/` (checked with `git diff c09d6df:explore/pio/src HEAD:src`), and D0 moves to `explore/d0/` with its 3 tests. Fine as planned, or another layout?
- **Held-out models in work runs (rule 5).** B4 adds new held-out models, the top score item, but since B0 ended a
  model can only be written in a review (one every 6 steps), which paces B4 at about one model per review. Extend
  the B0-era exception for held-out models only (work runs may add a model, logged in `bench/CHANGELOG.md` with its
  self-tests and mutations), or keep review-only?
- **A full CAN receiver (R089, R092).** R103/R104: it fits in 53 of 64 words with no third counter and passes on the RTL (+3.5 / -4.5 %), so there is no RTL question. It ACKs without a CRC check (D1 has no XOR), so it is not a full CAN node.
- *(Answered by Yousef 2026-12-18: 64 words for D1, done in R098: +3380 local cells.)*
- A path filter on `gds.yaml` (`src/**`, `info.yaml`, `test/**`) would stop every push rebuilding the unchanged
  `src/` (up to 10 builds queued at once this week). Yours.
