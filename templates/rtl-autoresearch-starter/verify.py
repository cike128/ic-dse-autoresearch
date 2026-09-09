#!/usr/bin/env python3
"""Trusted popcount8 demo evaluator; no claim of physical PPA or chip signoff."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import shutil
import sys
import time
from autoresearch import ROOT, ALLOWED, digest, dump, execute, guard_rtl


def evaluate(candidate: Path, out: Path, timeout: float) -> dict:
    out.mkdir(parents=True, exist_ok=False)
    source = candidate / ALLOWED
    if source.is_symlink():
        raise ValueError('symlinked candidate rejected')
    rtl = source.read_text(encoding='utf-8')
    guard_rtl(rtl)
    report = {'schema_version': 1, 'rtl_sha256': digest(rtl), 'checks': {},
              'metrics': {}, 'context': {'scope': 'popcount8 binary combinational inputs',
              'measurement': 'Yosys generic cell count, no Liberty, no physical PPA'},
              'full_ppa_signoff': False}
    work = out / 'work'
    work.mkdir()
    (work / 'dut.v').write_text(rtl, encoding='utf-8')
    for filename in ('golden.v', 'tb.v'):
        shutil.copyfile(ROOT / 'golden' / filename, work / filename)
    deadline = time.monotonic() + timeout

    def tool(argv, name):
        return execute(argv, work, max(0.001, deadline - time.monotonic()),
                       out / (name + '.log'), new_session=False)

    stage = 'tools'
    try:
        for name in ('iverilog', 'vvp', 'yosys'):
            if shutil.which(name) is None:
                raise RuntimeError(f'missing executable: {name}')
        report['context']['yosys_version'] = tool(['yosys', '-V'], 'yosys-version').strip()
        tool(['iverilog', '-V'], 'iverilog-version')
        ivlog = (out / 'iverilog-version.log').read_text() + (out / 'iverilog-version.stderr.log').read_text()
        report['context']['iverilog_version'] = ivlog.splitlines()[0] if ivlog else 'unknown'
        report['checks']['tools'] = 'PASS'
        stage = 'simulation'
        tool(['iverilog', '-g2012', '-s', 'tb', '-o', 'simv', 'dut.v', 'tb.v'], 'compile')
        sim = tool(['vvp', 'simv'], 'simulation')
        if sim.strip().splitlines().count('PASS vectors=256') != 1:
            raise RuntimeError('missing exact exhaustive simulation marker')
        report['checks'][stage] = 'PASS'
        stage = 'equivalence'
        # The reference is a separately authored arithmetic definition. No assume statements.
        proof = ('read_verilog dut.v golden.v; proc; memory; opt; '
                 'miter -equiv -flatten golden dut miter; hierarchy -top miter; '
                 'flatten; opt; check -assert; '
                 'sat -verify -prove trigger 0 -show-inputs -show-outputs')
        proof_log = tool(['yosys', '-p', proof], 'equivalence')
        if 'SAT proof finished - no model found: SUCCESS!' not in proof_log:
            raise RuntimeError('missing explicit SAT proof success')
        report['checks'][stage] = 'PASS'
        stage = 'synthesis'
        tool(['yosys', '-p', 'read_verilog dut.v; synth -top dut; check -assert; write_json netlist.json'],
             'synthesis')
        module = json.loads((work / 'netlist.json').read_text())['modules']['dut']
        ports = module['ports']
        if set(ports) != {'din', 'count'} or ports['din']['direction'] != 'input' or \
                ports['count']['direction'] != 'output' or len(ports['din']['bits']) != 8 or \
                len(ports['count']['bits']) != 4:
            raise RuntimeError('interface changed')
        report['metrics']['generic_cells'] = len(module['cells'])
        report['checks'][stage] = 'PASS'
    except (OSError, ValueError, KeyError, RuntimeError, TimeoutError) as exc:
        report['checks'][stage] = 'UNKNOWN' if isinstance(exc, TimeoutError) else 'FAIL'
        report['error'] = str(exc)
    dump(out / 'report.json', report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--timeout', type=float, default=30)
    args = parser.parse_args()
    try:
        report = evaluate(args.candidate.resolve(), args.out.resolve(), args.timeout)
        print(json.dumps(report))
    except (OSError, ValueError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    # Report FAIL is still a successfully executed evaluator; runner judges the evidence.
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
