module vector_unit (
    input logic clk, rst_n, start,
    input logic [2:0] op,
    input logic [4:0] shift,
    output logic busy, done, error,
    input logic in_valid,
    output logic in_ready,
    input logic [255:0] in_data,
    output logic out_valid,
    input logic out_ready,
    output logic [255:0] out_data,
    output logic [31:0] out_keep
);
    localparam logic [2:0] RELU = 1, BIAS = 2, REQUANT = 3;
    logic [2:0] mode, row;
    logic [4:0] amount;
    logic need_bias;
    logic [255:0] bias;
    wire [255:0] wide;
    wire [63:0] narrow;

    for (genvar i = 0; i < 8; i++) begin : lanes
        wire signed [31:0] x = in_data[32*i +: 32];
        wire signed [31:0] y = bias[32*i +: 32];
        wire signed [31:0] scaled = x >>> amount;
        assign wide[32*i +: 32] = mode == RELU ? (x[31] ? 32'd0 : x) : x + y;
        assign narrow[8*i +: 8] = scaled > 127 ? 8'h7f :
                                   scaled < -128 ? 8'h80 : scaled[7:0];
    end

    assign in_ready = busy && !out_valid;
    assign out_keep = mode == REQUANT ? 32'hff : 32'hffff_ffff;

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            busy <= 0;
            done <= 0;
            error <= 0;
            out_valid <= 0;
            need_bias <= 0;
            row <= 0;
            mode <= 0;
            amount <= 0;
        end else begin
            done <= 0;
            error <= 0;
            if (start && !busy) begin
                if (op < RELU || op > REQUANT) begin
                    done <= 1;
                    error <= 1;
                end else begin
                    busy <= 1;
                    mode <= op;
                    amount <= shift;
                    need_bias <= op == BIAS;
                    row <= 0;
                end
            end
            if (in_ready && in_valid) begin
                if (need_bias) begin
                    bias <= in_data;
                    need_bias <= 0;
                end else begin
                    out_data <= mode == REQUANT ? {192'd0, narrow} : wide;
                    out_valid <= 1;
                end
            end
            if (out_valid && out_ready) begin
                out_valid <= 0;
                row <= row + 1'b1;
                if (row == 7) begin
                    busy <= 0;
                    done <= 1;
                end
            end
        end
    end
endmodule
