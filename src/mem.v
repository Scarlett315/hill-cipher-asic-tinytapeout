/*
mod 2 (mem)
*/
module mem #(
    parameter DW = 8,
    parameter SIZE = 64,
    parameter ADDR_W = 6
)(
    input wire clk,
    input wire ld_en,
    input wire [ADDR_W-1:0] w_addr,
    input wire signed [DW-1:0] w_data,

    input wire [ADDR_W-1:0] r_addr,
    output wire signed [DW-1:0] r_data
);

    reg signed [DW-1:0] storage_array [0:SIZE-1];

    integer i;
    initial begin
        for (i = 0; i < SIZE; i = i + 1) begin
            storage_array[i] = {DW{1'b0}}; // Initializes all addresses to 0 on startup
        end
    end

    always @(posedge clk) begin
        if (ld_en) begin
            storage_array[w_addr] <= w_data;
        end
    end

    assign r_data = storage_array[r_addr];

endmodule