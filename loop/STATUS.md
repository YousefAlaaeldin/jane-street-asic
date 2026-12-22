# Status

*Updated by run R171 on 2026-12-22. The loop rewrites this page every run. History: DIRECTIONS.md and JOURNAL.md.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Converge 2027-01-01, deadline 2027-01-18 23:59 AoE (27 days left) |
| Design | **D1** (`explore/pio`, PIO-style engine) is the Converge design; D2 parked. 64-word program memory, ISA frozen at `c09d6df`. Real build (R099): +3.63 ns slack at 60 MHz, 15765 cells, 23.2 %, GL 14/14. Local: 12553 cells (12524 promoted) |
| Working on | **B9** (from R132): one held-out model per review until 12-31. Models 3 (Modbus RTU receiver, R134), 4 (HDLC on NRZI, R140) and 5 (ISO 7816-3 T=0 reader, R152, 59 words) are passed, chip-handled and closed. Model 6 (HDMI CEC initiator with bus arbitration) passed in R159, 43 words, closed. Model 7 (HD44780 display on a 4-bit parallel bus) passed in R163, 41 words, closed. **Model 8 (R168): 1-Wire with the design as the device** (answers resets, receives and sends bytes in the master's slots): passed in R169, chip-handled, 24 words; margins in R170 (clock +-5 %; the host must answer a byte within about 30 us). B8 done: SENT passed host-assisted, Wiegand tried (out of reach on the frozen ISA) |
| Flexibility score | **D1: 17 held-out protocols = 16 chip-handled + 1 host-assisted (SENT)**, plus the second role of two of them (Manchester transmit, 1-Wire device); Modbus RTU receiver passed in R134, HDLC/NRZI receiver in R140, ISO 7816-3 T=0 reader in R152, HDMI CEC initiator in R159, HD44780 display in R163; tried and not passed: Wiegand (R127-R128). D2: 11 = 9 + 2. Designed protocols from programs: D1 5 (UART TX/RX, SPI master and slave modes 0-3, I2C master) |
| Tests | `src/` (D0) 3/3; explore/pru (D2, parked) 64/64 (R146); explore/pio **151/151** (R171, 9 min with `loop/ptest.sh`); bench self-tests 99/99 (R168); promotion rehearsal with the whole suite `promote_ok=1`, 143/143 (R166); formal: 3 property groups in the suite |
| Programs as text | every held-out program and the designed examples: 25 `.pio` files checked word for word against the builders, the ISO reader, the CEC initiator, the display controller and the 1-Wire device against frozen word lists (R123-R171) |
| CI on `main` | `gds` green through 00a3d1a (R157); `test` and `docs` green on every later push that has finished; the later `gds` runs were still going at the session's end, none red |

## Last runs
- R171 (work): `programs/onewire_device.pio` checked against its 24 frozen words; the device's RTL test now runs the whole session; held-out count corrected 18 -> 17 (a protocol counts once); full suite 151/151.
- R170 (work): 1-Wire device margins: clock +-5 %, host answer within about 30 us, a reset in place of any slot, silent from reset.
- R169 (work): 1-Wire with the design as the device **passed** on D1: 24 words, chip-handled, fast, nominal and slow master; RTL at the real rate (counted as an 18th held-out; corrected in R171).
- R168 (review): model 7 closed; model 8 written (1-Wire with the design as the device, judged by a fast, nominal and slow master); self-tests 99/99.
- R167 (work): older transmitters with the partner's clock 1 % off: all pass; MDIO's H 12 sits exactly on 400 ns (use 13 with a fast clock); full suite 146/146.
- R166 (work): promotion rehearsal repeated: 143/143 in the promoted tree, D0 3/3, `promote_ok=1`; `promote.sh --full` now runs in 10 minutes.

## Next up
1. R172: read what a judge reads (README, datasheet draft, `info.yaml`) against the promoted tree. R173 spare: 1-Wire
   master's reset low 486 -> 512 us. R174 review: the next held-out model, or stop adding models for the write-up.
2. Converge starts 2027-01-01: promote D1 to `src/` (`tools/promote.sh`, `loop/PROMOTION.md`).

## Needs you
- **PC sleep:** the 2026-12-22 evening session (R156-R171) ran its full time without a pause, but it started 3 h 45 min
  after its schedule. If the PC may still sleep while plugged in, setting sleep to "Never" avoids lost sessions.
- **`gh` is logged out** (since 2026-12-19: keyring token invalid, HTTP 401). `git push` works; reading CI and
  triggering gds_explore need `gh`. Please run `gh auth login -h github.com` in Git Bash. Meanwhile the loop reads CI
  with curl and cannot trigger gds_explore, read a failed log or record gds metrics. R149-R150: a red gds could not be read, so
  this session spent about 70 minutes waiting on a rebuild to learn it was transient.

## Questions for you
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
  `git diff c09d6df:explore/pio/src HEAD:src`), and D0 moves to `explore/d0/` with its 3 tests. Fine as planned?
- A path filter on `gds.yaml` (`src/**`, `info.yaml`, `test/**`) would stop every push rebuilding the unchanged
  `src/`. Yours.
