from pathlib import Path
from types import SimpleNamespace
import sys
import tempfile
import unittest
from unittest.mock import patch
import json
import subprocess

SKILL = Path(__file__).resolve().parents[1] / 'skills/video-editor'
sys.path[:0] = [str(SKILL/'scripts'), str(SKILL/'adapters')]
import boundaries
import chatcut_plan
import joins
import media


def item(uid, asset, track, start=0, length=60):
    return dict(id=uid, assetId=asset, trackId=track, startFrame=start,
                durationFrames=length, sourceIn=0)


class ReviewTest(unittest.TestCase):
    def setUp(self):
        history = patch.dict('os.environ', {'VIDEO_EDITOR_AUDIT_HISTORY':'0'})
        history.start()
        self.addCleanup(history.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        self.sources = {'v':{},'other':{},'mix':dict(kind='audio')}
        self.tl = dict(id='timeline',durationFrames=300,
                       tracks=[dict(id=k) for k in ('picture','original','extra')],
                       videoItems=[item('shot','v','picture')],
                       audioItems=[item('sound','other','original'),item('music','mix','extra')],
                       relations=[])

    def audit(self, decisions=None):
        p = chatcut_plan.snapshot(30,self.sources,self.tl)
        return joins.audit(dict(p,decisions=decisions or {}),self.out)

    def test_coverage_independent_of_gain_and_roles(self):
        a = dict(frame=0,frames=30,source='v',in_us=0)
        steps = [['sound','v',900000,1100000],['sound','v',1400000,1500000]]
        for attrs in [dict(gain_db=-1),dict(fade_in=1),dict(role='ambient')]:
            b = dict(a,frame=30,in_us=1000000,**attrs)
            p = dict(fps=30,sources=self.sources,picture=[dict(a,frames=60)],sound=[a,b],
                     beats=[dict(name='turn',within=[0,60],steps=steps)])
            self.assertFalse(joins.audit(p,self.out)['missing_steps'])
            b['in_us'] += 100000
            self.assertTrue(joins.audit(p,self.out)['missing_steps'])

    def test_missing_lane_is_not_clean(self):
        self.tl['audioItems'] = []
        r = self.audit()
        self.assertEqual(r['sync'][0]['reasons'],['coverage'])
        self.assertEqual(r['summary']['sequence'],'not_assessed')
        self.assertEqual(r['native_windows'][0]['reason'],'sync_picture')
        self.assertEqual(r['preview_windows'][0]['ids'],[r['pending'][0]['id']])
        p = chatcut_plan.plan(30,self.sources,self.tl['videoItems'],[])
        self.assertTrue(joins.audit(p,self.out)['pending'])

    def test_live_review_requires_samples_and_invalidates_only_local_changes(self):
        r = self.audit()
        self.assertEqual(len(r['layers']),3)
        self.assertEqual(r['layers'][-1]['state'],'additional_audio')
        self.assertIn('source',r['sync'][0]['reasons'])
        self.assertEqual({w['reason'] for w in r['native_windows']},{'sync_picture','sync_sound'})
        key = r['pending'][0]['id']
        self.assertEqual(self.audit({key:'ok'})['pending'][0]['status'],'needs_preview')
        receipt = dict(preview=dict(timeline_id='wrong',from_frame=0,ids=[key],media_ids=['hash']),
                       frames_us=[100000],heard_us=[[0,1000000]])
        decisions = {key:dict(reason='Checked the match',receipt=receipt)}
        self.assertTrue(self.audit(decisions)['pending'])
        receipt['preview']['timeline_id'] = 'timeline'
        self.assertFalse(self.audit(decisions)['pending'])
        receipt['heard_us'] = []
        self.assertTrue(self.audit(decisions)['pending'])
        receipt['heard_us'] = [[0,1000000]]
        self.tl['audioItems'].append(item('later','mix','extra',240))
        self.assertFalse(self.audit(decisions)['pending'])
        self.tl['audioItems'][0]['volume'] = {'level':-80}
        self.assertTrue(self.audit(decisions)['pending'])
        self.tl['audioItems'][0].pop('volume')
        self.tl['audioItems'].pop(1)
        self.assertTrue(self.audit(decisions)['pending'])


    def test_readback_both_sides_and_stream_resolution(self):
        self.tl['videoItems'][0]['startFrame'] = 30
        self.tl['audioItems'][0]['startFrame'] = 30
        self.sources['other'].update(audio_streams=2,audio_index=2,playback_audio_index=1)
        r = self.audit()
        self.assertEqual(r['mapping_gaps'][0]['intervals'],[[30,90]])
        self.sources['other']['playback_audio_index'] = 2
        refreshed = self.audit()
        self.assertFalse(refreshed['mapping_gaps'])
        key = refreshed['pending'][0]['id']
        self.assertNotEqual(r['pending'][0]['id'],key)
        receipt = dict(preview=dict(timeline_id='timeline',from_frame=0,ids=[key],media_ids=['m']),
                       frames_us=[800000,1200000],heard_us=[[0,1000001]])
        d = {key:dict(reason='verified',receipt=receipt)}
        self.assertTrue(self.audit(d)['pending'])
        receipt['heard_us'].append([1000001,1200000])
        self.assertFalse(self.audit(d)['pending'])
        receipt['frames_us'] = [1200000]
        self.assertTrue(self.audit(d)['pending'])

    def test_cli_replay_isolated_from_live_check(self):
        def dump(name,data):
            p = self.out/name
            p.write_text(json.dumps(data))
            return str(p)
        inputs = dump('plan.json',dict(fps=30,sources=self.sources))
        timeline = dump('snapshot.json',self.tl)
        tuning = dump('candidate.json',dict(level_jump_db=12))
        def invoke(*args, dev=False):
            tool = SKILL.parents[1]/'tools/replay.py' if dev else SKILL/'scripts/joins.py'
            return subprocess.run([sys.executable,'-B',str(tool),inputs,
                                   '--out',str(self.out),'--snapshot',timeline,*args],
                                  capture_output=True).returncode
        self.assertEqual(invoke('--check'),3)
        original = (self.out/'joins.json').read_bytes()
        self.assertNotEqual(invoke('--tuning',tuning),0)
        self.assertFalse((self.out/'replay.json').exists())
        self.assertEqual(invoke('--tuning',tuning,dev=True),0)
        self.assertEqual(json.loads((self.out/'replay.json').read_text())['settings']['level_jump_db'],12)
        self.assertNotEqual(invoke('--check','--tuning',tuning,dev=True),0)
        self.assertEqual(original,(self.out/'joins.json').read_bytes())

    def test_unknowns_and_track_state(self):
        self.tl['tracks'][1]['muted'] = True
        r = self.audit()
        self.assertEqual(r['layers'][1]['state'],'disabled')
        self.assertEqual(r['sync'][0]['reasons'],['coverage'])
        self.tl['tracks'][1]['muted'] = False
        self.tl['audioItems'][0]['speedCurve'] = [1,2]
        self.assertEqual(self.audit()['mapping_gaps'][0]['reason'],'unsupported_mapping')
        self.tl['audioItems'][0].pop('speedCurve')
        del self.sources['other']
        self.assertTrue(self.audit()['mapping_gaps'])
        self.sources['other'] = dict(audio_streams=2)
        self.assertEqual(self.audit()['mapping_gaps'][0]['reason'],'editor_audio_stream_unverified')

    def test_transcript_precision_and_private_replay(self):
        clip = dict(in_us=0,end_us=1000000)
        row = dict(text='a sentence',start_us=0,end_us=3000000)
        for precision in ('segment',None,'unknown'):
            r = boundaries.Evidence([dict(row,precision=precision)],[]).edge(clip,False,0)
            self.assertEqual(r['risks'],['segment_overlap'])
        row.update(precision='word',end_us=940000)
        self.assertIn('tight_word',boundaries.Evidence([row],[]).edge(clip,False,0)['risks'])
        self.assertFalse(boundaries.Evidence([row],[],{'margin_ms':50}).edge(clip,False,0)['risks'])
        self.assertEqual(boundaries.settings()['margin_ms'],100)
        for bad in ({'margin_ms':-1},{'totalMs':100000},{'quiet_db':float('nan')}):
            with self.assertRaises(ValueError):
                boundaries.settings(bad)

    def test_default_stream_and_explicit_override_have_distinct_caches(self):
        path = self.out/'multi.mp4'
        media.run([media.media_tool('ffmpeg'),'-v','error','-f','lavfi','-i',
                   'color=blue:s=160x90:r=30:d=1','-f','lavfi','-i','anullsrc=r=48000:cl=mono:d=1',
                   '-f','lavfi','-i','sine=frequency=880:sample_rate=48000:duration=1',
                   '-map','0:v','-map','1:a','-map','2:a','-disposition:a:0','0',
                   '-disposition:a:1','default','-c:v',media.encoder(media.media_tool('ffmpeg')),
                   '-c:a','aac',str(path)])
        def prepare(index):
            d,v,a = media.probe(path,index)
            return media.prepare(SimpleNamespace(proxy=False,cache_dir=self.out/'cache',max_mib=24),
                                 path,media.source_identity(path),0,d,d,v,a)
        default = prepare(None)
        self.assertEqual(default['audio_index'],2)
        self.assertEqual(default['delivery'],'proxy')
        silent = prepare(1)
        self.assertNotEqual(silent['path'],default['path'])
        self.assertTrue(prepare(2)['cache_hit'])
        for source in (path,Path(default['path'])):
            self.assertGreater(boundaries.levels(source,self.out)[10][1],-40)
        self.assertLess(boundaries.levels(path,self.out,1)[10][1],-70)
        self.assertLess(boundaries.levels(Path(silent['path']),self.out)[10][1],-70)
        with self.assertRaises(ValueError):
            prepare(9)

    def test_independent_mic_checks_do_not_hide_sync_or_invent_spacing(self):
        self.tl['audioItems'][0].update(assetId='v',sourceIn=500000)
        self.tl['relations'] = [dict(kind='media-link',itemIds=['shot','sound'])]
        self.sources['mix'].update(audio_index=1,playback_audio_index=2,audio_streams=2,
            rows=[dict(text='dialogue',start_us=1800000,end_us=2200000,precision='word')])
        p = chatcut_plan.snapshot(30,self.sources,self.tl,roles={'music':'dialogue'},
            beats=[dict(name='narration',within=[0,60],steps=[
                ['picture','v',0,300000],['sound','mix',1000000,1200000]])])
        r = joins.audit(p,self.out)
        self.assertFalse(r['missing_steps'])
        self.assertEqual(r['sync'][0]['reasons'],['offset'])
        self.assertEqual(r['summary']['flags'],{'inside_word':1})
        self.assertEqual(r['mapping_gaps'][0]['source'],'mix')
        sync = joins.audit(dict(p,checks=['sync']),self.out)
        self.assertEqual(sync['sync'],r['sync'])
        self.assertFalse(sync['mapping_gaps'])
        self.assertFalse(sync['sound'])

    def test_spacing_evidence_is_independent_of_speech(self):
        self.tl['audioItems'].append(item('next','other','original',75))
        before = self.audit()
        self.sources['other']['rows'] = [dict(text='added',start_us=0,end_us=2500000,precision='word')]
        after = self.audit()
        def ids(r,kind):
            return [x['id'] for x in r['pending'] if x['kind']==kind]
        self.assertTrue(ids(before,'spacing'))
        self.assertEqual(ids(before,'spacing'),ids(after,'spacing'))
        self.assertNotEqual(ids(before,'speech'),ids(after,'speech'))
        self.assertEqual(ids(before,'sync'),ids(after,'sync'))
