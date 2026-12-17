/*
 * Copyright (c) 2026 Yousef Alaaeldin
 * SPDX-License-Identifier: Apache-2.0
 *
 * One D1 engine: a small state machine running a program from a register-file instruction memory.
 * See explore/pio/README.md for the instruction set. Every instruction takes 1 + delay clocks, taken or not;
 * only PULL from an empty TX FIFO, PUSH to a full RX FIFO and WAIT stall (the delay starts once they complete).
 *
 * Instruction (24 bits): [23:20] opcode, [19:12] delay, [11:10] side-set, [9:0] operand
 *   side-set: when enabled (side_count 1 or 2), bits [side_count-1:0] of [11:10] go to the side pins (values, or
 *             directions if side_dirs) in the clock the instruction takes effect, and already while it stalls (so
 *             "release SCL, wait for SCL high" works); they win over SET/OUT on a shared pin
 *   0 JMP  [7:5] cond, target = {[8], [4:0]} (6 bits, for 64 words; R098: bit 8 was spare, so every 32-word
 *          program keeps its encoding), the low AW bits used
 *          cond 0 always, 1 X==0, 2 X!=0 then X-- (X-- always happens), 3 Y==0, 4 Y!=0 then Y--,
 *          5 jump pin (in_base + jmp_pin, synchronised) is 1, 6-7 never
 *   1 SET  [9:8] dest (0 pins, 1 pindirs, 2 X, 3 Y), [7:0] value
 *          pins/pindirs: value[count-1:0] goes to pins set_base .. +set_count-1 (wrapping at 8)
 *   2 PULL OSR = next TX FIFO word; stalls while the TX FIFO is empty
 *   3 OUT  [7:5] dest (0 pins, 1 pindirs, 2 X, 3 Y, 4 null), [4:0] bit count (0 = 32)
 *          shifts count bits out of the OSR (LSB end if out_right, else MSB end); pins/pindirs use the OUT window
 *   4 IN   [7:5] source (0 pins, 1 X, 2 Y, 3 zeros), [4:0] bit count (0 = 32)
 *          shifts count bits of the source into the ISR: in_right puts them in at the MSB end (ISR >> n), otherwise
 *          at the LSB end (ISR << n). Pins: pin in_base is bit 0, then upward, wrapping at 8; bits 8-31 are 0
 *   5 PUSH RX FIFO <= ISR, ISR = 0; stalls while the RX FIFO is full
 *   6 WAIT [7] level, [2:0] pin index relative to in_base: stalls until that (synchronised) pin equals level
 *   7-15   reserved, executes as a no-op (still takes 1 + delay clocks)
 *
 * Clock divider: with clkdiv <= 1 the engine runs every clock; with clkdiv = N >= 2 it acts only on every Nth clock
 * (a "tick"), so every instruction takes (1 + delay) * N clocks. The first tick is the first clock after start.
 *
 * Fetch: the instruction register `instr` always holds imem[pc]; it is loaded with imem[pc_next] in the same clock
 * that pc becomes pc_next, so the memory read is not on the execute path and programs see no extra clocks.
 */

`default_nettype none

module pio_engine #(
    parameter AW = 6
) (
    input  wire          clk,
    input  wire          rst_n,
    input  wire          run,        // 0: hold at PC 0; rising: start from PC 0
    // instruction memory write port (from the host)
    input  wire          imem_we,
    input  wire [AW-1:0] imem_waddr,
    input  wire [23:0]   imem_wdata,
    // configuration
    input  wire [2:0]    set_base,
    input  wire [3:0]    set_count,  // 1..8 (0 or >8 behaves as 8)
    input  wire [2:0]    out_base,
    input  wire [3:0]    out_count,
    input  wire          out_right,
    input  wire [2:0]    in_base,
    input  wire          in_right,
    input  wire [2:0]    side_base,
    input  wire [1:0]    side_count, // 0 off, 1 or 2 pins (3 behaves as 2)
    input  wire          side_dirs,
    input  wire [2:0]    jmp_pin,    // JMP cond 5 tests pin in_base + jmp_pin
    input  wire [15:0]   clkdiv,
    // TX FIFO (host -> engine)
    input  wire          tx_empty,
    input  wire [31:0]   tx_data,
    output wire          tx_pop,
    // RX FIFO (engine -> host)
    input  wire          rx_full,
    output wire          rx_push,
    output wire [31:0]   rx_data,
    // pins
    input  wire [7:0]    pins_in,    // already synchronised
    output reg  [7:0]    pins_out,
    output reg  [7:0]    pins_oe,
    // debug / observability
    output wire [AW-1:0] pc_out
);

  localparam DEPTH = 1 << AW;

  reg [23:0] imem[0:DEPTH-1];
  always @(posedge clk) begin
    if (imem_we) imem[imem_waddr] <= imem_wdata;
  end

  reg [AW-1:0] pc;
  reg [7:0] delay_cnt;
  reg [15:0] x, y;
  reg [31:0] osr, isr;
  reg running;
  reg [23:0] instr;  // = imem[pc]

  wire [3:0] op = instr[23:20];
  wire [7:0] delay = instr[19:12];
  wire [1:0] side = instr[11:10];
  wire [9:0] arg = instr[9:0];

  // Pin window: rotate value and mask to [base, base+count), wrapping at 8.
  function [15:0] window;  // {mask, value}
    input [2:0] base;
    input [3:0] count;
    input [7:0] v;
    reg [7:0] cm;
    reg [15:0] m2, v2;
    begin
      cm = (count == 4'd0 || count >= 4'd8) ? 8'hFF : ((8'd1 << count) - 8'd1);
      m2 = {cm, cm} << base;
      v2 = {v & cm, v & cm} << base;
      window = {m2[15:8], v2[15:8]};
    end
  endfunction

  wire [15:0] set_w = window(set_base, set_count, arg[7:0]);
  wire [15:0] side_w = window(side_base, (side_count == 2'd1) ? 4'd1 : 4'd2, {6'd0, side});
  wire side_en = (side_count != 2'd0);

  // Bit count shared by OUT and IN.
  wire [5:0] n = {arg[4:0] == 5'd0, arg[4:0]};
  wire [31:0] nmask = (n == 6'd32) ? 32'hFFFF_FFFF : ((32'd1 << n) - 32'd1);

  // OUT: take n bits from the OSR. Every shift is by n itself (no 32 - n subtract in front of a shifter, L10):
  // shifting left, {out bits, new OSR} = {32'b0, OSR} << n.
  wire [63:0] osr_l = {32'd0, osr} << n;
  wire [31:0] out_bits = out_right ? (osr & nmask) : osr_l[63:32];
  wire [31:0] osr_next = out_right ? ((n == 6'd32) ? 32'd0 : (osr >> n)) : osr_l[31:0];
  wire [15:0] out_w = window(out_base, out_count, out_bits[7:0]);

  // IN: shift n bits of the source into the ISR.
  wire [15:0] pins_rot2 = {pins_in, pins_in} >> in_base;
  reg [31:0] in_src;
  always @(*) begin
    case (arg[7:5])
      3'd0: in_src = {24'd0, pins_rot2[7:0]};
      3'd1: in_src = {16'd0, x};
      3'd2: in_src = {16'd0, y};
      default: in_src = 32'd0;
    endcase
  end
  wire [31:0] in_bits = in_src & nmask;
  wire [63:0] isr_r = {in_bits, isr} >> n;  // shifting right: new bits enter at the MSB end
  wire [31:0] isr_next = in_right ? isr_r[31:0] : ((n == 6'd32) ? in_bits : ((isr << n) | in_bits));

  wire [5:0] jmp_target = {arg[8], arg[4:0]};
  reg jmp_take;
  always @(*) begin
    case (arg[7:5])
      3'd0: jmp_take = 1'b1;
      3'd1: jmp_take = (x == 16'd0);
      3'd2: jmp_take = (x != 16'd0);
      3'd3: jmp_take = (y == 16'd0);
      3'd4: jmp_take = (y != 16'd0);
      3'd5: jmp_take = pins_rot2[jmp_pin];
      default: jmp_take = 1'b0;
    endcase
  end

  // Clock divider: `tick` is a flip-flop, true on the clocks the engine acts.
  reg [15:0] divcnt;
  reg tick;
  wire [15:0] div_m1 = (clkdiv == 16'd0) ? 16'd0 : clkdiv - 1'b1;
  always @(posedge clk) begin
    if (!rst_n || !run || !running) begin
      divcnt <= div_m1;
      tick   <= 1'b1;
    end else if (tick) begin
      divcnt <= div_m1;
      tick   <= (div_m1 == 16'd0);
    end else begin
      divcnt <= divcnt - 1'b1;
      tick   <= (divcnt == 16'd1);
    end
  end

  wire exec = run & running & tick & (delay_cnt == 8'd0);
  wire wait_pin = pins_rot2[arg[2:0]];  // pin in_base + index, from the IN rotation (no adder)
  wire stall = ((op == 4'd2) & tx_empty) | ((op == 4'd5) & rx_full) | ((op == 4'd6) & (wait_pin != arg[7]));
  assign tx_pop = exec & (op == 4'd2) & ~tx_empty;
  assign rx_push = exec & (op == 4'd5) & ~rx_full;
  assign rx_data = isr;

  wire [AW-1:0] pc_next = (!run || !running)           ? {AW{1'b0}} :
                          (!tick || delay_cnt != 8'd0 || stall) ? pc :
                          (op == 4'd0 && jmp_take)     ? jmp_target[AW-1:0] : pc + 1'b1;
  always @(posedge clk) instr <= imem[pc_next];

  // Pin updates of this instruction. Only PULL, PUSH and WAIT stall, and they write pins by side-set alone, so the
  // same update applies whether or not the instruction stalls (stall stays off the pin path).
  reg [7:0] p_out, p_oe;
  always @(*) begin
    p_out = pins_out;
    p_oe  = pins_oe;
    if (op == 4'd1) begin
      if (arg[9:8] == 2'd0) p_out = (pins_out & ~set_w[15:8]) | set_w[7:0];
      if (arg[9:8] == 2'd1) p_oe = (pins_oe & ~set_w[15:8]) | set_w[7:0];
    end
    if (op == 4'd3) begin
      if (arg[7:5] == 3'd0) p_out = (pins_out & ~out_w[15:8]) | out_w[7:0];
      if (arg[7:5] == 3'd1) p_oe = (pins_oe & ~out_w[15:8]) | out_w[7:0];
    end
    if (side_en && !side_dirs) p_out = (p_out & ~side_w[15:8]) | side_w[7:0];
    if (side_en && side_dirs) p_oe = (p_oe & ~side_w[15:8]) | side_w[7:0];
  end

  always @(posedge clk) begin
    if (!rst_n) begin
      pc        <= {AW{1'b0}};
      delay_cnt <= 8'd0;
      x         <= 16'd0;
      y         <= 16'd0;
      osr       <= 32'd0;
      isr       <= 32'd0;
      running   <= 1'b0;
      pins_out  <= 8'd0;
      pins_oe   <= 8'd0;
    end else begin
      running <= run;
      pc      <= pc_next;
      if (!run || !running) begin
        // Stopped, or the first clock after start: (re)start cleanly from PC 0.
        delay_cnt <= 8'd0;
      end else if (!tick) begin
        // between ticks: nothing changes
      end else if (delay_cnt != 8'd0) begin
        delay_cnt <= delay_cnt - 1'b1;
      end else begin
        pins_out <= p_out;
        pins_oe  <= p_oe;
      end
      if (exec && !stall) begin
        delay_cnt <= delay;
        case (op)
          4'd0: begin  // JMP
            if (arg[7:5] == 3'd2) x <= x - 1'b1;
            if (arg[7:5] == 3'd4) y <= y - 1'b1;
          end
          4'd1: begin  // SET
            if (arg[9:8] == 2'd2) x <= {8'd0, arg[7:0]};
            if (arg[9:8] == 2'd3) y <= {8'd0, arg[7:0]};
          end
          4'd2: osr <= tx_data;  // PULL
          4'd3: begin  // OUT
            osr <= osr_next;
            if (arg[7:5] == 3'd2) x <= out_bits[15:0];
            if (arg[7:5] == 3'd3) y <= out_bits[15:0];
          end
          4'd4: isr <= isr_next;  // IN
          4'd5: isr <= 32'd0;     // PUSH (the FIFO takes rx_data = isr this clock)
          default: ;
        endcase
      end
    end
  end

  assign pc_out = pc;

endmodule
