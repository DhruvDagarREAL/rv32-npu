module cpu_core (
    input logic clk, rst_n,
    output wire req_valid, req_fetch, req_write,
    output wire [31:0] req_addr, req_data,
    output wire [3:0] req_mask,
    input logic req_ready, rsp_valid, rsp_error,
    input logic [31:0] rsp_data,
    output wire rsp_ready,

    output wire cmd_valid,
    output wire [2:0] cmd_op,
    input logic cmd_ready, cmd_invalid,
    input logic [31:0] acc_status,

    output logic [31:0] pc, retire_pc, retire_instr, instructions,
    output wire [1023:0] registers,
    output logic retired,
    output logic [31:0] scalar_stalls, scalar_retired,
    output wire halted,
    output logic [3:0] cause
);
    typedef enum logic [2:0] {FETCH, FETCH_WAIT, EXEC, DATA, DATA_WAIT, STOP} state_t;
    state_t state;
    logic [31:0] insn;
    wire [6:0] opcode = insn[6:0];
    wire [2:0] f3 = insn[14:12];
    wire [6:0] f7 = insn[31:25];
    wire [31:0] imm_i = {{20{insn[31]}}, insn[31:20]};
    wire [31:0] imm_s = {{20{insn[31]}}, f7, insn[11:7]};
    wire [31:0] imm_b = {{19{insn[31]}}, insn[31], insn[7], insn[30:25], insn[11:8], 1'b0};
    wire [31:0] imm_u = {insn[31:12],12'd0};
    wire [31:0] imm_j = {{11{insn[31]}}, insn[31], insn[19:12], insn[20], insn[30:21], 1'b0};
    wire custom, illegal, enqueue, fence_acc, status;
    wire [4:0] custom_rd;
    ai_isa_decode decoder (.instr(insn), .custom, .illegal, .enqueue,
                           .fence_acc, .status, .op(cmd_op), .rd(custom_rd));
    assign cmd_valid = state == EXEC && enqueue && !cmd_invalid;
    wire [31:0] a, b, alu_result;
    logic [31:0] write_data, next_pc;
    logic commit, write_rd, trap;
    logic [3:0] reason;
    register_file rf (
        .clk, .rst_n, .rs1(insn[19:15]), .rs2(insn[24:20]),
        .rd(custom ? custom_rd : insn[11:7]), .write_en(commit && write_rd),
        .write_data, .a, .b, .registers
    );
    wire immediate = opcode == 7'h13;
    alu arithmetic (.a, .b(immediate ? imm_i : b), .funct3(f3),
                    .alternate(insn[30] && (!immediate || f3 == 5)), .result(alu_result));

    // The bus uses aligned word addresses. The mask identifies read lanes too.
    wire store = opcode == 7'h23;
    wire [31:0] addr = a + (store ? imm_s : imm_i);
    wire [4:0] displacement = {addr[1:0],3'b000};
    wire [31:0] shifted = rsp_data >> displacement;
    wire [3:0] lanes = f3[1:0] == 0 ? 4'h1 : f3[1:0] == 1 ? 4'h3 : 4'hf;
    assign req_fetch = state == FETCH;
    assign req_valid = req_fetch || state == DATA;
    assign req_write = state == DATA && store;
    assign req_addr = req_fetch ? pc : {addr[31:2],2'd0};
    assign req_mask = req_fetch ? 4'hf : lanes << addr[1:0];
    assign req_data = req_write ? b << displacement : 0;
    assign rsp_ready = state == FETCH_WAIT || state == DATA_WAIT;
    assign halted = state == STOP;

    // Extra wait edges beyond the minimum multicycle instruction path.
    always_ff @(posedge clk) begin
        if (!rst_n) begin
            scalar_stalls <= 0;
            scalar_retired <= 0;
        end else begin
            if ((req_valid && !req_ready) || (rsp_ready && !rsp_valid) ||
                (cmd_valid && !cmd_ready) || (state == EXEC && fence_acc && acc_status[0]))
                scalar_stalls <= scalar_stalls + 1;
            if (commit && !custom) scalar_retired <= scalar_retired + 1;
        end
    end

    logic take;
    always_comb begin
        case (f3)
            0: take = a == b;
            1: take = a != b;
            4: take = $signed(a) < $signed(b);
            5: take = $signed(a) >= $signed(b);
            6: take = a < b;
            7: take = a >= b;
            default: take = 0;
        endcase
    end

    always_comb begin
        commit = 0;
        trap = 0;
        reason = 2;
        write_rd = 0;
        next_pc = pc + 4;
        write_data = alu_result;
        if (state == EXEC) begin
            commit = 1;
            case (opcode)
                7'h37, 7'h17: begin
                    write_rd = 1;
                    write_data = opcode == 7'h37 ? imm_u : pc + imm_u;
                end
                7'h13, 7'h33: begin
                    write_rd = 1;
                    if (!immediate || f3 == 1 || f3 == 5)
                        trap = f7 != 0 && !(f7 == 7'h20 && (f3 == 5 || (!immediate && f3 == 0)));
                end
                7'h6f, 7'h67: begin
                    write_rd = 1;
                    write_data = pc + 4;
                    if (opcode == 7'h6f) next_pc = pc + imm_j;
                    else if (f3 != 0) trap = 1;
                    else next_pc = (a + imm_i) & 32'hffff_fffe;
                end
                7'h63: begin
                    trap = f3 == 2 || f3 == 3;
                    if (take) next_pc = pc + imm_b;
                end
                7'h03, 7'h23: begin
                    commit = 0;
                    if (f3 > 5 || f3 == 3 || (store && f3 > 2))
                        trap = 1;
                    else if ((f3[1:0] == 1 && addr[0]) || (f3 == 2 && |addr[1:0])) begin
                        trap = 1;
                        reason = store ? 6 : 4;
                    end
                end
                7'h0f: trap = f3 != 0;
                7'h73: begin
                    trap = 1;
                    if (insn == 32'h00000073) reason = 11;
                    if (insn == 32'h00100073) reason = 3;
                end
                7'h0b: begin
                    trap = illegal || (enqueue && cmd_invalid);
                    commit = status || (fence_acc && !acc_status[0]) || (cmd_valid && cmd_ready);
                    write_rd = status;
                    write_data = acc_status;
                end
                default: trap = 1;
            endcase
            if (|next_pc[1:0]) begin
                trap = 1;
                reason = 0;
            end
        end
        if (state == DATA_WAIT && rsp_valid) begin
            commit = 1;
            write_rd = !store;
            case (f3)
                0: write_data = {{24{shifted[7]}},shifted[7:0]};
                1: write_data = {{16{shifted[15]}},shifted[15:0]};
                4: write_data = {24'd0,shifted[7:0]};
                5: write_data = {16'd0,shifted[15:0]};
                default: write_data = shifted;
            endcase
        end
        if (rsp_ready && rsp_valid && rsp_error) begin
            trap = 1;
            reason = state == FETCH_WAIT ? 1 : store ? 7 : 5;
        end
        if (trap) commit = 0;
    end

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            state <= FETCH;
            pc <= 0;
            insn <= 0;
            cause <= 0;
            instructions <= 0;
            retired <= 0;
            retire_pc <= 0;
            retire_instr <= 0;
        end else begin
            retired <= commit;
            if (trap) begin
                cause <= reason;
                state <= STOP;
            end else if (commit) begin
                instructions <= instructions + 1;
                retire_pc <= pc;
                retire_instr <= insn;
                pc <= next_pc;
                state <= FETCH;
            end else case (state)
                FETCH: if (req_ready) state <= FETCH_WAIT;
                FETCH_WAIT: if (rsp_valid) begin
                    insn <= rsp_data;
                    state <= EXEC;
                end
                EXEC: if (opcode == 7'h03 || store) state <= DATA;
                DATA: if (req_ready) state <= DATA_WAIT;
                default: state <= state;
            endcase
        end
    end
endmodule
