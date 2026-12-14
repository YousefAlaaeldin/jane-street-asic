`default_nettype none
`timescale 1ns / 1ps
// Wires a testbench-driven bus straight back out, so protocol models can be tested against each other
// (for example UartSource -> UartSink) without any design in between.
module loopback (
    input  wire       clk,
    input  wire [7:0] drive,
    output wire [7:0] sense
);
  assign sense = drive;
  initial begin
    $dumpfile("loopback.fst");
    $dumpvars(0, loopback);
  end
endmodule
