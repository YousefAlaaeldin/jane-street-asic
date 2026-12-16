/*
 * Copyright (c) 2026 Yousef Alaaeldin
 * SPDX-License-Identifier: Apache-2.0
 *
 * D2 pru: one small deterministic core with I/O instructions. Same ports, program memory size (32 x 24 bits),
 * host port and FIFOs as D1's pio_engine, so only the core differs. Every instruction takes exactly 1 clock, branch
 * taken or not; only DELAY, WAIT, PULL and PUSH take longer (they stall).
 *
 * State: r0-r7 (16 bits; r0 reads as 0), carry C, pins (values, directions).
 * Instruction (24 bits): [23:20] op, [19:17] a, [16:14] b, [13:0] imm
 *   0  LDI   r[a] = imm (0-16383)
 *   1  ALU   r[a] = r[a] op r[b], op = imm[2:0]: 0 add, 1 sub, 2 and, 3 or, 4 xor, 5 mov (r[a] = r[b]),
 *            6-7 no change                                                                             (R022)
 *   2  ADDI  r[a] = r[a] + sign-extended imm
 *   3  SHIFT r[a] shifted by 1, imm[0] 0 right / 1 left; bit in: imm[2:1] 0 zero, 1 C, 2 pin imm[5:3]
 *            (synchronised); C = bit shifted out                                                       (R020)
 *   4  PIN   pin imm[2:0]: imm[4:3] 0 clear, 1 set, 2 = C, 3 = not C; imm[5] 0 value, 1 direction
 *   5  PINW  imm[1:0]: 0 pins = r[a][7:0], 1 directions = r[a][7:0], 2 r[a] = pins (synchronised), 3 none (R022)
 *   6  BRA   to imm[4:0] if cond imm[8:6]: 0 always, 1 r[b] == 0, 2 r[b] != 0, 3 C, 4 not C,
 *            5 pin imm[11:9] high, 6 pin imm[11:9] low, 7 never (pins synchronised)                   (R022)
 *   7  DJNZ  r[a] = r[a] - 1; branch to imm[4:0] if the result is not 0 (so r[a] = N loops N times)
 *   8  WAIT  stall until pin imm[2:0] (synchronised) == imm[3]                                           (R022)
 *   9  PULL  r[a] = TX FIFO word [15:0]; stalls while empty                                              (R020)
 *   10 PUSH  RX FIFO = {16'b0, r[a]}; stalls while full                                                  (R020)
 *   11 DELAY stall for imm extra clocks (1 + imm in all)
 *   12-15 reserved: no-op
 *
 * Fetch as in D1: `instr` holds imem[pc] and is loaded with imem[pc_next] in the clock pc moves.
 */

`default_nettype none

module pru_core #(
    parameter AW = 5
) (
    input  wire          clk,
    input  wire          rst_n,
    input  wire          run,
    input  wire          imem_we,
    input  wire [AW-1:0] imem_waddr,
    input  wire [23:0]   imem_wdata,
    // D1 configuration inputs, kept so the top is unchanged; unused by D2
    input  wire [2:0]    set_base,
    input  wire [3:0]    set_count,
    input  wire [2:0]    out_base,
    input  wire [3:0]    out_count,
    input  wire          out_right,
    input  wire [2:0]    in_base,
    input  wire          in_right,
    input  wire [2:0]    side_base,
    input  wire [1:0]    side_count,
    input  wire          side_dirs,
    input  wire [2:0]    jmp_pin,
    input  wire [15:0]   clkdiv,
    // FIFOs
    input  wire          tx_empty,
    input  wire [31:0]   tx_data,
    output wire          tx_pop,
    input  wire          rx_full,
    output wire          rx_push,
    output wire [31:0]   rx_data,
    // pins
    input  wire [7:0]    pins_in,
    output reg  [7:0]    pins_out,
    output reg  [7:0]    pins_oe,
    output wire [AW-1:0] pc_out
);

  localparam DEPTH = 1 << AW;

  reg [23:0] imem[0:DEPTH-1];
  always @(posedge clk) begin
    if (imem_we) imem[imem_waddr] <= imem_wdata;
  end

  reg [AW-1:0] pc;
  reg [23:0] instr;
  reg [13:0] wait_cnt;  // DELAY countdown
  reg running;
  reg [15:0] r[1:7];
  reg carry;

  wire [3:0] op = instr[23:20];
  wire [2:0] a = instr[19:17];
  wire [2:0] b = instr[16:14];
  wire [13:0] imm = instr[13:0];

  wire [15:0] ra = (a == 3'd0) ? 16'd0 : r[a];
  wire [15:0] rb = (b == 3'd0) ? 16'd0 : r[b];

  // Branch decision: single-register tests only, so the path in front of the memory read stays short.
  reg bra_take;
  always @(*) begin
    case (imm[8:6])
      3'd0: bra_take = 1'b1;
      3'd1: bra_take = (rb == 16'd0);
      3'd2: bra_take = (rb != 16'd0);
      3'd3: bra_take = carry;
      3'd4: bra_take = ~carry;
      3'd5: bra_take = pins_in[imm[11:9]];
      3'd6: bra_take = ~pins_in[imm[11:9]];
      default: bra_take = 1'b0;
    endcase
  end
  wire djnz_take = (ra != 16'd1);  // r[a] - 1 != 0

  wire active = run & running;
  // DELAY: the first clock loads the countdown; the instruction completes when it reaches 0.
  reg in_delay;
  wire delay_done = in_delay && (wait_cnt == 14'd0);
  wire stall = ((op == 4'd11) && (imm != 14'd0) && !delay_done) || ((op == 4'd9) && tx_empty) ||
               ((op == 4'd10) && rx_full) || ((op == 4'd8) && (pins_in[imm[2:0]] != imm[3]));
  wire exec = active && !stall;

  wire [AW-1:0] pc_next = !active                                 ? {AW{1'b0}} :
                          stall                                   ? pc :
                          ((op == 4'd6 && bra_take) || (op == 4'd7 && djnz_take)) ? imm[AW-1:0] :
                          pc + 1'b1;
  always @(posedge clk) instr <= imem[pc_next];

  assign tx_pop = exec && (op == 4'd9);
  assign rx_push = exec && (op == 4'd10);
  assign rx_data = {16'd0, ra};

  // SHIFT by 1 through the carry.
  wire shift_in = (imm[2:1] == 2'd1) ? carry : (imm[2:1] == 2'd2) ? pins_in[imm[5:3]] : 1'b0;
  wire [15:0] shifted = imm[0] ? {ra[14:0], shift_in} : {shift_in, ra[15:1]};
  wire shift_out = imm[0] ? ra[15] : ra[0];
  wire pin_val = imm[4] ? (carry ^ imm[3]) : imm[3];  // 0 clear, 1 set, 2 = C, 3 = not C

  reg [15:0] alu;
  always @(*) begin
    case (imm[2:0])
      3'd0: alu = ra + rb;
      3'd1: alu = ra - rb;
      3'd2: alu = ra & rb;
      3'd3: alu = ra | rb;
      3'd4: alu = ra ^ rb;
      3'd5: alu = rb;
      default: alu = ra;
    endcase
  end

  integer i;
  always @(posedge clk) begin
    if (!rst_n) begin
      pc       <= {AW{1'b0}};
      running  <= 1'b0;
      wait_cnt <= 14'd0;
      in_delay <= 1'b0;
      pins_out <= 8'd0;
      pins_oe  <= 8'd0;
      carry    <= 1'b0;
      for (i = 1; i < 8; i = i + 1) r[i] <= 16'd0;
    end else begin
      running <= run;
      pc      <= pc_next;
      if (!active) begin
        in_delay <= 1'b0;
      end else if (op == 4'd11 && imm != 14'd0) begin
        if (!in_delay) begin
          in_delay <= 1'b1;
          wait_cnt <= imm - 1'b1;
        end else if (wait_cnt != 14'd0) begin
          wait_cnt <= wait_cnt - 1'b1;
        end else begin
          in_delay <= 1'b0;
        end
      end
      if (exec) begin
        case (op)
          4'd0: if (a != 3'd0) r[a] <= {2'd0, imm};
          4'd1: if (a != 3'd0) r[a] <= alu;
          4'd2: if (a != 3'd0) r[a] <= ra + {{2{imm[13]}}, imm};
          4'd3: begin
            if (a != 3'd0) r[a] <= shifted;
            carry <= shift_out;
          end
          4'd4: begin
            if (!imm[5]) pins_out[imm[2:0]] <= pin_val;
            else pins_oe[imm[2:0]] <= pin_val;
          end
          4'd9: if (a != 3'd0) r[a] <= tx_data[15:0];
          4'd5: begin
            if (imm[1:0] == 2'd0) pins_out <= ra[7:0];
            if (imm[1:0] == 2'd1) pins_oe <= ra[7:0];
            if (imm[1:0] == 2'd2 && a != 3'd0) r[a] <= {8'd0, pins_in};
          end
          4'd7: if (a != 3'd0) r[a] <= ra - 1'b1;
          default: ;
        endcase
      end
    end
  end

  assign pc_out = pc;

  wire _unused = &{set_base, set_count, out_base, out_count, out_right, in_base, in_right, side_base, side_count,
                   side_dirs, jmp_pin, clkdiv, tx_data[31:16], b, 1'b0};

endmodule
