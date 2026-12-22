"""The work of loop/ptest.sh: one simulation per test, `workers` at a time. See that file."""
import ast
import json
import os
import pathlib
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import xml.etree.ElementTree as ET

test_dir, workers, only = pathlib.PurePosixPath(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
root = pathlib.Path.cwd()


def listed_tests():
    """Every function decorated with cocotb.test in the Makefile's COCOTB_TEST_MODULES."""
    mk = (root / test_dir / "Makefile").read_text(encoding="utf-8")
    mods = re.search(r"^COCOTB_TEST_MODULES\s*=\s*(\S+)", mk, re.M).group(1).split(",")
    names = []
    for m in mods:
        tree = ast.parse((root / test_dir / f"{m}.py").read_text(encoding="utf-8"))
        for f in tree.body:
            if isinstance(f, ast.AsyncFunctionDef) and any("cocotb.test" in ast.unparse(d) for d in f.decorator_list):
                names.append(f.name)
    assert len(names) == len(set(names)), "a test name is used twice"
    return names


tests = listed_tests()
if only:
    want = only.split(",")
    assert set(want) <= set(tests), f"unknown: {set(want) - set(tests)}"
    tests = want
times_file = root / "loop" / ".build" / ("ptest_" + str(test_dir).replace("/", "_") + ".json")
times = json.loads(times_file.read_text()) if times_file.exists() else {}
todo = queue.Queue()
for t in sorted(tests, key=lambda t: -times.get(t, 1e9)):   # slowest first; unknown tests before all
    todo.put(t)

base = pathlib.Path(tempfile.mkdtemp(prefix="ptest-", dir="/tmp"))
skip = shutil.ignore_patterns(".git", "sim_build", "__pycache__", "*.fst", "results.xml", ".last_run.log", ".build", ".lock")
shutil.copytree(root, base / "w0", ignore=skip, symlinks=True)
for i in range(1, workers):
    shutil.copytree(base / "w0", base / f"w{i}", symlinks=True)
result, logs = {}, {}


def work(i):
    d = base / f"w{i}" / test_dir
    while True:
        try:
            name = todo.get_nowait()
        except queue.Empty:
            return
        (d / "results.xml").unlink(missing_ok=True)
        t0 = time.time()
        # PWD: the Makefiles build their paths from $(PWD); the caller's value would point at the original tree
        r = subprocess.run(["make", f"COCOTB_TESTCASE={name}"], cwd=d, env={**os.environ, "PWD": str(d)}, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True, errors="replace")
        ok = False
        try:
            cases = list(ET.parse(d / "results.xml").getroot().iter("testcase"))
            ran = [c for c in cases if c.find("skipped") is None]
            ok = len(ran) == 1 and ran[0].get("name") == name and \
                ran[0].find("failure") is None and ran[0].find("error") is None
        except (OSError, ET.ParseError):
            pass
        result[name] = (ok, time.time() - t0)
        if not ok:
            logs[name] = r.stdout


t0 = time.time()
threads = [threading.Thread(target=work, args=(i,)) for i in range(workers)]
for t in threads:
    t.start()
for t in threads:
    t.join()
shutil.rmtree(base)

bad = [t for t in tests if not result.get(t, (False, 0))[0]]
for t in bad:
    print(f"FAIL {t}\n" + "\n".join("   " + ln for ln in logs.get(t, "no result").splitlines()[-25:]))
for t, (_, s) in sorted(result.items(), key=lambda kv: -kv[1][1])[:5]:
    print(f"{s:7.1f} s  {t}")
times.update({t: round(s, 1) for t, (ok, s) in result.items() if ok})
times_file.parent.mkdir(exist_ok=True)
times_file.write_text(json.dumps(times, indent=1))
print(f"wall {time.time() - t0:.0f} s, {workers} workers")
print(f"tests_pass={len(tests) - len(bad)} tests_total={len(tests)}")
sys.exit(1 if bad or not tests else 0)
