# Status

*Updated by run R135 on 2026-12-21 (session ended past its limit after a PC stall). The loop rewrites this page every run. History: DIRECTIONS.md and JOURNAL.md.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Converge 2027-01-01, deadline 2027-01-18 23:59 AoE (28 days left) |
| Design | **D1** (`explore/pio`, PIO-style engine) is the Converge design; D2 parked. 64-word program memory, ISA frozen at `c09d6df`. Real build (R099): +3.63 ns slack at 60 MHz, 15765 cells, 23.2 %, GL 14/14. Local: 12553 cells (12524 promoted) |
| Working on | **B9** (from R132): one held-out model per review until 12-31. Model 3: **Modbus RTU receiver** (frames end on silence): passed on D1 in R134, chip-handled, 29 words. B8 done: SENT passed host-assisted, Wiegand tried (out of reach on the frozen ISA) |
| Flexibility score | **D1: 13 held-out = 12 chip-handled + 1 host-assisted (SENT)**; Modbus RTU receiver passed in R134; tried and not passed: Wiegand (R127-R128). D2: 11 = 9 + 2. Designed protocols from programs: D1 5 (UART TX/RX, SPI master and slave modes 0-3, I2C master) |
| Tests | `src/` (D0) 3/3; explore/pio 111/111 (R130; R134 added 2, both pass alone; the full run at R134 was cut off at 88/113 with no failure); bench self-tests 77/77 (R132); promotion rehearsal `promote_ok=1` (R131); formal: 3 property groups in the suite |
| Programs as text | all 12 held-out and the designed examples: 19 `.pio` files checked word for word against the builders (R123-R130) |
| CI on `main` | every finished `test`, `docs` and `gds` run green (read with curl: `gh` is logged out); gds runs queue up (every push rebuilds the unchanged `src/`) |

## Last runs
- R135 (work, partial, no code): model sweep: R134's Modbus program takes -2..+4 % (fast side thin); sample points 3 ticks earlier give -4..+3 %, boundaries unchanged; not committed (the PC stalled 05:42-07:32, session over its limit).
- R134 (work): Modbus RTU on D1, 29 words, chip-handled: RTL = model; boundaries at 1.50 / 3.50 characters; held-out 12 -> 13. A first version drifted (delay after the last sample), found on the model.
- R133 (work, paper): Modbus RTU on D1 is chip-handled on paper in about 22-24 words (UART loop + a two-stage silence timer on JMP PIN, end and late marker words).
- R132 (review): B8 closed (done when met; R123-R125 and R129-R131 raised no score, same cause twice); the "two models before Converge" premise corrected (11-16 steps a day); B9 written with every step defined; Modbus RTU model (4 self-tests, 5 mutations, sourced); self-tests 77/77.
- R131 (work): promotion rehearsed again: GL 14/14, text+formal 4/4 (19 `.pio` files), D0 3/3, `promote_ok=1`.
- R130 (work): `swd_host.pio`, `jtag_host.pio`: every held-out program listed; explore/pio 111/111.
- R128 (work): Wiegand's overflow on the model only: with a second-pin JMP condition an 18-word panel reads H10301 exactly; garbage on the frozen ISA.
- R127 (work, paper): Wiegand not chip-handled on the frozen ISA (one pin-branch source).

## Next up
1. **B9 model 3 (R136-R137):** redo R135: `early = 3` in `modbus_rx_program` (journal R135 has the exact change),
   +-2 % baud on the RTL, 19200 baud at CLKDIV 125, from reset, a 256-byte frame; a full explore/pio run (113 tests,
   last full pass 111/111 at R130); then the `.pio` listing. R138 review.
2. **R138 review:** model 4. Converge starts 2027-01-01: promote D1 to `src/` (`tools/promote.sh`, `loop/PROMOTION.md`).

## Needs you
- **`gh` is logged out** (since 2026-12-19: keyring token invalid, HTTP 401). `git push` works; reading CI and
  triggering gds_explore need `gh`. Please run `gh auth login -h github.com` in Git Bash. Meanwhile the loop reads CI
  with curl and cannot trigger gds_explore.

## Questions for you
- **Wiegand and the frozen ISA (R127-R128).** D1 cannot tell which of two lines pulsed without blocking. (a) A
  free-running sampler (`in pins, 2`, the host decodes everything) would pass it host-assisted in about 5 words, but
  would pass any slow protocol the same way; I do not count it. Count it, or not? (b) A JMP condition on a second pin
  (cond 6 = "pin JMPCFG + 1 is 1"; free encoding, every program unchanged; roughly tens of cells) makes Wiegand
  chip-handled: 18 words, exact on the reference model (test only). It is an RTL change, so a new freeze (rule 6:
  the 12 held-outs re-pass, as after the 64-word change). Add it at Converge, or keep the ISA frozen?
- **Held-out models in work runs (rule 5).** Corrected in R132: reviews are not scarce (11-16 steps a day, so many
  reviews before 12-31); the real cost is that once a model is passed or tried, the work steps before the next
  review cannot raise the score (seen twice: R123-R125, R129-R131). B9 now fills those steps with a fixed list.
  Allowing a work run to add a model (logged in `bench/CHANGELOG.md` with self-tests and mutations) would remove the
  wait. Extend the exception for held-out models, or keep review-only?
- **After promotion (`loop/PROMOTION.md`):** rule 6's `<rtl dir>` becomes `src/` (checked with
  `git diff c09d6df:explore/pio/src HEAD:src`), and D0 moves to `explore/d0/` with its 3 tests. Fine as planned?
- A path filter on `gds.yaml` (`src/**`, `info.yaml`, `test/**`) would stop every push rebuilding the unchanged
  `src/`. Yours.
