/*
 * Copyright (c) 2026 Yousef Alaaeldin
 * SPDX-License-Identifier: Apache-2.0
 *
 * Fixed-function UART transmitter: 8 data bits, no parity, 1 stop bit (8N1).
 * Milestone 1 of the protocol emulator: prove the pin-level timing path
 * before replacing it with a programmable engine.
 */

`default_nettype none

module uart_tx #(
    parameter integer CLKS_PER_BIT = 521  // 60 MHz / 115200 baud ~= 520.8
) (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       start,  // one-cycle pulse; ignored while busy
    input  wire [7:0] data,
    output reg        tx,
    output wire       busy
);

  localparam integer W = $clog2(CLKS_PER_BIT);
  localparam integer LAST_INT = CLKS_PER_BIT - 1;
  localparam [W-1:0] LAST_CLK = LAST_INT[W-1:0];

  reg [W-1:0] baud_cnt;
  reg [3:0]   bits_left;  // bits still to send after the current one
  reg [8:0]   shifter;    // remaining bits, LSB goes out next: {stop, data}
  reg         active;

  assign busy = active;

  always @(posedge clk) begin
    if (!rst_n) begin
      tx        <= 1'b1;
      active    <= 1'b0;
      baud_cnt  <= {W{1'b0}};
      bits_left <= 4'd0;
      shifter   <= 9'h1FF;
    end else if (!active) begin
      tx <= 1'b1;
      if (start) begin
        tx        <= 1'b0;             // start bit
        shifter   <= {1'b1, data};     // then data LSB first, then stop bit
        bits_left <= 4'd9;
        baud_cnt  <= {W{1'b0}};
        active    <= 1'b1;
      end
    end else if (baud_cnt == LAST_CLK) begin
      baud_cnt <= {W{1'b0}};
      if (bits_left == 4'd0) begin
        active <= 1'b0;                // stop bit has been held for a full bit time
      end else begin
        tx        <= shifter[0];
        shifter   <= {1'b1, shifter[8:1]};
        bits_left <= bits_left - 4'd1;
      end
    end else begin
      baud_cnt <= baud_cnt + 1'b1;
    end
  end

endmodule
