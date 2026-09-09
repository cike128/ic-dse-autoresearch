module golden(input [7:0] din, output [3:0] count);
assign count = {3'b0,din[0]} + {3'b0,din[1]} +
               {3'b0,din[2]} + {3'b0,din[3]} +
               {3'b0,din[4]} + {3'b0,din[5]} +
               {3'b0,din[6]} + {3'b0,din[7]};
endmodule
