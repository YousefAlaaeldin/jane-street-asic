"""Read the real chip numbers from a finished `gds` workflow run on GitHub.

Usage (from Git Bash, in the repo):
  python loop/ci_metrics.py                 # newest completed gds run on main
  python loop/ci_metrics.py 49382661749     # a given run id
  python loop/ci_metrics.py --from-dir DIR  # artifacts already downloaded into DIR (offline)

It downloads three artifacts with `gh run download` into a temporary folder:
  tt_submission           -> tt_submission/stats/metrics.csv, synthesis-stats.txt, commit_id.json
  precheck_reports        -> results.xml (one testcase per check, <failure> on a failed check)
  gatelevel_test_results  -> results.xml (cocotb JUnit of the gate-level test)
prints a summary, and prints the `loop/record.py` arguments for the CI columns.

Definitions (so numbers stay comparable between runs):
  cells       standard cells after place and route, without fill/tap cells (design__instance__count__stdcell);
              includes the buffers place and route adds (timing repair, hold, clock tree)
  synth_cells cells after synthesis, before place and route (last "cells" line of synthesis-stats.txt)
  util_pct    standard-cell area / core area, in percent (design__instance__utilization * 100)
  slack_ns    worst setup slack over all corners (timing__setup__ws); the clock period comes from src/config.json
  hold_ns     worst hold slack over all corners (timing__hold__ws)
"""
import argparse
import csv
import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

REPO = "YousefAlaaeldin/jane-street-asic"
ARTIFACTS = {
    "tt_submission": "sub",
    "precheck_reports": "pre",
    "gatelevel_test_results": "gl",
}


def gh(*args):
    r = subprocess.run(["gh", *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args)} failed: {r.stderr.strip()}")
    return r.stdout


def latest_gds_run():
    out = gh("run", "list", "-R", REPO, "--workflow", "gds", "--branch", "main", "--status", "completed",
             "--limit", "1", "--json", "databaseId")
    runs = json.loads(out)
    if not runs:
        raise RuntimeError("no completed gds run on main")
    return str(runs[0]["databaseId"])


def job_conclusions(run_id):
    out = gh("run", "view", run_id, "-R", REPO, "--json", "jobs,conclusion,headSha")
    d = json.loads(out)
    return d.get("conclusion"), d.get("headSha", "")[:7], {j["name"]: j["conclusion"] for j in d["jobs"]}


def download(run_id, dest):
    missing = []
    for name, sub in ARTIFACTS.items():
        try:
            gh("run", "download", run_id, "-R", REPO, "-n", name, "-D", os.path.join(dest, sub))
        except RuntimeError:
            missing.append(name)
    return missing


def find_one(root, pattern):
    hits = glob.glob(os.path.join(root, "**", pattern), recursive=True)
    return hits[0] if hits else None


def read_metrics(root):
    path = find_one(root, "metrics.csv")
    if not path:
        return {}
    with open(path, newline="", encoding="utf-8") as f:
        return {row[0]: row[1] for row in csv.reader(f) if len(row) >= 2}


def synth_cells(root):
    path = find_one(root, "synthesis-stats.txt")
    if not path:
        return None
    last = None
    with open(path, encoding="utf-8") as f:
        for line in f:
            m = re.match(r"\s*(\d+)\s+\S+\s+cells\s*$", line)
            if m:
                last = int(m.group(1))
    return last


def junit(path):
    """Return (passed, total, failed_names) from a JUnit XML file, or None if it is missing."""
    if not path or not os.path.exists(path):
        return None
    root = ET.parse(path).getroot()
    cases = root.iter("testcase")
    total, failed = 0, []
    for c in cases:
        total += 1
        if c.find("failure") is not None or c.find("error") is not None:
            failed.append(c.get("name"))
    return total - len(failed), total, failed


def num(metrics, key):
    v = metrics.get(key)
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def summarise(root):
    m = read_metrics(root)
    s = {
        "cells": int(num(m, "design__instance__count__stdcell")) if num(m, "design__instance__count__stdcell") is not None else None,
        "synth_cells": synth_cells(root),
        "ffs": int(num(m, "design__instance__count__class:sequential_cell") or 0) if m else None,
        "util_pct": round(num(m, "design__instance__utilization") * 100, 3) if num(m, "design__instance__utilization") is not None else None,
        "slack_ns": round(num(m, "timing__setup__ws"), 3) if num(m, "timing__setup__ws") is not None else None,
        "hold_ns": round(num(m, "timing__hold__ws"), 3) if num(m, "timing__hold__ws") is not None else None,
        "setup_vio": num(m, "timing__setup_vio__count"),
        "hold_vio": num(m, "timing__hold_vio__count"),
        "drc_errors": num(m, "magic__drc_error__count"),
        "lvs_errors": num(m, "design__lvs_error__count"),
        "antenna_nets": num(m, "antenna__violating__nets"),
    }
    commit = find_one(root, "commit_id.json")
    if commit:
        with open(commit, encoding="utf-8") as f:
            s["commit"] = json.load(f).get("commit", "")[:7]
    pre = junit(find_one(os.path.join(root, "pre"), "results.xml") if os.path.isdir(os.path.join(root, "pre")) else None)
    gl = junit(find_one(os.path.join(root, "gl"), "results.xml") if os.path.isdir(os.path.join(root, "gl")) else None)
    s["precheck"] = None if pre is None else ("pass" if not pre[2] and pre[1] else "fail")
    s["precheck_detail"] = pre
    s["gl"] = None if gl is None else ("pass" if not gl[2] and gl[1] else "fail")
    s["gl_detail"] = gl
    return s


def main():
    p = argparse.ArgumentParser()
    p.add_argument("run_id", nargs="?")
    p.add_argument("--from-dir", help="parse artifacts already downloaded here (subfolders sub/, pre/, gl/)")
    p.add_argument("--keep", action="store_true", help="keep the download folder and print its path")
    a = p.parse_args()

    conclusion, sha, jobs = None, "", {}
    if a.from_dir:
        root = a.from_dir
        missing = [n for n, sub in ARTIFACTS.items() if not os.path.isdir(os.path.join(root, sub))]
    else:
        run_id = a.run_id or latest_gds_run()
        conclusion, sha, jobs = job_conclusions(run_id)
        print(f"gds run {run_id} (commit {sha}): {conclusion}")
        for name, c in jobs.items():
            print(f"  job {name}: {c}")
        root = tempfile.mkdtemp(prefix="ci_metrics_")
        missing = download(run_id, root)
    if missing:
        print("missing artifacts:", ", ".join(missing))

    s = summarise(root)
    if not s.get("commit"):
        s["commit"] = sha
    print(f"commit        {s.get('commit')}")
    print(f"cells (P&R)   {s['cells']}   synth cells {s['synth_cells']}   flip-flops {s['ffs']}")
    print(f"utilisation   {s['util_pct']} %")
    print(f"setup slack   {s['slack_ns']} ns (worst corner)   hold slack {s['hold_ns']} ns")
    print(f"violations    setup {s['setup_vio']}  hold {s['hold_vio']}  DRC {s['drc_errors']}  "
          f"LVS {s['lvs_errors']}  antenna nets {s['antenna_nets']}")
    for key, label in (("precheck", "precheck"), ("gl", "GL test")):
        d = s[key + "_detail"]
        if d is None:
            # No artifact: fall back to the job conclusion, if we have one.
            job = {"precheck": "precheck", "gl": "gl_test"}[key]
            s[key] = {"success": "pass", "failure": "fail"}.get(jobs.get(job), None)
            print(f"{label:13} {s[key]} (from job conclusion, no artifact)")
        else:
            extra = f"  failed: {', '.join(d[2])}" if d[2] else ""
            print(f"{label:13} {s[key]} ({d[0]}/{d[1]}){extra}")

    args = []
    for flag, key in (("--ci-cells", "cells"), ("--util", "util_pct"), ("--slack", "slack_ns"),
                      ("--precheck", "precheck"), ("--gl", "gl"), ("--commit", "commit")):
        if s.get(key) not in (None, ""):
            args.append(f"{flag} {s[key]}")
    print("record.py args:", " ".join(args))
    if a.keep and not a.from_dir:
        print("artifacts kept in", root)
    bad = (s["precheck"] == "fail" or s["gl"] == "fail" or (s["setup_vio"] or 0) > 0 or (s["hold_vio"] or 0) > 0)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
