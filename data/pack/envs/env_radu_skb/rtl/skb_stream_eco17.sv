`timescale 1ns/1ps
// SKB-Stream: two-entry valid/ready buffer with data and last.
// Spec: see skb_stream_spec.md (requirements SKB-xxx-NN).
module skb_stream #(
  parameter int W = 32
) (
  input  logic         clk,
  input  logic         rst_n,
  input  logic         s_valid,
  output logic         s_ready,
  input  logic [W-1:0] s_data,
  input  logic         s_last,
  output logic         m_valid,
  input  logic         m_ready,
  output logic [W-1:0] m_data,
  output logic         m_last
);
  logic [W:0] slot0, slot1;   // {last, data}
  logic [1:0] count;
  logic       rd_ptr, wr_ptr;
  logic       push, pop;

  assign push = s_valid && s_ready;
  assign pop  = m_valid && m_ready;
  assign s_ready = (count != 2'd2) || m_ready   // ECO-17
  assign m_valid = (count != 2'd0);
  assign {m_last, m_data} = rd_ptr ? slot1 : slot0;

  always_ff @(posedge clk or negedge rst_n) begin : p_store
    if (!rst_n) begin slot0 <= '0; slot1 <= '0; wr_ptr <= 1'b0; end
    else if (push) begin
      if (wr_ptr) slot1 <= {s_last, s_data};
      else        slot0 <= {s_last, s_data};
      wr_ptr <= ~wr_ptr;
    end
  end

  always_ff @(posedge clk or negedge rst_n) begin : p_read
    if (!rst_n) rd_ptr <= 1'b0;
    else if (pop) rd_ptr <= ~rd_ptr;
  end

  always_ff @(posedge clk or negedge rst_n) begin : p_count
    if (!rst_n) count <= 2'd0;
    else count <= count + {1'b0, push} - {1'b0, pop};
  end
endmodule
