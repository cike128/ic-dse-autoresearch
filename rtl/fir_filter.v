//============================================================================
// Parameterized FIR Filter — Architecture Design Space Exploration
//
// Two architectures selectable via ARCH parameter:
//   ARCH=0 : Direct Form   — delay line + parallel multiply + adder chain
//   ARCH=1 : Transposed Form — broadcast multiply + register chain
//
// DSE-relevant parameters:
//   TAPS    : filter order      (area ∝ TAPS, quality ∝ TAPS)
//   DW/CW   : data/coeff width  (area ∝ width², delay ∝ width)
//   OW      : output width      (precision vs area)
//   SYMM    : exploit symmetric coefficients (halves multipliers)
//   REG_IN  : input register    (timing help, +1 latency)
//   REG_OUT : output register   (timing help, +1 latency)
//
// Coefficients: triangular window — h[k] = min(k+1, TAPS-k)
//   Always symmetric → SYMM optimization always valid
//
// Author : Auto-generated for IC DSE AutoResearch demo
// License: MIT
//============================================================================

module fir_filter #(
    parameter ARCH    = 0,      // 0: Direct Form, 1: Transposed Form
    parameter TAPS    = 8,      // Number of taps (4, 8, 12, 16)
    parameter DW      = 16,     // Input data width
    parameter CW      = 16,     // Coefficient width
    parameter OW      = 32,     // Output width
    parameter SYMM    = 0,      // 1: Symmetric coeff optimization (Direct only)
    parameter REG_IN  = 0,      // 1: Register input stage
    parameter REG_OUT = 0       // 1: Register output stage
)(
    input  wire                    clk,
    input  wire                    rst_n,
    input  wire                    valid_i,
    input  wire signed [DW-1:0]    data_i,
    output wire                    valid_o,
    output wire signed [OW-1:0]    data_o
);

    //------------------------------------------------------------------------
    // Coefficient Function — triangular window (always symmetric)
    //   TAPS=4  : [1, 2, 2, 1]
    //   TAPS=8  : [1, 2, 3, 4, 4, 3, 2, 1]
    //   TAPS=16 : [1, 2, 3, ..., 8, 8, ..., 3, 2, 1]
    //------------------------------------------------------------------------
    function signed [CW-1:0] coeff;
        input integer k;
        begin
            if (k < TAPS / 2)
                coeff = k + 1;
            else
                coeff = TAPS - k;
        end
    endfunction

    //------------------------------------------------------------------------
    // Optional Input Register
    //------------------------------------------------------------------------
    wire signed [DW-1:0] din;
    wire                  vin;

    generate if (REG_IN) begin : g_reg_in
        reg signed [DW-1:0] data_r;
        reg                  valid_r;
        always @(posedge clk or negedge rst_n) begin
            if (!rst_n) begin
                data_r  <= {DW{1'b0}};
                valid_r <= 1'b0;
            end else begin
                data_r  <= data_i;
                valid_r <= valid_i;
            end
        end
        assign din = data_r;
        assign vin = valid_r;
    end else begin : g_no_reg_in
        assign din = data_i;
        assign vin = valid_i;
    end endgenerate

    //------------------------------------------------------------------------
    // Core Computation
    //------------------------------------------------------------------------
    wire signed [OW-1:0] result;

    generate if (ARCH == 0) begin : g_direct_form
        //====================================================================
        // DIRECT FORM
        //   Structure: x→[delay line]→[multiply]→[accumulate]→y
        //   Pros: straightforward, easy to understand
        //   Cons: long combinational path through adder chain
        //====================================================================

        // --- Delay line (shift register) ---
        reg signed [DW-1:0] dl [0:TAPS-1];
        integer i;

        always @(posedge clk or negedge rst_n) begin
            if (!rst_n) begin
                for (i = 0; i < TAPS; i = i + 1)
                    dl[i] <= {DW{1'b0}};
            end else if (vin) begin
                dl[0] <= din;
                for (i = 1; i < TAPS; i = i + 1)
                    dl[i] <= dl[i-1];
            end
        end

        // --- Multiply & Accumulate ---
        reg signed [OW-1:0] acc;
        integer j;

        if (SYMM && (TAPS >= 4)) begin : g_symmetric
            //----------------------------------------------------------------
            // Symmetric optimization:
            //   Pre-add dl[k] + dl[TAPS-1-k], then multiply by shared coeff
            //   Saves TAPS/2 multipliers at cost of TAPS/2 pre-adders
            //----------------------------------------------------------------
            always @(*) begin
                acc = {OW{1'b0}};
                for (j = 0; j < TAPS / 2; j = j + 1) begin
                    acc = acc + (dl[j] + dl[TAPS-1-j]) * coeff(j);
                end
            end
        end else begin : g_full
            //----------------------------------------------------------------
            // Standard: one multiplier per tap
            //----------------------------------------------------------------
            always @(*) begin
                acc = {OW{1'b0}};
                for (j = 0; j < TAPS; j = j + 1) begin
                    acc = acc + dl[j] * coeff(j);
                end
            end
        end

        assign result = acc;

    end else begin : g_transposed_form
        //====================================================================
        // TRANSPOSED FORM
        //   Structure: x→[broadcast multiply]→[add+register chain]→y
        //   Pros: critical path = 1 multiplier + 1 adder (constant)
        //   Cons: all multipliers switch every cycle (higher power)
        //
        //   x[n]──┬─────┬─────┬─── ... ──┐
        //         │     │     │           │
        //       ×h[0] ×h[1] ×h[2]     ×h[N-1]
        //         │     │     │           │
        //         ▼     ▼     ▼           ▼
        //   y ← (+) ← D ← (+) ← D ← (+) ← D ←
        //====================================================================

        // --- Products (all taps, broadcast input) ---
        wire signed [OW-1:0] p [0:TAPS-1];
        genvar k;
        for (k = 0; k < TAPS; k = k + 1) begin : g_mult
            assign p[k] = din * coeff(k);
        end

        // --- Register chain ---
        reg signed [OW-1:0] chain [0:TAPS-2];
        integer m;

        always @(posedge clk or negedge rst_n) begin
            if (!rst_n) begin
                for (m = 0; m < TAPS - 1; m = m + 1)
                    chain[m] <= {OW{1'b0}};
            end else if (vin) begin
                // Last register: just the last product
                chain[TAPS-2] <= p[TAPS-1];
                // Other registers: product + downstream register
                for (m = 0; m < TAPS - 2; m = m + 1)
                    chain[m] <= p[m+1] + chain[m+1];
            end
        end

        // Output: first product + first register
        assign result = p[0] + chain[0];

    end endgenerate

    //------------------------------------------------------------------------
    // Optional Output Register
    //------------------------------------------------------------------------
    generate if (REG_OUT) begin : g_reg_out
        reg signed [OW-1:0] data_out_r;
        always @(posedge clk or negedge rst_n) begin
            if (!rst_n)
                data_out_r <= {OW{1'b0}};
            else
                data_out_r <= result;
        end
        assign data_o = data_out_r;
    end else begin : g_no_reg_out
        assign data_o = result;
    end endgenerate

    //------------------------------------------------------------------------
    // Valid Pipeline — delay valid_i by total latency
    //------------------------------------------------------------------------
    // Direct form internal latency: 0 (combinational output)
    // Transposed form internal latency: 0 (combinational at sum point)
    // Additional: REG_IN + REG_OUT
    localparam LATENCY = REG_IN + REG_OUT;

    generate if (LATENCY == 0) begin : g_vlat0
        assign valid_o = valid_i;
    end else if (LATENCY == 1) begin : g_vlat1
        reg vd;
        always @(posedge clk or negedge rst_n)
            if (!rst_n) vd <= 1'b0;
            else        vd <= valid_i;
        assign valid_o = vd;
    end else begin : g_vlat2
        reg [LATENCY-1:0] vsr;
        always @(posedge clk or negedge rst_n)
            if (!rst_n) vsr <= {LATENCY{1'b0}};
            else        vsr <= {vsr[LATENCY-2:0], valid_i};
        assign valid_o = vsr[LATENCY-1];
    end endgenerate

endmodule
