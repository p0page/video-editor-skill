"""Backend-independent checks against tiny private XML fixtures."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SKILL = Path(__file__).resolve().parents[1]/'skills/video-editor'
sys.path[:0] = [str(SKILL/'scripts'),str(SKILL/'adapters')]
import joins
import media
import splicekit


class ProjectTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        self.media = self.out/'original one.mov'
        self.media.touch()
        self.file = self.out/'project.fcpxml'
        self.plan = self.out/'plan.json'
        self.plan.write_text('{}')
        history = patch.dict('os.environ', {'VIDEO_EDITOR_AUDIT_HISTORY':'0'})
        history.start()
        self.addCleanup(history.stop)

    def xml(self, content, rate='1/30s'):
        self.file.write_text(f"""<fcpxml version="1.13"><resources>
        <format id="fmt" frameDuration="{rate}"/>
        <asset id="v" start="3600s" duration="12s" hasVideo="1" hasAudio="1">
          <media-rep kind="original-media" src="{self.media.as_uri()}"/>
        </asset></resources><library location="file:///sample/"><event uid="e">
        <project uid="p" name="cut"><sequence tcStart="60s" duration="6s" format="fmt">
        <spine>{content}</spine></sequence></project></event></library></fcpxml>""")

    def load(self, **options):
        self.plan.write_text(json.dumps(options))
        return joins.load_plan(self.plan,self.file,only=['picture','sync','captions','sequence'])

    def test_primary_and_connected_media_with_local_clocks(self):
        self.xml("""<asset-clip ref="v" offset="60s" start="3602s" duration="3s">
          <asset-clip lane="1" ref="v" offset="3603s" start="3601s" duration="1s">
            <audio-channel-source enabled="0"/></asset-clip>
          <asset-clip lane="-1" ref="v" offset="3603s" start="3600s" duration="2s"
                      srcEnable="audio" audioRole="music"/>
          <asset-clip lane="-2" ref="v" offset="3603s" duration="1s" enabled="0"/>
          <title lane="2" offset="3603s" duration="1s"><text>words</text></title>
        </asset-clip>""")
        p = self.load(work_id='local')
        self.assertEqual(p['snapshot']['project_uid'],'p')
        self.assertEqual(p['snapshot']['work_id'],'local')
        self.assertEqual([(v['frame'],v['in_us']) for v in p['picture']],[(0,2000000),(30,1000000)])
        self.assertEqual(len(p['sound']),1)
        self.assertEqual(p['additional_sound'][0]['role'],'ambient')
        self.assertEqual(p['captions'],[])
        self.assertEqual(next(iter(p['sources'].values()))['path'],str(self.media))
        self.assertEqual(p['snapshot']['gaps'],[])
        self.assertFalse(joins.audit(p,self.out)['sync'])
        p['sound'][0]['in_us'] += 100000
        self.assertEqual(joins.audit(p,self.out)['sync'][0]['reasons'],['offset'])
        title = p['snapshot']['layers'][-1]['id']
        with self.assertRaises(ValueError):
            self.load(caption_titles=[title],revision='old')
        p = self.load(caption_titles=[title],revision=p['snapshot']['revision'])
        self.assertEqual(p['captions'][0]['start_us'],1000000)

    def test_split_edit_and_disabled_source_components(self):
        self.xml("""<asset-clip ref="v" offset="60s" start="3601s" duration="3s"
           audioStart="3601s" audioDuration="16/5s"/>
        <asset-clip ref="v" offset="63s" start="3604s" duration="3s">
           <audio-channel-source enabled="0"/></asset-clip>""")
        p = self.load()
        self.assertEqual([c['frames'] for c in p['sound']],[96])
        self.assertFalse(joins.audit(p,self.out)['sync'])
        p['sound'][0]['in_us'] += 100000
        self.assertEqual(joins.audit(p,self.out)['sync'][0]['reasons'],['offset'])

    def test_bundle_binding_and_gaps(self):
        self.xml("""<asset-clip ref="v" offset="60s" start="3600s" duration="1s">
        <timeMap/></asset-clip><ref-clip ref="p2" offset="61s" duration="1s"/>
        <asset-clip ref="v" offset="62s" start="3600s" duration="1s">
        <audio-channel-source enabled="1"/><audio-channel-source enabled="1"/></asset-clip>""",
                 rate='1001/30000s')
        bundle = self.out/'export.fcpxmld'
        bundle.mkdir()
        self.file.rename(bundle/'Info.fcpxml')
        self.file = bundle
        p = self.load(project_uid='p')
        self.assertEqual(p['fps'],'30000/1001')
        self.assertEqual([g['reason'] for g in p['snapshot']['gaps']],
                         ['unsupported_retime','unsupported_ref-clip','unverified_audio_components'])
        self.assertEqual(p['sound'],[])
        for opts in [dict(backend='chatcut'),dict(project_uid='x'),dict(timeline_id='x'),dict(fps=30)]:
            with self.assertRaises(ValueError):
                self.load(**opts)

    def test_mixed_picture_and_sound_sequence(self):
        self.xml('<asset-clip ref="v" offset="60s" start="3602s" duration="3s"/>')
        src = {'stable':dict(path=str(self.media))}
        steps = [['sound','stable',2000000,3400000],['picture','stable',3000000,4000000]]
        beat = dict(name='exchange',within=[0,90],steps=steps)
        def report():
            return joins.audit(self.load(sources=src,beats=[beat]),self.out)
        self.assertEqual(report()['summary']['sequence'],'declared_steps')
        self.assertFalse(report()['missing_steps'])
        steps.reverse()
        self.assertEqual(report()['missing_steps'][0]['step'],1)
        steps.reverse()
        steps[1][-1] = 5100000
        self.assertEqual(report()['missing_steps'][0]['step'],1)

    def test_bookmarks_rotate_without_changing_edit_revision(self):
        self.xml('<title offset="60s" duration="2s"><text>hello</text></title>')
        text = self.file.read_text().replace('</asset>', '<bookmark>temporary</bookmark></asset>')
        self.file.write_text(text)
        info = self.load()['snapshot']
        selected = dict(caption_titles=[info['layers'][0]['id']], revision=info['revision'])
        self.file.write_text(text.replace('temporary','new'))
        self.assertEqual(self.load(**selected)['captions'][0]['text'],'hello')
        self.file.write_text(text.replace('hello','changed'))
        with self.assertRaisesRegex(ValueError,'revision'):
            self.load(**selected)

    def test_render_does_not_hide_short_or_silent_delivery(self):
        with patch.object(media,'probe',return_value=(2000000,dict(nb_frames='60',avg_frame_rate='30/1'),None)):
            report = media.compare_render(self.media,30,90,True)
            self.assertEqual(report['issues'],['frame_count_mismatch','duration_mismatch','missing_audio_stream'])
            self.assertFalse(media.compare_render(self.media,30,60,False)['issues'])

    def test_selection_and_snapshot_change(self):
        self.xml('<asset-clip ref="v" offset="60s" start="3600s" duration="2s"/>')
        text = self.file.read_text().replace('</event>', '<project uid="q"><sequence/></project></event>')
        self.file.write_text(text)
        with self.assertRaisesRegex(ValueError, 'exactly one'):
            self.load()
        self.assertEqual(self.load(project_uid='p')['snapshot']['project_uid'],'p')
        import fcp_plan
        original = fcp_plan.readback
        def changed(*args):
            result = original(*args)
            self.file.write_text(text+'\n')
            return result
        with patch.object(fcp_plan,'readback',side_effect=changed), self.assertRaisesRegex(ValueError,'changed'):
            self.load(project_uid='p')

    def test_mcp_forwards_one_call_and_handles_errors(self):
        stub = self.out/'mock-server'
        stub.write_text(f"""#!{sys.executable}
import json,sys
for line in sys.stdin:
    q = json.loads(line)
    if 'id' not in q:
        continue
    params = q['params']
    if q['method'] == 'initialize':
        result = {{}}
    elif params['name'] == 'fail':
        result = dict(isError=True,content=['unavailable'])
    else:
        print(json.dumps(dict(method='notifications/message',params={{}})),flush=True)
        result = dict(structuredContent=dict(result=json.dumps(params['arguments'])))
    print(json.dumps(dict(id=q['id'],result=result)),flush=True)
""")
        stub.chmod(0o700)
        with patch.object(splicekit,'SERVER',stub):
            args = dict(action='blade',dry_run=True)
            self.assertEqual(splicekit.invoke('timeline_action',args),args)
            with self.assertRaisesRegex(ValueError,'unavailable'):
                splicekit.invoke('fail',{})

    def test_chatcut_connected_overlay_preserves_offset_evidence(self):
        self.file = self.out/'timeline.json'
        video = dict(id='primary',assetId='v',trackId='v',startFrame=0,durationFrames=30,sourceIn=0)
        overlay = dict(video,id='overlay',trackId='b',assetId='b')
        audio = dict(video,id='audio',trackId='a',sourceIn=100000)
        state = dict(id='cut',durationFrames=30,tracks=[dict(id=k) for k in 'vba'],
                     videoItems=[video,overlay],audioItems=[audio],
                     relations=[dict(kind='media-link',itemIds=['primary','audio'])])
        self.file.write_text(json.dumps(state))
        params = dict(fps=30,sources=dict(v={},b={}),connected_ids=['overlay'])
        p = self.load(**params)
        self.assertEqual(joins.audit(p,self.out)['sync'][0]['reasons'],['offset'])
        with self.assertRaises(ValueError):
            self.load(**dict(params,connected_ids=['old']))
