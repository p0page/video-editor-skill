from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SKILL = Path(__file__).resolve().parents[1]/'skills/video-editor'
sys.path[:0] = [str(SKILL/'scripts'),str(SKILL/'adapters')]
import boundaries
import chatcut_plan
import joins
import media
import survey


def clip(frame, start, length, source='s', **extra):
    return dict(frame=frame, in_us=start, frames=length, source=source, **extra)


def draft(picture=(), sound=(), words=(), beats=()):
    return dict(fps=30, picture=picture, sound=sound, beats=beats,
                sources={'s':{'rows':words},'b':{}})


def word(a,b,text='word'):
    return dict(start_us=a,end_us=b,text=text,precision="word")


class JoinTest(unittest.TestCase):
    def setUp(self):
        history = patch.dict('os.environ', {'VIDEO_EDITOR_AUDIT_HISTORY':'0'})
        history.start()
        self.addCleanup(history.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)

    def run_plan(self, p, sheets=False):
        return joins.audit(p,self.out,sheets)

    def test_find_omission_before_model_has_named_any_action(self):
        v = [clip(0,0,30),clip(30,16_000_000,30)]
        p = draft(v, [dict(c) for c in v])
        r = self.run_plan(p, True)
        self.assertEqual(r['picture'][0]['omitted_us'],[1_000_000,16_000_000])
        self.assertTrue(r['picture'][0]['inspect_source'])
        self.assertEqual(r['pending'],[])
        p['picture'][1]['review_context'] = True
        r = self.run_plan(p)
        self.assertEqual(r['native_windows'][0]['reason'],'trace_action')
        self.assertEqual(r['pending'][0]['kind'],'omission')
        p['decisions'] = {r['pending'][0]['id']:'Checked removed pause'}
        self.assertEqual(self.run_plan(p)['pending'],[])
        p['picture'][1]['in_us'] += 100000
        self.assertTrue(self.run_plan(p)['pending'])

    def test_action_and_reaction_in_same_scene(self):
        p = draft([clip(0,1_000_000,60),clip(100,0,30),clip(130,4_000_000,30)],
                  beats=[dict(name='exchange',within=[100,220],steps=[
                      ['picture','s',1_200_000,2_500_000],['picture','s',4_100_000,4_700_000]])])
        self.assertEqual([x['step'] for x in self.run_plan(p)['missing_steps']],[0])
        p['picture'] = [clip(100,1_000_000,30),clip(130,2_000_000,90)]
        self.assertFalse(self.run_plan(p)['missing_steps'])
        p['beats'][0]['steps'].reverse()
        self.assertTrue(self.run_plan(p)['missing_steps'])

    def test_cross_file_audio_cue_and_cutaway(self):
        p = draft([clip(0,0,30),clip(30,0,30,'b'),clip(60,3_000_000,30)],
                  [clip(0,0,90)],beats=[dict(name='reply',within=[0,90],
                  steps=[['sound','s',600000,1200000],['picture','b',0,500000]])])
        r = self.run_plan(p)
        self.assertEqual(r['picture'][-1]['kind'],'return')
        self.assertFalse(r['missing_steps'])
        p['sound'] = []
        self.assertEqual(len(self.run_plan(p)['missing_steps']),1)

    def test_tight_tail_and_next_word(self):
        p = draft(sound=[clip(0,0,30,fade_out=2)], words=[
            word(0,800000),word(820000,980000),word(1030000,1200000)])
        with patch.object(boundaries,'levels',return_value=[[t,-55] for t in range(0,2000000,20000)]):
            p['sources']['s']['path'] = 'fixture'
            p['picture'] = p['sound']
            r = self.run_plan(p)
        out = r['sound'][-1]
        self.assertEqual(out['margin_us'],20000)
        self.assertIn('fade_on_word',out['risks'])
        self.assertEqual(out['candidates'],[])
        self.assertEqual(r['review_frames'],[30])

    def test_inner_word_both_sides_and_false_silence(self):
        p = draft(sound=[clip(0,500000,30)],words=[word(0,2000000,'[2 seconds silent]'),
                  word(400000,600000),word(1480000,1600000)])
        p['picture'] = p['sound']
        r = self.run_plan(p)
        self.assertEqual(r['summary']['flags']['inside_word'],2)
        self.assertEqual(len(r['pending']),2)
        self.assertTrue(r['unmeasured'])
        p['sound'] = [clip(0,0,30),clip(30,1000000,30)]
        p['picture'] = p['sound']
        p['sources']['s']['rows'] = [word(970000,1120000)]
        self.assertFalse(self.run_plan(p)['review_frames'])

    def test_candidate_can_remove_partial_filler_but_not_another_word(self):
        levels = [[t,-50] for t in range(0,2000000,20000)]
        e = boundaries.Evidence([word(0,720000),word(910000,1320000),word(1600000,1900000)],levels)
        c = joins.normalize([clip(0,0,30)],30)[0]
        r = e.edge(c,False,66000)
        left,right = r['candidates']
        self.assertTrue(820000 <= left['source_us'] <= 870000)
        self.assertTrue(1420000 <= right['source_us'] <= 1560000)

    def test_priority_and_missing_words(self):
        p = draft(sound=[clip(0,0,30,role='ambient'),clip(30,0,30,'b',role='dialogue')],
                  words=[word(900000,1100000)])
        p['picture'] = [dict(c) for c in p['sound']]
        r = self.run_plan(p)
        self.assertIn('unknown_dialogue',r['sound'][-1]['risks'])
        self.assertNotIn('candidates',r['sound'][-1])
        self.assertEqual(r['review_frames'],[30,60])
        p['sources']['b']['rows'] = [word(950000,1010000)]
        r = self.run_plan(p)
        self.assertEqual(r['review_frames'][0],60)
        p['decisions'] = {x['id']:'Reviewed original timing' for x in r['pending']}
        self.assertFalse(self.run_plan(p)['pending'])
        p['sound'][-1]['fade_out'] = 2
        self.assertTrue(self.run_plan(p)['pending'])

    def test_timeline_conversion_and_retime(self):
        item = dict(assetId='s',startFrame=97,durationFrames=30,sourceIn=2000000,
                    fadeOutDurationFrames=1,volume={'level':-4},playbackRate=1.5)
        p = chatcut_plan.plan('30000/1001',{'s':{}},[],[item])
        out = self.run_plan(p)['sound'][-1]
        self.assertEqual((out['frame'],out['source_us']),(127,3501500))
        with self.assertRaises(ValueError):
            chatcut_plan.placement(dict(item,reverse=True))
        with self.assertRaises(ValueError):
            joins.normalize([clip(0,0,5,rate=0)],30)

    def test_sync_checks_unlinked_items_and_binds_exceptions_to_timing(self):
        v = dict(id='v',assetId='s',startFrame=0,durationFrames=60,sourceIn=0)
        a = dict(v,id='a')
        link = dict(kind='media-link',itemIds=['v','a'])
        def check(sound, relations=(), notes=None):
            p = chatcut_plan.plan(30,{'s':{},'b':{}},[v],sound,relations=relations)
            p['decisions'] = notes or {}
            return self.run_plan(p)
        self.assertFalse(check([a],[link])['sync'])
        self.assertEqual(check([a])['sync'][0]['reasons'],['unlinked'])
        self.assertEqual(check([])['sync'][0]['reasons'],['coverage'])
        self.assertEqual(check([a,dict(a,id='b')],[link])['sync'][0]['reasons'],['coverage'])
        self.assertIn('rate',check([dict(a,speed=1.1)],[link])['sync'][0]['reasons'])
        other = dict(a,assetId='b')
        result = check([other])
        self.assertEqual(result['sync'][0]['reasons'],['source','unlinked'])
        notes = {result['pending'][0]['id']:'Checked the external recorder against the slate'}
        self.assertFalse(check([other],notes=notes)['pending'])
        self.assertTrue(check([dict(other,sourceIn=33333)],notes=notes)['pending'])

    def test_music_only_run_keeps_all_shots_and_detects_stray_sound(self):
        p = draft([clip(0,0,10),clip(10,0,10,'b'),clip(20,0,10)])
        p['check_sync'] = True
        r = self.run_plan(p)
        self.assertEqual(len(r['sync']),1)
        self.assertEqual(len(r['sync'][0]['picture']),3)
        p['decisions'] = {r['pending'][0]['id']:'Music covers the full montage'}
        self.assertFalse(self.run_plan(p)['pending'])
        p['sound'] = [clip(13,0,2)]
        self.assertEqual([s['frame'] for s in self.run_plan(p)['sync']],[0,13,15])
        self.assertTrue(self.run_plan(p)['pending'])

    def test_sync_compare_overlapping_source_time_across_split(self):
        p = draft([clip(0,0,60)],[clip(0,0,20),clip(20,666667,40)])
        self.assertFalse(self.run_plan(p)['sync'])
        p['sound'][1]['in_us'] += 33333
        risks = self.run_plan(p)['sync']
        self.assertEqual([(r['frame'],r['end'],r['reasons']) for r in risks],[(20,60,['offset'])])
        p['sound'].pop()
        self.assertEqual(self.run_plan(p)['sync'][0]['reasons'],['coverage'])

    def test_end_to_end_local_scan_and_cli(self):
        path = self.out/'sample clip.mp4'
        subprocess.run([media.media_tool('ffmpeg'),'-v','error','-nostdin','-f','lavfi',
                        '-i','testsrc2=s=192x108:r=30:d=6','-f','lavfi','-i',
                        'sine=frequency=440:duration=6','-c:v','mpeg4','-c:a','aac',str(path)],check=True)
        p = draft([clip(0,0,30),clip(30,5000000,30)],[clip(0,0,60)])
        p['sources']['s'].update(path=str(path),report=survey.scan(path,self.out)['report'])
        r = self.run_plan(p,True)
        row = r['picture'][0]
        self.assertTrue(Path(row['sheet']).is_file())
        self.assertTrue(Path(row['join_sheet']).is_file())
        self.assertTrue(all(1000000<=x<5000000 for x in row['sample_us'][1:-1]))
        self.assertFalse(r['unmeasured'])
        self.assertIn('s',r['no_words'])
        with patch.object(boundaries.subprocess,'run',side_effect=AssertionError('cache miss')):
            self.assertAlmostEqual(self.run_plan(p)['sound'][0]['rms_db'],-21,delta=2)
        def status():
            survey.write_json(self.out/'input.json',p)
            return subprocess.run([sys.executable,'-B',str(SKILL/'scripts/joins.py'),
                str(self.out/'input.json'),'--out',str(self.out),'--check'],capture_output=True).returncode
        self.assertEqual(status(),3)
        self.assertEqual(r['sync'][0]['reasons'],['offset'])
        p['decisions'] = {r['pending'][0]['id']:'Continuous test tone over picture jump'}
        self.assertEqual(status(),0)
        p['picture'][1]['review_context'] = True
        r = self.run_plan(p)
        self.assertEqual(status(),3)
        p['decisions'][r['pending'][0]['id']] = 'Intentional ellipsis'
        self.assertEqual(status(),0)
        p['beats'] = [dict(name='turn',within=[0,60],steps=[
            ['picture','s',2000000,3000000],['picture','s',5200000,5500000]])]
        self.assertEqual(status(),2)
        with path.open('ab') as f:
            f.write(b'changed')
        with self.assertRaises(ValueError):
            self.run_plan(p,True)
