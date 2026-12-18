// Wiring fixture for DMA client 1 and a competing matrix reader on client 2.
module dma_scratchpad (
    input logic clk, rst_n, start, store,
    input logic [31:0] ext_base, local_base,
    input logic [16:0] length,
    output wire busy, done, error,
    output wire [31:0] bytes_moved, stall_cycles,
    output wire mem_valid, mem_write,
    output wire [31:0] mem_addr, mem_wdata,
    output wire [3:0] mem_strb,
    input logic mem_ready, rsp_valid, rsp_error,
    input logic [31:0] rsp_data,
    output wire rsp_ready,
    input logic claim_valid,
    input logic [1:0] claim_id,
    input logic [50:0] claim_lo, claim_hi,
    input logic [2:0] claim_write,
    input logic [3:0] relinquish,
    output wire claim_ready, claim_error,
    output wire [3:0] owned,
    input logic [7:0] matrix_req,
    input logic [16:0] matrix_line,
    output wire [31:0] grant, rvalid,
    output wire [1023:0] rdata,
    output wire [3:0] fault,
    output wire [7:0] conflict,
    output wire [31:0] conflict_cycles, bank_stalls
);
    wire sp_valid, sp_write;
    wire [15:0] sp_addr;
    wire [31:0] sp_wdata;
    wire [2:0] bank = sp_addr[4:2];
    wire [7:0] mask = sp_valid ? 8'b1 << bank : 0;
    dma_engine dma (
        .clk, .rst_n, .start, .store, .ext_base, .local_base, .length,
        .busy, .done, .error, .bytes_moved, .stall_cycles,
        .mem_valid, .mem_write, .mem_addr, .mem_wdata, .mem_strb,
        .mem_ready, .rsp_valid, .rsp_error, .rsp_data, .rsp_ready,
        .sp_valid, .sp_write, .sp_addr, .sp_wdata,
        .sp_ready(fault[1] || grant[8+bank]), .sp_error(fault[1]),
        .sp_rvalid(rvalid[8+bank]), .sp_rdata(rdata[256+32*bank +: 32])
    );
    scratchpad memory (
        .clk, .rst_n, .claim_valid, .claim_id, .claim_lo, .claim_hi,
        .claim_write, .claim_ready, .claim_error, .relinquish, .owned,
        .line_addr({17'd0, matrix_line, 1'b0, sp_addr[15:5], 3'd0, sp_addr[1:0], 17'd0}),
        .req({8'd0, matrix_req, mask, 8'd0}), .wr({2'b0, sp_write, 1'b0}),
        .wdata({512'd0, {8{sp_wdata}}, 256'd0}), .byte_en('1),
        .grant, .rvalid, .fault, .rdata, .conflict,
        .conflict_cycles, .stall_cycles(bank_stalls)
    );
endmodule
