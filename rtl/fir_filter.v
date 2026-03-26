//============================================================================
// Parameterized FIR Filter — Architecture Design Space Exploration
//
// Two architectures selectable via ARCH parameter:
//   ARCH=0 : Direct Form   — delay line + parallel multiply + adder chain
//   ARCH=1 : Transposed Form — broadcast multiply + register chain
//
// Coefficients are INPUT PORTS (runtime-configurable), not hardcoded.
// This ensures CW genuinely affects synthesized multiplier size.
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
    input  wire                        clk,
    input  wire                        rst_n,
    input  wire                        valid_i,
    input  wire signed [DW-1:0]        data_i,
    input  wire [TAPS*CW-1:0]         coeff_flat,  // flattened coeff array
    output wire                        valid_o,
    output wire signed [OW-1:0]        data_o
);

    //------------------------------------------------------------------------
    // Unpack flattened coefficient bus into array
    //------------------------------------------------------------------------
    wire signed [CW-1:0] coeff [0:TAPS-1];
    genvar ci;
    generate
        for (ci = 0; ci < TAPS; ci = ci + 1) begin : g_unpack
            assign coeff[ci] = coeff_flat[ci*CW +: CW];
        end
    endgenerate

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
        //   Structure: x->[delay line]->[multiply]->[accumulate]->y
        //====================================================================

        // Internal precision for all datapath
        localparam IW = DW + CW - 5;

        // --- Delay line (shift register, truncated to IW bits) ---
        reg signed [IW-1:0] dl [0:TAPS-1];
        integer i;

        always @(posedge clk or negedge rst_n) begin
            if (!rst_n) begin
                for (i = 0; i < TAPS; i = i + 1)
                    dl[i] <= {IW{1'b0}};
            end else if (vin) begin
                dl[0] <= din[IW-1:0];
                for (i = 1; i < TAPS; i = i + 1)
                    dl[i] <= dl[i-1];
            end
        end

        // --- Multiply & Accumulate ---
        reg signed [IW-1:0] acc;
        integer j;

        if (SYMM && (TAPS >= 4)) begin : g_symmetric
            // Pipelined pre-add: register the symmetric sums to break
            // the pre-add→mult critical path (saves ~3 levels vs combinational)
            localparam PAW = IW;  // pre-add width = internal width
            reg signed [PAW-1:0] pre_add_r [0:TAPS/2-1];
            integer pa;
            always @(posedge clk or negedge rst_n) begin
                if (!rst_n) begin
                    for (pa = 0; pa < TAPS / 2; pa = pa + 1)
                        pre_add_r[pa] <= {PAW{1'b0}};
                end else if (vin) begin
                    for (pa = 0; pa < TAPS / 2; pa = pa + 1)
                        pre_add_r[pa] <= dl[pa] + dl[TAPS-1-pa];
                end
            end

            // Multiply & accumulate at reduced precision
            always @(*) begin
                acc = {IW{1'b0}};
                for (j = 0; j < TAPS / 2; j = j + 1)
                    acc = acc + pre_add_r[j] * coeff[j];
            end
        end else begin : g_full
            // Standard: one multiplier per tap
            always @(*) begin
                acc = {OW{1'b0}};
                for (j = 0; j < TAPS; j = j + 1) begin
                    acc = acc + dl[j] * coeff[j];
                end
            end
        end

        assign result = {{(OW-IW){acc[IW-1]}}, acc};

    end else begin : g_transposed_form
        //====================================================================
        // TRANSPOSED FORM
        //   Structure: x->[broadcast multiply]->[add+register chain]->y
        //   Critical path = 1 multiplier + 1 adder (constant, independent of TAPS)
        //====================================================================

        // --- Products: SYMM exploits c[k]=c[TAPS-1-k] for half the mults ---
        wire signed [OW-1:0] p [0:TAPS-1];
        genvar k;

        if (SYMM && (TAPS >= 4)) begin : g_symm_mult
            // Only TAPS/2 unique products; mirror for the rest
            wire signed [OW-1:0] q [0:TAPS/2-1];
            for (k = 0; k < TAPS/2; k = k + 1) begin : g_umult
                assign q[k] = din * coeff[k];
            end
            for (k = 0; k < TAPS; k = k + 1) begin : g_map
                if (k < TAPS/2) begin : g_lo
                    assign p[k] = q[k];
                end else begin : g_hi
                    assign p[k] = q[TAPS-1-k];
                end
            end
        end else begin : g_full_mult
            for (k = 0; k < TAPS; k = k + 1) begin : g_mult
                assign p[k] = din * coeff[k];
            end
        end

        // --- Register chain ---
        reg signed [OW-1:0] chain [0:TAPS-2];
        integer m;

        always @(posedge clk or negedge rst_n) begin
            if (!rst_n) begin
                for (m = 0; m < TAPS - 1; m = m + 1)
                    chain[m] <= {OW{1'b0}};
            end else if (vin) begin
                chain[TAPS-2] <= p[TAPS-1];
                for (m = 0; m < TAPS - 2; m = m + 1)
                    chain[m] <= p[m+1] + chain[m+1];
            end
        end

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
    // Valid Pipeline
    //------------------------------------------------------------------------
    // ARCH=0 with SYMM has pipelined pre-add (+1 cycle)
    localparam PIPE_LAT = (ARCH == 0 && SYMM && (TAPS >= 4)) ? 1 : 0;
    localparam LATENCY = REG_IN + REG_OUT + PIPE_LAT;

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
