/*
 * Copyright (c) 2026 Yousef Alaaeldin
 * SPDX-License-Identifier: Apache-2.0
 *
 * One D1 engine: a small state machine running a program from a register-file instruction memory.
 * See explore/pio/README.md for the instruction set. Every instruction takes 1 + delay clocks, taken or not;
 * only PULL from an empty FIFO stalls (the delay starts once it completes).
 *
 * Instruction (24 bits): [23:20] opcode, [19:12] delay, [11:0] operand
 *   0 JMP  operand [11:9] cond, [AW-1:0] target
 *          cond 0 always, 1 X==0, 2 X!=0 then X-- (X-- always happens), 3 Y==0, 4 Y!=0 then Y--, 5-7 never
 *   1 SET  operand [11:10] dest (0 pins, 1 pindirs, 2 X, 3 Y), [9:0] value
 *          pins/pindirs: value[count-1:0] goes to pins set_base .. +set_count-1 (wrapping at 8)
 *   2 PULL operand unused: OSR = next TX FIFO word; stalls while the FIFO is empty
 *   3 OUT  operand [11:9] dest (0 pins, 1 pindirs, 2 X, 3 Y, 4 null), [4:0] bit count (0 = 32)
 *          shifts count bits out of the OSR (LSB end if shift_right, else MSB end); pins/pindirs use the OUT window
 *   4-15   reserved, executes as a no-op (still takes 1 + delay clocks)
 *
 * Fetch: the instruction register `instr` always holds imem[pc]; it is loaded with imem[pc_next] in the same clock
 * that pc becomes pc_next, so the memory read is not on the execute path and programs see no extra clocks.
 */

`default_nettype none

module pio_engine #(
    parameter AW = 5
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
    input  wire          shift_right,
    // TX FIFO (host -> engine)
    input  wire          tx_empty,
    input  wire [31:0]   tx_data,
    output wire          tx_pop,
    // pins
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
  reg [31:0] osr;
  reg running;

  reg [23:0] instr;  // = imem[pc]
  wire [3:0] op = instr[23:20];
  wire [7:0] delay = instr[19:12];
  wire [11:0] arg = instr[11:0];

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

  // OUT: take n bits from the OSR.
  wire [5:0] n = {arg[4:0] == 5'd0, arg[4:0]};
  wire [31:0] nmask = (n == 6'd32) ? 32'hFFFF_FFFF : ((32'd1 << n) - 32'd1);
  wire [31:0] out_bits = shift_right ? (osr & nmask) : ((osr >> (6'd32 - n)) & nmask);
  wire [31:0] osr_next = (n == 6'd32) ? 32'd0 : (shift_right ? (osr >> n) : (osr << n));
  wire [15:0] out_w = window(out_base, out_count, out_bits[7:0]);

  reg jmp_take;
  always @(*) begin
    case (arg[11:9])
      3'd0: jmp_take = 1'b1;
      3'd1: jmp_take = (x == 16'd0);
      3'd2: jmp_take = (x != 16'd0);
      3'd3: jmp_take = (y == 16'd0);
      3'd4: jmp_take = (y != 16'd0);
      default: jmp_take = 1'b0;
    endcase
  end

  wire exec = run & running & (delay_cnt == 8'd0);
  wire stall = (op == 4'd2) & tx_empty;
  assign tx_pop = exec & (op == 4'd2) & ~tx_empty;

  wire [AW-1:0] pc_next = (!run || !running)           ? {AW{1'b0}} :
                          (delay_cnt != 8'd0 || stall) ? pc :
                          (op == 4'd0 && jmp_take)     ? arg[AW-1:0] : pc + 1'b1;
  always @(posedge clk) instr <= imem[pc_next];

  always @(posedge clk) begin
    if (!rst_n) begin
      pc        <= {AW{1'b0}};
      delay_cnt <= 8'd0;
      x         <= 16'd0;
      y         <= 16'd0;
      osr       <= 32'd0;
      running   <= 1'b0;
      pins_out  <= 8'd0;
      pins_oe   <= 8'd0;
    end else begin
      running <= run;
      pc      <= pc_next;
      if (!run || !running) begin
        // Stopped, or the first clock after start: (re)start cleanly from PC 0.
        delay_cnt <= 8'd0;
      end else if (delay_cnt != 8'd0) begin
        delay_cnt <= delay_cnt - 1'b1;
      end else if (!stall) begin
        delay_cnt <= delay;
        case (op)
          4'd0: begin  // JMP
            if (arg[11:9] == 3'd2) x <= x - 1'b1;
            if (arg[11:9] == 3'd4) y <= y - 1'b1;
          end
          4'd1: begin  // SET
            case (arg[11:10])
              2'd0: pins_out <= (pins_out & ~set_w[15:8]) | set_w[7:0];
              2'd1: pins_oe <= (pins_oe & ~set_w[15:8]) | set_w[7:0];
              2'd2: x <= {6'd0, arg[9:0]};
              2'd3: y <= {6'd0, arg[9:0]};
            endcase
          end
          4'd2: osr <= tx_data;  // PULL
          4'd3: begin  // OUT
            osr <= osr_next;
            case (arg[11:9])
              3'd0: pins_out <= (pins_out & ~out_w[15:8]) | out_w[7:0];
              3'd1: pins_oe <= (pins_oe & ~out_w[15:8]) | out_w[7:0];
              3'd2: x <= out_bits[15:0];
              3'd3: y <= out_bits[15:0];
              default: ;
            endcase
          end
          default: ;
        endcase
      end
    end
  end

  assign pc_out = pc;

endmodule
