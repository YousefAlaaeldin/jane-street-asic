# Status

*Updated by run R014 on 2026-12-16. The loop rewrites this page every run.*

| | |
|---|---|
| Phase | **Explore** (until 2026-12-31). Deadline 2027-01-18 23:59 AoE, 33 days left |
| Working on | **D1 pio**, step 7 of 10 done (R014): clock divider + JMP on a pin; 24/24 tests, 9173 local cells, depth 46 (guard: no step above 46 until real slack exists). One engine is about 19-20 % of the core (estimate). ISA freeze next |
| `src/` (the entry) | D0 fixed UART TX: 3/3 tests. CI (e336186): 278 cells, 0.34 % of the 8x4 core, setup slack 11.4 ns, hold 0.15 ns, precheck 10/10, GL 3/3 |
| gds build time | 50, 56, 77 min for single pushes; R006-R011 pushed 6 builds within 25 min, which run at the same time, so their durations are not comparable |
| Benchmark | UART TX/RX, SPI (modes 0-3), I2C, held-out 1-Wire and WS2812; self-tests 22/22 |
| Flexibility score | 0 held-out protocols (2 of 8 held-out models ready). Designed protocols from programs: 3 (UART TX, SPI master modes 0-3, I2C master; D1) |
| CI on `main` | test, docs and gds green for e336186 |

## Last runs
- R014 (work, D1): 16-bit clock divider (UART TX 13 -> 9 instructions) and JMP on a pin (waits with timeouts);
  depth stays at 46.
- R013 (work, D1): WAIT + side-set while stalled; I2C master (23 instructions) passes the bench slave with
  stretching, repeated START and NACK; depth held at 46 by removing subtracts and stall from the pin path.
- R012 (review): area binds after all (L4 rewritten: storage, not logic); park rule checked honestly and not
  applied (the deep paths can be cut without changing program timing); WAIT + I2C before the ISA freeze.

## Next up
1. Freeze the D1 ISA (commit hash in DIRECTIONS), then D1 steps 8-9: WS2812 and 1-Wire from programs alone.
2. D1 step 10: shared program memory / second engine decision, with flip-flop counts.
3. If D1 ends on track, a short D2 comparison (about 6 steps) before Converge (2027-01-01).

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
