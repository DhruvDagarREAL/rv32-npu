module pe (
    input logic clk, rst_n, clear, preload, enable,
    input logic signed [31:0] seed,
    input logic signed [7:0] a_in, b_in,
    input logic a_valid, b_valid,
    output logic signed [7:0] east, south,
    output logic east_valid, south_valid, mac_valid,
    output logic signed [31:0] acc
);
    logic signed [15:0] product;
    assign product = a_in * b_in;

    // Each operand moves independently, even on a one-sided bubble.
    always_ff @(posedge clk) begin
        if (!rst_n) begin
            east <= 0;
            south <= 0;
            east_valid <= 0;
            south_valid <= 0;
            mac_valid <= 0;
            acc <= 0;
        end else begin
            east <= a_in;
            south <= b_in;
            east_valid <= a_valid;
            south_valid <= b_valid;
            mac_valid <= !clear && !preload && enable && a_valid && b_valid;
            if (clear)
                acc <= 0;
            else if (preload)
                acc <= seed;
            else if (enable && a_valid && b_valid)
                acc <= acc + $signed({{16{product[15]}}, product});
        end
    end
endmodule
