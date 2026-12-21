# Status

*Updated by run R149 on 2026-12-21. The loop rewrites this page every run. History: DIRECTIONS.md and JOURNAL.md.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Converge 2027-01-01, deadline 2027-01-18 23:59 AoE (28 days left) |
| Design | **D1** (`explore/pio`, PIO-style engine) is the Converge design; D2 parked. 64-word program memory, ISA frozen at `c09d6df`. Real build (R099): +3.63 ns slack at 60 MHz, 15765 cells, 23.2 %, GL 14/14. Local: 12553 cells (12524 promoted) |
| Working on | **B9** (from R132): one held-out model per review until 12-31. Model 3: **Modbus RTU receiver** (frames end on silence): passed on D1 in R134, chip-handled, 29 words; baud margin -4..+3 % on the model, +-2 % on the RTL (R136); 19200 baud, from reset, 256-byte frame, `modbus_rx.pio` (R137): **model 3 complete**. Model 4 (R138): **HDLC on an NRZI line**: passed on D1 in R140, chip-handled, 39 words; senders -7..+6 % on the model, +-3 % on the RTL (R141); idle mark, a 256-octet frame, `hdlc_rx.pio`, and a fix: hunt delay 13 -> 14 (one opening flag after idle lost frames at 6 % slow) (R142): **closed in R144**. Model 5 (R144): **ISO 7816-3 T=0, the design as the reader** (concurrency: CLK must run while I/O is timed in its units; parity errors answered inside the character). B8 done: SENT passed host-assisted, Wiegand tried (out of reach on the frozen ISA) |
| Flexibility score | **D1: 14 held-out = 13 chip-handled + 1 host-assisted (SENT)**; Modbus RTU receiver passed in R134, HDLC/NRZI receiver in R140; tried and not passed: Wiegand (R127-R128). D2: 11 = 9 + 2. Designed protocols from programs: D1 5 (UART TX/RX, SPI master and slave modes 0-3, I2C master) |
| Tests | `src/` (D0) 3/3; explore/pru (D2, parked) 64/64 (R146); explore/pio **124/124** (R142); bench self-tests 87/87 (R144); promotion rehearsal with the whole suite `promote_ok=1`, 124/124 (R148); formal: 3 property groups in the suite |
| Programs as text | every held-out program and the designed examples: 21 `.pio` files checked word for word against the builders (R123-R142) |
| CI on `main` | **gds red for 8000566 (R148)**: stopped 2 min into Build GDS, `src/` unchanged, most likely a PDK download timeout (log unreadable without `gh`); R149 pushes the rebuild. `test` and `docs` green |

## Last runs
- R149 (fix): gds red on 8000566 after 2 min in Build GDS with `src/` unchanged; `src/` 3/3 locally; this push rebuilds.
- R148 (work): B9 list (b): `promote.sh --full`: D1's whole suite in the promoted tree 124/124, D0 3/3, `promote_ok=1`.
- R147 (work): B9 list (c): every held-out row in D1's README names its `.pio` listing (15 rows added).
- R146 (work): B9 list (d): parked D2 still passes, explore/pru 64/64 (10 min).
- R145 (work, paper): ISO 7816 reader on D1 chip-handled in about 60 of 64 words: CLK by side-set every instruction, so no WAIT and no stalling PULL/PUSH; the host keeps the FIFO ahead with script words; parity in the PC.
- R144 (review): HDLC closed (program changed after the pass, no RTL change, re-passed); model 5 = ISO 7816-3 T=0 reader by a primitive tally (concurrency); `iso7816.py`, 5 self-tests, 6 mutations caught, sources fetched; C38 -> L7; FUNDAMENTALS refreshed.
- R143 (work): datasheet draft gains "Known limits" (one pin-branch source, no division, no XOR, two counters, host port), each row a measured case; test count fixed (124).
- R142 (work): HDLC idle mark (7-40 1s) and a 256-octet frame (1310 words) = model; fault found and fixed: after idle, one opening flag from a 6 % slow sender read as an abort (hunt delay 13 -> 14); `hdlc_rx.pio`; 124/124.

## Next up
0. Read R149's gds run (rule 3: nothing else until green). Then R150 review (multiple of 6).
1. **B9 model 5:** R149 activation and ATR on D1 (side-set CLK at CLKDIV 8, model first). R150 review; then
   commands and both error directions, margins, the listing. B9's spare list (a)-(d) is done.
2. Converge starts 2027-01-01: promote D1 to `src/` (`tools/promote.sh`, `loop/PROMOTION.md`).

## Needs you
- **`gh` is logged out** (since 2026-12-19: keyring token invalid, HTTP 401). `git push` works; reading CI and
  triggering gds_explore need `gh`. Please run `gh auth login -h github.com` in Git Bash. Meanwhile the loop reads CI
  with curl and cannot trigger gds_explore or read a failed log (R149 had to infer a gds failure's cause).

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
