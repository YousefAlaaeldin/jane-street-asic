#!/usr/bin/env python3
"""Check the documents a reader starts from (R172). Run from the root of the tree to check; tools/promote.sh runs it in
the promoted tree. Prints each problem, then docs_ok=1 or 0.

- every relative link in README.md and docs/*.md leads to a file or folder that exists, and so does every link into this
  repository on GitHub; docs/info.md has no relative links, since Tiny Tapeout shows it on its own site (R185);
- every `path/file.ext` named in backticks in those files exists;
- every source file info.yaml lists exists in src/, and every src/*.v is listed;
- the UART frame the documented assembler command prints is the one shown in docs/info.md;
- the numbers of tests docs/info.md and docs/verification.md state are those in test/test.py and bench/selftest/;
- no wording left over from D0 or from the drafts.
"""
import os
import re
import subprocess
import sys

DOCS = ("README.md", *sorted("docs/" + f for f in os.listdir("docs") if f.endswith(".md")))
REPO = "https://github.com/YousefAlaaeldin/jane-street-asic/blob/main/"
STALE = ("milestone", "uart_tx.v", "explore/pio", "draft", "README.promoted")

bad = []
read = lambda p: open(p, encoding="utf-8").read()
for doc in DOCS:
    text = re.sub(r"<!--.*?-->", "", read(doc), flags=re.S)
    here = os.path.dirname(doc)
    links = [t for t in re.findall(r"\]\(([^)\s]+)\)", text) if not re.match(r"https?://|#|\.\./\.\./workflows/", t)]
    for t in links:
        if not os.path.exists(os.path.join(here, t.split("#")[0])):
            bad.append(f"{doc}: broken link {t}")
    if doc == "docs/info.md":
        bad += [f"{doc}: relative link {t}" for t in links]
    for t in re.findall(re.escape(REPO) + r"([^)\s#]+)", text):
        if not os.path.exists(t):
            bad.append(f"{doc}: no such file in the repository {t}")
    for t in re.findall(r"`(?:python )?((?:[\w.-]+/)+[\w.-]*)`", text):
        if not os.path.exists(t):
            bad.append(f"{doc}: no such path {t}")
    now = text.replace("c09d6df:explore/pio/src", "").lower()   # the frozen RTL's path in history, not in this tree
    bad += [f"{doc}: stale wording '{w}'" for w in STALE if w.lower() in now]

listed = set(re.findall(r'^    - "([^"]+)"', read("info.yaml"), flags=re.M))
have = {f for f in os.listdir("src") if f.endswith(".v")}
if listed != have:
    bad.append(f"info.yaml source_files {sorted(listed)} but src/ has {sorted(have)}")

info = read("docs/info.md")
out = subprocess.run([sys.executable, "tools/d1asm.py", "--frame", "programs/uart_tx.pio"], capture_output=True, text=True)
if out.returncode or out.stdout.strip() not in info:
    bad.append("docs/info.md: the load frame is not what tools/d1asm.py prints")
m = re.search(r"suite's (\d+) tests", info)
n = len(re.findall(r"^@cocotb\.test\(", read("test/test.py"), flags=re.M))
if not m or int(m.group(1)) != n:
    bad.append(f"docs/info.md states {m and m.group(1)} tests, test/test.py has {n}")

m = re.search(r"models have (\d+) tests", read("docs/verification.md"))
n = sum(len(re.findall(r"^@cocotb\.test\(", read(f"bench/selftest/{f}"), flags=re.M)) for f in os.listdir("bench/selftest") if f.endswith(".py"))
if not m or int(m.group(1)) != n:
    bad.append(f"docs/verification.md states {m and m.group(1)} model tests, bench/selftest has {n}")

for b in bad:
    print("   " + b)
print(f"   docs_ok={int(not bad)}")
sys.exit(bool(bad))
