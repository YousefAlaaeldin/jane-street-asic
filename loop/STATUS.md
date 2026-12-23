# Status

*Updated by run R203 on 2026-12-23. The loop rewrites this page every run. History: DIRECTIONS.md and JOURNAL.md.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Converge 2027-01-01, deadline 2027-01-18 23:59 AoE (26 days left) |
| Design | **D1** (`explore/pio`, PIO-style engine) is the Converge design; D2 parked. 64-word program memory, ISA frozen at `c09d6df`. Real build (R099): +3.63 ns slack at 60 MHz, 15765 cells, 23.2 %, GL 14/14. Local: 12553 cells (12524 promoted) |
| Working on | Nothing open: **S1** (a self-test for the finished chip, through the host port alone: 23.6 ms, catches 311 of 326 faults) has finished its list. T1, H1 and V3 are closed. B9 (held-out models) stays paused |
| Flexibility score | **D1: 17 held-out protocols = 16 chip-handled + 1 host-assisted (SENT)**, plus the second role of two of them (Manchester transmit, 1-Wire device). Tried and not passed: Wiegand (R127-R128). D2: 11 = 9 + 2. Designed protocols from programs: D1 5 (UART TX/RX, SPI master and slave modes 0-3, I2C master), and I2C target (R193-R194; masters must support clock stretching) |
| Tests | `src/` (D0) 3/3; explore/pio **197/197** (R202, in the promoted tree, about 6 minutes with `loop/ptest.sh`); explore/pru (D2, parked) 64/64 (R184); bench self-tests 99/99 (R168); promotion rehearsal with the whole suite `promote_ok=1`, `docs_ok=1` (R202); formal: 3 property groups in the suite; mutation sweep 326 of 361 caught, 35 explained (R190); the chip's own self-test alone catches 311 of the 326 (R200) |
| Programs as text | 29 `.pio` files, each checked word for word against its builder or a frozen word list, with its register settings as a `.config` line |
| CI on `main` | `test`, `docs` and `gds` green through 81e8338 (R195); later runs still going |

## Last runs
- R203 (fix): R202's commit had emptied D1's test file by a failed copy; restored, no test lost.
- R202 (work): the self-test's timing part no longer passes blindly when the host rarely polls; 197/197.
- R201 (work): the self-test also checks how long every delay and divider bit lasts, by counting polls; 195/195.
- R200 (work): the self-test alone catches 311 of the 326 faults (95.4 %; 90.2 % before three programs written for the misses); documented; 193/193.
- R199 (work): a self-test for the finished chip through the host port alone passes on the RTL in 6.9 ms, at two host speeds, and reports every stuck or shorted pin; 193/193.
- R198 (review): T1 closed, S1 (self-test) opened; L33 new, L7 and L32 extended.
- R197 (work): cold read: a host for the I2C target written from the documents alone passes on the RTL first time; gaps in the texts filled; the library now recognises a dead chip; 186/186.
- R196 (work): every wait of the host library ends, also with a dead chip; three faults fixed; 185/185.

## Next up
1. R203: a cold read of the self-test's texts by a fresh reader. R204 review: close S1.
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
