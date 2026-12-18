module acc_command_fifo #(
    parameter integer WIDTH = 154
) (
    input logic clk, rst_n,
    input logic push, pop,
    input logic [WIDTH-1:0] payload,
    output logic [WIDTH-1:0] head,
    output logic [2:0] count
);
    logic [1:0] first, last;
    wire put = push && count < 4;
    wire get = pop && count != 0;

    // Static slots avoid variable bit shifts by multiples of the 154-bit
    // descriptor width. Only count makes a payload live after reset.
    wire [WIDTH-1:0] entries [0:3];
    for (genvar i = 0; i < 4; i++) begin : slots
        logic [WIDTH-1:0] data;
        always_ff @(posedge clk) begin
            if (rst_n && put && last == 2'(i)) data <= payload;
        end
        assign entries[i] = data;
    end
    assign head = entries[first];

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            first <= 0;
            last <= 0;
            count <= 0;
        end else begin
            if (put) last <= last + 1'b1;
            if (get) first <= first + 1'b1;
            if (put && !get) count <= count + 1'b1;
            if (get && !put) count <= count - 1'b1;
        end
    end
endmodule
