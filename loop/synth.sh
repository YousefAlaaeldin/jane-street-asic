#!/usr/bin/env bash
# Rough local area estimate with generic CMOS gates (NOT the IHP cell library).
# Good for comparing designs against each other quickly. The real numbers come from the gds action.
# Run inside WSL from the repo root:   bash loop/synth.sh <src_dir> <top_module>
# Prints one line:  cells=<N> ffs=<N> transistors=<N>
# Budget reference: 8x4 tiles ~ 32K IHP cells nominal; plan to use well under ~60% after routing margin.
set -euo pipefail
src="$1"; top="$2"
source ~/.venvs/tt/bin/activate
mkdir -p loop/.build
log="loop/.build/synth_$(basename "$src").log"
files=$(ls "$src"/*.v | tr '\n' ' ')
# yowasp-yosys runs sandboxed: keep every path relative to the repo root.
if ! yowasp-yosys -q -l "$log" -p "read_verilog -I$src $files; synth -top $top -flatten; abc -g cmos2; opt_clean; stat -tech cmos" >/dev/null 2>&1; then
  tail -30 "$log"; exit 1
fi
# Only read the final statistics block (synth prints its own earlier).
last=$(grep -n 'Printing statistics' "$log" | tail -1 | cut -d: -f1)
tail -n +"$last" "$log" > "$log.final"
cells=$(grep -E '^\s+[0-9]+ cells$' "$log.final" | tail -1 | grep -oE '[0-9]+')
ffs=$(grep -E '^\s+[0-9]+\s+\$_.*DFF' "$log.final" | awk '{s+=$1} END {print s+0}')
tr=$(grep -E 'Estimated number of transistors' "$log.final" | tail -1 | grep -oE '[0-9]+' | head -1)
echo "cells=${cells:-?} ffs=${ffs:-0} transistors=${tr:-?}"
