module register_file (
    input logic clk, rst_n, write_en,
    input logic [4:0] rs1, rs2, rd,
    input logic [31:0] write_data,
    output wire [31:0] a, b,
    output wire [1023:0] registers
);
    logic [991:0] storage;
    assign registers = {storage, 32'd0};
    assign a = registers[32*rs1 +: 32];
    assign b = registers[32*rs2 +: 32];
    for (genvar i = 1; i < 32; i++) begin : gpr
        always_ff @(posedge clk) begin
            if (!rst_n)
                storage[32*(i-1) +: 32] <= 0;
            else if (write_en && rd == 5'(i))
                storage[32*(i-1) +: 32] <= write_data;
        end
    end
endmodule
