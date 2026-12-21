`timescale 1ns/1ps
// Smoke test for SKB-Stream: random traffic with backpressure, checks order and count only.
module tb_skb_smoke;
  logic clk = 0, rst_n = 0; always #5 clk = ~clk;
  logic s_valid = 0, s_last = 0, m_ready = 0; logic [31:0] s_data = 0; wire s_ready, m_valid, m_last; wire [31:0] m_data;
  skb_stream dut (.clk(clk), .rst_n(rst_n), .s_valid(s_valid), .s_ready(s_ready), .s_data(s_data), .s_last(s_last),
                  .m_valid(m_valid), .m_ready(m_ready), .m_data(m_data), .m_last(m_last));
  integer seed = 1, sent = 0, got = 0, bad = 0, cyc; logic [31:0] next_out = 0; logic accepted = 0;
  // transfers are counted on the rising edge, where the handshake happens
  always @(posedge clk) if (rst_n) begin
    accepted = s_valid && s_ready; if (accepted) sent = sent + 1;
    if (m_valid && m_ready) begin if (m_data !== next_out) bad = bad + 1; next_out = next_out + 1; got = got + 1; end
  end
  initial begin
    if ($value$plusargs("SEED=%d", seed)) ;
    repeat (3) @(negedge clk); rst_n = 1;
    for (cyc = 0; cyc < 400; cyc = cyc + 1) begin
      @(negedge clk);
      if (accepted) s_data = s_data + 1;
      if (!s_valid || accepted) s_valid = ($random(seed) & 1);   // the source holds a beat until it is accepted
      m_ready = (($random(seed) & 3) == 0);                        // sink mostly stalled: the buffer fills often
    end
    @(negedge clk); s_valid = 0; m_ready = 1; repeat (10) @(negedge clk);
    if (bad == 0 && got == sent && sent > 20) $display("TEST PASSED (%0d beats)", got); else $display("TEST FAILED sent %0d got %0d errors %0d", sent, got, bad);
    $finish;
  end
endmodule
