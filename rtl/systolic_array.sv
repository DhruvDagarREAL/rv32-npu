module systolic_array #(
    parameter integer ROWS = 8,
    parameter integer COLS = 8,
    parameter integer K = 8
) (
    input logic clk, rst_n, start, accumulate,
    output logic busy, done,
    input logic [255:0] line_data,
    input logic line_valid,
    output logic line_ready,
    input logic inject_enable,
    output logic computing,
    output wire [ROWS*COLS-1:0] mac_valid,
    output logic result_valid,
    input logic result_ready,
    output logic [32*COLS-1:0] result_data,
    output wire [ROWS*8-1:0] east,
    output wire [COLS*8-1:0] south,
    output wire [ROWS-1:0] east_valid,
    output wire [COLS-1:0] south_valid
);
    localparam integer A_LINES = (ROWS*K+31)/32;
    localparam integer B_LINES = (K*COLS+31)/32;
    localparam integer TAIL = ROWS+COLS-2;
    localparam integer CW = $clog2(A_LINES+B_LINES+K+ROWS+TAIL+1);
    typedef enum logic [2:0] {IDLE, STAGE, SEED, RUN, DRAIN, WRITE} state_t;
    state_t state;
    logic [CW-1:0] index;
    logic use_c;
    logic [A_LINES*256-1:0] a_tile;
    logic [B_LINES*256-1:0] b_tile;
    wire [32*COLS-1:0] sums [0:ROWS-1];
    wire inject = state == RUN && inject_enable;
    wire clear = state == SEED && !use_c;
    assign busy = state != IDLE;
    assign computing = state == RUN || state == DRAIN;
    assign line_ready = state == STAGE || (state == SEED && use_c);
    assign result_valid = state == WRITE;
    assign result_data = result_valid ? sums[int'(index)] : '0;

    // Only fully loaded tiles can reach RUN. No reset fanout on tile data.
    always_ff @(posedge clk) begin
        if (rst_n && state == STAGE && line_valid) begin
            if (index < CW'(A_LINES))
                a_tile[int'(index)*256 +: 256] <= line_data;
            else
                b_tile[(int'(index)-A_LINES)*256 +: 256] <= line_data;
        end
    end

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            state <= IDLE;
            index <= 0;
            use_c <= 0;
            done <= 0;
        end else begin
            done <= 0;
            case (state)
                IDLE: if (start) begin
                    state <= STAGE;
                    use_c <= accumulate;
                end
                STAGE: if (line_valid) begin
                    if (index == CW'(A_LINES+B_LINES-1)) begin
                        state <= SEED;
                        index <= 0;
                    end else index <= index + 1'b1;
                end
                SEED: if (!use_c || line_valid) begin
                    if (!use_c || index == CW'(ROWS-1)) begin
                        state <= RUN;
                        index <= 0;
                    end else index <= index + 1'b1;
                end
                RUN: if (inject_enable) begin
                    if (index == CW'(K-1)) begin
                        state <= TAIL == 0 ? WRITE : DRAIN;
                        index <= 0;
                    end else index <= index + 1'b1;
                end
                DRAIN: begin
                    if (index == CW'(TAIL-1)) begin
                        state <= WRITE;
                        index <= 0;
                    end else index <= index + 1'b1;
                end
                WRITE: if (result_ready) begin
                    if (index == CW'(ROWS-1)) begin
                        state <= IDLE;
                        index <= 0;
                        done <= 1;
                    end else index <= index + 1'b1;
                end
                default: begin
                    state <= IDLE;
                    index <= 0;
                end
            endcase
        end
    end

    wire [7:0] a [0:ROWS-1][0:COLS];
    wire [7:0] b [0:ROWS][0:COLS-1];
    wire av [0:ROWS-1][0:COLS];
    wire bv [0:ROWS][0:COLS-1];
    for (genvar j = 0; j < COLS; j++) begin : north
        if (j == 0) begin : direct
            assign b[0][j] = b_tile[int'(index)*COLS*8 +: 8];
            assign bv[0][j] = inject;
        end else begin : delayed
            skew_fifo #(.DELAY(j)) weights (
                .clk, .rst_n, .in_valid(inject),
                .in_data(b_tile[(int'(index)*COLS+j)*8 +: 8]),
                .out_data(b[0][j]), .out_valid(bv[0][j])
            );
        end
        assign south[j*8 +: 8] = b[ROWS][j];
        assign south_valid[j] = bv[ROWS][j];
    end
    for (genvar i = 0; i < ROWS; i++) begin : row
        if (i == 0) begin : direct
            assign a[i][0] = a_tile[int'(index)*8 +: 8];
            assign av[i][0] = inject;
        end else begin : delayed
            skew_fifo #(.DELAY(i)) activations (
                .clk, .rst_n, .in_valid(inject),
                .in_data(a_tile[(i*K+int'(index))*8 +: 8]),
                .out_data(a[i][0]), .out_valid(av[i][0])
            );
        end
        assign east[i*8 +: 8] = a[i][COLS];
        assign east_valid[i] = av[i][COLS];
        for (genvar j = 0; j < COLS; j++) begin : col
            pe mac (
                .clk, .rst_n, .clear, .enable(computing),
                .preload(state == SEED && use_c && line_valid && index == CW'(i)),
                .seed(line_data[j*32 +: 32]),
                .a_in(a[i][j]), .b_in(b[i][j]),
                .a_valid(av[i][j]), .b_valid(bv[i][j]),
                .east(a[i][j+1]), .south(b[i+1][j]),
                .east_valid(av[i][j+1]), .south_valid(bv[i+1][j]),
                .acc(sums[i][j*32 +: 32]), .mac_valid(mac_valid[i*COLS+j])
            );
        end
    end
endmodule
