#!/usr/bin/env bash
# Run a design's whole cocotb suite in parallel (R155). Run inside WSL from the repo root:
#   bash loop/ptest.sh <test_dir> [workers] [name,name,...]     e.g.  bash loop/ptest.sh explore/pio/test
# Same tests, same checks as loop/test.sh, which stays the reference (and the gate for src/): every test runs in its
# own simulation, from reset, in a private copy of the tree under /tmp, so workers share nothing. The test list is
# read from the test modules, and a listed test with no result counts as failed: nothing can be skipped silently.
# Prints failures and the 5 slowest tests, then:  tests_pass=<N> tests_total=<N>   (exit code as loop/test.sh)
set -uo pipefail
dir="${1:?usage: ptest.sh <test_dir> [workers] [names]}"; workers="${2:-12}"; only="${3:-}"
[ -f loop/test.sh ] && [ -f "$dir/Makefile" ] || { echo "run from the repo root, with a test dir"; exit 2; }
source ~/.venvs/tt/bin/activate
exec python loop/ptest.py "$dir" "$workers" "$only"
