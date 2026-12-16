from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

S = Path(__file__).resolve().parents[1] / 'skills/video-editor'
sys.path[:0] = [str(S/'scripts'), str(S/'adapters')]
import chatcut_plan
import joins
import media
import records
import survey
import taste


class NativeTest(unittest.TestCase):
    def setUp(self):
        history = patch.dict('os.environ', {'VIDEO_EDITOR_AUDIT_HISTORY':'0'})
        history.start()
        self.addCleanup(history.stop)
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for module, name in [(survey, 'notes'), (taste, 'defaults')]:
            stub = patch.object(module, 'ROOT', self.root/name)
            stub.start()
            self.addCleanup(stub.stop)

    def test_no_scan_and_shared_notes(self):
        source = self.root/'clip.mov'
        source.write_bytes(b'original')
        with patch.object(survey, 'scan', side_effect=AssertionError('unexpected scan')), \
             patch.object(media, 'probe', return_value=(4000000, {}, {'index':1})):
            info = records.lookup(source)
            key = info['key']
            report = self.root/'offline.json'
            survey.write_json(report, dict(key=key,source=str(source.resolve()),duration_us=4000000,
                                          pages=[dict(file='unused.jpg',times_us=[2000])]))
            survey.observations(report, dict(text='archived', pages=[0]))
            self.assertEqual(records.lookup(source)['notes'][0]['text'], 'archived')
            note = dict(text='new action',frames_us=[102000, 102000],heard_us=[[2000,4000000]])
            self.assertEqual(records.record(source,key,note), 2)
            self.assertEqual(records.record(source,key,note), 2)
            self.assertEqual(records.lookup(source,'ACTION')['notes'][0]['frames_us'],[102000])
            self.assertEqual(records.lookup(source,summary=True)['sampled_frames'],2)
            self.assertEqual(len(survey.observations(report)['notes']),2)
            for bad in [dict(pages=[1]),dict(frames_us=[4000000]),dict(heard_us=[[1,0]]),{}]:
                with self.assertRaises(ValueError):
                    records.record(source,key,dict(text='invalid',**bad))
            source.write_bytes(b'replaced')
            self.assertEqual(records.lookup(source)['notes'],[])
            with self.assertRaises(ValueError):
                records.record(source,key,note)

    def test_checkpoints_and_scope(self):
        rule = dict(topic='pacing',text='Example',evidence='test',genre='VLOG')
        item = taste.run('suggest',entry=rule)
        self.assertEqual(taste.run('read',genre='vlog'),[])
        self.assertEqual(taste.run('review',genre='vlog')['candidates'][0]['id'],item['id'])
        self.assertEqual(taste.run('add',entry=rule)['status'],'candidate')
        taste.run('confirm',uid=item['id'])
        self.assertEqual(taste.run('read',genre='interview'),[])
        other = taste.run('add',entry=dict(rule,project='p'))
        self.assertEqual(len(taste.run('read',project='q',genre='vlog')),1)
        self.assertEqual(taste.run('read',project='p',genre='vlog')[0]['id'],other['id'])
        self.assertEqual(taste.run('read',project='p'),[])
        with self.assertRaises(ValueError):
            taste.run('correct',uid=other['id'],entry=rule)
        taste.run('correct',uid=other['id'],entry=dict(rule,project='p',text='Changed'))
        self.assertEqual(taste.run('read',project='p',genre='vlog')[0]['text'],'Changed')
        taste.run('reject',uid=item['id'])
        self.assertEqual(taste.run('suggest',entry=rule)['status'],'rejected')
        self.assertEqual(taste.run('read',genre='vlog'),[])
        taste.run('forget',uid=other['id'])
        self.assertEqual(taste.run('read',genre='vlog',project='p'),[])
        self.assertEqual((taste.ROOT/'rules.json').stat().st_mode & 0o777,0o600)
        self.assertEqual(taste.ROOT.stat().st_mode & 0o777,0o700)

    def test_unexpected_spacing_needs_review(self):
        sources = {'s':dict(duration_us=3000000)}
        items = [dict(id='a',assetId='s',startFrame=0,durationFrames=30,sourceIn=0),
                 dict(id='b',assetId='s',startFrame=32,durationFrames=30,sourceIn=1000000)]
        for start in (29,32):
            items[1]['startFrame'] = start
            r = joins.audit(chatcut_plan.plan(30,sources,items,items), self.root)
            expected = {'context','spacing'}
            if start < 30:
                expected.add('sync')
                self.assertEqual(r['sync'][0]['reasons'], ['coverage'])
            self.assertEqual({x['kind'] for x in r['pending']}, expected)
            self.assertIn(start,r['review_frames'])

    def test_native_risk_and_missing_trigger(self):
        sources = {'s':dict(duration_us=6000000)}
        items = [dict(id='a',assetId='s',startFrame=0,durationFrames=30,sourceIn=0),
                 dict(id='b',assetId='s',startFrame=30,durationFrames=30,sourceIn=5000000)]
        steps = [['picture','s',500000,900000],['picture','s',5500000,5800000]]
        beats = [dict(name='exchange',within=[0,60],steps=steps)]
        with patch.object(joins,'make_sheets',side_effect=AssertionError('no sheets')):
            def audit(**kw):
                return joins.audit(chatcut_plan.plan(30,sources,items,items,**kw),self.root)
            self.assertFalse(audit()['pending'])
            self.assertTrue(audit(review_ids={'b'})['pending'])
            result = audit(beats=beats)
            self.assertEqual(result['pending'][0]['kind'],'omission')
            self.assertEqual(result['native_windows'][0],dict(frame=30,source='s',
                start_us=0,end_us=6000000,reason='trace_action'))
            steps[0][2:]=[2500000,3500000]
            result = audit(beats=beats)
            self.assertEqual(result['missing_steps'][0]['step'],0)
            self.assertEqual(result['native_windows'][0]['reason'],'missing_step')
            items[1]['sourceIn']+=2000
            with self.assertRaises(ValueError):
                audit()
