// Collect an entire input line, or commit one masked output line. The
// engines never request an input while holding an output.
module acc_stream_port (
    input logic clk, rst_n,
    input logic [15:0] read_base, write_base,
    input logic [7:0] write_mask,
    input logic read_ready, write_valid,
    output logic read_valid,
    output wire write_ready,
    output logic [255:0] read_data,
    output wire [16:0] line_addr,
    output wire [7:0] req,
    input logic [7:0] grant, rvalid,
    input logic [255:0] rdata
);
    logic [7:0] accepted, returned;
    assign line_addr = {1'b0,write_valid ? write_base : read_base};
    assign req = ~accepted & (write_valid ? write_mask : {8{read_ready && !read_valid}});
    assign write_ready = write_valid && ((grant | accepted) == write_mask);
    always_ff @(posedge clk) begin
        if (!rst_n || write_ready || (read_valid && read_ready)) begin
            accepted <= 0;
            returned <= 0;
            read_valid <= 0;
        end else begin
            accepted <= accepted | grant;
            returned <= returned | rvalid;
            if (&(returned | rvalid)) read_valid <= 1;
        end
        for (integer bank = 0; bank < 8; bank++)
            if (rvalid[bank])
                read_data[bank*32 +: 32] <= rdata[bank*32 +: 32];
    end
endmodule
