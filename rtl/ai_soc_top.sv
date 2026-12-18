module ai_soc_top (
    input logic clk, rst_n,
    output wire mem_valid, mem_write,
    output wire [31:0] mem_addr, mem_wdata,
    output wire [3:0] mem_strb,
    input logic mem_ready, rsp_valid, rsp_error,
    input logic [31:0] rsp_data,
    output wire rsp_ready,

    output wire halted, retired,
    output wire [3:0] cause,
    output wire [31:0] pc, retire_pc, retire_instr, acc_status,
    output wire [1023:0] registers,
    output logic [31:0] cycles,
    output wire [31:0] instructions,
    output wire [31:0] dma_bytes, dma_stalls, bank_stalls, conflict_cycles,
    output wire [31:0] queue_stalls, dispatch_stalls,
    output wire [7:0] conflict,
    output wire [3:0] owned,
    output wire [3:1] engine_busy, launch, finished,
    output wire computing,
    output wire [63:0] mac_valid, east, south,
    output wire [7:0] east_valid, south_valid,
    output wire [31:0] scalar_stalls, scalar_retired,
    output logic [31:0] active_cycles, compute_cycles, mac_count, vector_ops,
    output logic internal_fault
);
    wire cpu_valid, cpu_fetch, cpu_write, cpu_ready, cpu_accept;
    wire [31:0] cpu_addr, cpu_data;
    wire [3:0] cpu_mask;
    wire cmd_valid, cmd_ready, cmd_invalid;
    wire [2:0] cmd_op;
    wire ram = cpu_addr < 32'h1000_0000;
    wire local_access = !cpu_fetch && cpu_addr[31:16] == 16'h4000;
    wire mmio = !cpu_fetch && cpu_addr >= 32'h5000_0000 &&
                cpu_addr < 32'h5000_0028 && cpu_mask == 4'hf;
    wire direct = cpu_valid && !ram && !local_access;
    wire [31:0] cfg_read;
    logic direct_rsp, local_error;
    logic [31:0] local_data;

    wire [31:0] grant, rvalid;
    wire [1023:0] rdata;
    wire [3:0] fault;
    wire cpu_local = cpu_valid && local_access;
    wire cpu_transfer = |grant[7:0] || fault[0];
    wire cpu_return = |rvalid[7:0];
    wire ram_ready, ram_response;
    assign cpu_ready = ram_ready || direct || cpu_transfer;
    always_ff @(posedge clk) begin
        if (!rst_n) begin
            direct_rsp <= 0;
            local_error <= 0;
            local_data <= 0;
            cycles <= 0;
        end else begin
            cycles <= cycles + 1;
            direct_rsp <= direct || (cpu_transfer && cpu_write) || fault[0];
            local_error <= (direct && !mmio) || fault[0];
            local_data <= cfg_read;
        end
    end
    cpu_core cpu (
        .clk, .rst_n, .req_valid(cpu_valid), .req_fetch(cpu_fetch), .req_write(cpu_write),
        .req_addr(cpu_addr), .req_data(cpu_data), .req_mask(cpu_mask), .req_ready(cpu_ready),
        .rsp_valid(ram_response || direct_rsp || cpu_return),
        .rsp_error(ram_response ? rsp_error : local_error),
        .rsp_data(ram_response ? rsp_data : cpu_return ? rdata[32*cpu_addr[4:2] +: 32] : local_data),
        .rsp_ready(cpu_accept), .cmd_valid, .cmd_op, .cmd_ready, .cmd_invalid, .acc_status,
        .pc, .retire_pc, .retire_instr, .registers, .retired, .instructions, .scalar_stalls, .scalar_retired, .halted, .cause
    );

    wire dma_valid, dma_write, dma_ready, dma_response, dma_accept;
    wire [31:0] dma_addr, dma_data;
    wire [3:0] dma_strb;
    system_bus bus (
        .clk, .rst_n, .cpu_valid(cpu_valid && ram), .cpu_write, .cpu_addr, .cpu_data,
        .cpu_strb(cpu_write ? cpu_mask : 4'd0), .cpu_ready(ram_ready),
        .cpu_response(ram_response), .cpu_accept,
        .dma_valid, .dma_write, .dma_addr, .dma_data, .dma_strb, .dma_ready,
        .dma_response, .dma_accept, .mem_valid, .mem_write, .mem_addr, .mem_wdata,
        .mem_strb, .mem_ready, .rsp_valid, .rsp_ready
    );

    // Only the head descriptor drives launch. Each engine latches its own
    // addresses on that edge, before the queue advances.
    wire [2:0] op;
    wire [15:0] a, b, c, bias, q, local_base;
    wire [31:0] ext_base;
    wire [16:0] length;
    wire accumulate, dma_error, vec_error;
    wire [4:0] amount;
    wire acc_claim, claim_ready, claim_error;
    wire [1:0] acc_id;
    wire [50:0] acc_lo, acc_hi;
    wire [2:0] acc_write;
    wire cpu_claim = cpu_local && !owned[0];
    logic hold_acc;
    wire choose_cpu = cpu_claim && !hold_acc;
    wire [16:0] word_offset = {1'b0,cpu_addr[15:0]};
    always_ff @(posedge clk) begin
        if (!rst_n) begin
            hold_acc <= 0;
            internal_fault <= 0;
        end else begin
            hold_acc <= !choose_cpu && acc_claim && !claim_ready;
            if (claim_error || |fault[3:2] || vec_error) internal_fault <= 1;
        end
    end
    acc_controller controller (
        .clk, .rst_n, .cfg_we(direct && mmio && cpu_write),
        .cfg_index(cpu_addr[5:2]), .cfg_data(cpu_data), .cfg_read,
        .cmd_valid, .cmd_op, .cmd_ready, .cmd_invalid, .acc_status,
        .op, .a, .b, .c, .bias, .q, .local_base, .ext_base, .length, .accumulate,
        .amount, .finished, .dma_error, .launch, .claim_valid(acc_claim),
        .claim_id(acc_id), .claim_lo(acc_lo), .claim_hi(acc_hi), .claim_write(acc_write),
        .claim_ready(claim_ready && !choose_cpu && !claim_error),
        .queue_stalls, .dispatch_stalls
    );

    wire sp_valid, sp_write;
    wire [15:0] sp_addr;
    wire [31:0] sp_wdata;
    wire [2:0] bank = sp_addr[4:2];
    dma_engine dma (
        .clk, .rst_n, .start(launch[1]), .store(op == 5),
        .ext_base, .local_base({16'd0,local_base}), .length,
        .busy(engine_busy[1]), .done(finished[1]), .error(dma_error),
        .bytes_moved(dma_bytes), .stall_cycles(dma_stalls),
        .mem_valid(dma_valid), .mem_write(dma_write), .mem_addr(dma_addr),
        .mem_wdata(dma_data), .mem_strb(dma_strb), .mem_ready(dma_ready),
        .rsp_valid(dma_response), .rsp_error, .rsp_data, .rsp_ready(dma_accept),
        .sp_valid, .sp_write, .sp_addr, .sp_wdata,
        .sp_ready(fault[1] || grant[8+bank]), .sp_error(fault[1]),
        .sp_rvalid(rvalid[8+bank]), .sp_rdata(rdata[256+32*bank +: 32])
    );

    wire [16:0] matrix_line, vector_line;
    wire [7:0] matrix_req, vector_req;
    wire [255:0] m_in, m_out, v_in, v_out;
    wire m_valid, m_ready, m_write, m_ack;
    wire v_valid, v_ready, v_write, v_ack;
    wire [31:0] keep;
    logic [15:0] ma, mb, mc, vc, vb, vq;
    logic [3:0] m_input;
    logic [2:0] m_row, v_row;
    logic use_bias, quantize;
    always_ff @(posedge clk) begin
        if (!rst_n) begin
            m_input <= 0;
            m_row <= 0;
            v_row <= 0;
            use_bias <= 0;
            quantize <= 0;
        end else begin
            if (launch[2]) begin
                ma <= a;
                mb <= b;
                mc <= c;
                m_input <= 0;
                m_row <= 0;
            end else begin
                if (m_valid && m_ready) m_input <= m_input + 1'b1;
                if (m_ack) m_row <= m_row + 1'b1;
            end
            if (launch[3]) begin
                vc <= c;
                vb <= bias;
                vq <= q;
                use_bias <= op == 2;
                quantize <= op == 3;
                v_row <= 0;
            end else begin
                if (v_valid && v_ready) use_bias <= 0;
                if (v_ack) v_row <= v_row + 1'b1;
            end
        end
    end
    wire [15:0] m_read_base = m_input < 4 ?
        (m_input[1] ? mb : ma) + {10'd0,m_input[0],5'd0} :
        mc + ({12'd0,m_input}-16'd4)*16'd32;
    acc_stream_port matrix_port (
        .clk, .rst_n, .read_base(m_read_base), .write_base(mc + {8'd0,m_row,5'd0}),
        .write_mask(8'hff), .read_ready(m_ready), .write_valid(m_write),
        .read_valid(m_valid), .write_ready(m_ack), .read_data(m_in),
        .line_addr(matrix_line), .req(matrix_req), .grant(grant[23:16]),
        .rvalid(rvalid[23:16]), .rdata(rdata[767:512])
    );
    systolic_array matrix (
        .clk, .rst_n, .start(launch[2]), .accumulate,
        .busy(engine_busy[2]), .done(finished[2]), .line_data(m_in),
        .line_valid(m_valid), .line_ready(m_ready), .inject_enable(1'b1),
        .computing, .mac_valid, .result_valid(m_write), .result_ready(m_ack),
        .result_data(m_out), .east, .south, .east_valid, .south_valid
    );

    wire [15:0] c_row = vc + {8'd0,v_row,5'd0};
    wire [15:0] q_line = vq + {10'd0,v_row[2],5'd0};
    wire [2:0] lane_offset = quantize ? {v_row[1:0],1'b0} : 0;
    acc_stream_port vector_port (
        .clk, .rst_n, .read_base(use_bias ? vb : c_row),
        .write_base(quantize ? q_line : c_row),
        .write_mask(quantize ? 8'h03 << lane_offset : 8'hff),
        .read_ready(v_ready), .write_valid(v_write), .read_valid(v_valid),
        .write_ready(v_ack), .read_data(v_in), .line_addr(vector_line),
        .req(vector_req), .grant(grant[31:24]), .rvalid(rvalid[31:24]),
        .rdata(rdata[1023:768])
    );
    vector_unit vector (
        .clk, .rst_n, .start(launch[3]), .op, .shift(amount),
        .busy(engine_busy[3]), .done(finished[3]), .error(vec_error),
        .in_valid(v_valid), .in_ready(v_ready), .in_data(v_in),
        .out_valid(v_write), .out_ready(v_ack), .out_data(v_out), .out_keep(keep)
    );

    wire [7:0] cpu_req = cpu_local && owned[0] ? 8'b1 << cpu_addr[4:2] : 0;
    wire [7:0] dma_req = sp_valid ? 8'b1 << bank : 0;
    scratchpad memory (
        .clk, .rst_n, .claim_valid(cpu_claim || acc_claim),
        .claim_id(choose_cpu ? 2'd0 : acc_id),
        .claim_lo(choose_cpu ? {34'd0,word_offset} : acc_lo),
        .claim_hi(choose_cpu ? {34'd0,word_offset+17'd4} : acc_hi),
        .claim_write(choose_cpu ? {2'd0,cpu_write} : acc_write),
        .claim_ready, .claim_error, .relinquish({finished,cpu_transfer}), .owned,
        .line_addr({vector_line,matrix_line,1'b0,sp_addr[15:5],3'd0,sp_addr[1:0],
                    1'b0,cpu_addr[15:5],5'd0}),
        .req({vector_req,matrix_req,dma_req,cpu_req}),
        .wr({v_write,m_write,sp_write,cpu_write}),
        .wdata({v_out << {lane_offset,5'd0},m_out,{8{sp_wdata}},{8{cpu_data}}}),
        .byte_en({keep << {lane_offset,2'd0},64'hffff_ffff_ffff_ffff,{8{cpu_mask}}}),
        .grant, .rvalid, .fault, .rdata, .conflict, .conflict_cycles, .stall_cycles(bank_stalls)
    );
    // mac_valid is registered by the PEs. Count the last beat during drain
    // into writeback, before a fenced program can observe the final total.
    logic [6:0] mac_increment;
    always_comb begin
        mac_increment = 0;
        for (integer i = 0; i < 64; i++)
            mac_increment = mac_increment + {6'd0,mac_valid[i]};
    end
    always_ff @(posedge clk) begin
        if (!rst_n) begin
            active_cycles <= 0;
            compute_cycles <= 0;
            mac_count <= 0;
            vector_ops <= 0;
        end else begin
            if (|engine_busy) active_cycles <= active_cycles + 1;
            if (computing) compute_cycles <= compute_cycles + 1;
            mac_count <= mac_count + {25'd0,mac_increment};
            if (v_ack) vector_ops <= vector_ops + 8;
        end
    end
endmodule
