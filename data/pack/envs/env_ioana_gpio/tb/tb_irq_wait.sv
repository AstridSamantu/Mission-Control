`timescale 1ns/1ps
module tb_irq_wait; logic clk = 0; always #5 clk = ~clk;
  initial begin $display("waiting for irq ..."); wait (0); end
endmodule
