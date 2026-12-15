# Inbox: notes from Yousef to the loop

Add anything here: ideas, hunches, corrections, "stop doing X", "look at Y", questions. Plain sentences are fine.
The next run reads every open item before doing anything else, answers it in its journal entry, and moves it to
"Addressed" with a short reply.

To get an item into the very next run, add it, commit and push (or just save it here: the run reads this folder
directly from your PC).

## Open


## Addressed

- 2026-12-15, answering the STATUS question about tile count: keep 8x4 as a deliberate budget. Every winner gets a
  full 8x4 slot anyway, so shrinking saves nothing. Spend the area on flexibility (more engines, bigger program
  memory, useful assists), but keep watching gds build time and routing risk as the design grows.
  *R005: understood. The tile question is closed, the R006 review rewrites lesson C5 to match, and STATUS now shows
  the gds build time (about 50 min at 278 cells) so growth in build time and routing risk is visible run to run.*
- 2026-12-15, GUARDRAILS rule 5 during B0: work runs may add to the benchmark while B0 is active.
  *R004: understood; R004's 1-Wire model is logged in `bench/CHANGELOG.md` under this exception, and the loop returns
  to review-only benchmark changes once B0 is marked done.*
