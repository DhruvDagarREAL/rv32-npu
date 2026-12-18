module skew_fifo #(
    parameter integer DELAY = 1,
    parameter integer WIDTH = 8
) (
    input logic clk, rst_n, in_valid,
    input logic [WIDTH-1:0] in_data,
    output logic out_valid,
    output logic [WIDTH-1:0] out_data
);
    // A bubble occupies a slot, just like a valid sample.
    wire [WIDTH:0] path [0:DELAY];
    assign path[0] = {in_valid, in_data};
    for (genvar i = 0; i < DELAY; i++) begin : stages
        logic [WIDTH:0] slot;
        always_ff @(posedge clk) begin
            if (!rst_n)
                slot <= '0;
            else
                slot <= path[i];
        end
        assign path[i+1] = slot;
    end
    assign {out_valid, out_data} = path[DELAY];
endmodule
