/*
 * Copyright (c) 2026 Yousef Alaaeldin
 * SPDX-License-Identifier: Apache-2.0
 *
 * Host port: an SPI slave (mode 0, MSB first, CS active low) the RP2350 uses to load programs and set registers.
 * The pins come from outside the chip, so they are synchronised (2 flops) before use; the host SPI clock must stay
 * below about clk/8 (7.5 MHz at 60 MHz).
 *
 * Frame = one CS-low period. Byte 0 is a command:
 *   0x01 WRITE_IMEM  addr, then 3 bytes per 24-bit word (big-endian); the address auto-increments per word.
 *   0x02 WRITE_REG   index, then 1 byte per register; the index auto-increments per byte.
 *   0x03 WRITE_FIFO  4 bytes per 32-bit word (big-endian), each word pushed into the TX FIFO.
 *   0x04 READ_FIFO   then clock 4 bytes per word: MISO returns RX FIFO words, MSB first (0 when it is empty).
 *                    A word is popped when the host clocks its first bit, so stopping at a word boundary loses nothing.
 * Unknown commands are ignored until CS rises.
 * MISO: the status byte, latched when CS falls, is shifted out MSB first during the first byte of every frame
 * (changed after each falling SCK edge, so the host samples it on the rising edge as usual); then 0, or RX words.
 */

`default_nettype none

module host_spi #(
    parameter AW = 6  // instruction memory address width
) (
    input  wire          clk,
    input  wire          rst_n,
    input  wire          sck_pin,
    input  wire          mosi_pin,
    input  wire          cs_n_pin,
    output wire          miso,
    // instruction memory write port
    output reg           imem_we,
    output reg  [AW-1:0] imem_waddr,
    output reg  [23:0]   imem_wdata,
    // register write port
    output reg           reg_we,
    output reg  [7:0]    reg_waddr,
    output reg  [7:0]    reg_wdata,
    // TX FIFO write port
    output reg           fifo_we,
    output reg  [31:0]   fifo_wdata,
    // RX FIFO read port
    input  wire          rx_empty,
    input  wire [31:0]   rx_rdata,
    output reg           rx_pop,
    // status byte returned on MISO
    input  wire [7:0]    status
);

  reg [2:0] sck_s, cs_s;
  reg [1:0] mosi_s;
  always @(posedge clk) begin
    if (!rst_n) begin
      sck_s  <= 3'b000;
      cs_s   <= 3'b111;
      mosi_s <= 2'b00;
    end else begin
      sck_s  <= {sck_s[1:0], sck_pin};
      cs_s   <= {cs_s[1:0], cs_n_pin};
      mosi_s <= {mosi_s[0], mosi_pin};
    end
  end
  wire sck_rise = sck_s[1] & ~sck_s[2];
  wire sck_fall = ~sck_s[1] & sck_s[2];
  wire cs_fall  = ~cs_s[1] & cs_s[2];
  wire cs_act   = ~cs_s[1];
  // mosi_s[1] is aligned with sck_s[1]: the MOSI value the host held at its SCK rising edge.

  localparam S_CMD = 3'd0, S_IADDR = 3'd1, S_IDATA = 3'd2, S_RADDR = 3'd3, S_RDATA = 3'd4, S_IGNORE = 3'd5,
             S_FDATA = 3'd6, S_RFIFO = 3'd7;

  reg [2:0] state;
  reg [2:0] bitcnt;
  reg [6:0] shreg;
  reg [1:0] bytecnt;  // byte within a 24- or 32-bit word
  reg [23:0] wordhi;
  reg [31:0] miso_sh;
  reg rd_load;    // load the next RX word at the next falling SCK
  reg rd_loaded;  // a real RX word is in miso_sh: pop it at the next rising SCK
  wire [7:0] byte_in = {shreg, mosi_s[1]};
  wire byte_done = cs_act & sck_rise & (bitcnt == 3'd7);

  always @(posedge clk) begin
    if (!rst_n) begin
      state      <= S_CMD;
      bitcnt     <= 3'd0;
      shreg      <= 7'd0;
      bytecnt    <= 2'd0;
      wordhi     <= 16'd0;
      imem_we    <= 1'b0;
      imem_waddr <= {AW{1'b0}};
      imem_wdata <= 24'd0;
      reg_we     <= 1'b0;
      reg_waddr  <= 8'd0;
      reg_wdata  <= 8'd0;
      fifo_we    <= 1'b0;
      fifo_wdata <= 32'd0;
      miso_sh    <= 32'd0;
      rd_load    <= 1'b0;
      rd_loaded  <= 1'b0;
      rx_pop     <= 1'b0;
    end else begin
      fifo_we <= 1'b0;
      rx_pop  <= 1'b0;
      if (cs_fall) begin
        miso_sh   <= {status, 24'd0};
        rd_load   <= 1'b0;
        rd_loaded <= 1'b0;
      end else if (cs_act & sck_fall) begin
        if (rd_load) begin
          miso_sh   <= rx_empty ? 32'd0 : rx_rdata;
          rd_loaded <= ~rx_empty;
          rd_load   <= 1'b0;
        end else begin
          miso_sh <= {miso_sh[30:0], 1'b0};
        end
      end else if (cs_act & sck_rise & rd_loaded) begin
        rx_pop    <= 1'b1;
        rd_loaded <= 1'b0;
      end
      if (!cs_act) begin
        rd_load   <= 1'b0;
        rd_loaded <= 1'b0;
      end
      // Advance the write addresses one clock after a write.
      if (imem_we) imem_waddr <= imem_waddr + 1'b1;
      if (reg_we) reg_waddr <= reg_waddr + 1'b1;
      imem_we <= 1'b0;
      reg_we  <= 1'b0;
      if (!cs_act) begin
        state   <= S_CMD;
        bitcnt  <= 3'd0;
        bytecnt <= 2'd0;
      end else if (sck_rise) begin
        bitcnt <= bitcnt + 1'b1;
        shreg  <= byte_in[6:0];
      end
      if (byte_done) begin
        case (state)
          S_CMD: begin
            bytecnt <= 2'd0;
            state   <= (byte_in == 8'h01) ? S_IADDR : (byte_in == 8'h02) ? S_RADDR :
                       (byte_in == 8'h03) ? S_FDATA : (byte_in == 8'h04) ? S_RFIFO : S_IGNORE;
            if (byte_in == 8'h04) rd_load <= 1'b1;
          end
          S_RFIFO: begin
            if (bytecnt == 2'd3) rd_load <= 1'b1;
            bytecnt <= bytecnt + 1'b1;
          end
          S_IADDR: begin
            imem_waddr <= byte_in[AW-1:0];
            bytecnt    <= 2'd0;
            state      <= S_IDATA;
          end
          S_IDATA: begin
            if (bytecnt == 2'd2) begin
              imem_wdata <= {wordhi[15:0], byte_in};
              imem_we    <= 1'b1;
              bytecnt    <= 2'd0;
            end else begin
              wordhi  <= {wordhi[15:0], byte_in};
              bytecnt <= bytecnt + 1'b1;
            end
          end
          S_FDATA: begin
            if (bytecnt == 2'd3) begin
              fifo_wdata <= {wordhi, byte_in};
              fifo_we    <= 1'b1;
            end else begin
              wordhi <= {wordhi[15:0], byte_in};
            end
            bytecnt <= bytecnt + 1'b1;
          end
          S_RADDR: begin
            reg_waddr <= byte_in;
            state     <= S_RDATA;
          end
          S_RDATA: begin
            reg_wdata <= byte_in;
            reg_we    <= 1'b1;
          end
          default: ;
        endcase
      end
    end
  end

  assign miso = miso_sh[31];

endmodule
