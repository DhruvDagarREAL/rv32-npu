module ai_isa_decode (
    input  logic [31:0] instr,
    output logic        custom,
    output logic        illegal,
    output logic        enqueue,
    output logic        fence_acc,
    output logic        status,
    output logic [2:0]  op,
    output logic [4:0]  rd
);
    assign custom = instr[6:0] == 7'h0b;
    assign illegal = custom && (|instr[31:15] ||
                     (instr[14:12] != 3'd7 && |instr[11:7]));
    assign op = custom && !illegal ? instr[14:12] : 3'd0;
    assign enqueue = custom && !illegal && op < 3'd6;
    assign fence_acc = op == 3'd6;
    assign status = op == 3'd7;
    assign rd = status ? instr[11:7] : 5'd0;
endmodule
