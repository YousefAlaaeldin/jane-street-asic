# Status

*Updated by run R181 on 2026-12-22. The loop rewrites this page every run. History: DIRECTIONS.md and JOURNAL.md.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Converge 2027-01-01, deadline 2027-01-18 23:59 AoE (27 days left) |
| Design | **D1** (`explore/pio`, PIO-style engine) is the Converge design; D2 parked. 64-word program memory, ISA frozen at `c09d6df`. Real build (R099): +3.63 ns slack at 60 MHz, 15765 cells, 23.2 %, GL 14/14. Local: 12553 cells (12524 promoted) |
| Working on | **F1, full-duplex UART on one engine** (from the R180 review): passes on the RTL in 60 words, received rate +-2.5 %. W1, the write-up, is done (R175-R179): the documents a judge reads, drafted in `explore/pio/docs/` and installed by `tools/promote.sh`: README, datasheet, architecture, programming guide, verification. **B9** (held-out models) is paused after model 8: the primitives left are known limits of the frozen ISA |
| Flexibility score | **D1: 17 held-out protocols = 16 chip-handled + 1 host-assisted (SENT)**, plus the second role of two of them (Manchester transmit, 1-Wire device). Tried and not passed: Wiegand (R127-R128). D2: 11 = 9 + 2. Designed protocols from programs: D1 5 (UART TX/RX, SPI master and slave modes 0-3, I2C master) |
| Tests | `src/` (D0) 3/3; explore/pio **160/160** (R179; 162 since R181, the new two run with the affected ones; in the promoted tree; 331-394 s with `loop/ptest.sh`); explore/pru (D2, parked) 64/64 (R146); bench self-tests 99/99 (R168); promotion rehearsal with the whole suite `promote_ok=1`, `docs_ok=1` (R179); formal: 3 property groups in the suite |
| Programs as text | 28 `.pio` files, each checked word for word against its builder or a frozen word list |
| CI on `main` | `test` and `docs` green on every push that has finished; `gds` green on every run that has finished, newest d7a7d69 (R163), 16 still running, none red |

## Last runs
- R179 (work): cold read by a fresh reader: the reference model's pin-count codes fixed, SPI slave listings, documentation gaps closed; 160/160.
- R181 (work): full-duplex UART on one engine passes on the RTL: 60 words, no RTL change.
- R180 (review): W1 closed, F1 opened.
- R178 (work): `docs/architecture.md`: the blocks, the choices and what each cost, D1 against D2.
- R177 (work): `docs/verification.md`; the promotion checklist's freeze check could never have come out empty: fixed.
- R176 (work): `docs/programming.md`, a guide whose listing, frame and script are run by a test.
- R175 (work): the longest tests split per session: full suite 158/158 in 331 s (534 s before).
- R174 (review): B9 paused, W1 opened.
- R173 (work): 1-Wire master's reset times 486 -> 512 us: clock tolerance 1 % -> 5 %.
- R172 (work): README for the promoted tree, `tools/check_docs.py` in the rehearsal.

## Next up
1. R182, F1 step 2: margins (centre the sample points; glitch, late host, from reset). R183: the documents. R186 review.
2. Converge starts 2027-01-01: promote D1 to `src/` (`tools/promote.sh`, `loop/PROMOTION.md`).

## Needs you
- **PC sleep:** the 2026-12-22 evening session (R156-R171) ran its full time without a pause, but it started 3 h 45 min
  after its schedule. If the PC may still sleep while plugged in, setting sleep to "Never" avoids lost sessions.
- **`gh` is logged out** (since 2026-12-19: keyring token invalid, HTTP 401). `git push` works; reading CI and
  triggering gds_explore need `gh`. Please run `gh auth login -h github.com` in Git Bash. Meanwhile the loop reads CI
  with curl and cannot trigger gds_explore, read a failed log or record gds metrics. R149-R150: a red gds could not be read, so
  this session spent about 70 minutes waiting on a rebuild to learn it was transient.

## Questions for you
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
