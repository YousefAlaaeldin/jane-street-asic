/*
 * Copyright (c) 2026 Yousef Alaaeldin
 * SPDX-License-Identifier: Apache-2.0
 *
 * Protocol emulator top level (Jane Street protocol emulator ASIC competition).
 *
 * Milestone 1: a UART transmitter on uo_out[0].
 *   ui_in[7:0] : byte to send
 *   uio_in[0]  : SEND, a rising edge starts a transmission
 *   uo_out[0]  : UART TX, 115200 baud 8N1 at the 60 MHz demo-board clock
 *   uo_out[1]  : BUSY
 */

`default_nettype none

module tt_um_yousefalaaeldin_protoemu (
    input  wire [7:0] ui_in,    // Dedicated inputs
    output wire [7:0] uo_out,   // Dedicated outputs
    input  wire [7:0] uio_in,   // IOs: Input path
    output wire [7:0] uio_out,  // IOs: Output path
    output wire [7:0] uio_oe,   // IOs: Enable path (active high: 0=input, 1=output)
    input  wire       ena,      // always 1 when the design is powered, so you can ignore it
    input  wire       clk,      // clock
    input  wire       rst_n     // reset_n - low to reset
);

  // SEND comes from outside the chip, so synchronise it before edge-detecting.
  reg [2:0] send_sync;
  always @(posedge clk) begin
    if (!rst_n) send_sync <= 3'b000;
    else        send_sync <= {send_sync[1:0], uio_in[0]};
  end
  wire send_rise = send_sync[1] & ~send_sync[2];

  wire tx;
  wire busy;

  uart_tx #(
      .CLKS_PER_BIT(521)
  ) u_uart_tx (
      .clk  (clk),
      .rst_n(rst_n),
      .start(send_rise),
      .data (ui_in),
      .tx   (tx),
      .busy (busy)
  );

  assign uo_out  = {6'b0, busy, tx};
  assign uio_out = 8'b0;
  assign uio_oe  = 8'b0;  // all bidirectional pins are inputs for now

  // List all unused inputs to prevent warnings
  wire _unused = &{ena, uio_in[7:1], 1'b0};

endmodule
