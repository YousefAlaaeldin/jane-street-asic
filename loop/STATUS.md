# Status

*Updated by run R130 on 2026-12-21. The loop rewrites this page every run.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Deadline 2027-01-18 23:59 AoE, 28 days left |
| Working on | **D1 is the Converge design; D2 parked.** D1: 64 words (freeze `c09d6df`), real build meets 60 MHz (+3.63 ns, 15765 cells, 23.2 %, GL 14/14, R099). V1 done (R097-R101: GL subset, 2000 random programs, 3000 random host frames). **P1 done (R103-R108):** a full CAN receiver (destuff, resync, ACK) in 53 words with no RTL change, +3.5 / -4.5 % on the RTL; 64 words with fail-safe recovery (no host, a late host, stuff errors: one frame lost, no pull outside an ACK slot); limits: no CRC (no XOR), early ACK past +6 %. **R109:** the last word checks the CRC delimiter before the ACK (a form error after a 0 is refused). **C0 promotion readiness** from R110: `tools/promote.sh` builds and tests the promoted tree under `/tmp` (D0 kept in `explore/d0/`); checklist in `loop/PROMOTION.md`. **R111:** text assembler (`pioasm.assemble_text`, `tools/d1asm.py`): the 64-word CAN receiver as text equals the builder's words; disassemble/assemble exact on every builder program. **R112:** six example programs as `.pio` files in `explore/pio/programs/` (UART TX/RX, SPI any mode, I2C, WS2812, the CAN receiver), checked word for word against the builders; `promote.sh` copies them. **R113:** D1's datasheet draft `explore/pio/docs/info.md`, its UART listing and host frames checked by a test; `promote.sh` installs it. C0's four steps done. **R114 review: C0 done** (promotion rehearsed end to end); next direction **V2: formal checks of D1's RTL** with yosys's built-in SAT (R115-R118; feasibility probed). **R115:** first proof: FIFO bounds, pointers and status bits proven by induction on the unchanged RTL (`explore/pio/formal/run.sh`, ~1 s), 3 planted faults caught. **R116:** FIFO order and integrity proven (`order_props.sv`, a one-word scoreboard checked at the engine's input and the host's read), 3 more planted faults caught that R115's proof misses. **R117:** the engine proven alone with free inputs (`engine_props.sv`: fetch, FIFO handshakes, stall, stop, state changes only on execution); V2's done-when met. **R118:** `test_formal_proofs` runs the proofs with the suite (3.7 s) and after promotion; explore/pio 106/106. **R119:** the datasheet draft states the verification depth (directed, random, formal, gate level). **R120 review: V2 done** (3 property groups, 10 planted faults, proofs in the suite; L30); next **B8: held-out models on D1, one per review** (R120 wrote the first model: SENT receiver, pulse-length measuring; R121: SENT on D1, 12 words, host-assisted, RTL = model word for word; R122: pause, from reset, shortest tick; R123-R125: held-out programs as `.pio` files: SENT, CAN TX, MDIO, I2S, 1-Wire, NEC, PS/2, DMX512, Manchester (R129), SWD, JTAG (R130): all 12 listed; **R126 review:** B8 continues; stalled after SENT stated (rule 5); `SentSensor.send(align=True)`; second model **Wiegand** (two lines, frame end by silence); **R127 (paper):** Wiegand is not chip-handled on the frozen ISA (one pin-branch source), tried, overflow: a second-pin JMP condition; **R128:** measured on the model: 18 words with that condition, garbage without). |
| `src/` (the entry) | D0 fixed UART TX: 3/3 tests. CI (9c2ab6f = R087): 278 cells, 0.34 % of the 8x4 core, setup slack 11.4 ns, hold 0.15 ns, precheck 10/10, GL 3/3 |
| gds build time | 49-71 min for R047-R056 with up to 10 queued at once (every push rebuilds the unchanged `src/`) |
| Benchmark | UART TX/RX, SPI (modes 0-3), I2C; held-out 1-Wire, WS2812, NEC IR, PS/2 host, Manchester, SWD host, JTAG host, DMX512, CAN 2.0A transmit (R066), MDIO station (R072), I2S controller (R076); SWD/JTAG targets (R057) and the SPI slave (R060) take an output delay; self-tests 73/73 (R126: the Wiegand model, 13th held-out, and the SENT align test; R120: the SENT model, 12th held-out; R084: a PS/2 keyboard that polls late, an I2C slave whose data appears late); explore/pio 111/111 (R130), explore/pru 64/64; open-drain discipline enforced by the bench itself (R078) |
| Flexibility score | **D1: 12 held-out = 11 chip-handled + 1 host-assisted** (CAN 2.0A transmit R067, MDIO station R073, I2S controller R077; SENT receiver R121, host-assisted: the chip timestamps edges, the host decodes); **D2: 11 = 9 chip-handled + 2 host-assisted** (SWD, JTAG as bit engines; CAN R068 and MDIO R074, each 32 of 32 words; I2S R079, 25); zero RTL change since each freeze. Designed protocols from programs: D1 5 (UART TX, UART RX, SPI master and slave modes 0-3, I2C master), D2 4 (no I2C) |
| CI on `main` | green on every `test` and `docs` run this session; gds: every finished run through R087 passed (278 cells, slack 11.379 ns, precheck 10/10, GL 3/3; `src/` unchanged since R056); every gds run through R098's follow-up green; R120-R122 `test`, `docs`, `gds` green (92d1b4e); R103's `test` and `docs` green (read with curl; `gh` logged out); gds_explore of D1 at `c09d6df` green with GL 14/14 (R099) |

## Last runs
- R130 (work, B8 spare): `programs/swd_host.pio` (29), `jtag_host.pio` (26) = their builders (8 cases): every held-out program has a checked listing; full explore/pio 111/111.
- R129 (work, B8 spare): `programs/manchester_rx.pio` (14), `manchester_tx.pio` (29), `manchester_tx_encoded.pio` (8) = their builders (7 cases); full explore/pio run at R128: 110/111, the one failure my own (a `.pio` file written mid-run), passing after.
- R128 (work, B8): the Wiegand overflow on the model only (`Pin2Engine` adds cond 6 = pin JMPCFG+1): an 18-word panel reads H10301 exactly at nominal and SIA-limit timing; on the frozen ISA it reads garbage. No RTL change.
- R127 (work, B8, paper): Wiegand on D1 is out of reach chip-handled: JMP tests one pin, WAIT blocks, nothing moves a second pin into X/Y/PC. Overflow: JMP cond 6 on pin JMPCFG+1, about 14-18 words. A 5-word sampler would work host-assisted but is not counted (asked below). Held-out stays 12.
- R126 (review): B8 judged (SENT passed; R123-R125 no score gain: stalled, because rule 5 keeps models in reviews); `SentSensor.send(align=True)` (opt-in, C34) with a self-test, D1 harness uses it; Wiegand model (4 self-tests, 5 mutations, sourced); self-tests 73/73.
- R125 (work, B8 spare): `programs/onewire.pio` (21), `nec_tx.pio` (22), `ps2_host.pio` (26), `dmx_tx.pio` (17) = their builders (8 cases); one planted fault per file caught.

## Next up
1. **R131:** rehearse the promotion again (`tools/promote.sh`: 19 program files, the new bench model).
   **R132 review:** B8 (two models tried: SENT passed host-assisted, Wiegand tried), C34/C35, the last Explore days.
2. Converge starts 2027-01-01: promote D1 to `src/`.

## Needs you
- **`gh` is logged out** (found 2026-12-19 after R100: `gh auth status` says the keyring token is invalid, HTTP 401). `git push` still works (its own credential helper), but reading CI and triggering gds_explore need `gh`. Please run `gh auth login -h github.com` in Git Bash. (Meanwhile the loop reads CI through the public API with curl; it cannot trigger gds_explore.)
- Nothing blocking. (Answered 2026-12-18: D1 is the Converge design; D2 parked; D1's program memory is 64 words, done in R098.)

## Questions for you
- **Wiegand (R127) and the frozen ISA.** D1 cannot tell which of two lines pulsed without blocking (one JMP pin;
  WAIT has no timeout), so Wiegand is not chip-handled. (a) A free-running sampler (`in pins, 2` every ~10 us, the
  host decodes everything) would pass it host-assisted in about 5 words, but it would pass any slow protocol the
  same way; I do not count it. Count it, or not? (b) For Converge: a JMP condition on a second pin (cond 6 = "pin
  JMPCFG + 1 is 1"; cond 6 and operand bit 9 are free, so every program keeps its encoding; roughly tens of cells)
  would make Wiegand chip-handled: measured on the reference model (R128, test only) at 18 words, exact at nominal
  and SIA-limit timing; but it is an RTL change and so a new freeze (rule 6: the 12
  held-outs would have to re-pass, as after the 64-word change). Worth it, or keep the ISA frozen?
- **After promotion (R110, `loop/PROMOTION.md`):** GUARDRAILS rule 6's `<rtl dir>` becomes `src/` (checked with `git diff c09d6df:explore/pio/src HEAD:src`), and D0 moves to `explore/d0/` with its 3 tests. Fine as planned, or another layout?
- **Held-out models in work runs (rule 5).** New held-out models are the top score item, but since B0 ended a
  model can only be written in a review (one every 6 steps). Concretely (R120): only the R120 and R126 reviews fall
  before Converge, so **at most two more held-out models** at this pace (B8). R126 adds evidence: after SENT passed (R121-R122),
  three work steps (R123-R125) could raise no score, since no new model could be written until this review. Extend
  the B0-era exception for held-out models only (work runs may add a model, logged in `bench/CHANGELOG.md` with its
  self-tests and mutations), or keep review-only?
- **A full CAN receiver (R089, R092).** R103/R104: it fits in 53 of 64 words with no third counter and passes on the RTL (+3.5 / -4.5 %), so there is no RTL question. It ACKs without a CRC check (D1 has no XOR), so it is not a full CAN node.
- *(Answered by Yousef 2026-12-18: 64 words for D1, done in R098: +3380 local cells.)*
- A path filter on `gds.yaml` (`src/**`, `info.yaml`, `test/**`) would stop every push rebuilding the unchanged
  `src/` (up to 10 builds queued at once this week). Yours.
