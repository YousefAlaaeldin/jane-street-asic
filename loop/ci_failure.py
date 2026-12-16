"""Say whether a failed GitHub Actions run failed because of the design or because of the infrastructure.

Usage (from Git Bash, in the repo):
  python loop/ci_failure.py 49819755351

It reads `gh run view <id> --log-failed` and looks for known infrastructure signatures (written in R044, after two
gds runs on main failed in 2 minutes because the IHP PDK download timed out). Exit code 0 = infrastructure only
(rebuild with an unchanged-src push; do not touch src/), 1 = design or unknown (read the log), 2 = could not read.
"""
import re
import subprocess
import sys

# (pattern, explanation). Extend when a new infrastructure failure is seen, with the run id in a comment.
INFRA = [
    (r"httpx2?\.(ReadTimeout|ConnectTimeout|ConnectError|RemoteProtocolError)", "network timeout (PDK or tool download)"),  # R044: 49819755351, 49819863378
    (r"ciel/manage\.py.*in fetch", "ciel could not fetch the PDK"),
    (r"Failed to deploy to GitHub Pages", "GitHub Pages deployment (viewer job)"),  # R022/R026: 49692284490, 49692991518
    (r"No space left on device", "runner out of disk"),
    (r"The runner has received a shutdown signal", "runner shut down"),
]
# Signatures that point at the design itself; any of these makes the verdict "design".
DESIGN = [r"^%Error", r"FAILED", r"Timing violations", r"DRC errors", r"LVS errors", r"precheck.*fail"]


def classify(log):
    infra = sorted({why for pat, why in INFRA if re.search(pat, log)})
    design = [pat for pat in DESIGN if re.search(pat, log, re.MULTILINE)]
    return infra, design


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    try:
        log = subprocess.run(["gh", "run", "view", sys.argv[1], "--log-failed"], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", check=True).stdout
    except (OSError, subprocess.CalledProcessError) as e:
        print(f"could not read the log: {e}")
        return 2
    # Drop the "<job>\t<step>\t<timestamp> " prefix so ^ anchors work on the tool output.
    log = "\n".join(line.split("Z ", 1)[-1] for line in log.splitlines())
    infra, design = classify(log)
    if infra and not design:
        print("infrastructure: " + "; ".join(infra))
        return 0
    print("design or unknown" + (f" (design signatures: {design})" if design else "")
          + (f"; infrastructure signatures also present: {infra}" if infra else ""))
    return 1


if __name__ == "__main__":
    sys.exit(main())
