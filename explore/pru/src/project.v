/*
 * Copyright (c) 2026 Yousef Alaaeldin
 * SPDX-License-Identifier: Apache-2.0
 *
 * D2 pru prototype top level (explore/pru; host port, FIFOs and registers copied from explore/pio). Same module name and ports as src/, so it can be promoted unchanged.
 *
 *   ui_in[0]   host SPI SCK      (mode 0)
 *   ui_in[1]   host SPI MOSI
 *   ui_in[2]   host SPI CS_N
 *   uo_out[0]  host SPI MISO     (status byte during the first byte of each frame)
 *   uio[7:0]   engine pins: uio_out = engine pin values, uio_oe = engine pin directions (1 = drive);
 *              uio_in is synchronised (2 flops) before the engine sees it, so IN reads a pin 2 clocks late
 *
 * Registers (host command 0x02):
 *   0 CTRL    bit 0: run engine 0 (a rising edge restarts it at PC 0)
 *   1 SETCFG  [2:0] SET pin base, [7:4] SET pin count (1-8, 0 = 8)
 *   2 OUTCFG  [2:0] OUT pin base, [7:4] OUT pin count (1-8, 0 = 8)
 *   3 SHIFTCFG bit 0: OUT shifts right (LSB first; reset 1), 0 = left (MSB first)
 *              bit 1: IN shifts right (new bits enter at the MSB end; reset 1), 0 = left (enter at the LSB end)
 *   4 INCFG   [2:0] IN pin base
 *   5 SIDECFG [2:0] side-set pin base, [5:4] side-set pin count (0 = off, 1, 2), bit 7: side-set drives directions
 *   6 JMPCFG  [2:0] JMP pin (JMP cond 5), relative to the IN base
 *   7 CLKDIV_LO, 8 CLKDIV_HI: 16-bit clock divider (0 or 1 = every clock; N = act on every Nth clock)
 * Host command 0x03 pushes 32-bit words into a 4-deep TX FIFO (words sent while it is full are dropped);
 * command 0x04 reads words from a 4-deep RX FIFO the engine fills with PUSH.
 * Status byte: bit 0 TX FIFO full, bit 1 TX FIFO empty, [4:2] TX FIFO level (0-4), bit 5 RX FIFO not empty,
 * bit 6 RX FIFO full, bit 7 engine 0 running.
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
  wire          rx_pop_host;
  wire          rxf_empty;
  wire [31:0]   rxf_head;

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
      .rx_empty  (rxf_empty),
      .rx_rdata  (rxf_head),
      .rx_pop    (rx_pop_host),
      .status    (status)
  );

  reg [7:0] ctrl;
  reg [7:0] setcfg, outcfg, shiftcfg, incfg, sidecfg, jmpcfg, div_lo, div_hi;
  always @(posedge clk) begin
    if (!rst_n) begin
      ctrl     <= 8'd0;
      setcfg   <= 8'h80;  // base 0, count 8
      outcfg   <= 8'h80;
      shiftcfg <= 8'h03;  // OUT and IN shift right (LSB first)
      incfg    <= 8'h00;
      sidecfg  <= 8'h00;  // side-set off
      jmpcfg   <= 8'h00;
      div_lo   <= 8'h00;  // full speed
      div_hi   <= 8'h00;
    end else if (reg_we) begin
      case (reg_waddr)
        8'd0: ctrl <= reg_wdata;
        8'd1: setcfg <= reg_wdata;
        8'd2: outcfg <= reg_wdata;
        8'd3: shiftcfg <= reg_wdata;
        8'd4: incfg <= reg_wdata;
        8'd5: sidecfg <= reg_wdata;
        8'd6: jmpcfg <= reg_wdata;
        8'd7: div_lo <= reg_wdata;
        8'd8: div_hi <= reg_wdata;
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

  // RX FIFO: 4 x 32 bits, engine 0 pushes, host reads.
  reg [31:0] rxf[0:3];
  reg [1:0] rxf_rd, rxf_wr;
  reg [2:0] rxf_level;
  wire rxf_full = (rxf_level == 3'd4);
  assign rxf_empty = (rxf_level == 3'd0);
  wire rx_push;
  wire [31:0] rx_data;
  wire rxf_pop = rx_pop_host & ~rxf_empty;
  always @(posedge clk) begin
    if (!rst_n) begin
      rxf_rd    <= 2'd0;
      rxf_wr    <= 2'd0;
      rxf_level <= 3'd0;
    end else begin
      if (rx_push) begin
        rxf[rxf_wr] <= rx_data;
        rxf_wr <= rxf_wr + 1'b1;
      end
      if (rxf_pop) rxf_rd <= rxf_rd + 1'b1;
      rxf_level <= rxf_level + {2'd0, rx_push} - {2'd0, rxf_pop};
    end
  end
  assign rxf_head = rxf[rxf_rd];

  assign status = {ctrl[0], rxf_full, ~rxf_empty, txf_level, txf_empty, txf_full};

  // Engine pin inputs come from outside the chip: synchronise them (L1).
  reg [7:0] pin_s1, pin_s2;
  always @(posedge clk) begin
    if (!rst_n) begin
      pin_s1 <= 8'd0;
      pin_s2 <= 8'd0;
    end else begin
      pin_s1 <= uio_in;
      pin_s2 <= pin_s1;
    end
  end

  wire [7:0] pins_out, pins_oe;
  wire [AW-1:0] pc;

  pru_core #(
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
      .out_right (shiftcfg[0]),
      .in_base   (incfg[2:0]),
      .in_right  (shiftcfg[1]),
      .side_base (sidecfg[2:0]),
      .side_count(sidecfg[5:4]),
      .side_dirs (sidecfg[7]),
      .jmp_pin   (jmpcfg[2:0]),
      .clkdiv    ({div_hi, div_lo}),
      .tx_empty  (txf_empty),
      .tx_data   (txf[txf_rd]),
      .tx_pop    (tx_pop),
      .rx_full   (rxf_full),
      .rx_push   (rx_push),
      .rx_data   (rx_data),
      .pins_in   (pin_s2),
      .pins_out  (pins_out),
      .pins_oe   (pins_oe),
      .pc_out    (pc)
  );

  assign uo_out  = {7'b0, miso};
  assign uio_out = pins_out;
  assign uio_oe  = pins_oe;

  wire _unused = &{ena, ui_in[7:3], pc, ctrl[7:1], shiftcfg[7:2], incfg[7:3], sidecfg[6], jmpcfg[7:3], 1'b0};

endmodule
