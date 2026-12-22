# Status

*Updated by run R155 on 2026-12-22 (session end). The loop rewrites this page every run. History: DIRECTIONS.md and JOURNAL.md.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Converge 2027-01-01, deadline 2027-01-18 23:59 AoE (27 days left) |
| Design | **D1** (`explore/pio`, PIO-style engine) is the Converge design; D2 parked. 64-word program memory, ISA frozen at `c09d6df`. Real build (R099): +3.63 ns slack at 60 MHz, 15765 cells, 23.2 %, GL 14/14. Local: 12553 cells (12524 promoted) |
| Working on | **B9** (from R132): one held-out model per review until 12-31. Model 3: **Modbus RTU receiver** (frames end on silence): passed on D1 in R134, chip-handled, 29 words; baud margin -4..+3 % on the model, +-2 % on the RTL (R136); 19200 baud, from reset, 256-byte frame, `modbus_rx.pio` (R137): **model 3 complete**. Model 4 (R138): **HDLC on an NRZI line**: passed on D1 in R140, chip-handled, 39 words; senders -7..+6 % on the model, +-3 % on the RTL (R141); idle mark, a 256-octet frame, `hdlc_rx.pio`, and a fix: hunt delay 13 -> 14 (one opening flag after idle lost frames at 6 % slow) (R142): **closed in R144**. Model 5 (R144): **ISO 7816-3 T=0, the design as the reader** (concurrency: CLK must run while I/O is timed in its units; parity errors answered inside the character): **passed in R152**, chip-handled, 59 words (R151 activation and ATR; R152 SEND and whole commands, errors both ways), RTL = model, no card violations; margins (R153): ATR delay 400-40000, CLKDIV 7-30, the host must answer within 3 etu (17856 clocks). B8 done: SENT passed host-assisted, Wiegand tried (out of reach on the frozen ISA) |
| Flexibility score | **D1: 15 held-out = 14 chip-handled + 1 host-assisted (SENT)**; Modbus RTU receiver passed in R134, HDLC/NRZI receiver in R140, ISO 7816-3 T=0 reader in R152; tried and not passed: Wiegand (R127-R128). D2: 11 = 9 + 2. Designed protocols from programs: D1 5 (UART TX/RX, SPI master and slave modes 0-3, I2C master) |
| Tests | `src/` (D0) 3/3; explore/pru (D2, parked) 64/64 (R146); explore/pio **130/130** (R153, 38 min, 6 ISO tests included); bench self-tests 87/87 (R144); promotion rehearsal with the whole suite `promote_ok=1`, 124/124 (R148); formal: 3 property groups in the suite |
| Programs as text | every held-out program and the designed examples: 22 `.pio` files checked word for word against the builders, the ISO reader against a frozen word list (R123-R154) |
| CI on `main` | `test`, `docs`, `gds` green through 84394c3 (R154) |

## Last runs
- R155 (work): datasheet draft: smart card reader, "One thread" limit; `loop/ptest.sh` parallel runner: bench 91/91 in 63 s, no result yet on explore/pio.
- R154 (work): `programs/iso7816_reader.pio`: the ISO tests load the file, checked against its 59 frozen words.
- R153 (work): ISO reader margins: ATR delay 400 / 40000, CLKDIV 7 and 30 clean (6, 31 flagged), stall points exactly PULL and PUSH, host latency clean to 17000 clocks, CLK stops at 24000; full suite 130/130.
- R152 (work): ISO 7816 reader **passed**: SEND in 10 words, a T=0 host (READ, UPDATE, unknown INS, errors both ways), RTL = model, no violations; held-out 14 -> 15. C41 candidate.
- R151 (work): ISO 7816 reader on D1: activation and ATR, 49 words, CLK by side-set (static 2-colouring check), parity in the PC with the error signal; model and RTL equal, no card violations, bad-parity T0 repeated. C40 candidate.
- R150 (review): model 5 continues (1 of 4 steps used); its program step now verifies with the new tests plus `test_program_files`, the full suite moves to the margins step; C39 candidate; FUNDAMENTALS item 11 gains R145's paper result.

## Next up
1. **R156 review:** apply `loop/drafts/R156-bench.patch` (see `R156-review.md` beside it): model 6, HDMI CEC with
   arbitration, and a late-answering card; close model 5; C39-C41; FUNDAMENTALS item 11. Then prove `loop/ptest.sh`
   on explore/pio against R153's 130/130.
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
