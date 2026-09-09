// Lookup-style baseline; not claimed optimal. All binary inputs are defined.
module dut(input [7:0] din, output [3:0] count);
function [3:0] pc4;
input [3:0] value;
begin
case (value)
4'd0: pc4=4'd0;
4'd1: pc4=4'd1;
4'd2: pc4=4'd1;
4'd3: pc4=4'd2;
4'd4: pc4=4'd1;
4'd5: pc4=4'd2;
4'd6: pc4=4'd2;
4'd7: pc4=4'd3;
4'd8: pc4=4'd1;
4'd9: pc4=4'd2;
4'd10: pc4=4'd2;
4'd11: pc4=4'd3;
4'd12: pc4=4'd2;
4'd13: pc4=4'd3;
4'd14: pc4=4'd3;
4'd15: pc4=4'd4;
default: pc4=4'd0;
endcase
end
endfunction
assign count = pc4(din[3:0]) + pc4(din[7:4]);
endmodule
