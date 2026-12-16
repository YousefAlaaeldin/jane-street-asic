/*
 * Copyright (c) 2026 Yousef Alaaeldin
 * SPDX-License-Identifier: Apache-2.0
 *
 * One D1 engine: a small state machine running a program from a register-file instruction memory.
 * See explore/pio/README.md for the instruction set. Every instruction takes 1 + delay clocks, taken or not.
 *
 * Instruction (24 bits): [23:20] opcode, [19:12] delay, [11:0] operand
 *   0 JMP  operand [11:9] cond, [AW-1:0] target
 *          cond 0 always, 1 X==0, 2 X!=0 then X-- (X-- always happens), 3 Y==0, 4 Y!=0 then Y--, 5-7 never
 *   1 SET  operand [11:10] dest (0 pins, 1 pindirs, 2 X, 3 Y), [9:0] value
 *          pins/pindirs: value[count-1:0] goes to pins base .. base+count-1 (wrapping at 8)
 *   2-15   reserved, executes as a no-op (still takes 1 + delay clocks)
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
    input  wire [3:0]    set_count,  // 1..8 (0 behaves as 8)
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
  reg running;

  wire [23:0] instr = imem[pc];
  wire [3:0] op = instr[23:20];
  wire [7:0] delay = instr[19:12];
  wire [11:0] arg = instr[11:0];

  // SET pins / pindirs: rotate value and mask to the window [base, base+count).
  wire [7:0] cnt_mask = (set_count == 4'd0 || set_count >= 4'd8) ? 8'hFF : ((8'd1 << set_count) - 8'd1);
  wire [15:0] m2 = {cnt_mask, cnt_mask} << set_base;
  wire [15:0] v2 = {arg[7:0] & cnt_mask, arg[7:0] & cnt_mask} << set_base;
  wire [7:0] win_mask = m2[15:8];
  wire [7:0] win_val = v2[15:8];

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

  always @(posedge clk) begin
    if (!rst_n) begin
      pc        <= {AW{1'b0}};
      delay_cnt <= 8'd0;
      x         <= 16'd0;
      y         <= 16'd0;
      running   <= 1'b0;
      pins_out  <= 8'd0;
      pins_oe   <= 8'd0;
    end else begin
      running <= run;
      if (!run || !running) begin
        // Stopped, or the first clock after start: (re)start cleanly from PC 0.
        pc        <= {AW{1'b0}};
        delay_cnt <= 8'd0;
      end else if (delay_cnt != 8'd0) begin
        delay_cnt <= delay_cnt - 1'b1;
      end else begin
        delay_cnt <= delay;
        pc        <= pc + 1'b1;
        case (op)
          4'd0: begin  // JMP
            if (jmp_take) pc <= arg[AW-1:0];
            if (arg[11:9] == 3'd2) x <= x - 1'b1;
            if (arg[11:9] == 3'd4) y <= y - 1'b1;
          end
          4'd1: begin  // SET
            case (arg[11:10])
              2'd0: pins_out <= (pins_out & ~win_mask) | win_val;
              2'd1: pins_oe <= (pins_oe & ~win_mask) | win_val;
              2'd2: x <= {6'd0, arg[9:0]};
              2'd3: y <= {6'd0, arg[9:0]};
            endcase
          end
          default: ;
        endcase
      end
    end
  end

  assign pc_out = pc;

endmodule
