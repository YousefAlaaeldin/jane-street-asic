#!/usr/bin/env bash
# V2: prove D1's formal properties by induction with yosys's built-in SAT solver (no other tool).
# Run inside WSL from the repo root:   bash explore/pio/formal/run.sh [props.sv ...] [--src DIR]
# (after promotion: bash formal/run.sh). The design is the folder above this script's: its src/ and formal/*_props.sv
# are the defaults. Paths stay relative to the working directory, since the WebAssembly yosys sees only that.
# Each property file is a wrapper `formal_top` around the unchanged RTL (the top module, or the module named on an
# optional "// top:" line, e.g. pio_engine with every input free); its "// expose:" line names internal
# signals that yosys's `expose` turns into ports of the top module first (this yosys has no `bind`), so GUARDRAILS
# rule 6 holds. The design is flattened and its memories mapped to flip-flops before `expose`, so a FIFO word is
# the wire txf[0] (port \txf[0] ) and an engine port is the wire u_eng0.tx_data. Exposed wires are marked keep
# first, so a planted fault that leaves one unused still yields a counterexample, not a missing port.
# The proof starts from the reset state (rst_n low in the first step), then rst_n is free.
# Prints one line per file: "<file> proven" or "<file> FAILED", then formal_ok=1 or formal_ok=0.
# --bmc N: instead of induction, check the assertions only for the first N steps from reset (bounded model check;
# "proven" then means "no counterexample within N steps"). Used to show that a deliberately false assertion is
# reachable, i.e. that a property is not vacuous.
set -uo pipefail
here=$(dirname "$0")
src=$(dirname "$here")/src
bmc=0
files=()
while [ $# -gt 0 ]; do
  case "$1" in --src) src="$2"; shift 2 ;; --bmc) bmc="$2"; shift 2 ;; *) files+=("$1"); shift ;; esac
done
[ ${#files[@]} -gt 0 ] || files=("$here"/*_props.sv)
[ -f ~/.venvs/tt/bin/activate ] && source ~/.venvs/tt/bin/activate  # elsewhere (CI), yowasp-yosys must be on PATH
if [ "$bmc" -gt 0 ]; then
  satcmd="sat -seq $bmc -prove-asserts -set-init-zero -set-at 1 rst_n 0"; okpat="no model found: SUCCESS"
else
  satcmd="sat -tempinduct -prove-asserts -set-init-zero -set-at 1 rst_n 0 -seq 1 -maxsteps 8"; okpat="Induction step proven: SUCCESS"
fi
ok=1
for f in "${files[@]}"; do
  log="/tmp/formal_$(basename "$f" .sv).log"
  sigs=$(sed -n 's#^// expose: ##p' "$f" | head -1)
  top=$(sed -n 's#^// top: ##p' "$f" | head -1); top=${top:-tt_um_yousefalaaeldin_protoemu}
  # names are yosys selection patterns (txf?[0123]? matches the memory words txf[0]..txf[3]): no shell globbing
  sel=$(set -f; for s in $sigs; do printf 'w:%s ' "$s"; done)
  yowasp-yosys -p "read_verilog -sv $src/host_spi.v $src/pio_engine.v $src/project.v;
    hierarchy -top $top; proc; flatten; cd $top; setattr -set keep 1 $sel;
    memory -nordff; expose $sel; cd ..;
    read_verilog -sv -formal $f; hierarchy -top formal_top; prep -top formal_top; flatten; memory; chformal -lower; opt_clean;
    $satcmd" \
    > "$log" 2>&1
  if grep -q "$okpat" "$log" && ! grep -qE "^ERROR|FAIL" "$log"; then
    echo "$f proven"
  else
    echo "$f FAILED (see $log)"; ok=0
  fi
done
echo "formal_ok=$ok"
[ $ok = 1 ]
