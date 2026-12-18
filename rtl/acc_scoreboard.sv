// The scratchpad owns the range CAM. A reservation and engine launch
// are one transaction. The sole DMA slot also excludes other RAM commands.
module acc_scoreboard (
    input logic clk, rst_n, pending,
    input logic [2:0] op,
    input logic [15:0] a, b, c, bias, q, local_base,
    input logic [16:0] length,
    input logic [3:1] finished,
    output logic [3:1] active,
    output wire [3:1] launch,
    output wire claim_valid,
    output logic [1:0] claim_id,
    output logic [50:0] claim_lo, claim_hi,
    output logic [2:0] claim_write,
    input logic claim_ready
);
    always_comb begin
        claim_lo = 0;
        claim_hi = 0;
        claim_write = 0;
        if (op >= 4) begin
            claim_id = 1;
            claim_lo[16:0] = {1'b0,local_base};
            claim_hi[16:0] = {1'b0,local_base} + length;
            claim_write[0] = op == 4;
        end else begin
            claim_id = op == 0 ? 2 : 3;
            claim_lo[16:0] = {1'b0,c};
            claim_hi[16:0] = {1'b0,c} + 17'd256;
            claim_write[0] = op != 3;
            case (op)
                0: begin
                    claim_lo[50:17] = {1'b0,b,1'b0,a};
                    claim_hi[50:17] = {{1'b0,b}+17'd64,{1'b0,a}+17'd64};
                end
                2: begin
                    claim_lo[33:17] = {1'b0,bias};
                    claim_hi[33:17] = {1'b0,bias}+17'd32;
                end
                3: begin
                    claim_lo[33:17] = {1'b0,q};
                    claim_hi[33:17] = {1'b0,q}+17'd64;
                    claim_write[1] = 1;
                end
                default: claim_write[0] = 1;
            endcase
        end
    end
    assign claim_valid = pending && !active[claim_id];
    assign launch = (claim_valid && claim_ready) ? (3'b001 << (claim_id-1'b1)) : 0;
    always_ff @(posedge clk) begin
        if (!rst_n) active <= 0;
        else active <= (active & ~finished) | launch;
    end
endmodule
