#!/usr/bin/env bash
# Area breakdown for D2 (copied from explore/pru/area_sweep.sh) (local generic-gate estimate, same flow as loop/synth.sh). Run in WSL from the repo root:
#   bash explore/pru/area_sweep.sh
# Prints cells and flip-flops for: the whole top, the engine alone at program depths 8-64, the host port, and a bare
# 24-bit-wide register memory with 1 and 2 read ports (what a shared program memory would cost). Then the same
# designs mapped with a gate set that includes MUX/AOI/OAI cells, closer to a real library: generic cmos2 gates
# overstate multiplexers (a program memory's read port) against flip-flops.
set -euo pipefail
source ~/.venvs/tt/bin/activate
mkdir -p loop/.build
S=explore/pru/src
stat() {  # $1 = label, $2 = yosys read/elab commands, $3 = top
  local log="loop/.build/pru_area_$1.log"
  yowasp-yosys -q -l "$log" -p "$2; synth -top $3 -flatten; abc -g cmos2; opt_clean; stat -tech cmos" >/dev/null 2>&1
  local last; last=$(grep -n 'Printing statistics' "$log" | tail -1 | cut -d: -f1)
  tail -n +"$last" "$log" > "$log.final"
  local cells ffs
  cells=$(grep -E '^\s+[0-9]+ cells$' "$log.final" | tail -1 | grep -oE '[0-9]+')
  ffs=$(grep -E '^\s+[0-9]+\s+\$_.*DFF' "$log.final" | awk '{s+=$1} END {print s+0}')
  printf '%-28s cells=%-6s ffs=%s\n' "$1" "$cells" "$ffs"
}
stat top "read_verilog $S/project.v $S/host_spi.v $S/pru_core.v" tt_um_yousefalaaeldin_protoemu
for aw in 3 4 5 6; do
  stat "engine_AW$aw" "read_verilog $S/pru_core.v; chparam -set AW $aw pru_core" pru_core
done
stat host_spi "read_verilog $S/host_spi.v" host_spi
cat > loop/.build/mem_ports.v <<'V'
module mem1 #(parameter AW = 5) (input clk, input we, input [AW-1:0] wa, input [23:0] wd,
    input [AW-1:0] ra, output reg [23:0] rd);
  reg [23:0] m[0:(1<<AW)-1];
  always @(posedge clk) begin if (we) m[wa] <= wd; rd <= m[ra]; end
endmodule
module mem2 #(parameter AW = 5) (input clk, input we, input [AW-1:0] wa, input [23:0] wd,
    input [AW-1:0] ra, input [AW-1:0] rb, output reg [23:0] qa, output reg [23:0] qb);
  reg [23:0] m[0:(1<<AW)-1];
  always @(posedge clk) begin if (we) m[wa] <= wd; qa <= m[ra]; qb <= m[rb]; end
endmodule
V
stat mem_32x24_1port "read_verilog loop/.build/mem_ports.v" mem1
stat mem_32x24_2ports "read_verilog loop/.build/mem_ports.v" mem2

echo "--- with MUX/AOI/OAI cells in the gate set ---"
G=AND,NAND,OR,NOR,XOR,XNOR,ANDNOT,ORNOT,MUX,AOI3,OAI3,AOI4,OAI4
mux() {
  local log="loop/.build/pru_mux_$1.log"
  yowasp-yosys -q -l "$log" -p "$2; synth -top $3 -flatten; abc -g $G; opt_clean; stat" >/dev/null 2>&1
  local last; last=$(grep -n 'Printing statistics' "$log" | tail -1 | cut -d: -f1)
  printf '%-28s cells=%s\n' "$1" "$(tail -n +"$last" "$log" | grep -E '^ +[0-9]+ cells$' | tail -1 | grep -oE '[0-9]+')"
}
mux d0_src "read_verilog src/project.v src/uart_tx.v" tt_um_yousefalaaeldin_protoemu
mux top "read_verilog $S/project.v $S/host_spi.v $S/pru_core.v" tt_um_yousefalaaeldin_protoemu
mux engine_AW5 "read_verilog $S/pru_core.v" pru_core
mux mem_32x24_1port "read_verilog loop/.build/mem_ports.v" mem1
mux mem_32x24_2ports "read_verilog loop/.build/mem_ports.v" mem2
