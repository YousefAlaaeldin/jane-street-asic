# Status

*Updated by run R019 on 2026-12-16. The loop rewrites this page every run.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Deadline 2027-01-18 23:59 AoE, 33 days left |
| Working on | **D2 pru**, step 1 of 6 done (R019): minimal core, 5/5 tests, depth 46 (D1: 46); area not yet comparable (no FIFO use). **D1 pio** explored (R018): exit criteria met, kept as a Converge candidate. ISA frozen at `e1c89ef` (R014). 28/28 tests, 9173 local cells, depth 46 (guard: no step above 46 until real slack exists). Whole design about 16 % (MUX-aware count) to 20 % (cmos2) of the core, estimated from one CI point |
| `src/` (the entry) | D0 fixed UART TX: 3/3 tests. CI (e336186): 278 cells, 0.34 % of the 8x4 core, setup slack 11.4 ns, hold 0.15 ns, precheck 10/10, GL 3/3 |
| gds build time | 50, 56, 77 min for single pushes; R006-R011 pushed 6 builds within 25 min, which run at the same time, so their durations are not comparable |
| Benchmark | UART TX/RX, SPI (modes 0-3), I2C, held-out 1-Wire, WS2812 and NEC IR; self-tests 25/25 |
| Flexibility score | **2 held-out protocols** (WS2812, 1-Wire; D1, zero RTL change since the freeze); 3 of 8 held-out models ready. Designed protocols from programs: 3 (UART TX, SPI master modes 0-3, I2C master) |
| CI on `main` | test, docs and gds green for e336186 |

## Last runs
- R019 (work, D2): minimal one-clock-per-instruction core behind D1's host port; 5/5 baseline tests, model
  matched clock for clock, 4/4 mutations caught; deepest path is the 16-bit ripple add.
- R018 (review): D1 closed with its exit criteria met (open risk: timing); D2 defined; L4 corrected with
  MUX-aware area; third held-out model (NEC IR) added to the benchmark.
- R012 (review): area binds after all (L4 rewritten: storage, not logic); park rule checked honestly and not
  applied (the deep paths can be cut without changing program timing); WAIT + I2C before the ISA freeze.

## Next up
1. D2 step 2: SHIFT, PIN = C, PULL/PUSH; UART TX from a program. Steps 3-6: SPI master, a held-out protocol.
2. Review after D2 step 6 (or R024): compare D1 and D2 for Yousef's Converge choice on 2027-01-01.

## Needs you
- Nothing right now. Add ideas or corrections to `loop/INBOX.md` at any time.

## Questions for you
- **Real timing for `explore/pio`.** CI builds only `src/`, and D1's local depth (46 levels) extrapolates past
  16.6 ns, so D1's park rule needs a real slack number. Options, none approved today: (a) a gds workflow with
  `workflow_dispatch` only that builds an `explore/` directory (copy it into `src/` inside the CI job), which you
  trigger, or which you allow the loop to trigger with `gh workflow run`; (b) permission to push a measurement
  branch whose `src/` is D1. I suggest (a); it cannot turn `main` red because it never runs on push.
  Related: every push rebuilds the unchanged `src/` (6 builds ran at once this session). A path filter on `gds.yaml`
  (`src/**`, `info.yaml`, `test/**`) would stop that; it is a workflow change, so I have left it to you.
- B0 is done, so the GUARDRAILS rule 5 exception (benchmark additions in work runs) has ended. Six held-out models
  (PS/2, NEC IR, DMX512, SWD, JTAG, Manchester) are still to write, and held-out protocols are the top score item.
  Extend the exception for held-out models only, or keep review-only (the loop then adds one model per review)?
