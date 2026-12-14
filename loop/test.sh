#!/usr/bin/env bash
# Run a design's cocotb tests. Run inside WSL from the repo root:
#   bash loop/test.sh <test_dir>      e.g.  bash loop/test.sh test     or   bash loop/test.sh explore/pio/test
# Prints the cocotb summary, then one line:  tests_pass=<N> tests_total=<N>
# Exit code is non-zero if any test failed or the run broke.
set -uo pipefail
dir="$1"
source ~/.venvs/tt/bin/activate
cd "$dir" || exit 2
make clean >/dev/null 2>&1
make > .last_run.log 2>&1
grep -E '\*\* (test|TESTS=)' .last_run.log | sed 's/^ *//'
python - <<'PY'
import sys, xml.etree.ElementTree as ET
try:
    root = ET.parse("results.xml").getroot()
except Exception as e:
    print(f"tests_pass=0 tests_total=0  (no results.xml: {e}; see .last_run.log)")
    sys.exit(1)
cases = root.iter("testcase")
total = fail = 0
for c in cases:
    total += 1
    if c.find("failure") is not None or c.find("error") is not None:
        fail += 1
print(f"tests_pass={total - fail} tests_total={total}")
sys.exit(1 if fail or total == 0 else 0)
PY
