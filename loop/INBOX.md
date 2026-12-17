# Inbox: notes from Yousef to the loop

Add anything here: ideas, hunches, corrections, "stop doing X", "look at Y", questions. Plain sentences are fine.
The next run reads every open item before doing anything else, answers it in its journal entry, and moves it to
"Addressed" with a short reply.

To get an item into the very next run, add it, commit and push (or just save it here: the run reads this folder
directly from your PC).

## Open

(none)

## Addressed

- 2026-12-16, answering the STATUS question about real timing for explore designs: option (a) is done. There is now a
  manual workflow, `.github/workflows/gds_explore.yaml`, that builds any `explore/<name>` design with the real IHP
  flow (gds + precheck, optional gate-level test of that design's own tests, no Pages). You may trigger it yourself;
  the limits are in GUARDRAILS rule 10b. First builds of `explore/pio` and `explore/pru` were started when it was added. Use the real
  slack to settle D1's and D2's park rules, and put real timing in the D1 vs D2 table. The path filter for
  `gds.yaml` is not done yet; I'll decide that separately.
  *R045, partial (kept open until D1 is read): D2's build is recorded: it meets 60 MHz with +2.79 ns slack, 8835
  cells, 13.1 %, precheck pass, so D2 needs no timing change. D1's build (run 49819884046, attempt 2) is still
  running; the next step records it and settles D1's park rule.*
  *R046: done. D1 meets 60 MHz with +4.40 ns slack (10995 cells, 16.0 %, precheck 10/10), so its park rule does not
  fire; real timing for both designs is in the STATUS table and DIRECTIONS. The `gds.yaml` path filter stays your call.*

- 2026-12-15, answering the STATUS question about tile count: keep 8x4 as a deliberate budget. Every winner gets a
  full 8x4 slot anyway, so shrinking saves nothing. Spend the area on flexibility (more engines, bigger program
  memory, useful assists), but keep watching gds build time and routing risk as the design grows.
  *R005: understood. The tile question is closed, the R006 review rewrites lesson C5 to match, and STATUS now shows
  the gds build time (about 50 min at 278 cells) so growth in build time and routing risk is visible run to run.*
- 2026-12-15, GUARDRAILS rule 5 during B0: work runs may add to the benchmark while B0 is active.
  *R004: understood; R004's 1-Wire model is logged in `bench/CHANGELOG.md` under this exception, and the loop returns
  to review-only benchmark changes once B0 is marked done.*
