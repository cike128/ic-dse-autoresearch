import contextlib
import copy
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import autoresearch as ar
import agent
import verify

FAKE_EVALUATOR = '''import argparse, hashlib, json
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('--candidate'); p.add_argument('--out'); p.add_argument('--timeout')
a=p.parse_args(); out=Path(a.out); out.mkdir(parents=True)
s=(Path(a.candidate)/'rtl/dut.v').read_text()
bad="assign count = 4'd0;" in s
r={'schema_version':1,'rtl_sha256':hashlib.sha256(s.encode()).hexdigest(),
   'checks':{k:('FAIL' if bad else 'PASS') for k in ['simulation','equivalence','synthesis']},
   'context':{'scope':'FAKE_CONTROLLER_TEST_ONLY_NOT_RTL_VERIFICATION'},
   'metrics':{'generic_cells':20 if 'wire [1:0] p0' in s else 100}}
(out/'report.json').write_text(json.dumps(r))
'''


class ControllerTests(unittest.TestCase):
    def setUp(self):
        self.config = ar.load_json((ar.ROOT/'config.demo.json').read_text())
        self.rtl = (ar.ROOT/'rtl/dut.v').read_text()
        self.report = {'schema_version':1, 'rtl_sha256':ar.digest(self.rtl),
            'checks':{k:'PASS' for k in self.config['required_checks']},
            'context':{'kind':'UNIT_TEST_ONLY'}, 'metrics':{'generic_cells':100}}

    def judge(self, report=None, config=None, context=None):
        return ar.judge(report or self.report, config or self.config, ar.digest(self.rtl), context)

    def test_valid_report(self):
        self.assertTrue(self.judge()[0])

    def test_nonpass_checks_fail_closed(self):
        for status in ['FAIL','UNKNOWN',None,True,'pass','TIMEOUT']:
            with self.subTest(status=status):
                r=copy.deepcopy(self.report); r['checks']['equivalence']=status
                self.assertFalse(self.judge(r)[0])

    def test_missing_check(self):
        del self.report['checks']['simulation']; self.assertFalse(self.judge()[0])

    def test_wrong_candidate_hash(self):
        self.report['rtl_sha256']='wrong'; self.assertFalse(self.judge()[0])

    def test_changed_context(self):
        self.assertFalse(self.judge(context={'kind':'OTHER_CORNER'})[0])

    def test_nan_infinity_bool_rejected(self):
        for metric in [float('nan'),float('inf'),True,None,'100']:
            self.report['metrics']['generic_cells']=metric
            self.assertFalse(self.judge()[0])

    def test_missing_physical_metric_rejected(self):
        self.config['limits']['power_mw']={'max':1.5}
        self.assertFalse(self.judge()[0])

    def test_hard_limits_not_overridden_by_score(self):
        self.config['limits']['worst_slack_ns']={'min':0}
        self.report['metrics'].update(generic_cells=1,worst_slack_ns=-0.001)
        self.assertFalse(self.judge()[0])

    def test_duplicate_json_keys(self):
        with self.assertRaises(ValueError): ar.load_json('{"a":1,"a":2}')

    def test_json_nonfinite(self):
        for s in ['{"x":NaN}','{"x":Infinity}']:
            with self.assertRaises(ValueError): ar.load_json(s)

    def test_allowlist(self):
        for path in ['../golden.v','golden/golden.v','/tmp/rtl.v','rtl/../dut.v']:
            with self.assertRaises(ValueError):
                ar.proposal(json.dumps({'hypothesis':'bad path','files':{path:self.rtl}}))

    def test_system_tasks_directives_and_attributes(self):
        for extra in ['$display("PASS");','`include "secret"','(* keep *)','initial begin end']:
            with self.assertRaises(ValueError): ar.guard_rtl(self.rtl+'\n'+extra)

    def test_demo_proposal_is_valid_protocol(self):
        for n in [1,2,3]:
            obj=agent.demo({'trial':n,'best_files':{'rtl/dut.v':self.rtl}})
            self.assertEqual(ar.proposal(json.dumps(obj))[1],obj['files']['rtl/dut.v'])

    def test_config_limits(self):
        for key,value in [('max_trials',0),('max_wall_seconds',float('nan')),('min_improvement',0)]:
            c=copy.deepcopy(self.config);c[key]=value
            with self.assertRaises(ValueError): ar.check_config(c)

    def test_command_nonzero_and_timeout(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)
            with self.assertRaises(RuntimeError):
                ar.execute([sys.executable,'-c','raise SystemExit(3)'],p,3,p/'exit.log')
            with self.assertRaises(TimeoutError):
                ar.execute([sys.executable,'-c','import time;time.sleep(3)'],p,0.1,p/'timeout.log')

    def test_command_output_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)
            with self.assertRaises(RuntimeError):
                ar.execute([sys.executable,'-c','print("x"*5000000)'],p,3,p/'big.log')

    def test_full_controller_with_explicitly_fake_metrics(self):
        before=self.rtl
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory); fake=p/'fake_eval.py';fake.write_text(FAKE_EVALUATOR)
            c=copy.deepcopy(self.config);c['evaluator_command'][1]=str(fake)
            cfg=p/'config.json';ar.dump(cfg,c)
            with contextlib.redirect_stdout(io.StringIO()): summary=ar.run(cfg,p/'run')
            rows=[json.loads(x) for x in (p/'run/history.jsonl').read_text().splitlines()]
            self.assertEqual([x['decision'] for x in rows],
                             ['KEEP','REJECT','KEEP','SKIP_DUPLICATE','SKIP_DUPLICATE'])
            self.assertEqual(summary['best_metrics']['generic_cells'],20)
            self.assertEqual((p/'run/best/rtl/dut.v').read_text(),agent.BALANCED)
            self.assertEqual((ar.ROOT/'rtl/dut.v').read_text(),before)
            self.assertFalse(summary['full_ppa_signoff'])
            with self.assertRaises(FileExistsError): ar.run(cfg,p/'run')

    def test_failed_baseline_stops_before_agent(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory);fake=p/'fake_eval.py'
            fake.write_text(FAKE_EVALUATOR.replace('bad="assign count = 4\'d0;" in s','bad=True'))
            c=copy.deepcopy(self.config);c['evaluator_command'][1]=str(fake)
            cfg=p/'config.json';ar.dump(cfg,c)
            with contextlib.redirect_stdout(io.StringIO()),self.assertRaises(RuntimeError):
                ar.run(cfg,p/'run')
            self.assertFalse((p/'run/trial-0001').exists())
            self.assertFalse((p/'run/best').exists())

    def test_frozen_input_change_stops_run(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)
            with patch.object(ar,'frozen_hashes',side_effect=[{'x':'before'},{'x':'after'}]):
                with self.assertRaisesRegex(RuntimeError,'trusted input changed'):
                    ar.run(ar.ROOT/'config.demo.json',p/'run')

    def test_missing_eda_does_not_pass(self):
        with tempfile.TemporaryDirectory() as directory, patch('verify.shutil.which',return_value=None):
            r=verify.evaluate(ar.ROOT,Path(directory)/'evidence',2)
            self.assertEqual(r['checks']['tools'],'FAIL')
            self.assertFalse(self.judge(r)[0])

    def test_live_model_requires_explicit_credentials(self):
        with patch.dict('os.environ',{},clear=True),self.assertRaises(ValueError):
            agent.openai({'remaining_seconds':1})


EDA_AVAILABLE=all(shutil.which(x) for x in ['iverilog','vvp','yosys'])

@unittest.skipUnless(EDA_AVAILABLE,'Icarus/Yosys absent: no real RTL/EDA result claimed')
class EDAIntegrationTests(unittest.TestCase):
    def test_reference_baseline_and_balanced(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            for name,text in [('baseline',(ar.ROOT/'rtl/dut.v').read_text()),('balanced',agent.BALANCED)]:
                candidate=root/name;(candidate/'rtl').mkdir(parents=True)
                (candidate/'rtl/dut.v').write_text(text)
                report=verify.evaluate(candidate,root/(name+'-evidence'),30)
                for check in ['simulation','equivalence','synthesis']:
                    self.assertEqual(report['checks'].get(check),'PASS',report)

    def test_wrong_design_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);candidate=root/'candidate';(candidate/'rtl').mkdir(parents=True)
            wrong=agent.demo({'trial':1})['files']['rtl/dut.v']
            (candidate/'rtl/dut.v').write_text(wrong)
            report=verify.evaluate(candidate,root/'evidence',30)
            self.assertEqual(report['checks'].get('simulation'),'FAIL')

if __name__=='__main__': unittest.main()
