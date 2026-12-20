# Status

*Updated by run R121 on 2026-12-21. The loop rewrites this page every run.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Deadline 2027-01-18 23:59 AoE, 28 days left |
| Working on | **D1 is the Converge design; D2 parked.** D1: 64 words (freeze `c09d6df`), real build meets 60 MHz (+3.63 ns, 15765 cells, 23.2 %, GL 14/14, R099). V1 done (R097-R101: GL subset, 2000 random programs, 3000 random host frames). **P1 done (R103-R108):** a full CAN receiver (destuff, resync, ACK) in 53 words with no RTL change, +3.5 / -4.5 % on the RTL; 64 words with fail-safe recovery (no host, a late host, stuff errors: one frame lost, no pull outside an ACK slot); limits: no CRC (no XOR), early ACK past +6 %. **R109:** the last word checks the CRC delimiter before the ACK (a form error after a 0 is refused). **C0 promotion readiness** from R110: `tools/promote.sh` builds and tests the promoted tree under `/tmp` (D0 kept in `explore/d0/`); checklist in `loop/PROMOTION.md`. **R111:** text assembler (`pioasm.assemble_text`, `tools/d1asm.py`): the 64-word CAN receiver as text equals the builder's words; disassemble/assemble exact on every builder program. **R112:** six example programs as `.pio` files in `explore/pio/programs/` (UART TX/RX, SPI any mode, I2C, WS2812, the CAN receiver), checked word for word against the builders; `promote.sh` copies them. **R113:** D1's datasheet draft `explore/pio/docs/info.md`, its UART listing and host frames checked by a test; `promote.sh` installs it. C0's four steps done. **R114 review: C0 done** (promotion rehearsed end to end); next direction **V2: formal checks of D1's RTL** with yosys's built-in SAT (R115-R118; feasibility probed). **R115:** first proof: FIFO bounds, pointers and status bits proven by induction on the unchanged RTL (`explore/pio/formal/run.sh`, ~1 s), 3 planted faults caught. **R116:** FIFO order and integrity proven (`order_props.sv`, a one-word scoreboard checked at the engine's input and the host's read), 3 more planted faults caught that R115's proof misses. **R117:** the engine proven alone with free inputs (`engine_props.sv`: fetch, FIFO handshakes, stall, stop, state changes only on execution); V2's done-when met. **R118:** `test_formal_proofs` runs the proofs with the suite (3.7 s) and after promotion; explore/pio 106/106. **R119:** the datasheet draft states the verification depth (directed, random, formal, gate level). **R120 review: V2 done** (3 property groups, 10 planted faults, proofs in the suite; L30); next **B8: held-out models on D1, one per review** (R120 wrote the first model: SENT receiver, pulse-length measuring; R121: SENT on D1, 12 words, host-assisted, RTL = model word for word). |
| `src/` (the entry) | D0 fixed UART TX: 3/3 tests. CI (9c2ab6f = R087): 278 cells, 0.34 % of the 8x4 core, setup slack 11.4 ns, hold 0.15 ns, precheck 10/10, GL 3/3 |
| gds build time | 49-71 min for R047-R056 with up to 10 queued at once (every push rebuilds the unchanged `src/`) |
| Benchmark | UART TX/RX, SPI (modes 0-3), I2C; held-out 1-Wire, WS2812, NEC IR, PS/2 host, Manchester, SWD host, JTAG host, DMX512, CAN 2.0A transmit (R066), MDIO station (R072), I2S controller (R076); SWD/JTAG targets (R057) and the SPI slave (R060) take an output delay; self-tests 68/68 (R120: the SENT model, 12th held-out; R084: a PS/2 keyboard that polls late, an I2C slave whose data appears late); explore/pio 106/106, explore/pru 64/64; open-drain discipline enforced by the bench itself (R078) |
| Flexibility score | **D1: 12 held-out = 11 chip-handled + 1 host-assisted** (CAN 2.0A transmit R067, MDIO station R073, I2S controller R077; SENT receiver R121, host-assisted: the chip timestamps edges, the host decodes); **D2: 11 = 9 chip-handled + 2 host-assisted** (SWD, JTAG as bit engines; CAN R068 and MDIO R074, each 32 of 32 words; I2S R079, 25); zero RTL change since each freeze. Designed protocols from programs: D1 5 (UART TX, UART RX, SPI master and slave modes 0-3, I2C master), D2 4 (no I2C) |
| CI on `main` | green on every `test` and `docs` run this session; gds: every finished run through R087 passed (278 cells, slack 11.379 ns, precheck 10/10, GL 3/3; `src/` unchanged since R056); every gds run through R098's follow-up green; R103's `test` and `docs` green (read with curl; `gh` logged out); gds_explore of D1 at `c09d6df` green with GL 14/14 (R099) |

## Last runs
- R121 (work, B8): SENT receiver on D1 as a 12-word edge timestamper (X counts every 3 clocks, pushed at each falling edge; the host decodes): RTL = model word for word, nominal and +-20 % sensors exact, bad CRC / 3 % drift / cut frame refused. Host-assisted (R054). Held-out D1 11 -> 12.
- R120 (review): V2 done (outcome in DIRECTIONS); L30 from C32+C33; datasheet verification claims corrected (gate level never fault-tested; "106 tests" mixed kinds); CI `test` installs `test/requirements.txt` (so yosys after promotion); new direction B8 (held-out models on D1, one per review); SENT model written (4 self-tests, 5 mutations, sourced). Self-tests 68/68.
- R119 (work, V2 spare): `explore/pio/docs/info.md` "How it is verified": directed 106 tests, random 2000 programs + 3000 host frames, formal 3 property groups (~4 s, with the tests), gate level 14/14; 17 planted faults (16 caught, 1 equivalent); promoted tree OK.
- R118 (work, V2): `test_formal_proofs` runs `formal/run.sh` from the repo root (3.7 s, fails without yosys); `run.sh` finds its design from its own path; `promote.sh` copies `formal/` and adds `yowasp-yosys` to the promoted requirements. explore/pio 106/106; promoted tree GL 14/14, text+formal 4/4; the test fails on a planted fault.
- R117 (work, V2): `explore/pio/formal/engine_props.sv` on `pio_engine` with every input free: 12 assertions proven at induction length 1 (~1.6 s); 4 planted faults and 4 false variants give counterexamples from reset at depth 2-3; finding: `instr` keeps the old word for a clock after a host write to the fetched address (header comment overstates; harmless, programs load while stopped).
- R116 (work, V2): `explore/pio/formal/order_props.sv`: every word leaves each FIFO unchanged and in order (induction, ~1 s); `run.sh` flattens, maps memories, keeps exposed wires, adds `--bmc N`; 3 new planted faults caught; bounded checks from reset cannot reach a FIFO push (~85 clocks deep; 100 steps exhaust WebAssembly memory), so reachability rests on simulation.

## Next up
1. **B8 (R122-R123):** SENT on D1: from-reset check (L25), the measuring error against the tick (how short a tick
   still decodes), a pause pulse; R123 spare. **R126 review:** fix the bench sensor's first-edge timing (it must
   start on a falling clock edge; a clock short otherwise) and add the second model.
2. Converge starts 2027-01-01: promote D1 to `src/`.

## Needs you
- **`gh` is logged out** (found 2026-12-19 after R100: `gh auth status` says the keyring token is invalid, HTTP 401). `git push` still works (its own credential helper), but reading CI and triggering gds_explore need `gh`. Please run `gh auth login -h github.com` in Git Bash. (Meanwhile the loop reads CI through the public API with curl; it cannot trigger gds_explore.)
- Nothing blocking. (Answered 2026-12-18: D1 is the Converge design; D2 parked; D1's program memory is 64 words, done in R098.)

## Questions for you
- **After promotion (R110, `loop/PROMOTION.md`):** GUARDRAILS rule 6's `<rtl dir>` becomes `src/` (checked with `git diff c09d6df:explore/pio/src HEAD:src`), and D0 moves to `explore/d0/` with its 3 tests. Fine as planned, or another layout?
- **Held-out models in work runs (rule 5).** New held-out models are the top score item, but since B0 ended a
  model can only be written in a review (one every 6 steps). Concretely (R120): only the R120 and R126 reviews fall
  before Converge, so **at most two more held-out models** at this pace (B8). Extend
  the B0-era exception for held-out models only (work runs may add a model, logged in `bench/CHANGELOG.md` with its
  self-tests and mutations), or keep review-only?
- **A full CAN receiver (R089, R092).** R103/R104: it fits in 53 of 64 words with no third counter and passes on the RTL (+3.5 / -4.5 %), so there is no RTL question. It ACKs without a CRC check (D1 has no XOR), so it is not a full CAN node.
- *(Answered by Yousef 2026-12-18: 64 words for D1, done in R098: +3380 local cells.)*
- A path filter on `gds.yaml` (`src/**`, `info.yaml`, `test/**`) would stop every push rebuilding the unchanged
  `src/` (up to 10 builds queued at once this week). Yours.
