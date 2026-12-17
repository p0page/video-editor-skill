from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT/'skills/video-editor/scripts'
sys.path.insert(0,str(SCRIPTS))
import audit_log
import joins


class AuditLogTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.db = self.work/'store/runs.sqlite3'
        for stub in (patch.object(audit_log,'ROOT',self.db.parent),
                     patch.dict(os.environ, VIDEO_EDITOR_AUDIT_HISTORY='1')):
            stub.start()
            self.addCleanup(stub.stop)
        self.source = 'private-asset-id'
        self.plan = dict(fps=30, sources={self.source:dict(path='private-source-path',rows=[
            dict(text='private-transcript',start_us=850000,end_us=1200000,precision='word')])},
            picture=[dict(source=self.source,frame=0,frames=30,in_us=0)], sound=[],
            snapshot=dict(timeline_id='private-timeline',duration=30,
                          layers=[dict(source=self.source,frame=0,end=30,description='private-layer')]))
        self.plan['sound'] = [dict(self.plan['picture'][0],in_us=10000)]

    def rows(self):
        with closing(sqlite3.connect(self.db)) as db:
            return [json.loads(data) for data, in db.execute('SELECT payload FROM runs ORDER BY seq')]

    def test_only_facts_and_receipt_times(self):
        report = joins.audit(self.plan,self.work)
        self.assertIn('private-transcript',json.dumps(report))
        key = next(r['id'] for r in report['pending'] if r['kind']=='sync')
        receipt = dict(preview=dict(ids=[key],timeline_id='private-timeline',from_frame=0,
                                    media_ids=['private-media']), frames_us=[12000],heard_us=[[0,500000]])
        self.plan['decisions'] = {key:dict(reason='private-reason',receipt=receipt)}
        joins.audit(self.plan,self.work)
        rows = self.rows()
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[1]['checks'][0]['status'],'reviewed_sample')
        self.assertEqual(rows[1]['checks'][0]['heard_us'],[[0,500000]])
        self.assertEqual(rows[1]['edges'][1]['margin_us'],-190000)
        self.assertIn('offset',rows[1]['sync'][0][2])
        self.assertNotIn(b'private-',self.db.read_bytes())
        self.assertEqual(self.db.stat().st_mode & 0o777,0o600)
        self.assertEqual(self.db.parent.stat().st_mode & 0o777,0o700)

    def test_repeat_change_revert_and_expiry(self):
        for pos in [0,0,5000,0]:
            self.plan['sound'][0]['in_us'] = pos
            joins.audit(self.plan,self.work)
        self.assertEqual([r['sound'][0][3] for r in self.rows()],[0,5000,0])
        with patch.object(audit_log.time,'time',return_value=4000000000):
            joins.audit(self.plan,self.work)
        self.assertEqual(len(self.rows()),1)

    def test_caps_are_independent(self):
        with patch.object(audit_log,'MAX_RUNS',2):
            for t in range(3):
                audit_log._append('scope',json.dumps([t]).encode(),t)
            self.assertEqual(self.rows(),[[1],[2]])
        with patch.object(audit_log,'MAX_BYTES',4):
            audit_log._append('scope',b'[3]',3)
            self.assertEqual(self.rows(),[[3]])
            audit_log._append('scope',b'[33333]',4)
            self.assertEqual(self.rows(),[[3]])

    def test_opt_out_unavailable_and_locked_db_do_not_change_audit(self):
        with patch.dict(os.environ, VIDEO_EDITOR_AUDIT_HISTORY='0'):
            baseline = joins.audit(self.plan,self.work)
        self.assertFalse(self.db.exists())
        with patch.object(audit_log,'_append',side_effect=OSError('full disk')):
            self.assertEqual(baseline, joins.audit(self.plan,self.work))
        self.assertEqual(baseline, joins.audit(self.plan,self.work))
        with closing(sqlite3.connect(self.db)) as db:
            db.execute('BEGIN EXCLUSIVE')
            self.assertEqual(baseline, joins.audit(self.plan,self.work))

    def test_development_tool_never_populates_history(self):
        plan = self.work/'plan.json'
        plan.write_text(json.dumps(self.plan))
        params = self.work/'settings.json'
        params.write_text('{}')
        env = dict(os.environ,HOME=str(self.work))
        def invoke(tool,*args):
            return subprocess.run([sys.executable,'-B',str(tool),str(plan),'--out',str(self.work),*args],
                                  env=env,check=True,capture_output=True)
        invoke(ROOT/'tools/replay.py','--tuning',str(params))
        self.assertFalse(list(self.work.rglob('runs.sqlite3')))
        env.pop('VIDEO_EDITOR_AUDIT_HISTORY',None)
        disabled = invoke(SCRIPTS/'joins.py')
        self.assertFalse(list(self.work.rglob('runs.sqlite3')))
        env['VIDEO_EDITOR_AUDIT_HISTORY'] = '1'
        normal = invoke(SCRIPTS/'joins.py')
        self.assertEqual(len(list(self.work.rglob('runs.sqlite3'))),1)
        self.assertEqual((normal.stdout,normal.stderr),(disabled.stdout,disabled.stderr))
