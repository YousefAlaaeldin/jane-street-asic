# Promoting D1 to `src/` (Converge, from 2027-01-01)

Written in R110 (direction C0). `tools/promote.sh` builds exactly this tree in a folder under `/tmp` and tests it
there; the real promotion is one commit made from Windows (Git Bash) that reproduces it. Nothing here may change
D1's RTL: held-out credit needs `explore/pio/src` (and, after promotion, `src/`) identical to the freeze `c09d6df`.

## Rehearse (any time, `src/` untouched)

```
wsl.exe -d Ubuntu -- bash -lc 'cd ~/jsasic && bash tools/promote.sh'          # GL subset, ~15 s
wsl.exe -d Ubuntu -- bash -lc 'cd ~/jsasic && bash tools/promote.sh /tmp/jsasic-full --full'   # whole suite, ~6 min (ptest.sh, R175)
```

It ends with `promote_ok=1` when D1's tests pass in the promoted `test/`, D0's 3 pass in `explore/d0/test`, and the
promoted `src/` synthesises.

## What changes, and why

| Path | Change | Why |
|---|---|---|
| `src/project.v`, `src/uart_tx.v` | move to `explore/d0/src/` | D0 stops being the entry; its RTL and tests are kept, not deleted (GUARDRAILS rule 1) |
| `test/` (D0's) | move to `explore/d0/test/`; its Makefile's `PYTHONPATH` becomes `$(PWD)/../../..` | the bench import from depth 3 |
| `src/config.json` | stays | the IHP flow settings (60 MHz, density) are not design-specific |
| `src/host_spi.v`, `src/pio_engine.v`, `src/project.v` | copied from `explore/pio/src/` | D1, byte for byte |
| `test/test.py`, `test/pioasm.py`, `test/tb.v`, `test/Makefile` | copied from `explore/pio/test/`; Makefile header and `PYTHONPATH` (`$(PWD)/..:$(PWD)`) for depth 1; `requirements.txt` kept | D1's suite; `tb.v` is identical to D0's |
| `programs/*.pio` | copied from `explore/pio/programs/` (R112) | D1's example programs as text; `test/test.py` reads them as `../programs` (`test_program_files` checks them against the builders) |
| `formal/` | copied from `explore/pio/formal/` (R115-R118); `test/requirements.txt` gains `yowasp-yosys==0.71.0.0.post1285` | `test_formal_proofs` runs `formal/run.sh` from the repo root, so CI's `make` in `test/` proves the properties too (a few seconds); without yosys the test fails rather than skips. CI's `test` job runs `pip install -r test/requirements.txt` (checked in `test.yaml`, R120), so it gets yosys with no workflow change |
| `info.yaml` | `source_files` = the three D1 files; pinout: `ui[0..2]` HOST_SCK, HOST_MOSI, HOST_CS_N, `uo[0]` HOST_MISO, `uio[0..7]` ENGINE_PIN0-7, the rest blank | the datasheet and the flow read these |
| `docs/info.md` | replaced by `explore/pio/docs/info.md` (R113 draft) without its draft note; `test_info_md_examples` checks its UART listing and frames | judged heavily; describes D0 today |
| `docs/programming.md` | copied from `explore/pio/docs/` (R176) | how to write a program, for a reader new to the chip; `test_programming_md_examples` runs what it shows |
| `docs/verification.md` | copied from `explore/pio/docs/` (R177) | the verification write-up the competition asks for |
| `docs/architecture.md` | copied from `explore/pio/docs/` (R178) | the architecture page the competition asks for |
| `README.md` | replaced by `explore/pio/docs/README.promoted.md` (R172); `tools/check_docs.py` then checks every link, the source list, the documented load frame and the test count | first thing a judge reads; the old one describes D0 and how to create the repo |

Not changed: `.github/workflows/` (Yousef's). `test.yaml` runs `make` in `test/`, so CI then runs D1's whole suite
(about 45 minutes at local speed, R166, against D0's seconds). The GL job in `gds.yaml` runs `test/` with `GATES=yes`, and D1's Makefile
then takes only `GL_TESTS` (14 tests, R097), as `gds_explore` already does.

## On the day (Git Bash, from the repo root)

1. Rehearse with `--full` at the commit being promoted; it must print `promote_ok=1`.
2. Move and copy as the table says (`git mv src/project.v src/uart_tx.v explore/d0/src/`, `git mv test explore/d0/test`,
   then copy D1's files), edit `info.yaml` and the two Makefiles as the script does.
3. Check before committing (WSL): `bash loop/test.sh test` (D1, all pass), `bash loop/test.sh explore/d0/test` (3/3),
   `bash loop/synth.sh src tt_um_yousefalaaeldin_protoemu`, and from Git Bash
   `git diff c09d6df:explore/pio/src HEAD:src -- '*.v'` after the commit (must be empty; without `'*.v'` it always lists
   `src/config.json`, R177: the held-out rule's RTL directory
   becomes `src/`).
4. Commit, push, and record the first gds of the promoted `src/` (cells, utilisation, slack, precheck, GL) with
   `loop/record.py --dir src`. The `gds_explore` build of the same RTL (R099: 15765 cells, 23.2 %, +3.63 ns, GL
   14/14) is what to expect.

## Open for Converge (not decided here)

- `tools/d1asm.py` reads `test/pioasm.py` once D1 is in `test/`, so it does not need `explore/pio/` (R172).
  `explore/pio/` then duplicates `src/` and `test/`. Keep it frozen as the reference the journal points at, or
  replace it with a pointer; its tests run only locally, so CI time is not affected either way.
- GUARDRAILS rule 6 names `<rtl dir>`; after promotion that is `src/`. Worth a line in STATUS for Yousef.

- The gate-level subset has no program with a two-way parallel bus. `test_lcd_bus_times` (1.4 s at RTL) is a candidate for
  `GL_TESTS`; try it in a `gds_explore` GL run first (needs `gh`), so promotion day brings no surprise.
- CI's `test` job runs the suite one test after another, in one simulation. Tried as CI does it (R190, the tree of R184): 164/164 in 58 minutes on a busy PC, so no test leaks into the next; `tb.fst`, which CI uploads, is 6.4 MB. The
  job has GitHub's default limit of 6 hours.

## Measured in the rehearsal (R110)

- GL subset in the promoted `test/`: 14/14; full suite 102/102 (1057 s); `explore/d0/test`: 3/3.
- R166 (2026-12-22, with the CEC and display programs): full suite 143/143 (607 s in parallel), D0 3/3, 12524 cells,
  `promote_ok=1`.
- Local area of the promoted `src/`: 12524 cells, 2207 flip-flops, against 12553 for the same files in
  `explore/pio/src`: generic-gate synthesis moves by about 0.2 % with the source path alone, so compare local counts
  only from the same folder (L3, L11).
