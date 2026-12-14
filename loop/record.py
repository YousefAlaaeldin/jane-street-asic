"""Append one measurement row to loop/SCORE.csv.

Example:
  python loop/record.py --run R005 --dir explore/pio --direction D1 --tests 7/7 --cells 2140 --ffs 610 \
      --designed 2 --heldout 0 --note "UART TX + SPI mode 0 from programs"
CI numbers for src/ (from loop/ci_metrics.py):
  python loop/record.py --run R006 --dir src --direction D0 --ci-cells 210 --util 1.3 --slack 9.8 \
      --precheck pass --gl pass --commit c8ad992
"""
import argparse
import csv
import datetime
import os
import subprocess

COLUMNS = [
    "run", "date", "commit", "direction", "dir", "tests_pass", "tests_total",
    "designed_protocols", "heldout_protocols", "local_cells", "local_ffs",
    "ci_cells", "ci_util_pct", "ci_slack_ns", "precheck", "gl_test", "note",
]

here = os.path.dirname(os.path.abspath(__file__))
path = os.path.join(here, "SCORE.csv")

p = argparse.ArgumentParser()
p.add_argument("--run", required=True)
p.add_argument("--dir", required=True)
p.add_argument("--direction", default="")
p.add_argument("--commit", default="")
p.add_argument("--tests", default="", help="pass/total, e.g. 7/7")
p.add_argument("--designed", default="")
p.add_argument("--heldout", default="")
p.add_argument("--cells", default="")
p.add_argument("--ffs", default="")
p.add_argument("--ci-cells", default="")
p.add_argument("--util", default="")
p.add_argument("--slack", default="")
p.add_argument("--precheck", default="")
p.add_argument("--gl", default="")
p.add_argument("--note", default="")
a = p.parse_args()

commit = a.commit or subprocess.run(
    ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=here
).stdout.strip()
tp, tt = (a.tests.split("/") + [""])[:2] if a.tests else ("", "")

row = dict(zip(COLUMNS, [
    a.run, datetime.date.today().isoformat(), commit, a.direction, a.dir, tp, tt,
    a.designed, a.heldout, a.cells, a.ffs, a.ci_cells, a.util, a.slack, a.precheck, a.gl, a.note,
]))
new = not os.path.exists(path)
with open(path, "a", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=COLUMNS)
    if new:
        w.writeheader()
    w.writerow(row)
print("recorded:", row)
