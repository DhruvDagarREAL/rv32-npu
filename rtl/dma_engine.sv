module dma_engine (
    input logic clk, rst_n, start, store,
    input logic [31:0] ext_base, local_base,
    input logic [16:0] length,
    output logic busy, done, error,
    output logic [31:0] bytes_moved, stall_cycles,

    output logic mem_valid, mem_write,
    output logic [31:0] mem_addr, mem_wdata,
    output logic [3:0] mem_strb,
    input logic mem_ready, rsp_valid, rsp_error,
    input logic [31:0] rsp_data,
    output logic rsp_ready,

    output logic sp_valid, sp_write,
    output logic [15:0] sp_addr,
    output logic [31:0] sp_wdata,
    input logic sp_ready, sp_error, sp_rvalid,
    input logic [31:0] sp_rdata
);
    typedef enum logic [2:0] {IDLE, EXTERNAL, RESPONSE, LOCAL, RETURN_DATA} state_t;
    state_t state;
    logic direction;
    logic [16:0] remaining;
    logic [31:0] payload;
    wire invalid = length == 0 || |length[1:0] || |ext_base[1:0] ||
                   |local_base[1:0] ||
                   {1'b0,local_base} + {16'd0,length} > 33'd65536 ||
                   {1'b0,ext_base} + {16'd0,length} > 33'h01000_0000;
    assign busy = state != IDLE;
    assign mem_valid = state == EXTERNAL;
    assign mem_write = direction;
    assign mem_strb = direction ? 4'hf : 4'h0;
    assign mem_wdata = payload;
    assign rsp_ready = state == RESPONSE;
    assign sp_valid = state == LOCAL;
    assign sp_write = !direction;
    assign sp_wdata = payload;
    wire local_fire = sp_valid && sp_ready;
    wire response_fire = rsp_ready && rsp_valid;
    wire failed = (local_fire && sp_error) || (response_fire && rsp_error);
    wire committed = direction ? response_fire : local_fire;

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            state <= IDLE;
            done <= 0;
            error <= 0;
            direction <= 0;
            bytes_moved <= 0;
            stall_cycles <= 0;
            payload <= 0;
            mem_addr <= 0;
            sp_addr <= 0;
            remaining <= 0;
        end else begin
            done <= 0;
            if ((mem_valid && !mem_ready) || (rsp_ready && !rsp_valid) ||
                (sp_valid && !sp_ready) || (state == RETURN_DATA && !sp_rvalid))
                stall_cycles <= stall_cycles + 1'b1;
            if (failed) begin
                state <= IDLE;
                done <= 1;
                error <= 1;
            end else if (committed) begin
                bytes_moved <= bytes_moved + 4;
                if (remaining == 4) begin
                    state <= IDLE;
                    done <= 1;
                end else begin
                    remaining <= remaining - 4;
                    mem_addr <= mem_addr + 4;
                    sp_addr <= sp_addr + 4;
                    state <= direction ? LOCAL : EXTERNAL;
                end
            end else case (state)
                IDLE: if (start) begin
                    if (invalid) begin
                        error <= 1;
                        done <= 1;
                    end else begin
                        direction <= store;
                        mem_addr <= ext_base;
                        sp_addr <= local_base[15:0];
                        remaining <= length;
                        state <= store ? LOCAL : EXTERNAL;
                    end
                end
                EXTERNAL: if (mem_ready) state <= RESPONSE;
                RESPONSE: if (rsp_valid) begin
                    payload <= rsp_data;
                    state <= LOCAL;
                end
                LOCAL: if (sp_ready) state <= RETURN_DATA;
                RETURN_DATA: if (sp_rvalid) begin
                    payload <= sp_rdata;
                    state <= EXTERNAL;
                end
                default: state <= IDLE;
            endcase
        end
    end
endmodule
