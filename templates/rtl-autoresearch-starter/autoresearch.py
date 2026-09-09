#!/usr/bin/env python3
"""Bounded, proposal-only RTL search. Standard library; Linux/macOS/WSL.

This is an engineering harness, NOT a security sandbox or signoff flow.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
from typing import Any

ROOT = Path(__file__).resolve().parent
ALLOWED = 'rtl/dut.v'
MAX_JSON = 1_000_000


def load_json(text: str) -> Any:
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError(f'duplicate JSON key: {key}')
            result[key] = value
        return result
    def constant(value):
        raise ValueError(f'non-finite JSON constant: {value}')
    return json.loads(text, object_pairs_hook=pairs, parse_constant=constant)


def dump(path: Path, obj: Any) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2,
                               allow_nan=False) + '\n', encoding='utf-8')


def digest(text: str) -> str:
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def guard_rtl(text: str) -> None:
    """Deliberately restrictive demo subset, not a complete Verilog sandbox."""
    import re
    if not isinstance(text, str) or not text.strip() or len(text.encode()) > 100_000:
        raise ValueError('RTL must be nonempty UTF-8 text, at most 100 KB')
    if not text.isascii() or '\x00' in text:
        raise ValueError('demo RTL must be ASCII without NUL bytes')
    # Check raw text as well as tokens; comments are intentionally not exempt.
    if any(token in text for token in ('`', '$', '(*', 'translate_off', 'translate_on')):
        raise ValueError('directives, system tasks, attributes and synthesis pragmas forbidden')
    if re.search(r'\b(initial|force|release|defparam|specify|primitive)\b', text):
        raise ValueError('unsupported or unsafe construct in demo RTL')
    if re.search(r'\balways\s*@\s*\(\s*(posedge|negedge)', text):
        raise ValueError('demo is combinational; clocked processes are forbidden')
    if len(re.findall(r'\bmodule\b', text)) != 1 or not re.search(r'\bmodule\s+dut\b', text):
        raise ValueError('exactly one module named dut is required')


def proposal(text: str) -> tuple[str, str, dict]:
    if len(text.encode()) > MAX_JSON:
        raise ValueError('proposal too large')
    obj = load_json(text)
    if not isinstance(obj, dict) or set(obj) - {'hypothesis', 'files', 'usage'}:
        raise ValueError('unexpected proposal fields')
    files = obj.get('files')
    if not isinstance(files, dict) or set(files) != {ALLOWED}:
        raise ValueError(f'only {ALLOWED} may be replaced')
    hypothesis = obj.get('hypothesis')
    if not isinstance(hypothesis, str) or not 1 <= len(hypothesis) <= 2000:
        raise ValueError('hypothesis must contain 1..2000 characters')
    guard_rtl(files[ALLOWED])
    usage = obj.get('usage', {})
    if not isinstance(usage, dict):
        raise ValueError('usage must be an object')
    return hypothesis, files[ALLOWED], usage


def frozen_hashes(config: Path) -> dict[str, str]:
    paths = [ROOT / name for name in
             ('autoresearch.py', 'verify.py', 'agent.py', 'program.md',
              'golden/golden.v', 'golden/tb.v', ALLOWED)] + [config]
    result = {}
    for path in paths:
        if path.is_symlink() or not path.is_file():
            raise ValueError(f'missing or symlinked trusted input: {path}')
        result[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def execute(argv: list[str], cwd: Path, seconds: float, log: Path,
            payload: str = '', new_session: bool = True) -> str:
    """No shell. Bounded output, timeout, and POSIX child-process-group cleanup."""
    if os.name != 'posix':
        raise RuntimeError('run in Linux, macOS or WSL; native Windows is not supported')
    if seconds <= 0:
        raise TimeoutError('wall-clock budget exhausted')
    if not argv or any(not isinstance(x, str) or not x for x in argv):
        raise ValueError('commands must be nonempty argv arrays')
    cwd.mkdir(parents=True, exist_ok=True)
    err_path = log.with_suffix('.stderr.log')
    with tempfile.TemporaryFile() as inp, log.open('wb') as out, err_path.open('wb') as err:
        inp.write(payload.encode()); inp.seek(0)
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
        process = subprocess.Popen(argv, cwd=cwd, stdin=inp, stdout=out, stderr=err,
                                   start_new_session=new_session, env=env)
        end = time.monotonic() + seconds
        try:
            while True:
                if os.fstat(out.fileno()).st_size + os.fstat(err.fileno()).st_size > 4_000_000:
                    raise RuntimeError('command output exceeded 4 MB')
                code = process.poll()
                if code is not None:
                    break
                if time.monotonic() >= end:
                    raise TimeoutError(f'timeout: {Path(argv[0]).name}')
                time.sleep(0.025)
        finally:
            # Clean up descendants even if their parent already exited.
            try:
                os.killpg(process.pid, signal.SIGKILL) if new_session else process.kill()
            except ProcessLookupError:
                pass
            process.wait()
    if code != 0:
        # Do not copy arbitrary stderr into API prompts (could contain credentials).
        raise RuntimeError(f'command exit {code}; inspect {log.name} and {err_path.name}')
    return log.read_text(encoding='utf-8')


def expand(argv: list[str], values: dict[str, str]) -> list[str]:
    return [arg.format_map(values) for arg in argv]


def finite(value: Any) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def judge(report: dict, config: dict, rtl_hash: str,
          expected_context: dict | None = None) -> tuple[bool, str]:
    """Missing evidence, FAIL, UNKNOWN, timeout and NaN never pass."""
    if not isinstance(report, dict) or report.get('schema_version') != 1:
        return False, 'bad report schema'
    if report.get('rtl_sha256') != rtl_hash:
        return False, 'report does not match candidate'
    checks = report.get('checks')
    if not isinstance(checks, dict):
        return False, 'missing checks'
    for name in config['required_checks']:
        if checks.get(name) != 'PASS':
            return False, f'{name} is not PASS'
    context = report.get('context')
    if not isinstance(context, dict) or not context:
        return False, 'missing measurement context'
    if expected_context is not None and context != expected_context:
        return False, 'measurement context changed'
    metrics = report.get('metrics')
    if not isinstance(metrics, dict):
        return False, 'missing metrics'
    names = set(config['limits']) | {config['objective']}
    for name in names:
        if not finite(metrics.get(name)):
            return False, f'missing/non-finite metric: {name}'
    for name, bounds in config['limits'].items():
        if 'min' in bounds and metrics[name] < bounds['min']:
            return False, f'{name} below hard minimum'
        if 'max' in bounds and metrics[name] > bounds['max']:
            return False, f'{name} above hard maximum'
    return True, 'all configured gates passed'


def check_config(c: dict) -> None:
    if not isinstance(c, dict) or c.get('schema_version') != 1:
        raise ValueError('unsupported config schema')
    for key in ('max_trials', 'max_no_improvement'):
        if type(c.get(key)) is not int or c[key] < 1:
            raise ValueError(f'{key} must be a positive integer')
    for key in ('max_wall_seconds', 'command_timeout_seconds', 'agent_timeout_seconds',
                'min_improvement'):
        if not finite(c.get(key)) or c[key] <= 0:
            raise ValueError(f'{key} must be positive and finite')
    for key in ('agent_command', 'evaluator_command', 'required_checks'):
        if not isinstance(c.get(key), list) or not c[key] or not all(
                isinstance(x, str) and x for x in c[key]):
            raise ValueError(f'{key} must be a nonempty string array')
    if not isinstance(c.get('objective'), str) or not c['objective']:
        raise ValueError('objective is required (minimization only)')
    if not isinstance(c.get('limits'), dict):
        raise ValueError('limits must be an object')
    for key, bounds in c['limits'].items():
        if not isinstance(bounds, dict) or not bounds or set(bounds) - {'min', 'max'}:
            raise ValueError(f'bad limits: {key}')
        if not all(finite(x) for x in bounds.values()):
            raise ValueError('limits must be finite numbers')
        if bounds.get('min', -math.inf) > bounds.get('max', math.inf):
            raise ValueError('minimum is greater than maximum')


def run(config_path: Path, output: Path) -> dict:
    config_path = config_path.resolve()
    config = load_json(config_path.read_text(encoding='utf-8'))
    check_config(config)
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)  # Never reuse stale output.
    pins = frozen_hashes(config_path)
    started = time.monotonic()
    deadline = started + config['max_wall_seconds']
    dump(output / 'config.snapshot.json', config)
    dump(output / 'trusted.sha256.json', pins)
    history: list[dict] = []
    seen: set[str] = set()
    best_rtl = (ROOT / ALLOWED).read_text(encoding='utf-8')
    best_report = None
    streak = 0
    stop_reason = 'max_trials'

    def pin_check():
        if frozen_hashes(config_path) != pins:
            raise RuntimeError('trusted input changed; stopping instead of changing the exam')

    def record(item):
        history.append(item)
        with (output / 'history.jsonl').open('a', encoding='utf-8') as file:
            file.write(json.dumps(item, ensure_ascii=False, allow_nan=False) + '\n')
        print(f"trial={item['trial']} {item['decision']}: {item['reason']}", flush=True)

    for trial in range(config['max_trials'] + 1):
        pin_check()
        if time.monotonic() >= deadline:
            stop_reason = 'wall_budget'; break
        folder = output / f'trial-{trial:04d}'
        folder.mkdir()
        hypothesis, usage = 'trusted baseline', {}
        try:
            if trial:
                request = {'trial': trial, 'spec': (ROOT / 'program.md').read_text(),
                           'best_files': {ALLOWED: best_rtl},
                           'best_report': best_report,
                           'history': history[-8:], 'remaining_seconds': deadline - time.monotonic()}
                values = {'python': sys.executable, 'root': str(ROOT)}
                raw = execute(expand(config['agent_command'], values), folder / 'agent-work',
                              min(config['agent_timeout_seconds'], deadline - time.monotonic()),
                              folder / 'proposal.json', json.dumps(request))
                pin_check()
                hypothesis, candidate, usage = proposal(raw)
            else:
                candidate = best_rtl
                guard_rtl(candidate)
            candidate_hash = digest(candidate)
            if candidate_hash in seen:
                record({'trial': trial, 'decision': 'SKIP_DUPLICATE', 'reason': 'same RTL hash',
                        'hypothesis': hypothesis, 'usage': usage})
                streak += 1
            else:
                seen.add(candidate_hash)
                candidate_dir = folder / 'candidate'
                (candidate_dir / 'rtl').mkdir(parents=True)
                (candidate_dir / ALLOWED).write_text(candidate, encoding='utf-8')
                evidence = folder / 'evidence'
                values = {'python': sys.executable, 'root': str(ROOT),
                          'candidate': str(candidate_dir), 'out': str(evidence),
                          'timeout': str(min(config['command_timeout_seconds'],
                                             max(0.001, deadline - time.monotonic())))}
                execute(expand(config['evaluator_command'], values), folder,
                        min(config['command_timeout_seconds'], deadline - time.monotonic()),
                        folder / 'evaluator.log')
                pin_check()
                # Detect even accidental mutation of the candidate during evaluation.
                if (candidate_dir / ALLOWED).read_text() != candidate:
                    raise RuntimeError('candidate changed during evaluation')
                report_path = evidence / 'report.json'
                if report_path.is_symlink() or report_path.stat().st_size > MAX_JSON:
                    raise ValueError('invalid report file')
                report = load_json(report_path.read_text(encoding='utf-8'))
                ok, reason = judge(report, config, candidate_hash,
                                   best_report['context'] if best_report else None)
                if trial == 0 and not ok:
                    raise RuntimeError(f'baseline failed: {reason}')
                improvement = (best_report is None or
                    best_report['metrics'][config['objective']] - report['metrics'].get(
                        config['objective'], math.inf) >= config['min_improvement']) if ok else False
                keep = ok and improvement
                if keep:
                    best_rtl, best_report = candidate, report
                    best = output / 'best'
                    (best / 'rtl').mkdir(parents=True, exist_ok=True)
                    (best / ALLOWED).write_text(best_rtl, encoding='utf-8')
                    dump(best / 'report.json', best_report)
                    dump(best / 'origin.json', {'trial': trial, 'rtl_sha256': candidate_hash,
                                               'evidence': str(evidence.relative_to(output))})
                    streak = 0
                else:
                    streak += 1
                record({'trial': trial, 'decision': 'KEEP' if keep else 'REJECT',
                        'reason': reason if not ok or keep else 'no sufficient improvement',
                        'hypothesis': hypothesis, 'rtl_sha256': candidate_hash,
                        'metrics': report.get('metrics', {}), 'usage': usage})
        except (ValueError, RuntimeError, OSError, TimeoutError, KeyError) as exc:
            pin_check()
            record({'trial': trial, 'decision': 'ERROR', 'reason': str(exc),
                    'hypothesis': hypothesis, 'usage': usage})
            if trial == 0:
                raise RuntimeError('baseline not accepted; no search was performed') from exc
            streak += 1
        if streak >= config['max_no_improvement']:
            stop_reason = 'no_improvement_budget'; break
    pin_check()
    if best_report is None:
        raise RuntimeError('no verified baseline within budget')
    summary = {'status': 'COMPLETED', 'stop_reason': stop_reason,
               'elapsed_seconds': round(time.monotonic() - started, 3),
               'trials_including_baseline': len(history),
               'best_metrics': best_report['metrics'], 'context': best_report['context'],
               'human_signoff': 'REQUIRED', 'full_ppa_signoff': False}
    dump(output / 'summary.json', summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, default=ROOT / 'config.demo.json')
    parser.add_argument('--out', type=Path, required=True, help='new output directory; must not exist')
    args = parser.parse_args()
    try:
        print(json.dumps(run(args.config, args.out), ensure_ascii=False, indent=2))
    except (ValueError, RuntimeError, OSError, TimeoutError, KeyboardInterrupt) as exc:
        print(f'STOPPED: {exc}', file=sys.stderr)
        return 1
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
