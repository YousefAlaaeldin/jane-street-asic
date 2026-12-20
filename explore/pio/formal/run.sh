#!/usr/bin/env bash
# V2: prove D1's formal properties by induction with yosys's built-in SAT solver (no other tool).
# Run inside WSL from the repo root:   bash explore/pio/formal/run.sh [props.sv ...] [--src DIR]
# Each property file is a wrapper `formal_top` around the unchanged RTL; its "// expose:" line names internal
# signals that yosys's `expose` turns into ports of the top module first (this yosys has no `bind`), so GUARDRAILS
# rule 6 holds.
# The proof starts from the reset state (rst_n low in the first step), then rst_n is free.
# Prints one line per file: "<file> proven" or "<file> FAILED", then formal_ok=1 or formal_ok=0.
set -uo pipefail
src=explore/pio/src
files=()
while [ $# -gt 0 ]; do
  case "$1" in --src) src="$2"; shift 2 ;; *) files+=("$1"); shift ;; esac
done
[ ${#files[@]} -gt 0 ] || files=(explore/pio/formal/*_props.sv)
source ~/.venvs/tt/bin/activate
ok=1
for f in "${files[@]}"; do
  log="/tmp/formal_$(basename "$f" .sv).log"
  sigs=$(sed -n 's#^// expose: ##p' "$f" | head -1)
  sel=$(for s in $sigs; do printf 'w:%s ' "$s"; done)
  yowasp-yosys -p "read_verilog -sv $src/host_spi.v $src/pio_engine.v $src/project.v;
    hierarchy -top tt_um_yousefalaaeldin_protoemu; proc; cd tt_um_yousefalaaeldin_protoemu; expose $sel; cd ..;
    read_verilog -sv -formal $f; hierarchy -top formal_top; prep -top formal_top; flatten; memory; chformal -lower; opt_clean;
    sat -tempinduct -prove-asserts -set-init-zero -set-at 1 rst_n 0 -seq 1 -maxsteps 8" \
    > "$log" 2>&1
  if grep -q "Induction step proven: SUCCESS" "$log" && ! grep -qE "^ERROR|FAIL" "$log"; then
    echo "$f proven"
  else
    echo "$f FAILED (see $log)"; ok=0
  fi
done
echo "formal_ok=$ok"
[ $ok = 1 ]
