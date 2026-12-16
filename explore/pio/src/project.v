/*
 * Copyright (c) 2026 Yousef Alaaeldin
 * SPDX-License-Identifier: Apache-2.0
 *
 * D1 pio prototype top level (explore/pio). Same module name and ports as src/, so it can be promoted unchanged.
 *
 *   ui_in[0]   host SPI SCK      (mode 0)
 *   ui_in[1]   host SPI MOSI
 *   ui_in[2]   host SPI CS_N
 *   uo_out[0]  host SPI MISO     (status byte during the first byte of each frame)
 *   uio[7:0]   engine pins: uio_out = engine pin values, uio_oe = engine pin directions (1 = drive)
 *
 * Registers (host command 0x02):
 *   0 CTRL    bit 0: run engine 0 (a rising edge restarts it at PC 0)
 *   1 SETCFG  [2:0] SET pin base, [7:4] SET pin count (1-8, 0 = 8)
 *   2 OUTCFG  [2:0] OUT pin base, [7:4] OUT pin count (1-8, 0 = 8)
 *   3 SHIFTCFG bit 0: OUT shifts right (LSB first; reset value 1), 0 = left (MSB first)
 * Host command 0x03 pushes 32-bit words into a 4-deep TX FIFO (words sent while it is full are dropped).
 * Status byte: bit 0 TX FIFO full, bit 1 TX FIFO empty, [4:2] TX FIFO level (0-4), bit 7 engine 0 running.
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
  wire          fifo_we;
  wire [31:0]   fifo_wdata;
  wire [7:0]    status;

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
      .reg_wdata (reg_wdata),
      .fifo_we   (fifo_we),
      .fifo_wdata(fifo_wdata),
      .status    (status)
  );

  reg [7:0] ctrl;
  reg [7:0] setcfg, outcfg, shiftcfg;
  always @(posedge clk) begin
    if (!rst_n) begin
      ctrl     <= 8'd0;
      setcfg   <= 8'h80;  // base 0, count 8
      outcfg   <= 8'h80;
      shiftcfg <= 8'h01;  // shift right (LSB first)
    end else if (reg_we) begin
      case (reg_waddr)
        8'd0: ctrl <= reg_wdata;
        8'd1: setcfg <= reg_wdata;
        8'd2: outcfg <= reg_wdata;
        8'd3: shiftcfg <= reg_wdata;
        default: ;
      endcase
    end
  end

  // TX FIFO: 4 x 32 bits, host writes, engine 0 pops.
  reg [31:0] txf[0:3];
  reg [1:0] txf_rd, txf_wr;
  reg [2:0] txf_level;
  wire txf_full = (txf_level == 3'd4);
  wire txf_empty = (txf_level == 3'd0);
  wire tx_pop;
  wire txf_push = fifo_we & ~txf_full;
  always @(posedge clk) begin
    if (!rst_n) begin
      txf_rd    <= 2'd0;
      txf_wr    <= 2'd0;
      txf_level <= 3'd0;
    end else begin
      if (txf_push) begin
        txf[txf_wr] <= fifo_wdata;
        txf_wr <= txf_wr + 1'b1;
      end
      if (tx_pop) txf_rd <= txf_rd + 1'b1;
      txf_level <= txf_level + {2'd0, txf_push} - {2'd0, tx_pop};
    end
  end
  assign status = {ctrl[0], 2'b00, txf_level, txf_empty, txf_full};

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
      .out_base  (outcfg[2:0]),
      .out_count (outcfg[7:4]),
      .shift_right(shiftcfg[0]),
      .tx_empty  (txf_empty),
      .tx_data   (txf[txf_rd]),
      .tx_pop    (tx_pop),
      .pins_out  (pins_out),
      .pins_oe   (pins_oe),
      .pc_out    (pc)
  );

  assign uo_out  = {7'b0, miso};
  assign uio_out = pins_out;
  assign uio_oe  = pins_oe;

  wire _unused = &{ena, ui_in[7:3], uio_in, pc, ctrl[7:1], shiftcfg[7:1], 1'b0};

endmodule
