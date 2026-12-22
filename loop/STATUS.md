# Status

*Updated by run R164 on 2026-12-22. The loop rewrites this page every run. History: DIRECTIONS.md and JOURNAL.md.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Converge 2027-01-01, deadline 2027-01-18 23:59 AoE (27 days left) |
| Design | **D1** (`explore/pio`, PIO-style engine) is the Converge design; D2 parked. 64-word program memory, ISA frozen at `c09d6df`. Real build (R099): +3.63 ns slack at 60 MHz, 15765 cells, 23.2 %, GL 14/14. Local: 12553 cells (12524 promoted) |
| Working on | **B9** (from R132): one held-out model per review until 12-31. Models 3 (Modbus RTU receiver, R134), 4 (HDLC on NRZI, R140) and 5 (ISO 7816-3 T=0 reader, R152, 59 words) are passed, chip-handled and closed. Model 6 (HDMI CEC initiator with bus arbitration) passed in R159, 43 words, closed. **Model 7 (R162): HD44780 character display on a 4-bit parallel bus, the design as the controller**: passed in R163, chip-handled, 41 words, RTL = model; margins in R164 (tightest: E cycle 63 clocks against 60). B8 done: SENT passed host-assisted, Wiegand tried (out of reach on the frozen ISA) |
| Flexibility score | **D1: 17 held-out = 16 chip-handled + 1 host-assisted (SENT)**; Modbus RTU receiver passed in R134, HDLC/NRZI receiver in R140, ISO 7816-3 T=0 reader in R152, HDMI CEC initiator in R159, HD44780 display in R163; tried and not passed: Wiegand (R127-R128). D2: 11 = 9 + 2. Designed protocols from programs: D1 5 (UART TX/RX, SPI master and slave modes 0-3, I2C master) |
| Tests | `src/` (D0) 3/3; explore/pru (D2, parked) 64/64 (R146); explore/pio **138/138** (R161, 9 min with `loop/ptest.sh`); bench self-tests 96/96 (R162); promotion rehearsal with the whole suite `promote_ok=1`, 124/124 (R148); formal: 3 property groups in the suite |
| Programs as text | every held-out program and the designed examples: 23 `.pio` files checked word for word against the builders, the ISO reader and the CEC initiator against frozen word lists (R123-R161) |
| CI on `main` | `test`, `docs`, `gds` green through e79ed2d (R155); later pushes: `test` and `docs` green, `gds` still running at R162 |

## Last runs
- R164 (work): LCD margins: every bus time asserted on the pins (tightest 5 %), read delay, slow and dead display, from reset; no change needed.
- R163 (work): HD44780 display controller on a 4-bit parallel bus **passed** on D1: 41 words, chip-handled, whole session, RTL = model; held-out 16 -> 17.
- R162 (review): model 6 closed; model 7 written (HD44780 display, 4-bit parallel bus, from the datasheet); C42 into L7; self-tests 96/96.
- R161 (work): `programs/cec_initiator.pio` checked against its 43 frozen words; datasheet rows; full suite 138/138.
- R160 (work): CEC margins: clock +-4 % (+-1 % for arbitration in the 4th bit), races, late host, 16 blocks; fault fixed: the free-time wait had no margin (5 -> 5.33 bits). C42 candidate.
- R159 (work): HDMI CEC initiator with arbitration **passed** on D1: 43 words, chip-handled, seven cases, RTL = model, 3 planted faults caught; held-out 15 -> 16.

## Next up
1. Model 7 (HD44780): R165 the listing and the datasheet. R168 review. Repeat `promote.sh --full` once before 01-01.
2. Converge starts 2027-01-01: promote D1 to `src/` (`tools/promote.sh`, `loop/PROMOTION.md`).

## Needs you
- **The PC sleeps during runs** (2026-12-22: four times; a 2-hour session lasted until 13:30 and lost its review step).
  Please set sleep to "Never" while plugged in, or schedule the runs for when the PC stays awake.
- **`gh` is logged out** (since 2026-12-19: keyring token invalid, HTTP 401). `git push` works; reading CI and
  triggering gds_explore need `gh`. Please run `gh auth login -h github.com` in Git Bash. Meanwhile the loop reads CI
  with curl and cannot trigger gds_explore, read a failed log or record gds metrics. R149-R150: a red gds could not be read, so
  this session spent about 70 minutes waiting on a rebuild to learn it was transient.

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
