# RTL AutoResearch task contract

This document applies to this standalone starter, not the parent FIR DSE project.

Implement the exact binary-input combinational function `count = popcount(din)`.
The module must be `dut(input [7:0] din, output [3:0] count)`.
All 256 binary input values are legal. Output range is 0..8. No clock, latency,
state, reset, parameters, changed port names, or changed precision is allowed.
X/Z input behavior is outside this demo's claimed verification scope.

Your only output is JSON with `hypothesis` and `files`.
`files` must contain exactly `rtl/dut.v`, with its complete replacement text.
No Markdown code fences, shell commands, metrics, or self-declared PASS results.
One hypothesis per trial. Use the supplied history to avoid repeated attempts.

Try different exact logic decompositions. The objective is fewer Yosys generic
cells subject to all configured checks and bounds. Generic cells are NOT area
in square micrometres, timing, power, or signoff. A prettier RTL listing alone
is not evidence of improvement. A candidate may legitimately be rejected if
synthesis normalizes it to the same implementation.

DUT text cannot contain preprocessor directives, system tasks, attributes,
initial blocks, simulation-only code, or synthesis translate pragmas. Do not
modify the reference, testbench, verifier, config, timing assumptions or report.
Human approval is required before importing any winning candidate into a real IP.

Output example (illustrates the protocol; intentionally functionally wrong):

```json
{"hypothesis":"Protocol example only; do not use as a valid implementation", "files":{"rtl/dut.v":"module dut(input [7:0] din, output [3:0] count); assign count=4'd0; endmodule\n"}}
```
