`timescale 1ns/1ps
module tb_gpio_lite;
  logic clk = 0, rst_n = 0;
  always #5 clk = ~clk;
  logic [7:0] awaddr = 0, araddr = 0; logic awvalid = 0, wvalid = 0, bready = 0, arvalid = 0, rready = 0;
  logic [31:0] wdata = 0; logic [3:0] wstrb = 0;
  wire awready, wready, bvalid, arready, rvalid; wire [1:0] bresp, rresp; wire [31:0] rdata;
  logic [31:0] hw_data_in = 0; logic hw_data_in_we = 0;
  logic [31:0] hw_set_irq_stat = 0;
  wire [31:0] reg_data_out;
  wire [31:0] reg_dir;
  wire [31:0] reg_rise_en;
  wire [31:0] reg_fall_en;
  wire [31:0] reg_debounce;
  wire irq_out;
  gpio_lite dut (.clk(clk), .rst_n(rst_n), .s_awaddr(awaddr), .s_awvalid(awvalid), .s_awready(awready), .s_wdata(wdata), .s_wstrb(wstrb), .s_wvalid(wvalid), .s_wready(wready), .s_bresp(bresp), .s_bvalid(bvalid), .s_bready(bready), .s_araddr(araddr), .s_arvalid(arvalid), .s_arready(arready), .s_rdata(rdata), .s_rresp(rresp), .s_rvalid(rvalid), .s_rready(rready), .hw_data_in(hw_data_in), .hw_data_in_we(hw_data_in_we), .hw_set_irq_stat(hw_set_irq_stat), .reg_data_out(reg_data_out), .reg_dir(reg_dir), .reg_rise_en(reg_rise_en), .reg_fall_en(reg_fall_en), .reg_debounce(reg_debounce), .irq_any(irq_out));
  integer errors = 0; integer chk_err = 0;
  task automatic fail(input string msg); begin errors = errors + 1; chk_err = chk_err + 1; $display("ERROR %s", msg); end endtask
  task automatic check_begin; begin chk_err = 0; end endtask
  task automatic check_end(input string name); begin if (chk_err == 0) $display("CHECK %s PASS", name); else $display("CHECK %s FAIL (%0d)", name, chk_err); end endtask
  task automatic axi_write(input [7:0] a, input [31:0] dta, input [3:0] s, output [1:0] resp);
    integer t; begin
      @(negedge clk); awaddr = a; wdata = dta; wstrb = s; awvalid = 1; wvalid = 1; bready = 1;
      t = 0; @(posedge clk); while (!(awready && wready) && t < 100) begin t = t + 1; @(posedge clk); end
      @(negedge clk); awvalid = 0; wvalid = 0;
      t = 0; while (!bvalid && t < 100) begin t = t + 1; @(negedge clk); end
      resp = bresp; if (t >= 100) fail($sformatf("write timeout addr %h", a));
      @(posedge clk); @(negedge clk); bready = 0;
    end endtask
  task automatic axi_read(input [7:0] a, output [31:0] dta, output [1:0] resp);
    integer t; begin
      @(negedge clk); araddr = a; arvalid = 1; rready = 1;
      t = 0; @(posedge clk); while (!arready && t < 100) begin t = t + 1; @(posedge clk); end
      @(negedge clk); arvalid = 0;
      t = 0; while (!rvalid && t < 100) begin t = t + 1; @(negedge clk); end
      dta = rdata; resp = rresp; if (t >= 100) fail($sformatf("read timeout addr %h", a));
      @(posedge clk); @(negedge clk); rready = 0;
    end endtask
  task automatic expect_rd(input [7:0] a, input [31:0] exp, input string what);
    logic [31:0] v; logic [1:0] rs; begin axi_read(a, v, rs);
      if (v !== exp || rs !== 2'b00) fail($sformatf("%s: addr %h read %h resp %0d, expected %h OKAY", what, a, v, rs, exp)); end endtask
  logic [1:0] r; logic [31:0] v; integer b;
  initial begin
    repeat (3) @(posedge clk); @(negedge clk); rst_n = 1; repeat (2) @(posedge clk);
    check_begin;
    expect_rd(8'h00, 32'h00000000, "reset DATA_IN");
    expect_rd(8'h04, 32'h00000000, "reset DATA_OUT");
    expect_rd(8'h08, 32'h00000000, "reset DIR");
    expect_rd(8'h0C, 32'h00000000, "reset RISE_EN");
    expect_rd(8'h10, 32'h00000000, "reset FALL_EN");
    expect_rd(8'h14, 32'h00000000, "reset IRQ_STAT");
    expect_rd(8'h18, 32'h00000010, "reset DEBOUNCE");
    expect_rd(8'h1C, 32'h4750494F, "reset ID");
    check_end("reset");
    check_begin;
    for (b = 0; b < 32; b = b + 1) if (32'h0000FFFF & (32'h1 << b)) begin
      axi_write(8'h04, 32'h1 << b, 4'hF, r); if (r !== 2'b00) fail("rw_walk bresp DATA_OUT");
      expect_rd(8'h04, 32'h1 << b, "rw_walk DATA_OUT"); end
    axi_write(8'h04, 32'h00000000, 4'hF, r);
    for (b = 0; b < 32; b = b + 1) if (32'h0000FFFF & (32'h1 << b)) begin
      axi_write(8'h08, 32'h1 << b, 4'hF, r); if (r !== 2'b00) fail("rw_walk bresp DIR");
      expect_rd(8'h08, 32'h1 << b, "rw_walk DIR"); end
    axi_write(8'h08, 32'h00000000, 4'hF, r);
    for (b = 0; b < 32; b = b + 1) if (32'h0000FFFF & (32'h1 << b)) begin
      axi_write(8'h0C, 32'h1 << b, 4'hF, r); if (r !== 2'b00) fail("rw_walk bresp RISE_EN");
      expect_rd(8'h0C, 32'h1 << b, "rw_walk RISE_EN"); end
    axi_write(8'h0C, 32'h00000000, 4'hF, r);
    for (b = 0; b < 32; b = b + 1) if (32'h0000FFFF & (32'h1 << b)) begin
      axi_write(8'h10, 32'h1 << b, 4'hF, r); if (r !== 2'b00) fail("rw_walk bresp FALL_EN");
      expect_rd(8'h10, 32'h1 << b, "rw_walk FALL_EN"); end
    axi_write(8'h10, 32'h00000000, 4'hF, r);
    for (b = 0; b < 32; b = b + 1) if (32'h00001FFF & (32'h1 << b)) begin
      axi_write(8'h18, 32'h1 << b, 4'hF, r); if (r !== 2'b00) fail("rw_walk bresp DEBOUNCE");
      expect_rd(8'h18, 32'h1 << b, "rw_walk DEBOUNCE"); end
    axi_write(8'h18, 32'h00000010, 4'hF, r);
    check_end("rw_walk");
    check_begin;
    axi_write(8'h1C, ~32'h4750494F, 4'hF, r); if (r !== 2'b00) fail("ro_ignore bresp ID");
    expect_rd(8'h1C, 32'h4750494F, "ro_ignore ID");
    axi_write(8'h00, ~32'h00000000, 4'hF, r); if (r !== 2'b00) fail("ro_ignore bresp DATA_IN");
    expect_rd(8'h00, 32'h00000000, "ro_ignore DATA_IN");
    check_end("ro_ignore");
    check_begin;
    @(negedge clk); hw_data_in = 32'hA5C35A3C; hw_data_in_we = 1; @(negedge clk); hw_data_in_we = 0; hw_data_in = 0;
    expect_rd(8'h00, 32'h00005A3C, "ro_hw_load DATA_IN");
    check_end("ro_hw_load");
    check_begin;
    @(negedge clk); hw_set_irq_stat = 32'h0000FFFF; @(negedge clk); hw_set_irq_stat = 0;
    expect_rd(8'h14, 32'h0000FFFF, "w1c set IRQ_STAT");
    axi_write(8'h14, 32'h0, 4'hF, r); expect_rd(8'h14, 32'h0000FFFF, "w1c write0 keeps IRQ_STAT");
    axi_write(8'h14, 32'h0000FFFF, 4'hF, r); expect_rd(8'h14, 32'h0, "w1c write1 clears IRQ_STAT");
    @(negedge clk); hw_set_irq_stat = 32'h0000FFFF; @(negedge clk); hw_set_irq_stat = 0;
    @(negedge clk); awaddr = 8'h14; wdata = 32'h0000FFFF; wstrb = 4'hF; awvalid = 1; wvalid = 1; bready = 1; hw_set_irq_stat = 32'h00000001;
    @(negedge clk); awvalid = 0; wvalid = 0; hw_set_irq_stat = 0; @(negedge clk); bready = 0;
    expect_rd(8'h14, 32'h00000001, "w1c set wins over clear IRQ_STAT");
    axi_write(8'h14, 32'h0000FFFF, 4'hF, r);
    check_end("w1c");
    check_begin;
    axi_write(8'h04, 32'h0, 4'hF, r);
    axi_write(8'h04, 32'hFFFFFFFF, 4'h1, r); expect_rd(8'h04, 32'h000000FF, "strobe lane 0"); axi_write(8'h04, 32'h0, 4'hF, r);
    axi_write(8'h04, 32'hFFFFFFFF, 4'h2, r); expect_rd(8'h04, 32'h0000FF00, "strobe lane 1"); axi_write(8'h04, 32'h0, 4'hF, r);
    axi_write(8'h04, 32'hFFFFFFFF, 4'h4, r); expect_rd(8'h04, 32'h00000000, "strobe lane 2"); axi_write(8'h04, 32'h0, 4'hF, r);
    axi_write(8'h04, 32'hFFFFFFFF, 4'h8, r); expect_rd(8'h04, 32'h00000000, "strobe lane 3"); axi_write(8'h04, 32'h0, 4'hF, r);
    axi_write(8'h04, 32'h00000000, 4'hF, r);
    check_end("strobe");
    check_begin;
    axi_write(8'h40, 32'hDEADBEEF, 4'hF, r); if (r !== 2'b10) fail($sformatf("unmapped write bresp %0d", r));
    axi_read(8'h40, v, r); if (r !== 2'b10) fail($sformatf("unmapped read rresp %0d", r));
    check_end("unmapped");
    if (errors == 0) $display("TEST PASSED"); else $display("TEST FAILED %0d errors", errors);
    $finish;
  end
  initial begin #2000000; $display("TEST FAILED timeout"); $finish; end
endmodule
