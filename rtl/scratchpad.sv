// Four clients. Each may issue any subset of one aligned 32-byte line.
// Packed fields use client zero, bank zero and range zero at the LSB.
module scratchpad (
    input logic clk, rst_n,
    input logic claim_valid,
    input logic [1:0] claim_id,
    input logic [50:0] claim_lo, claim_hi,
    input logic [2:0] claim_write,
    output logic claim_ready, claim_error,
    input logic [3:0] relinquish,
    output logic [3:0] owned,

    input logic [67:0] line_addr,
    input logic [31:0] req,
    input logic [3:0] wr,
    input logic [1023:0] wdata,
    input logic [127:0] byte_en,
    output wire [31:0] grant, rvalid,
    output wire [3:0] fault,
    output wire [1023:0] rdata,
    output wire [7:0] conflict,
    output logic [31:0] conflict_cycles, stall_cycles
);
    // Acquire up to three disjoint half-open byte ranges atomically.
    logic [203:0] lo, hi;
    logic [11:0] writable;
    logic malformed, blocked;
    always_comb begin
        malformed = claim_hi == 0;
        blocked = owned[claim_id];
        for (integer s = 0; s < 3; s++) begin
            if (claim_hi[s*17 +: 17] != 0 || claim_lo[s*17 +: 17] != 0) begin
                if (claim_lo[s*17 +: 17] >= claim_hi[s*17 +: 17] ||
                    claim_hi[s*17 +: 17] > 17'd65536 ||
                    |claim_lo[s*17 +: 2] || |claim_hi[s*17 +: 2])
                    malformed = 1;
                for (integer p = 0; p < s; p++)
                    if (claim_lo[s*17 +: 17] < claim_hi[p*17 +: 17] &&
                        claim_lo[p*17 +: 17] < claim_hi[s*17 +: 17])
                        malformed = 1;
                for (integer t = 0; t < 12; t++)
                    if (owned[t/3] && (claim_write[s] || writable[t]) &&
                        claim_lo[s*17 +: 17] < hi[t*17 +: 17] &&
                        lo[t*17 +: 17] < claim_hi[s*17 +: 17])
                        blocked = 1;
            end
        end
    end
    assign claim_ready = rst_n && (malformed || !blocked);
    assign claim_error = claim_valid && claim_ready && malformed;
    always_ff @(posedge clk) begin
        if (!rst_n)
            owned <= 0;
        else begin
            owned <= owned & ~relinquish;
            if (claim_valid && claim_ready && !malformed) begin
                owned[claim_id] <= 1;
                lo[claim_id*51 +: 51] <= claim_lo;
                hi[claim_id*51 +: 51] <= claim_hi;
                writable[claim_id*3 +: 3] <= claim_write;
            end
        end
    end

    // Reject the whole presented mask if even one requested word is illegal.
    for (genvar c = 0; c < 4; c++) begin : clients
        wire [16:0] base = line_addr[c*17 +: 17];
        wire [7:0] allowed;
        for (genvar b = 0; b < 8; b++) begin : lanes
            wire [16:0] address = base + 17'(4*b);
            wire [2:0] hit;
            for (genvar s = 0; s < 3; s++) begin : ranges
                localparam integer T = c*3+s;
                assign hit[s] = (!wr[c] || writable[T]) &&
                                address >= lo[T*17 +: 17] && address < hi[T*17 +: 17];
            end
            assign allowed[b] = |hit;
        end
        assign fault[c] = rst_n && |req[c*8 +: 8] &&
                          (!owned[c] || base[16] || |base[4:0] ||
                           |(req[c*8 +: 8] & ~allowed));
    end

    for (genvar b = 0; b < 8; b++) begin : banks
        logic [1:0] turn, winner, reader;
        wire [3:0] pending;
        wire [31:0] data;
        wire valid;
        for (genvar c = 0; c < 4; c++) begin : ports
            localparam integer L = c*8+b;
            assign pending[c] = rst_n && req[L] && !fault[c];
            assign grant[L] = pending[c] && winner == 2'(c);
            assign rvalid[L] = valid && reader == 2'(c);
            assign rdata[L*32 +: 32] = rvalid[L] ? data : 0;
        end
        assign conflict[b] = |(pending & (pending - 1'b1));
        // Last matching assignment wins, starting priority at turn.
        always_comb begin
            winner = turn;
            for (integer offset = 3; offset >= 0; offset--)
                if (pending[turn + 2'(offset)])
                    winner = turn + 2'(offset);
        end
        always_ff @(posedge clk) begin
            if (!rst_n) begin
                turn <= 0;
                reader <= 0;
            end else if (|pending) begin
                turn <= winner + 1'b1;
                reader <= winner;
            end
        end
        sram_bank ram (
            .clk, .rst_n,
            .read_en(|pending && !wr[winner]), .write_en(|pending && wr[winner]),
            .addr(line_addr[winner*17+5 +: 11]),
            .wdata(wdata[winner*256+b*32 +: 32]),
            .byte_en(byte_en[winner*32+b*4 +: 4]),
            .read_valid(valid), .rdata(data)
        );
    end

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            conflict_cycles <= 0;
            stall_cycles <= 0;
        end else begin
            if (|conflict) conflict_cycles <= conflict_cycles + 1'b1;
            if (|conflict || (claim_valid && !claim_ready))
                stall_cycles <= stall_cycles + 1'b1;
        end
    end
endmodule
