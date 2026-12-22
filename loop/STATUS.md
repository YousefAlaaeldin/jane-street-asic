# Status

*Updated by run R195 on 2026-12-23. The loop rewrites this page every run. History: DIRECTIONS.md and JOURNAL.md.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Converge 2027-01-01, deadline 2027-01-18 23:59 AoE (26 days left) |
| Design | **D1** (`explore/pio`, PIO-style engine) is the Converge design; D2 parked. 64-word program memory, ISA frozen at `c09d6df`. Real build (R099): +3.63 ns slack at 60 MHz, 15765 cells, 23.2 %, GL 14/14. Local: 12553 cells (12524 promoted) |
| Working on | Nothing open: **T1** (the chip as an I2C target), **H1** (host library, register settings in every program file, switching without a reset) and **V3** (mutation sweep) have finished their lists. B9 (held-out models) stays paused |
| Flexibility score | **D1: 17 held-out protocols = 16 chip-handled + 1 host-assisted (SENT)**, plus the second role of two of them (Manchester transmit, 1-Wire device). Tried and not passed: Wiegand (R127-R128). D2: 11 = 9 + 2. Designed protocols from programs: D1 5 (UART TX/RX, SPI master and slave modes 0-3, I2C master), and I2C target (R193-R194; masters must support clock stretching) |
| Tests | `src/` (D0) 3/3; explore/pio **184/184** (R195, in the promoted tree, about 6 minutes with `loop/ptest.sh`); explore/pru (D2, parked) 64/64 (R184); bench self-tests 99/99 (R168); promotion rehearsal with the whole suite `promote_ok=1`, `docs_ok=1` (R195); formal: 3 property groups in the suite; mutation sweep 326 of 361 caught, 35 explained (R190) |
| Programs as text | 29 `.pio` files, each checked word for word against its builder or a frozen word list, with its register settings as a `.config` line |
| CI on `main` | `test`, `docs` and `gds` green on every run that has finished (newest `gds`: e6d2c86, R185); later `gds` runs still going, none red |

## Last runs
- R195 (work): the I2C target through the shipped host library, right after a UART program; 184/184; session ended.
- R194 (work): I2C target at 100 and 400 kHz, masters 30 % off, a late host; its text corrected (13 clocks per word; masters must support stretching); 183/183.
- R193 (work): the chip as an I2C target passes on the RTL in 24 words; the host compares the address while SCL is held.
- R192 (review): H1 and V3 closed, T1 (I2C target) opened; L7 and L25 extended.
- R191 (work): what each program takes from its start state, over all paths: 11 of 28 count on pin values of 0 (the library restores them), CAN's Y is harmless.
- R190 (work): mutation sweep of the RTL: 326 of 361 one-token faults caught, the other 35 make no difference on the pins; two tests added for 8 gaps; no design fault found. The suite run as CI will run it: 164/164 in 58 min.
- R189 (work): one chip switched SPI, UART, I2C, WS2812, UART after a single reset with only the library and the program files; pins must be released in between; 175/175.

## Next up
1. R196: a cold read of the host-library and I2C target texts by a fresh session. R198 review: close T1.
2. Converge starts 2027-01-01: promote D1 to `src/` (`tools/promote.sh`, `loop/PROMOTION.md`).

## Needs you
- **PC sleep:** the 2026-12-22 evening session (R156-R171) started 3 h 45 min after its schedule and the next one (R172-R184) 1 h 32 min after; neither paused. If the PC may still sleep while plugged in, setting sleep to "Never" avoids lost sessions.
- **`gh` is logged out** (since 2026-12-19: keyring token invalid, HTTP 401). `git push` works; reading CI and
  triggering gds_explore need `gh`. Please run `gh auth login -h github.com` in Git Bash. Meanwhile the loop reads CI
  with curl and cannot trigger gds_explore, read a failed log or record gds metrics. R149-R150: a red gds could not be read, so
  this session spent about 70 minutes waiting on a rebuild to learn it was transient.

## Questions for you
- **May the loop push a rehearsal branch?** It would hold the promoted tree, so that the real `test`, `docs` and `gds` workflows
  run on it before 2027-01-01 (they run on every push, so no `gh` is needed). Only pushes to `main` are approved, so it has not
  been done. The datasheet has never been through Tiny Tapeout's own docs build.
- **Comments in the frozen Verilog.** The headers still say "D1 pio prototype" and "See explore/pio/README.md". Correcting them
  changes no logic, but the freeze check (`git diff ... '*.v'`) would no longer print nothing. Leave them, or allow a comment-only
  change at promotion, shown by an identical netlist?
- **The README's "How it was made" section** (`explore/pio/docs/README.promoted.md`) says that most of the work was done by
  Claude in scheduled sessions, under your rules. It goes public at promotion. Is the wording what you want?
- **Does a second role count?** The loop's rule is that a protocol counts once (Manchester, both directions). R169 passed
  1-Wire with the design as the *device* and first counted it as an 18th; R171 took that back to 17. Keep it so?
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
  `git diff c09d6df:explore/pio/src HEAD:src -- '*.v'`), and D0 moves to `explore/d0/` with its 3 tests. Fine as planned?
- A path filter on `gds.yaml` (`src/**`, `info.yaml`, `test/**`) would stop every push rebuilding the unchanged
  `src/`. Yours.
