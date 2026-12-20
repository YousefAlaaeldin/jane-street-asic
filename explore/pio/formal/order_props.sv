// R116 (V2): FIFO order on D1's top level. A word leaves each FIFO unchanged, and only after exactly the words that
// were in the FIFO ahead of it (first in, first out). The RTL is not touched (GUARDRAILS rule 6): run.sh maps the
// memories to flip-flops and makes the signals on the "expose:" line ports of the top module (yosys `expose`).
//
// Method: a one-word scoreboard. The free inputs pick_tx / pick_rx choose, at any push, one word to follow. The
// scoreboard keeps its value and how many words are ahead of it; each pop lowers that count, and the pop that
// takes the followed word must happen when the count is 0 and must deliver the same value. Because the solver
// may follow any word of any input sequence, this proves order and integrity for every word.
// expose: txf_level txf_rd txf_wr txf_push tx_pop fifo_wdata u_eng0.tx_data txf?[0123]? rxf_level rxf_rd rxf_wr rx_push rx_data rxf_pop rxf_head rxf?[0123]?
module formal_top (
    input wire       clk,
    input wire       rst_n,
    input wire       ena,
    input wire [7:0] ui_in,
    input wire [7:0] uio_in,
    input wire       pick_tx,
    input wire       pick_rx
);
  wire [7:0] uo_out, uio_out, uio_oe;
  wire [2:0] txf_level, rxf_level;
  wire [1:0] txf_rd, txf_wr, rxf_rd, rxf_wr;
  wire txf_push, tx_pop, rx_push, rxf_pop;
  wire [31:0] fifo_wdata, eng_tx_data, rx_data, rxf_head;
  wire [31:0] t0, t1, t2, t3, r0, r1, r2, r3;

  tt_um_yousefalaaeldin_protoemu dut (
      .ui_in(ui_in), .uo_out(uo_out), .uio_in(uio_in), .uio_out(uio_out), .uio_oe(uio_oe), .ena(ena), .clk(clk),
      .rst_n(rst_n),
      .txf_level(txf_level), .txf_rd(txf_rd), .txf_wr(txf_wr), .txf_push(txf_push), .tx_pop(tx_pop),
      .fifo_wdata(fifo_wdata), .\u_eng0.tx_data (eng_tx_data), .\txf[0] (t0), .\txf[1] (t1), .\txf[2] (t2), .\txf[3] (t3),
      .rxf_level(rxf_level), .rxf_rd(rxf_rd), .rxf_wr(rxf_wr), .rx_push(rx_push), .rx_data(rx_data),
      .rxf_pop(rxf_pop), .rxf_head(rxf_head), .\rxf[0] (r0), .\rxf[1] (r1), .\rxf[2] (r2), .\rxf[3] (r3)
  );

  function [31:0] word(input [1:0] i, input [31:0] w0, input [31:0] w1, input [31:0] w2, input [31:0] w3);
    word = (i == 2'd0) ? w0 : (i == 2'd1) ? w1 : (i == 2'd2) ? w2 : w3;
  endfunction

  // TX: the host pushes (txf_push, fifo_wdata), engine 0 pops; tx_head is the word the engine is given.
  wire [31:0] tx_head = eng_tx_data;
  reg tx_trk;
  reg [31:0] tx_val;
  reg [2:0] tx_ahead;
  always @(posedge clk) begin
    if (!rst_n) tx_trk <= 1'b0;
    else if (tx_trk) begin
      if (tx_pop) begin
        if (tx_ahead == 3'd0) tx_trk <= 1'b0;
        else tx_ahead <= tx_ahead - 3'd1;
      end
    end else if (txf_push && pick_tx) begin
      tx_trk   <= 1'b1;
      tx_val   <= fifo_wdata;
      tx_ahead <= txf_level - {2'd0, tx_pop};
    end
  end

  // RX: engine 0 pushes (rx_push, rx_data), the host pops the head rxf_head.
  reg rx_trk;
  reg [31:0] rx_val;
  reg [2:0] rx_ahead;
  always @(posedge clk) begin
    if (!rst_n) rx_trk <= 1'b0;
    else if (rx_trk) begin
      if (rxf_pop) begin
        if (rx_ahead == 3'd0) rx_trk <= 1'b0;
        else rx_ahead <= rx_ahead - 3'd1;
      end
    end else if (rx_push && pick_rx) begin
      rx_trk   <= 1'b1;
      rx_val   <= rx_data;
      rx_ahead <= rxf_level - {2'd0, rxf_pop};
    end
  end

  always @(*) begin
    if (rst_n) begin
      // supporting invariants (also proven in fifo_props.sv)
      assert (txf_level <= 3'd4);
      assert (rxf_level <= 3'd4);
      assert (txf_wr == txf_rd + txf_level[1:0]);
      assert (rxf_wr == rxf_rd + rxf_level[1:0]);
      // the followed word is still inside the FIFO, behind exactly tx_ahead words, and unchanged
      if (tx_trk) begin
        assert (tx_ahead < txf_level);
        assert (word(txf_rd + tx_ahead[1:0], t0, t1, t2, t3) == tx_val);
        // the pop that takes it comes after all the words ahead of it, and delivers its value
        if (tx_pop && tx_ahead == 3'd0) assert (tx_head == tx_val);
      end
      if (rx_trk) begin
        assert (rx_ahead < rxf_level);
        assert (word(rxf_rd + rx_ahead[1:0], r0, r1, r2, r3) == rx_val);
        if (rxf_pop && rx_ahead == 3'd0) assert (rxf_head == rx_val);
      end
    end
  end
endmodule
