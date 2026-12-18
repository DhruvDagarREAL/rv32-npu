module alu (
    input logic [31:0] a, b,
    input logic [2:0] funct3,
    input logic alternate,
    output logic [31:0] result
);
    always_comb begin
        case (funct3)
            0: result = alternate ? a - b : a + b;
            1: result = a << b[4:0];
            2: result = {31'd0, $signed(a) < $signed(b)};
            3: result = {31'd0, a < b};
            4: result = a ^ b;
            5: begin
                if (alternate) result = $signed(a) >>> b[4:0];
                else result = a >> b[4:0];
            end
            6: result = a | b;
            7: result = a & b;
        endcase
    end
endmodule
