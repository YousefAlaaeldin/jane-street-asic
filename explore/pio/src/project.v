/*
 * Copyright (c) 2026 Yousef Alaaeldin
 * SPDX-License-Identifier: Apache-2.0
 *
 * D1 pio prototype top level (explore/pio). Same module name and ports as src/, so it can be promoted unchanged.
 *
 *   ui_in[0]   host SPI SCK      (mode 0)
 *   ui_in[1]   host SPI MOSI
 *   ui_in[2]   host SPI CS_N
 *   uo_out[0]  host SPI MISO     (0 for now)
 *   uio[7:0]   engine pins: uio_out = engine pin values, uio_oe = engine pin directions (1 = drive)
 *
 * Registers (host command 0x02):
 *   0 CTRL    bit 0: run engine 0 (a rising edge restarts it at PC 0)
 *   1 SETCFG  [2:0] SET pin base, [7:4] SET pin count (1-8, 0 = 8)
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

  localparam AW = 5;

  wire          imem_we;
  wire [AW-1:0] imem_waddr;
  wire [23:0]   imem_wdata;
  wire          reg_we;
  wire [7:0]    reg_waddr;
  wire [7:0]    reg_wdata;
  wire          miso;

  host_spi #(
      .AW(AW)
  ) u_host (
      .clk       (clk),
      .rst_n     (rst_n),
      .sck_pin   (ui_in[0]),
      .mosi_pin  (ui_in[1]),
      .cs_n_pin  (ui_in[2]),
      .miso      (miso),
      .imem_we   (imem_we),
      .imem_waddr(imem_waddr),
      .imem_wdata(imem_wdata),
      .reg_we    (reg_we),
      .reg_waddr (reg_waddr),
      .reg_wdata (reg_wdata)
  );

  reg [7:0] ctrl;
  reg [7:0] setcfg;
  always @(posedge clk) begin
    if (!rst_n) begin
      ctrl   <= 8'd0;
      setcfg <= 8'h80;  // base 0, count 8
    end else if (reg_we) begin
      case (reg_waddr)
        8'd0: ctrl <= reg_wdata;
        8'd1: setcfg <= reg_wdata;
        default: ;
      endcase
    end
  end

  wire [7:0] pins_out, pins_oe;
  wire [AW-1:0] pc;

  pio_engine #(
      .AW(AW)
  ) u_eng0 (
      .clk       (clk),
      .rst_n     (rst_n),
      .run       (ctrl[0]),
      .imem_we   (imem_we),
      .imem_waddr(imem_waddr),
      .imem_wdata(imem_wdata),
      .set_base  (setcfg[2:0]),
      .set_count (setcfg[7:4]),
      .pins_out  (pins_out),
      .pins_oe   (pins_oe),
      .pc_out    (pc)
  );

  assign uo_out  = {7'b0, miso};
  assign uio_out = pins_out;
  assign uio_oe  = pins_oe;

  wire _unused = &{ena, ui_in[7:3], uio_in, pc, 1'b0};

endmodule
