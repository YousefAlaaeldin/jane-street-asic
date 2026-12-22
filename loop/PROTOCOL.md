# Loop protocol

This is the procedure every scheduled run follows. `loop/GUARDRAILS.md` overrides it.
Review runs may change this file, but every change goes in the changelog at the bottom with its reason.

## The idea in one paragraph

Work in small, measured steps from fundamentals. Each architecture idea is a **direction** with a written hypothesis,
a run budget and exit criteria. Work on it steadily, measure every step against the same benchmark, and write down what
was learned. Every few runs, step back in a **review**: return to `FUNDAMENTALS.md`, distil the journal into
`LESSONS.md`, and decide on purpose whether to continue, revise or switch. A direction is never dropped in the middle
of a work run because it got hard; only a review can drop it, and only with evidence. When switching, carry the
lessons (and reusable code in `bench/` and `tools/`) into the next direction instead of starting from zero.

## Files

| File | Purpose | Who writes it |
|---|---|---|
| `GUARDRAILS.md` | Hard rules | Yousef only |
| `INBOX.md` | Yousef's notes, ideas and instructions to the loop | Yousef adds; the loop moves handled items to "Addressed" with its answer |
| `STATUS.md` | One-screen dashboard: phase, current direction, scores, last runs, questions | Loop, every run (rewrite, keep it short) |
| `JOURNAL.md` | One entry per run, newest at the top, never edited afterwards | Loop, every run |
| `LESSONS.md` | Short transferable principles, each with evidence (run ids) | Loop, in reviews (work runs may add a "candidate") |
| `FUNDAMENTALS.md` | First-principles analysis of what protocols need | Loop, in reviews |
| `DIRECTIONS.md` | Every direction: hypothesis, budget, exit criteria, status, outcome | Loop |
| `SCORE.csv` | One row per measurement, written with `loop/record.py` | Loop, every run that measures something |

## Every run, in order

A **run** is one scheduled session of up to 2 hours (GUARDRAILS rule 11). It is made of **steps**. Each step has its
own id (R006, R007, ...), its own run type, journal entry, commit and push, so everything below that says "run id" or
"work run" means one step. Section 1 happens once per session; sections 2 to 6 repeat for each step (see section 7).

### 1. Preflight (stop early if unsafe)
- `cd "/c/Users/youse/R projects/hardware/jane-street-asic"` in Git Bash.
- If `loop/.lock` exists and is less than 3 hours old, another run is active: exit without changes.
  Otherwise write the session start time into `loop/.lock` (it is gitignored); it is also the clock for the
  2-hour limit.
- `git status --porcelain`. Changes to files under `loop/` that Yousef made (INBOX.md especially) are his:
  commit them first as `Notes from Yousef` and never stash or discard them. Any other uncommitted change means a
  previous run died: run `git stash push -u -m "orphan from crashed run <date>"`, note it in this run's journal
  entry, and continue.
- `git pull --ff-only origin main`.
- Today's date decides the phase (GUARDRAILS rule 13). Next run id = last id in `JOURNAL.md` + 1 (R001, R002, ...).

### 2. Read the state
- `loop/INBOX.md` (all open items), `loop/STATUS.md`, the 3 newest `JOURNAL.md` entries, `loop/LESSONS.md`,
  the current direction in `loop/DIRECTIONS.md`.
- CI for the latest pushed commit: `gh run list --branch main --limit 8`. If the `gds` run finished since the last
  run, get its numbers with `python loop/ci_metrics.py <run-id>` and record them with `loop/record.py`.
- Real builds of explore designs: `gh run list --workflow gds_explore.yaml --limit 6`. Record finished ones the same
  way, with `--dir explore/<name>` and the commit the build used. When an explore design changes in a way that can
  move area or timing, or has never been built, trigger a build (GUARDRAILS rule 10b) so a later step has real slack
  to judge it by. Builds take about an hour: carry on with other steps meanwhile, never wait idle for one.

### 3. Pick the run type (first that applies)
1. **FIX**: CI on `main` is red, or `bash loop/test.sh test` fails. Fix it; nothing else.
2. **INBOX**: there are open items. Handle them (a large one may become the plan for the next runs).
3. **REVIEW**: any of these is true:
   - this run id is a multiple of 6;
   - the last 3 work runs on this direction produced no score gain and no new lesson ("stalled");
   - the direction used up its run budget;
   - a phase boundary was crossed since the last review.
4. **WORK**: the next step of the current direction (or of the benchmark, while it is being built).

### 4. Do the run

**WORK run**
- Write the hypothesis first: "If I do X, I expect metric Y to change by about Z, because ...".
- Do one focused step. Prefer the smallest change that tests the hypothesis.
- Verify: run the relevant tests in WSL (`bash loop/test.sh <dir>`; for a large suite `bash loop/ptest.sh <dir> 14`, the
  same tests in parallel; the gate for `src/` stays `loop/test.sh test`), and `bash loop/synth.sh <src> <top>` if RTL changed.
- If the step fails, that is still a result. Do not try to make it succeed at any cost: record what was learned and
  what to try next. Spend at most one more run on the same sub-problem before writing it up as "stuck" for the review.

**REVIEW run** (no new features)
- Reread `FUNDAMENTALS.md` and update it with what the evidence now says.
- Read every journal entry since the last review. Promote durable findings into `LESSONS.md`, merge duplicates,
  and delete lessons the evidence no longer supports. A lesson is something that would change a decision on
  another design, not a log line.
- Score the current direction against its exit criteria and decide, with reasons: **continue** (optionally
  revise the next steps), **revise** the hypothesis, **park** (keep the code, may return), or **switch**.
  When switching, choose the next direction from fundamentals plus lessons, write its hypothesis, budget and exit
  criteria in `DIRECTIONS.md` *before* starting it, and list which lessons and code it inherits.
- Check the time left against the phases. Update `STATUS.md`. Optionally improve this protocol (log it below).

**FIX run**: find the root cause, fix it, add a test that would have caught it if one is missing, and add a lesson
candidate.

### 5. Write it down (every run, even a failed or empty one)
- Add the journal entry at the top of `JOURNAL.md` using the template there.
- Record measurements: `python loop/record.py --run R0xx --dir <dir> --tests 3/3 --cells 153 ...`.
- Rewrite `STATUS.md` (keep it to one screen).
- Move handled INBOX items to "Addressed" with a one-line answer and the run id.
- Keep `docs/` in step with `src/` (architecture, instruction set, verification). The write-up is judged heavily.

### 6. Commit and push
- Before committing anything under `src/` or `test/`: `bash loop/test.sh test` must pass.
- `git add -A && git commit` with a message starting with the run id, e.g. `R014 pio: add WAIT pin instruction`,
  ending with the line `Co-Authored-By: Claude <noreply@anthropic.com>`.
- `git push origin main`. Each push runs the chip build on GitHub (about 50 minutes); a later step reads its results.

### 7. Next step or end the session
- Check the time against the start time in `loop/.lock`. If less than 1 hour 45 minutes has passed, go back to
  section 2 for the next step: reread INBOX.md (Yousef may have written meanwhile) and CI, then pick the run type
  again. A review is due whenever its rule says so, also in the middle of a session.
- End the session when the time is up, when no useful step is left, or when a guardrail says stop. Do not start a
  step you cannot finish, test and commit before the 2-hour mark.
- At the end: make sure STATUS.md describes the state after the last step, then delete `loop/.lock`.

## Scoring (what "better" means)

The judges weigh flexibility first. In order of importance:
1. **Held-out protocols** that work with only a new program (zero RTL change). This is the flexibility score.
2. **Designed protocols** that pass their benchmark tests (UART TX/RX, SPI, I2C first).
3. **Hardware cost and health**: area (local estimate per direction; real cells and utilisation from CI, for `src/`
   on every push and for `explore/` designs through `gds_explore`),
   timing slack at 60 MHz, precheck pass, gate-level test pass.
4. **Verification depth**: kinds of checking used (directed, random, formal, gate-level), and how much they cover.
5. **Clarity**: how easy the architecture and instruction set are to explain and program.

Never trade a higher item for a lower one without saying so in the journal.

## Changelog
- 2026-12-14: first version, written with Yousef before the first run.
- 2026-12-16 (Yousef): runs become 2-hour sessions of several steps (sections intro and 7, lock holds the start
  time). Runs R001-R005 each used only 3 to 8 minutes of their 45-minute budget. Step size and direction budgets are
  unchanged: a budget of N runs now means N steps.
- 2026-12-22 (R162 review): `loop/ptest.sh` named for large suites: proven in R157 (130/130, planted faults reported);
  D1's whole suite takes 9 minutes instead of 38, so a step that changes a shared harness can run all of it.
- 2026-12-22 (R180 review): documents under `explore/pio/docs/` are checked in the promoted tree by `tools/promote.sh`
  (`tools/check_docs.py`): run it in any step that changes a document, a program or the number of tests.
