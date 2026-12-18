module acc_controller (
    input logic clk, rst_n,
    input logic cfg_we,
    input logic [3:0] cfg_index,
    input logic [31:0] cfg_data,
    output logic [31:0] cfg_read,
    input logic cmd_valid,
    input logic [2:0] cmd_op,
    output wire cmd_ready,
    output logic cmd_invalid,
    output wire [31:0] acc_status,

    output wire [2:0] op,
    output wire [15:0] a, b, c, bias, q, local_base,
    output wire [31:0] ext_base,
    output wire [16:0] length,
    output wire accumulate,
    output wire [4:0] amount,
    input logic [3:1] finished,
    input logic dma_error,
    output wire [3:1] launch,
    output wire claim_valid,
    output wire [1:0] claim_id,
    output wire [50:0] claim_lo, claim_hi,
    output wire [2:0] claim_write,
    input logic claim_ready,
    output logic [31:0] queue_stalls, dispatch_stalls
);
    logic [15:0] ra, rb, rc, rbias, rq, rlocal;
    logic [31:0] rext;
    logic [16:0] rlen;
    logic racc;
    logic [4:0] rshift;
    always_ff @(posedge clk) begin
        if (!rst_n)
            {ra,rb,rc,rbias,rq,racc,rshift,rext,rlocal,rlen} <= '0;
        else if (cfg_we) begin
            case (cfg_index)
                0: ra <= cfg_data[15:0];
                1: rb <= cfg_data[15:0];
                2: rc <= cfg_data[15:0];
                3: rbias <= cfg_data[15:0];
                4: rq <= cfg_data[15:0];
                5: racc <= cfg_data[0];
                6: rshift <= cfg_data[4:0];
                7: rext <= cfg_data;
                8: rlocal <= cfg_data[15:0];
                9: rlen <= cfg_data[16:0];
                default: rext <= rext;
            endcase
        end
    end
    always_comb begin
        case (cfg_index)
            0: cfg_read = {16'd0,ra};
            1: cfg_read = {16'd0,rb};
            2: cfg_read = {16'd0,rc};
            3: cfg_read = {16'd0,rbias};
            4: cfg_read = {16'd0,rq};
            5: cfg_read = {31'd0,racc};
            6: cfg_read = {27'd0,rshift};
            7: cfg_read = rext;
            8: cfg_read = {16'd0,rlocal};
            9: cfg_read = {15'd0,rlen};
            default: cfg_read = 0;
        endcase
    end

    function automatic logic overlaps(input logic [15:0] x, y,
                                      input logic [16:0] nx, ny);
        overlaps = {1'b0,x} < {1'b0,y}+ny && {1'b0,y} < {1'b0,x}+nx;
    endfunction
    wire bad_c = |rc[4:0] || rc > 16'hff00;
    always_comb begin
        case (cmd_op)
            0: cmd_invalid = bad_c || |ra[4:0] || |rb[4:0] ||
                ra > 16'hffc0 || rb > 16'hffc0 || overlaps(ra,rb,64,64) ||
                overlaps(ra,rc,64,256) || overlaps(rb,rc,64,256);
            1: cmd_invalid = bad_c;
            2: cmd_invalid = bad_c || |rbias[4:0] || overlaps(rc,rbias,256,32);
            3: cmd_invalid = bad_c || |rq[4:0] || rq > 16'hffc0 || overlaps(rc,rq,256,64);
            4,5: cmd_invalid = |rext[1:0] || |rlocal[1:0] || |rlen[1:0] || rlen == 0 ||
                {2'd0,rlocal}+{1'b0,rlen} > 18'd65536 ||
                {1'b0,rext}+{16'd0,rlen} > 33'h01000_0000;
            default: cmd_invalid = 1;
        endcase
    end

    wire [2:0] count;
    wire [3:1] active;
    wire pending = count != 0;
    assign cmd_ready = count < 4;
    assign acc_status = {23'd0,count,dma_error,active[1],active[3],active[2],
                         !cmd_ready,pending || |active};
    acc_command_fifo queue (
        .clk, .rst_n, .push(cmd_valid && !cmd_invalid), .pop(|launch), .count,
        .payload({cmd_op,ra,rb,rc,rbias,rq,racc,rshift,rext,rlocal,rlen}),
        .head({op,a,b,c,bias,q,accumulate,amount,ext_base,local_base,length})
    );
    acc_scoreboard scoreboard (
        .clk, .rst_n, .pending, .op, .a, .b, .c, .bias, .q, .local_base, .length,
        .finished, .active, .launch, .claim_valid, .claim_id, .claim_lo, .claim_hi,
        .claim_write, .claim_ready
    );
    always_ff @(posedge clk) begin
        if (!rst_n) begin
            queue_stalls <= 0;
            dispatch_stalls <= 0;
        end else begin
            if (cmd_valid && !cmd_ready) queue_stalls <= queue_stalls + 1;
            if (pending && !(|launch)) dispatch_stalls <= dispatch_stalls + 1;
        end
    end
endmodule
