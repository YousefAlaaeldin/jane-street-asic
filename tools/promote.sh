#!/usr/bin/env bash
# C0 (R110): build the tree D1's promotion produces, in a separate folder, and test it there.
# Run inside WSL from the repo root:   bash tools/promote.sh [out_dir] [--full]
#   out_dir  default /tmp/jsasic-promoted; it is deleted and rebuilt. Never the repo itself: the real promotion
#            (Converge, 2027-01-01) is a commit made from Windows, copying what this script shows.
#   --full   run D1's whole suite in the promoted test/ (R166: with loop/ptest.sh, about 6 minutes); default: the GL
#            subset (seconds).
# What promotion changes (loop/PROMOTION.md lists the same, with the reasons):
#   src/       D1's RTL (explore/pio/src/*.v) replaces D0's project.v and uart_tx.v; config.json stays.
#   test/      D1's test.py, pioasm.py and Makefile (PROJECT_SOURCES and PYTHONPATH for depth 1); tb.v is the same.
#   programs/  D1's example programs as text (R112: explore/pio/programs/*.pio), which test/ reads as ../programs.
#   formal/    D1's formal proofs (R115-R117), run by test_formal_proofs; test/requirements.txt gains yowasp-yosys.
#   docs/programming.md  how to write a program (R176), checked by test_programming_md_examples.
#   docs/verification.md  how it was verified (R177); docs/architecture.md  why it looks like this (R178).
#   docs/info.md  the datasheet, from explore/pio/docs/info.md (R113) without its draft note.
#   README.md  from explore/pio/docs/README.promoted.md (R172); step 4 checks every relative link and source file.
#   explore/d0 D0's RTL and tests move here, so its 3 tests keep running (GUARDRAILS rule 1: no test is deleted).
#   info.yaml  source_files and the pinout (host SPI on ui[0..2] / uo[0], engine pins on uio[0..7]).
# Prints the steps, the test summary and the local area, then "promote_ok=1" if everything passed.
set -euo pipefail
out="${1:-/tmp/jsasic-promoted}"
full="${2:-}"
case "$out" in /tmp/*) ;; *) echo "out_dir must be under /tmp (got $out)"; exit 2 ;; esac
[ -f loop/test.sh ] && [ -d explore/pio/src ] || { echo "run from the repo root"; exit 2; }

rm -rf "$out"
mkdir -p "$out"
tar --exclude=.git --exclude=sim_build --exclude=__pycache__ --exclude='*.fst' --exclude=results.xml \
    --exclude=.last_run.log --exclude=loop/.build --exclude=loop/.lock -cf - . | tar -xf - -C "$out"
cd "$out"

echo "1. D0 -> explore/d0"
mkdir -p explore/d0
mv src explore/d0/src
mv test explore/d0/test
mkdir src
mv explore/d0/src/config.json src/config.json
sed -i 's#^export PYTHONPATH := $(PWD)/..:$(PYTHONPATH)#export PYTHONPATH := $(PWD)/../../..:$(PYTHONPATH)#' explore/d0/test/Makefile
grep -q 'PWD)/../../..:' explore/d0/test/Makefile || { echo "D0 Makefile PYTHONPATH not rewritten"; exit 1; }

echo "2. D1 -> src/ and test/"
cp explore/pio/src/*.v src/
mkdir test
cp explore/pio/test/test.py explore/pio/test/pioasm.py explore/pio/test/tb.v explore/d0/test/requirements.txt test/
[ -f explore/d0/test/tb.gtkw ] && cp explore/d0/test/tb.gtkw test/
cp -r explore/pio/programs programs
cp -r explore/pio/formal formal
# R118: test_formal_proofs runs formal/run.sh, which needs yosys in CI too (the version the loop proves with)
echo "yowasp-yosys==0.71.0.0.post1285" >> test/requirements.txt
python3 - <<'PY'
import re
s = open("explore/pio/docs/info.md", encoding="utf-8").read()
s, n = re.subn(r"\n\(R113 draft for D1\..*?describes src/\.\)\n", "\n", s, flags=re.S)
assert n == 1, "draft note not found"
open("docs/info.md", "w", encoding="utf-8").write(s)
PY
cp explore/pio/docs/README.promoted.md README.md
cp explore/pio/docs/{architecture,programming,verification}.md docs/
sed -e 's#^export PYTHONPATH := $(PWD)/../../..:$(PWD):$(PYTHONPATH)#export PYTHONPATH := $(PWD)/..:$(PWD):$(PYTHONPATH)#' \
    -e 's#^\# D1 pio prototype tests.*#\# D1 (the PIO-style engine) tests. Run in WSL from the repo root:  bash loop/test.sh test#' \
    explore/pio/test/Makefile > test/Makefile
grep -q '^export PYTHONPATH := $(PWD)/..:$(PWD):' test/Makefile || { echo "test/Makefile PYTHONPATH not rewritten"; exit 1; }

echo "3. info.yaml"
python3 - <<'PY'
import re
s = open("info.yaml", encoding="utf-8").read()
srcs = sorted(f for f in __import__("os").listdir("src") if f.endswith(".v"))
s, n = re.subn(r'(  source_files:\n)(    - "[^"]+"\n)+', lambda m: m.group(1) + "".join(f'    - "{f}"\n' for f in srcs), s)
assert n == 1, "source_files block not found"
pins = {"ui[0]": "HOST_SCK", "ui[1]": "HOST_MOSI", "ui[2]": "HOST_CS_N", "uo[0]": "HOST_MISO"}
pins.update({f"ui[{k}]": "" for k in range(3, 8)})
pins.update({f"uo[{k}]": "" for k in range(1, 8)})
pins.update({f"uio[{k}]": f"ENGINE_PIN{k}" for k in range(8)})
for p, v in pins.items():
    s, n = re.subn(rf'^(  {re.escape(p)}:) ".*"$', rf'\1 "{v}"', s, flags=re.M)
    assert n == 1, p
open("info.yaml", "w", encoding="utf-8").write(s)
print("   source_files:", ", ".join(srcs))
PY
grep -q 'module tt_um_yousefalaaeldin_protoemu' src/project.v || { echo "top module missing in src/project.v"; exit 1; }

echo "4. documents and tests"
ok=1
# R172: what a judge follows must exist in this tree, and nothing may still describe D0 or the draft
python3 tools/check_docs.py || ok=0
if [ "$full" = "--full" ]; then
  bash loop/ptest.sh test 14 || ok=0
else
  source ~/.venvs/tt/bin/activate
  (cd test && make clean >/dev/null 2>&1; make GL_SUBSET=yes > .last_run.log 2>&1) || true
  python3 - <<'PY' || ok=0
import sys, xml.etree.ElementTree as ET
r = ET.parse("test/results.xml").getroot()
cases = list(r.iter("testcase"))
fail = sum(1 for c in cases if c.find("failure") is not None or c.find("error") is not None)
print(f"   GL subset in the promoted test/: tests_pass={len(cases) - fail} tests_total={len(cases)}")
sys.exit(1 if fail or not cases else 0)
PY
  # R112, R113: the program files and docs/info.md are found from the promoted test/ (../programs) and match the builders
  # R118: the formal proofs run from the promoted tree (formal/run.sh, src/)
  (cd test && make COCOTB_TESTCASE=test_asm_text,test_program_files,test_info_md_examples,test_programming_md_examples,test_formal_proofs > .last_run_text.log 2>&1) || true
  python3 - <<'PY' || ok=0
import sys, xml.etree.ElementTree as ET
r = ET.parse("test/results.xml").getroot()
cases = list(r.iter("testcase"))
fail = sum(1 for c in cases if c.find("failure") is not None or c.find("error") is not None)
print(f"   program text and formal tests in the promoted test/: tests_pass={len(cases) - fail} tests_total={len(cases)}")
sys.exit(1 if fail or len(cases) != 5 else 0)
PY
fi
bash loop/test.sh explore/d0/test | tail -1 || ok=0

echo "5. local area of the promoted src/"
bash loop/synth.sh src tt_um_yousefalaaeldin_protoemu || ok=0
echo "promote_ok=$ok  (tree: $out)"
[ "$ok" = 1 ]
