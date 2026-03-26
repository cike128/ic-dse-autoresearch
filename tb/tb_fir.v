//============================================================================
// Self-Checking Testbench for Parameterized FIR Filter
//
// Verification strategy: Impulse Response Test
//   1. Apply unit impulse (data_i = 1, then 0s)
//   2. Expected output = coefficient sequence: h[0], h[1], ..., h[TAPS-1]
//   3. Auto-detect pipeline latency, compare outputs
//   4. Print PASS / FAIL with error details
//
// Parameters are passed via iverilog -P flags from evaluate.py
//============================================================================

`timescale 1ns / 1ps

module tb_fir;

    // ---------- Parameters (overridden by -P flags) ----------
    parameter ARCH    = 0;
    parameter TAPS    = 8;
    parameter DW      = 16;
    parameter CW      = 16;
    parameter OW      = 32;
    parameter SYMM    = 0;
    parameter REG_IN  = 0;
    parameter REG_OUT = 0;

    // ---------- Coefficient function (must match RTL) ----------
    function signed [CW-1:0] expected_coeff;
        input integer k;
        begin
            if (k < TAPS / 2)
                expected_coeff = k + 1;
            else
                expected_coeff = TAPS - k;
        end
    endfunction

    // ---------- DUT signals ----------
    reg                    clk;
    reg                    rst_n;
    reg                    valid_i;
    reg  signed [DW-1:0]   data_i;
    wire                   valid_o;
    wire signed [OW-1:0]   data_o;

    // ---------- DUT instantiation ----------
    fir_filter #(
        .ARCH    (ARCH),
        .TAPS    (TAPS),
        .DW      (DW),
        .CW      (CW),
        .OW      (OW),
        .SYMM    (SYMM),
        .REG_IN  (REG_IN),
        .REG_OUT (REG_OUT)
    ) dut (
        .clk     (clk),
        .rst_n   (rst_n),
        .valid_i (valid_i),
        .data_i  (data_i),
        .valid_o (valid_o),
        .data_o  (data_o)
    );

    // ---------- Clock generation (100 MHz) ----------
    initial clk = 0;
    always #5 clk = ~clk;

    // ---------- Output capture ----------
    localparam MAX_SAMPLES = 64;
    reg signed [OW-1:0] captured [0:MAX_SAMPLES-1];
    integer cap_idx;
    integer first_nonzero;

    always @(posedge clk) begin
        if (valid_o && cap_idx < MAX_SAMPLES) begin
            captured[cap_idx] = data_o;
            cap_idx = cap_idx + 1;
        end
    end

    // ---------- Main test sequence ----------
    integer err_count;
    integer i;
    reg signed [OW-1:0] expected_val;

    initial begin
        // Optional waveform dump
        $dumpfile("build/fir_waves.vcd");
        $dumpvars(0, tb_fir);

        // Initialize
        rst_n   = 0;
        valid_i = 0;
        data_i  = 0;
        cap_idx = 0;
        err_count = 0;

        // Reset (drive on negedge to avoid race conditions)
        repeat (10) @(negedge clk);
        rst_n = 1;
        repeat (5) @(negedge clk);

        // ---- Impulse Response Test ----
        // Send unit impulse: data=1 for one cycle, then data=0
        // Drive on falling edge → stable before rising edge
        @(negedge clk);
        valid_i = 1;
        data_i  = {{(DW-1){1'b0}}, 1'b1};  // = +1 in signed DW-bit

        @(negedge clk);
        data_i  = {DW{1'b0}};               // = 0

        // Continue feeding zeros for enough cycles
        repeat (TAPS + REG_IN + REG_OUT + 20) @(negedge clk);
        valid_i = 0;

        // Wait for pipeline drain
        repeat (10) @(posedge clk);

        // ---- Verify captured outputs ----
        $display("--------------------------------------------");
        $display("FIR DSE Test: ARCH=%0d TAPS=%0d DW=%0d CW=%0d OW=%0d SYMM=%0d REG_IN=%0d REG_OUT=%0d",
                 ARCH, TAPS, DW, CW, OW, SYMM, REG_IN, REG_OUT);
        $display("Captured %0d output samples", cap_idx);

        // Find first non-zero output (detect actual latency)
        first_nonzero = -1;
        for (i = 0; i < cap_idx; i = i + 1) begin
            if (captured[i] !== 0 && first_nonzero == -1)
                first_nonzero = i;
        end

        if (first_nonzero == -1) begin
            $display("FAIL: all outputs are zero");
            err_count = 1;
        end else begin
            $display("First non-zero output at sample %0d (latency)", first_nonzero);

            // Check TAPS outputs starting from first_nonzero
            for (i = 0; i < TAPS; i = i + 1) begin
                if ((first_nonzero + i) < cap_idx) begin
                    expected_val = expected_coeff(i);
                    if (captured[first_nonzero + i] !== expected_val) begin
                        $display("  ERROR at tap %0d: got %0d, expected %0d",
                                 i, captured[first_nonzero + i], expected_val);
                        err_count = err_count + 1;
                    end
                end else begin
                    $display("  ERROR: not enough captured samples for tap %0d", i);
                    err_count = err_count + 1;
                end
            end

            // Check that outputs after impulse response are zero
            for (i = TAPS; i < TAPS + 4; i = i + 1) begin
                if ((first_nonzero + i) < cap_idx) begin
                    if (captured[first_nonzero + i] !== 0) begin
                        $display("  ERROR: non-zero tail at offset %0d: got %0d",
                                 i, captured[first_nonzero + i]);
                        err_count = err_count + 1;
                    end
                end
            end
        end

        // ---- Summary ----
        $display("--------------------------------------------");
        if (err_count == 0)
            $display("PASS");
        else
            $display("FAIL: %0d errors", err_count);
        $display("--------------------------------------------");

        $finish;
    end

    // Timeout watchdog
    initial begin
        #100000;
        $display("FAIL: timeout");
        $finish;
    end

endmodule
