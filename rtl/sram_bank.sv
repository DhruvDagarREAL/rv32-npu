module sram_bank #(
    parameter integer ADDR_WIDTH = 11
) (
    input logic clk, rst_n, read_en, write_en,
    input logic [ADDR_WIDTH-1:0] addr,
    input logic [31:0] wdata,
    input logic [3:0] byte_en,
    output logic read_valid,
    output logic [31:0] rdata
);
    logic [31:0] mem [0:(1<<ADDR_WIDTH)-1];

    // Single address, read-before-write. Payload is meaningful only with valid.
    always_ff @(posedge clk) begin
        read_valid <= rst_n && read_en;
        if (read_en)
            rdata <= mem[addr];
        if (rst_n && write_en)
            for (integer lane = 0; lane < 4; lane++)
                if (byte_en[lane])
                    mem[addr][8*lane +: 8] <= wdata[8*lane +: 8];
    end
endmodule
