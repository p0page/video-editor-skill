from pathlib import Path
import sys
import subprocess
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

    def test_independent_media_tools_before_bundled_fallback(self):
        with patch.dict('os.environ',PATH=str(self.root)):
            for name in ('ffmpeg','ffprobe'):
                tool = self.root/name
                tool.touch(mode=0o700)
                self.assertEqual(media.media_tool(name),str(tool))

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
        rule = dict(tags=['vlog','pacing'],text='Example',evidence='test')
        item = taste.run('suggest',entry=rule)
        self.assertEqual(taste.run('read'),[])
        self.assertEqual(taste.run('review')['candidates'][0]['id'],item['id'])
        self.assertEqual(taste.run('add',entry=rule)['status'],'candidate')
        taste.run('confirm',uid=item['id'])
        other = taste.run('add',entry=dict(rule,project='p'))
        self.assertEqual(len(taste.run('read',project='q')),1)
        self.assertEqual([r['id'] for r in taste.run('read',project='p')],[other['id'],item['id']])
        with self.assertRaises(ValueError):
            taste.run('correct',uid=other['id'],entry=rule)
        taste.run('correct',uid=other['id'],entry=dict(rule,project='p',text='Changed'))
        self.assertEqual(taste.run('read',project='p')[0]['text'],'Changed')
        taste.run('reject',uid=item['id'])
        self.assertEqual(taste.run('suggest',entry=rule)['status'],'rejected')
        self.assertEqual(taste.run('read'),[])
        taste.run('forget',uid=other['id'])
        self.assertEqual(taste.run('read',project='p'),[])
        self.assertEqual((taste.ROOT/'rules.json').stat().st_mode & 0o777,0o600)
        self.assertEqual(taste.ROOT.stat().st_mode & 0o777,0o700)

    def test_free_tags_do_not_filter_or_grant_project_access(self):
        base = dict(text='Example', evidence='test')
        for tags in ([' VLOG ', '竖屏', 'vlog'], ['interview'], []):
            taste.run('add',entry=dict(base,tags=tags))
        taste.run('add',entry=dict(base,project='p',tags=['interview']))
        taste.run('suggest',entry=dict(base,project='p',tags=['private']))
        self.assertFalse(taste.run('review',project='q')['candidates'])
        self.assertEqual([r['tags'] for r in taste.run('read')],[['vlog','竖屏'],['interview'],[]])
        duplicate = taste.run('add',entry=dict(base,tags=['竖屏','Vlog']))
        self.assertTrue(duplicate['duplicate'])
        taste.run('correct',uid=duplicate['id'],entry=dict(base,text='revised'))
        self.assertEqual(taste.run('read')[0]['tags'],['vlog','竖屏'])
        taste.run('correct',uid=duplicate['id'],entry=dict(base,text='revised',tags=[]))
        self.assertEqual(taste.run('read')[0]['tags'],[])
        for tags in (None, 'vlog', [0], ['  ']):
            with self.assertRaises(ValueError):
                taste.run('add',entry=dict(base,tags=tags))

    def test_no_old_cli_switches(self):
        for cmd,flag in [('read','--genre'),('review','--topic')]:
            result = subprocess.run([sys.executable,'-B',str(S/'scripts/taste.py'),cmd,flag,'old'],
                                    capture_output=True,text=True)
            self.assertEqual(result.returncode,2)
            self.assertIn('unrecognized arguments',result.stderr)

    def test_legacy_labels_migrate_without_changing_status_or_project(self):
        old = dict(id='legacy',genre='VLOG',topic='workflow',text='rule',
                   project='p',status='candidate',evidence='test')
        with taste.locked_rules() as rows:
            rows.append(old)
        self.assertFalse(taste.run('review')['candidates'])
        view = taste.run('review',project='p')['candidates'][0]
        self.assertEqual(view['tags'],['vlog','workflow'])
        self.assertEqual(view['type'],'workflow')
        with taste.locked_rules() as rows:
            self.assertEqual(rows,[old])
        base = dict(project='p',text='rule',evidence='test')
        self.assertEqual(taste.run('add',entry=dict(base,tags=['workflow','vlog']))['status'],'candidate')
        with taste.locked_rules() as rows:
            self.assertEqual(rows,[view])
        taste.run('reject',uid='legacy')
        legacy = dict(base,genre='vlog',topic='workflow')
        self.assertEqual(taste.run('suggest',entry=legacy)['status'],'rejected')
        self.assertFalse(taste.run('read',project='p'))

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

    def test_stream_bound_listening_and_legacy_notes(self):
        src = self.root/'two-streams.mov'
        src.write_bytes(b'fixture')
        def probe(path,audio_index=None):
            return 3000000,{},dict(index=audio_index or 1,stream_count=2)
        with patch.object(media,'probe',side_effect=probe):
            key = records.lookup(src)['key']
            legacy = dict(text='old mic',heard_us=[[100,200]],frames_us=[])
            survey.write_json(survey.ROOT/(key+'.json'),[legacy])
            self.assertEqual(records.lookup(src)['unverified_audio'],1)
            self.assertFalse(records.lookup(src)['notes'])
            with self.assertRaises(ValueError):
                records.record(src,key,legacy)
            records.record(src,key,dict(text='visual',frames_us=[100]))
            records.record(src,key,dict(text='second mic',audio_index=2,heard_us=[[100,200]]))
            self.assertEqual([n['text'] for n in records.lookup(src)['notes']],['visual'])
            self.assertEqual(records.lookup(src,summary=True,audio_index=2)['heard_intervals'],1)
            self.assertEqual(records.lookup(src,summary=True,audio_index=1)['heard_intervals'],0)
        with patch.object(media,'probe',return_value=(3000000,{},dict(index=1,stream_count=1))):
            self.assertEqual(records.lookup(src)['notes'][0]['text'],'old mic')

    def test_techniques_are_optional_and_preserve_tags_and_status(self):
        base = dict(tags=['interview','story'], evidence='feedback')
        taste.run('add',entry=dict(base,type='preference',text='style'))
        taste.run('add',entry=dict(base,type='workflow',text='approval'))
        technique = dict(base,type='technique',text='method')
        uid = taste.run('suggest',entry=technique)['id']
        self.assertFalse(taste.run('read',kind='technique'))
        self.assertEqual(taste.run('review')['candidates'][0]['type'],'technique')
        taste.run('confirm',uid=uid)
        self.assertEqual([r['text'] for r in taste.run('read')],['style','approval'])
        taste.run('correct',uid=uid,entry=dict(text='revised method', evidence='test'))
        updated = taste.run('read',kind='technique')[0]
        self.assertEqual((updated['id'], updated['tags']), (uid, base['tags']))
        taste.run('reject',uid=uid)
        self.assertEqual(taste.run('add',entry=dict(base,text='revised method'))['status'],'rejected')
        self.assertFalse(taste.run('read',kind='technique'))
        with self.assertRaises(ValueError):
            taste.run('add',entry=dict(technique,type='other'))

    def test_legacy_tip_is_an_opt_in_technique(self):
        base = dict(topic='story', evidence='feedback')
        with taste.locked_rules() as rows:
            rows.append(dict(base, id='old', type='tip', text='original', status='confirmed'))
        self.assertFalse(taste.run('read'))
        current = taste.run('read', kind='technique')
        self.assertEqual(current[0]['type'], 'technique')
        self.assertEqual(taste.run('read', kind='tip'), current)
        taste.run('correct', uid='old', entry=dict(base, text='revised'))
        taste.run('add', entry=dict(base, type='tip', text='another'))
        with taste.locked_rules() as rows:
            self.assertEqual([r['type'] for r in rows], ['technique', 'technique'])
        self.assertFalse(taste.run('read'))

    def test_legacy_defaults_and_atomic_rollback(self):
        with taste.locked_rules() as rows:
            for topic in ('pacing','workflow'):
                rows.append(dict(id=topic,topic=topic,text='example',status='confirmed',evidence='test'))
        self.assertEqual([r['type'] for r in taste.run('read')],['preference','workflow'])
        with self.assertRaises(ValueError):
            with taste.locked_rules() as rows:
                rows.clear()
                raise ValueError('abort')
        self.assertEqual(len(taste.run('read')),2)
