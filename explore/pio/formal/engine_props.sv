// R117 (V2): properties of one D1 engine, proven on pio_engine alone with every input free (the configuration,
// the FIFO flags and data, the pins, the program-memory write port and `run` may change on any clock), which is
// stronger than proving them through the top level. The RTL is not touched (GUARDRAILS rule 6): run.sh maps the
// program memory to flip-flops and makes the signals on the "expose:" line ports (yosys `expose`).
//
// Proven, for every input sequence, comparing each clock with the one before (registers p_*):
//   fetch   instr == imem[pc], except in the clock after a host write to the address the engine was fetching
//           (the memory read returns the old word; with the engine stopped the next clock reloads it)
//   FIFOs   PULL pops only a non-empty TX FIFO, PUSH pushes only to a non-empty RX FIFO slot (never when full),
//           and neither happens while the engine is stopped or stalled
//   stall   a stalled PULL, PUSH or WAIT changes no register (PC, delay, X, Y, OSR, ISR); the pins change only
//           inside the side-set window
//   stop    with run low, X, Y, OSR, ISR and the pins keep their values, and PC and the delay count go to 0
//   only an executed instruction changes X, Y, OSR, ISR; the pins change only on a tick with no delay pending;
//           between ticks and during a delay nothing changes but the delay count (one less per tick)
// top: pio_engine
// expose: pc pc_next instr delay_cnt x y osr isr running tick exec stall side_w side_en imem?[0123456789]? imem?[0123456789][0123456789]?
module formal_top (
    input wire        clk,
    input wire        rst_n,
    input wire        run,
    input wire        imem_we,
    input wire [5:0]  imem_waddr,
    input wire [23:0] imem_wdata,
    input wire [2:0]  set_base,
    input wire [3:0]  set_count,
    input wire [2:0]  out_base,
    input wire [3:0]  out_count,
    input wire        out_right,
    input wire [2:0]  in_base,
    input wire        in_right,
    input wire [2:0]  side_base,
    input wire [1:0]  side_count,
    input wire        side_dirs,
    input wire [2:0]  jmp_pin,
    input wire [15:0] clkdiv,
    input wire        tx_empty,
    input wire [31:0] tx_data,
    input wire        rx_full,
    input wire [7:0]  pins_in
);
  wire tx_pop, rx_push;
  wire [31:0] rx_data;
  wire [7:0] pins_out, pins_oe;
  wire [5:0] pc_out, pc, pc_next;
  wire [23:0] instr;
  wire [7:0] delay_cnt;
  wire [15:0] x, y, side_w;
  wire [31:0] osr, isr;
  wire running, tick, exec, stall, side_en;
  wire [23:0] m[0:63];

  pio_engine dut (
      .clk(clk), .rst_n(rst_n), .run(run), .imem_we(imem_we), .imem_waddr(imem_waddr), .imem_wdata(imem_wdata),
      .set_base(set_base), .set_count(set_count), .out_base(out_base), .out_count(out_count),
      .out_right(out_right), .in_base(in_base), .in_right(in_right), .side_base(side_base),
      .side_count(side_count), .side_dirs(side_dirs), .jmp_pin(jmp_pin), .clkdiv(clkdiv),
      .tx_empty(tx_empty), .tx_data(tx_data), .tx_pop(tx_pop), .rx_full(rx_full), .rx_push(rx_push),
      .rx_data(rx_data), .pins_in(pins_in), .pins_out(pins_out), .pins_oe(pins_oe), .pc_out(pc_out),
      .pc(pc), .pc_next(pc_next), .instr(instr), .delay_cnt(delay_cnt), .x(x), .y(y), .osr(osr), .isr(isr),
      .running(running), .tick(tick), .exec(exec), .stall(stall), .side_w(side_w), .side_en(side_en),
      .\imem[0] (m[0]), .\imem[1] (m[1]), .\imem[2] (m[2]), .\imem[3] (m[3]), .\imem[4] (m[4]), .\imem[5] (m[5]),
      .\imem[6] (m[6]), .\imem[7] (m[7]), .\imem[8] (m[8]), .\imem[9] (m[9]), .\imem[10] (m[10]), .\imem[11] (m[11]),
      .\imem[12] (m[12]), .\imem[13] (m[13]), .\imem[14] (m[14]), .\imem[15] (m[15]), .\imem[16] (m[16]), .\imem[17] (m[17]),
      .\imem[18] (m[18]), .\imem[19] (m[19]), .\imem[20] (m[20]), .\imem[21] (m[21]), .\imem[22] (m[22]), .\imem[23] (m[23]),
      .\imem[24] (m[24]), .\imem[25] (m[25]), .\imem[26] (m[26]), .\imem[27] (m[27]), .\imem[28] (m[28]), .\imem[29] (m[29]),
      .\imem[30] (m[30]), .\imem[31] (m[31]), .\imem[32] (m[32]), .\imem[33] (m[33]), .\imem[34] (m[34]), .\imem[35] (m[35]),
      .\imem[36] (m[36]), .\imem[37] (m[37]), .\imem[38] (m[38]), .\imem[39] (m[39]), .\imem[40] (m[40]), .\imem[41] (m[41]),
      .\imem[42] (m[42]), .\imem[43] (m[43]), .\imem[44] (m[44]), .\imem[45] (m[45]), .\imem[46] (m[46]), .\imem[47] (m[47]),
      .\imem[48] (m[48]), .\imem[49] (m[49]), .\imem[50] (m[50]), .\imem[51] (m[51]), .\imem[52] (m[52]), .\imem[53] (m[53]),
      .\imem[54] (m[54]), .\imem[55] (m[55]), .\imem[56] (m[56]), .\imem[57] (m[57]), .\imem[58] (m[58]), .\imem[59] (m[59]),
      .\imem[60] (m[60]), .\imem[61] (m[61]), .\imem[62] (m[62]), .\imem[63] (m[63])
  );

  // The previous clock, as the wrapper saw it.
  reg p_valid;  // rst_n was high in the previous clock too
  reg p_run, p_running, p_tick, p_exec, p_stall, p_side_en, p_side_dirs, p_hit;
  reg [5:0] p_pc;
  reg [7:0] p_dcnt, p_out, p_oe, p_side_mask;
  reg [15:0] p_x, p_y;
  reg [31:0] p_osr, p_isr;
  always @(posedge clk) begin
    p_valid     <= rst_n;
    p_run       <= run;
    p_running   <= running;
    p_tick      <= tick;
    p_exec      <= exec;
    p_stall     <= stall;
    p_side_en   <= side_en;
    p_side_dirs <= side_dirs;
    p_side_mask <= side_w[15:8];
    p_hit       <= imem_we && (imem_waddr == pc_next);
    p_pc        <= pc;
    p_dcnt      <= delay_cnt;
    p_out       <= pins_out;
    p_oe        <= pins_oe;
    p_x         <= x;
    p_y         <= y;
    p_osr       <= osr;
    p_isr       <= isr;
  end

  wire [7:0] side_out_mask = (p_side_en && !p_side_dirs) ? p_side_mask : 8'd0;
  wire [7:0] side_oe_mask = (p_side_en && p_side_dirs) ? p_side_mask : 8'd0;
  wire regs_same = (x == p_x) && (y == p_y) && (osr == p_osr) && (isr == p_isr);
  wire pins_same = (pins_out == p_out) && (pins_oe == p_oe);

  always @(*) begin
    if (rst_n) begin
      // FIFO handshakes (every clock)
      assert (!(tx_pop && tx_empty));
      assert (!(rx_push && rx_full));
      if (!run || (exec && stall)) assert (!tx_pop && !rx_push);
    end
    if (rst_n && p_valid) begin
      // fetch
      if (!p_hit) assert (instr == m[pc]);
      // stall
      if (p_exec && p_stall) begin
        assert (pc == p_pc && delay_cnt == p_dcnt && regs_same);
        assert (((pins_out ^ p_out) & ~side_out_mask) == 8'd0);
        assert (((pins_oe ^ p_oe) & ~side_oe_mask) == 8'd0);
      end
      // stop
      if (!p_run) assert (regs_same && pins_same && pc == 6'd0 && delay_cnt == 8'd0);
      // only an executed instruction changes the registers; pins only on a tick with no delay pending
      if (!(p_exec && !p_stall)) assert (regs_same);
      if (!(p_run && p_running && p_tick && p_dcnt == 8'd0)) assert (pins_same);
      // between ticks and during a delay: PC holds, the delay count moves only on a tick
      if (p_run && p_running && !p_tick) assert (pc == p_pc && delay_cnt == p_dcnt);
      if (p_run && p_running && p_tick && p_dcnt != 8'd0) assert (pc == p_pc && delay_cnt == p_dcnt - 8'd1);
    end
  end
endmodule
