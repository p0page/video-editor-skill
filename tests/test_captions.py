import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

SKILL = Path(__file__).resolve().parents[1] / 'skills/video-editor'
sys.path[:0] = [str(SKILL/'scripts'), str(SKILL/'adapters')]
import captions
import chatcut_transcripts
import joins


def card(text, a, b, track='main'):
    return dict(id=str(a), track=track, text=text, start_us=a, end_us=b)


def word(text, a, b, precision='word'):
    return dict(text=text, start_us=a, end_us=b, precision=precision)


def clip(**kwargs):
    return dict(dict(frame=0, frames=300, in_us=0, source='voice'), **kwargs)


def audit(cards, rows, sound=None, **kwargs):
    return captions.audit(cards, [clip()] if sound is None else sound, {'voice':rows},
                          30, 300, **kwargs)


class CaptionTest(unittest.TestCase):
    def test_projection_trim_speed_fractional_fps_and_dropped_words(self):
        rows = [word('dropped',0,200000), word('今天',1200000,1800000),
                word('很好',1800000,2200000), word('partial',2900000,3500000)]
        r = captions.audit([card('今天，很好！',1101000,1601000),card('partial',2100000,2200000)],
                           [clip(frame=30,frames=30,rate=2,in_us=1000000)],
                           {'voice':rows}, '30000/1001', 300)
        self.assertEqual(r['cards'][0]['delta_us'], [0,0])
        self.assertEqual(r['cards'][1]['status'], 'unmatched')
        self.assertNotIn('今天', json.dumps(r,ensure_ascii=False))

    def test_late_after_ripple_and_drift(self):
        rows = [word('first',0,400000),word('second',1100000,1500000),word('third',2100000,2500000)]
        cards = [card('FIRST',0,400000),card('second',3100000,3500000),card('third',4400000,4800000)]
        r = audit(cards, rows)
        self.assertEqual(r['summary']['shifted'], {'late':2})
        self.assertEqual(r['groups'][0]['first_delta_us'], [2000000]*2)
        self.assertEqual(r['groups'][0]['last_delta_us'], [2300000]*2)
        self.assertFalse(audit(cards,rows,threshold_us=2500000)['groups'])
        self.assertEqual(audit([card('third',0,400000)],rows)['summary']['shifted'],{'early':1})

    def test_inversion_duplicate_ambiguous_and_segment(self):
        rows = [word('你好',0,100000),word('再见',2000000,2500000)]
        r = audit([card('再见',0,100000),card('你好',2000000,2500000)],rows)
        self.assertEqual(r['summary']['matches'], {'order_conflict':2})
        self.assertFalse(r['summary']['flags'])
        c = [card('你好',1000000,1100000)]
        self.assertEqual(audit(c,rows,[clip(),clip(frame=30)])['cards'][0]['status'],'ambiguous')
        self.assertEqual(audit(c+c,rows)['summary']['matches'],{'order_conflict':2})
        r = audit(c,[word('你好',0,100000,'segment')])
        self.assertEqual(r['cards'][0]['status'],'segment')
        self.assertFalse(r['cards'][0]['flags'])
        self.assertEqual(audit(c,[word('你好吗',0,100000,'segment')])['cards'][0]['status'],'unmatched')

    def test_structure_tracks_missing_and_ambient(self):
        cards = [card('hi',-1,500000),card('ok',10000,300000),card('x',12000,300000,'other'),
                 card('xx',500000,500000),card('bye',9999999,11000000)]
        r = audit(cards,[],sound=[])
        self.assertEqual(r['summary']['flags'],dict(no_mapped_audio=4,overlap=1,
                                                     invalid_interval=1,out_of_bounds=2))
        self.assertEqual(audit(cards,[])['summary']['placements_without_rows'],1)
        r = audit([card('hi',0,500000)],[word('hi',0,500000)],sound=[clip(role='ambient')])
        self.assertEqual(r['cards'][0]['status'],'unmatched')

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.timeline = dict(id='tl',durationFrames=300,relations=[],
            captionSettings=dict(assetId='sub',enabled=True,captionTracksPath='captions/sub.json'),
            tracks=[dict(id='v'),dict(id='a')],
            videoItems=[dict(id='shot',assetId='other',trackId='v',startFrame=0,durationFrames=300,sourceIn=0)],
            audioItems=[dict(id='mic',assetId='voice',trackId='a',startFrame=30,durationFrames=180,sourceIn=0)])
        self.plan = dict(fps=30,sources=dict(voice=dict(kind='audio'),other={}))
        self.write('captions/sub.json',[dict(id='main',visible=True,cards=[
            dict(id='c',tokens=[dict(text='Hello',timingSource='manual')],
                 timing=dict(kind='timeline',start=1000000,end=1600000))])])
        self.write('assets/transcription/voice.json',dict(assetId='voice',utterances=[
            dict(tokens=[dict(text='Hello',start=0,end=600000)])]))

    def write(self,path,value):
        p = self.root/path
        p.parent.mkdir(exist_ok=True,parents=True)
        p.write_text(json.dumps(value))
        return p

    def run_snapshot(self, name='timelines/tl.json', **kw):
        p = joins.load_plan(self.write('plan.json',self.plan),self.write(name,self.timeline),**kw)
        with patch.dict('os.environ',{'VIDEO_EDITOR_AUDIT_HISTORY':'0'}):
            return joins.audit(p,self.root)

    def test_saved_chatcut_and_drop_in_provider(self):
        baseline = self.run_snapshot()
        self.assertEqual(baseline['captions']['cards'][0]['delta_us'],[0,0])
        self.assertEqual(baseline['sync'][0]['reasons'],['coverage'])
        self.plan['sources']['voice'].update(provider='other',rows=[word('hello',0,600000)])
        with patch.object(chatcut_transcripts,'transcript',side_effect=AssertionError):
            self.assertEqual(self.run_snapshot()['captions'],baseline['captions'])
            self.plan['sources']['voice']['rows'] = [word('hello',800000,1400000)]
            self.assertEqual(self.run_snapshot()['captions']['cards'][0]['delta_us'],[-800000]*2)
            self.plan['sources']['voice']['rows'] = []
            self.assertEqual(self.run_snapshot()['captions']['summary']['matches'],{'unmatched':1})

    def test_muted_unsupported_and_disabled(self):
        self.timeline['tracks'][1]['muted'] = True
        result = self.run_snapshot()['captions']
        self.assertEqual(result['cards'][0]['flags'],['no_mapped_audio'])
        self.timeline['tracks'][1]['muted'] = False
        self.timeline['audioItems'][0]['timeRemap'] = [1,2]
        r = self.run_snapshot()
        self.assertTrue(r['mapping_gaps'])
        self.assertEqual(r['captions']['cards'][0]['status'],'unmatched')
        self.timeline['captionSettings']['enabled'] = False
        self.assertNotIn('captions',self.run_snapshot())

    def test_detached_snapshot_binding_and_resource_escape(self):
        self.assertEqual(self.run_snapshot('copy.json')['captions']['summary']['gaps'],1)
        self.plan['caption_snapshot'] = dict(timeline_id='wrong',cards=[card('Hello',1000000,1600000)])
        with self.assertRaises(ValueError):
            self.run_snapshot('copy.json')
        self.plan['caption_snapshot']['timeline_id'] = 'tl'
        self.plan['sources']['voice']['rows'] = [word('Hello',0,600000)]
        self.assertTrue(self.run_snapshot('copy.json')['captions']['gaps'])
        self.plan['caption_snapshot'].update(revision='r1', complete=True)
        self.assertTrue(self.run_snapshot('copy.json',caption_revision='r2')['captions']['gaps'])
        self.assertEqual(self.run_snapshot('copy.json',caption_revision='r1')['captions']['cards'][0]['delta_us'],[0,0])
        del self.plan['caption_snapshot']
        self.timeline['captionSettings'].update(assetId='../outside',captionTracksPath='captions/../outside.json')
        self.assertEqual(self.run_snapshot()['captions']['summary']['gaps'],1)

    def test_saved_cards_override_stale_and_empty_supplied_copies(self):
        for cards in ([], [card('Hello',5000000,5600000)]):
            self.plan['caption_snapshot'] = dict(timeline_id='tl',cards=cards,complete=True,revision='old')
            actual = self.run_snapshot(only=['captions'])['captions']
            self.assertEqual(actual['cards'][0]['delta_us'],[0,0])

    def test_blade_preserves_caption_but_not_across_tracks_roles_rates_or_streams(self):
        words = [word('他说',700000,1300000)]
        first = clip(track='a',frames=30,role='dialogue',audio_index=1)
        second = dict(first,frame=30,in_us=1000000,fade_in=1)
        cards = [card('他说',700000,1300000)]
        self.assertEqual(audit(cards,words,[first,second])['cards'][0]['delta_us'],[0,0])
        for changed in (dict(track='b'),dict(role='ambient'),dict(rate=2),dict(audio_index=2),
                        dict(frame=31),dict(in_us=1010000)):
            r = audit(cards,words,[first,dict(second,**changed)])
            self.assertEqual(r['cards'][0]['status'],'unmatched')
        later = clip(frame=90,frames=60,track='a')
        self.assertEqual(audit(cards,words,[first,second,later])['cards'][0]['status'],'ambiguous')

    def test_selection_skips_unrequested_work(self):
        with patch('boundaries.levels',side_effect=AssertionError), patch('joins.sound_checks',side_effect=AssertionError):
            self.assertEqual(self.run_snapshot(only=['captions'])['captions']['summary']['matches'],{'word':1})
            with patch.object(chatcut_transcripts,'saved',side_effect=AssertionError), \
                 patch('chatcut_captions.saved',side_effect=AssertionError):
                for choice in ('sync','picture','sequence'):
                    result = self.run_snapshot(only=[choice])
                    self.assertNotIn('captions',result)
                    self.assertEqual(result['summary']['checks'],[choice])
                    self.assertEqual(bool(result['sync']), choice=='sync')
                    self.assertFalse(result['sound'])

    def test_saved_speech_independent_of_caption_visibility(self):
        self.timeline['audioItems'][0]['durationFrames'] = 12
        self.plan['roles'] = {'mic':'dialogue'}
        for enabled in (True,False):
            self.timeline['captionSettings']['enabled'] = enabled
            with patch('chatcut_captions.saved',side_effect=AssertionError):
                r = self.run_snapshot(only=['speech'])
            self.assertEqual(r['summary']['flags']['inside_word'],1)
            self.assertFalse(r['sync'])
        self.plan['sources']['voice']['rows'] = []
        self.assertNotIn('inside_word',self.run_snapshot(only=['speech'])['summary']['flags'])

    def test_partial_rows_are_not_proof_of_unique_match(self):
        self.plan['sources']['voice'].update(rows=[word('Hello',3000000,3600000)],
                                             transcript_ranges_us=[[3000000,4000000]])
        r = self.run_snapshot(only=['captions'])
        self.assertEqual(r['mapping_gaps'][0]['reason'],'partial_transcript')
        self.assertEqual(r['captions']['cards'][0]['status'],'partial_transcript')
        self.assertFalse(r['captions']['summary']['flags'])
