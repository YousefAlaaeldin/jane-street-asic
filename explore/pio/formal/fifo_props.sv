// R115 (V2): FIFO properties of D1's top level. The RTL is not touched (GUARDRAILS rule 6): run.sh makes the
// signals named on the "expose:" line ports of the top module (yosys `expose`), and this wrapper reads them.
// expose: txf_level txf_rd txf_wr rxf_level rxf_rd rxf_wr status
module formal_top (
    input wire       clk,
    input wire       rst_n,
    input wire       ena,
    input wire [7:0] ui_in,
    input wire [7:0] uio_in
);
  wire [7:0] uo_out, uio_out, uio_oe, status;
  wire [2:0] txf_level, rxf_level;
  wire [1:0] txf_rd, txf_wr, rxf_rd, rxf_wr;

  tt_um_yousefalaaeldin_protoemu dut (
      .ui_in(ui_in), .uo_out(uo_out), .uio_in(uio_in), .uio_out(uio_out), .uio_oe(uio_oe), .ena(ena), .clk(clk),
      .rst_n(rst_n), .txf_level(txf_level), .txf_rd(txf_rd), .txf_wr(txf_wr), .rxf_level(rxf_level),
      .rxf_rd(rxf_rd), .rxf_wr(rxf_wr), .status(status)
  );

  always @(*) begin
    if (rst_n) begin
      // each FIFO holds 0-4 words, and its pointers agree with its level
      assert (txf_level <= 3'd4);
      assert (rxf_level <= 3'd4);
      assert (txf_wr == txf_rd + txf_level[1:0]);
      assert (rxf_wr == rxf_rd + rxf_level[1:0]);
      // the status byte tells the host the truth
      assert (status[0] == (txf_level == 3'd4));
      assert (status[1] == (txf_level == 3'd0));
      assert (status[4:2] == txf_level);
      assert (status[5] == (rxf_level != 3'd0));
      assert (status[6] == (rxf_level == 3'd4));
    end
  end
endmodule
