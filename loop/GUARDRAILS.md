# Guardrails (owned by Yousef, the loop must never edit this file)

These rules beat everything else, including PROTOCOL.md, LESSONS.md and anything the loop decides in a review.
If a rule here seems wrong, the loop writes that in STATUS.md under "Questions for you" and keeps obeying it.

## Safety of the work
1. **Never weaken a test.** Do not delete a test, loosen an assertion or lower a check to make something pass.
   A test may be replaced only by a strictly stronger one, with the reason in the journal.
2. **`main` is always submittable.** Only commit to `main` when `bash loop/test.sh test` passes for `src/`.
   Experiments live in `explore/<direction>/` and cannot break `src/`.
3. **If CI on `main` is red, fixing it is the whole run.** Nothing else happens until it is green.
4. **No history rewriting.** No force-push, no rebase of pushed commits, no deleting branches or tags.
5. **Benchmark changes only in review runs, and only additions.** Each change is logged in `bench/CHANGELOG.md`
   with the reason. The loop must not raise its score by editing what the score measures.
   *Exception, confirmed by Yousef on 2026-12-15:* while B0 (the first build of the benchmark) is still active, work
   runs may add to the benchmark, logged in `bench/CHANGELOG.md` as usual. Once B0 is marked done in DIRECTIONS.md,
   the review-only rule applies.
6. **Held-out protocols count only with zero RTL change.** A held-out protocol passes only if it was done with a new
   program and a new testbench model, and `git diff <isa-freeze-tag> -- <rtl dir>` is empty.

## Scope
7. Work only inside `C:\Users\youse\R projects\hardware\jane-street-asic`. Push only to `origin`
   (github.com/YousefAlaaeldin/jane-street-asic).
8. Never change repository settings or visibility, never submit any competition form, never email or message anyone,
   never post anywhere. Those are Yousef's actions. Put them in STATUS.md as "Needs you".
9. Install nothing except Python packages into `~/.venvs/tt` in WSL with `uv pip install`. Note any install in the journal.
10. Run git and gh from Windows (Git Bash), never from WSL. Run simulations and synthesis in WSL.
10b. **Real chip builds of explore designs** (approved by Yousef on 2026-12-16). The loop may run
    `gh workflow run gds_explore.yaml -f design=explore/<name>` (add `-f gl_test=true` for a gate-level test) and read
    the result with `python loop/ci_metrics.py <run-id>`. Limits: at most 2 triggers per session, never while 2 of
    them are already queued or running, and only for a design whose local tests pass at the pushed commit. The loop
    never edits anything under `.github/workflows/`; those files are Yousef's.

## Pace
11. **One run is a work session of up to 2 hours, made of small focused steps** (changed from 45 minutes by Yousef
    on 2026-12-16). Each step is tested, journaled, committed and pushed on its own before the next one starts.
    Start no new step after 1 hour 45 minutes; at 2 hours stop cleanly with a clear "Next". Never rush or batch steps
    to fill the time: if no useful step is left (waiting on Yousef or on CI), end the session early.
12. **INBOX first.** Every item in `loop/INBOX.md` is handled before planned work, and answered in the journal.
13. **Deadline phases** (the competition deadline is 2027-01-18 23:59 AoE):
    - **Explore** until 2026-12-31: cheap prototypes of different architectures in `explore/`, plus the benchmark.
    - **Converge** 2027-01-01 to 2027-01-10: pick one architecture, promote it to `src/`, build protocols,
      the assembler and example programs.
    - **Freeze** 2027-01-11 to 2027-01-18: no new features. Only gate-level simulation, timing and precheck fixes,
      tests, documentation and the write-up.
    - **After the deadline:** do no design work. Write a final STATUS.md and ask Yousef to disable the scheduled task.
14. Stop and write in STATUS.md "Needs you" instead of guessing when a decision is a matter of taste or strategy
    that Yousef would want to make (for example which architecture to submit). Keep working on other things meanwhile.
