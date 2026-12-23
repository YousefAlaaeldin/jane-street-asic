#!/usr/bin/env python3
"""Mutation sweep of the RTL (R190): how many small faults would the tests notice?

Run in WSL from the repo root:   python tools/mutate.py <design_dir> [--workers N] [--seed S --sample K] [--tests NAMES] [--list]
<design_dir> holds src/ and test/ (explore/pio; "." after promotion). Every place in src/*.v where one of the operators
below applies gives one mutant: a copy of the RTL with that one change. The design itself is never touched: the mutants
are built in copies under /tmp. Each mutant runs the test STAGES in order until one fails; a mutant that hangs, or does
not compile, is reported as such. Survivors are printed with their line and must be explained one by one: either the
change makes no difference (equivalent) or a test is missing.

Operators: == and != swapped; & and |, && and || swapped; ~ and ! dropped; +1 and -1 swapped; << and >> swapped;
the arms of ?: swapped; a sized constant one higher (modulo its width). Reset values, declarations, localparams,
comments and the _unused line are left out, but for constants inside `if (!rst_n)` blocks, which are mutated too.
"""
import argparse
import os
import pathlib
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time
import xml.etree.ElementTree as ET

STAGES = [
    "test_idle_after_reset,test_square_wave_exact,test_side_set_values_and_dirs,test_set_window_wraps,test_wait_pin,"
    "test_loop_counts,test_status_and_fifo_full,test_stop_reload_restart,test_rx_fifo_full_stalls_and_reads,"
    "test_host_port_shortest_timing,test_window_count_codes,test_uart_tx_exact,"
    "test_reset_values_and_kept_program,test_miso_between_frames",
    "test_random_programs_differential,test_random_host_frames",
    "test_random_ignored_bits,test_read_empty_push_race,test_formal_proofs,test_flush_without_reset,test_host_library",
]
SKIP = re.compile(r"^\s*(//|\*|/\*|`|localparam|parameter|input|output|module|endmodule|function|endfunction|wire _unused)")


def mutants(text):
    """-> [(line number, description, new line)]"""
    out, comment = [], False
    for no, raw in enumerate(text.split("\n"), 1):
        if comment or raw.lstrip().startswith("/*"):
            comment = "*/" not in raw
            continue
        code = raw.split("//")[0]
        if SKIP.match(code) or not code.strip() or re.match(r"^\s*(reg|wire)\b[^=]*;", code):
            continue
        tail = raw[len(code):]
        # a range such as [7:0] or [AW-1:0] is not an expression to change
        ranges = [m.span() for m in re.finditer(r"\[[^\[\]]*:[^\[\]]*\]", code)]
        inside = lambda i: any(a <= i < b for a, b in ranges)

        def put(m, new, what):
            if not inside(m.start()):
                out.append((no, what, code[:m.start()] + new + code[m.end():] + tail))
        for m in re.finditer(r"==|!=", code):
            put(m, "!=" if m.group() == "==" else "==", f"{m.group()} swapped")
        for m in re.finditer(r"&&|\|\||(?<![&|])[&|](?![&|])", code):
            if code[:m.start()].rstrip().endswith(("=", "(")):
                continue      # a reduction operator
            put(m, m.group().translate(str.maketrans("&|", "|&")), f"{m.group()} swapped")
        for m in re.finditer(r"~|!(?!=)", code):
            put(m, "", f"{m.group()} dropped")
        for m in re.finditer(r"([+-])(?= 1'b1| \{)", code):
            put(m, "-" if m.group() == "+" else "+", f"{m.group()} swapped")
        for m in re.finditer(r"<<|>>", code):
            put(m, ">>" if m.group() == "<<" else "<<", f"{m.group()} swapped")
        for m in re.finditer(r"\? ([^?:]+) : ([^?:;]+)(?=[;)?]|$)", code):
            put(m, f"? {m.group(2).strip()} : {m.group(1).strip()}", "?: arms swapped")
        for m in re.finditer(r"(\d+)'([bdh])([0-9A-Fa-f_]+)", code):
            w, base = int(m.group(1)), {"b": 2, "d": 10, "h": 16}[m.group(2)]
            v = (int(m.group(3).replace("_", ""), base) + 1) % (1 << w)
            put(m, f"{w}'d{v}", f"{m.group()} -> {v}")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("design")
    ap.add_argument("--workers", type=int, default=14)
    ap.add_argument("--sample", type=int, default=0, help="only this many, chosen with --seed")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--only", default="", help="file:line,file:line,...: only these lines' mutants")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--tests", default="", help="name,name,...: one stage of these tests in place of STAGES")
    a = ap.parse_args()
    stages = [a.tests] if a.tests else STAGES
    root, design = pathlib.Path.cwd(), pathlib.PurePosixPath(a.design)
    todo = []
    for f in sorted((root / design / "src").glob("*.v")):
        todo += [(f.name, *m) for m in mutants(f.read_text(encoding="utf-8").replace("\r\n", "\n"))]
    if a.only:
        todo = [t for t in todo if f"{t[0]}:{t[1]}" in a.only.split(",")]
    if a.sample:
        import random
        todo = random.Random(a.seed).sample(todo, min(a.sample, len(todo)))
    if a.list:
        for f, no, what, line in todo:
            print(f"{f}:{no}: {what}: {line.strip()}")
        print(len(todo), "mutants")
        return 0

    base = pathlib.Path(tempfile.mkdtemp(prefix="mutate-", dir="/tmp"))
    skip = shutil.ignore_patterns(".git", "sim_build", "__pycache__", "*.fst", "results.xml", ".last_run.log", ".build", ".lock")
    shutil.copytree(root, base / "w0", ignore=skip, symlinks=True)
    (base / "w0" / ".github").mkdir(exist_ok=True)
    for i in range(1, a.workers):
        shutil.copytree(base / "w0", base / f"w{i}", symlinks=True)

    for i in range(a.workers):      # run.sh logs to a fixed name in /tmp: mutants proven side by side must not share it
        sh = base / f"w{i}" / design / "formal" / "run.sh"
        old = sh.read_text(encoding="utf-8")
        assert "/tmp/formal_" in old
        sh.write_text(old.replace("/tmp/formal_", f"{base}/w{i}/formal_"), encoding="utf-8")

    def run(d, tests):
        """-> 'pass', 'fail', 'hang' or 'build' (it does not compile)"""
        (d / "results.xml").unlink(missing_ok=True)
        shutil.rmtree(d / "sim_build", ignore_errors=True)
        env = {**os.environ, "PWD": str(d), "PIO_RANDOM_PROGRAMS": "40", "PIO_HOST_FRAMES": "300"}
        p = subprocess.Popen(["make", f"COCOTB_TESTCASE={tests}"], cwd=d, env=env, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, errors="replace", start_new_session=True)
        try:
            log, _ = p.communicate(timeout=240)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, 9)     # make's children too: this process group is ours alone
            p.communicate()
            return "hang"
        try:
            cases = [c for c in ET.parse(d / "results.xml").getroot().iter("testcase") if c.find("skipped") is None]
        except (OSError, ET.ParseError):
            return "build" if "error" in log.lower() and "cocotb.regression" not in log else "fail"
        ok = len(cases) == len(tests.split(",")) and all(c.find("failure") is None and c.find("error") is None for c in cases)
        return "pass" if ok else "fail"

    t0 = time.time()
    clean = base / "w0" / design / "test"
    assert all(run(clean, s) == "pass" for s in stages), "the unchanged design must pass every stage"
    print(f"{len(todo)} mutants; the unchanged design passes every stage in {time.time() - t0:.0f} s", flush=True)
    q, results = queue.Queue(), []
    for t in todo:
        q.put(t)

    def work(i):
        d = base / f"w{i}" / design
        while True:
            try:
                f, no, what, line = q.get_nowait()
            except queue.Empty:
                return
            p = d / "src" / f
            keep = p.read_text(encoding="utf-8")
            lines = keep.replace("\r\n", "\n").split("\n")
            lines[no - 1] = line
            p.write_text("\n".join(lines), encoding="utf-8")
            how = "survived"
            for k, s in enumerate(stages):
                r = run(d / "test", s)
                if r != "pass":
                    how = f"{r} in stage {k + 1}"
                    break
            p.write_text(keep, encoding="utf-8")
            results.append((f, no, what, line.strip(), how))
    ts = [threading.Thread(target=work, args=(i,)) for i in range(a.workers)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    shutil.rmtree(base)
    tally = {}
    for r in sorted(results):
        tally[r[4]] = tally.get(r[4], 0) + 1
        if r[4] == "survived" or r[4].startswith("build"):
            print(f"{r[4]}: {r[0]}:{r[1]}: {r[2]}: {r[3]}")
    print(", ".join(f"{k}: {v}" for k, v in sorted(tally.items())))
    n = len(results) - sum(v for k, v in tally.items() if k.startswith("build"))
    print(f"mutants={n} caught={n - tally.get('survived', 0)} survived={tally.get('survived', 0)} wall={time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
