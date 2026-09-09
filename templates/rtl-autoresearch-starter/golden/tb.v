`timescale 1ns/1ps
module tb;
reg [7:0] din;
wire [3:0] count;
integer value;
integer bit_index;
integer expected;
dut u_dut(.din(din), .count(count));
initial begin
    for (value = 0; value < 256; value = value + 1) begin
        din = value;
        expected = 0;
        for (bit_index = 0; bit_index < 8; bit_index = bit_index + 1)
            expected = expected + ((value >> bit_index) & 1);
        #1;
        if (count !== expected[3:0])
            $fatal(1, "FAIL input=%0d actual=%0d expected=%0d", value, count, expected);
    end
    $display("PASS vectors=256");
    $finish;
end
initial begin
    #1000;
    $fatal(1, "FAIL simulation watchdog");
end
endmodule
