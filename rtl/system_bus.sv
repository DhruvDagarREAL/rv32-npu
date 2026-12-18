// At most one outstanding transaction. Lock the winner on a stalled
// request and retain its identity through the response handshake.
module system_bus (
    input logic clk, rst_n,
    input logic cpu_valid, cpu_write, dma_valid, dma_write,
    input logic [31:0] cpu_addr, cpu_data, dma_addr, dma_data,
    input logic [3:0] cpu_strb, dma_strb,
    output wire cpu_ready, dma_ready, cpu_response, dma_response,
    input logic cpu_accept, dma_accept,
    output wire mem_valid, mem_write,
    output wire [31:0] mem_addr, mem_wdata,
    output wire [3:0] mem_strb,
    input logic mem_ready, rsp_valid,
    output wire rsp_ready
);
    logic waiting, locked, owner, turn;
    wire select_dma = locked ? owner : dma_valid && (turn || !cpu_valid);
    assign mem_valid = rst_n && !waiting && (cpu_valid || dma_valid);
    assign mem_addr = select_dma ? dma_addr : cpu_addr;
    assign mem_write = select_dma ? dma_write : cpu_write;
    assign mem_wdata = select_dma ? dma_data : cpu_data;
    assign mem_strb = select_dma ? dma_strb : cpu_strb;
    assign cpu_ready = mem_valid && mem_ready && !select_dma;
    assign dma_ready = mem_valid && mem_ready && select_dma;
    assign cpu_response = waiting && !owner && rsp_valid;
    assign dma_response = waiting && owner && rsp_valid;
    assign rsp_ready = waiting && (owner ? dma_accept : cpu_accept);
    always_ff @(posedge clk) begin
        if (!rst_n) begin
            waiting <= 0;
            locked <= 0;
            owner <= 0;
            turn <= 0;
        end else if (mem_valid) begin
            locked <= !mem_ready;
            owner <= select_dma;
            waiting <= mem_ready;
        end else if (rsp_valid && rsp_ready) begin
            waiting <= 0;
            turn <= !owner;
        end
    end
endmodule
