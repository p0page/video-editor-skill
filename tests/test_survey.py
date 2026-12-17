import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills/video-editor/scripts'))
import media
import survey


class SurveyTest(unittest.TestCase):
    def test_hdr_proxy_and_sheet_use_sdr_without_reusing_old_proxy(self):
        from types import SimpleNamespace
        ffmpeg = media.media_tool('ffmpeg')
        try:
            media.hdr_filter(ffmpeg)
        except ValueError as exc:
            self.skipTest(str(exc))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for transfer in ('arib-std-b67','smpte2084'):
                src = root/(transfer+'.mkv')
                subprocess.run([ffmpeg,'-v','error','-f','lavfi','-i',
                    'testsrc2=s=320x180:r=30:d=0.6,format=yuv420p10le,setparams=color_trc='
                    +transfer+':color_primaries=bt2020:colorspace=bt2020nc','-c:v','ffv1',str(src)],check=True)
                length,video,audio = media.probe(src)
                self.assertEqual(video['color_transfer'],transfer)
                args = SimpleNamespace(proxy=False,max_mib=24,cache_dir=root)
                identity = media.source_identity(src)
                _, legacy = media.proxy_layout(root,identity,length,24*media.MIB)
                def prepare():
                    return media.prepare(args,src,identity,0,length,length,video,audio)
                proxy = Path(prepare()['path'])
                self.assertNotEqual(proxy,legacy[0])
                self.assertTrue(media.valid_proxy(video,media.probe(proxy)[1]))
                self.assertTrue(prepare()['cache_hit'])
                with patch.object(media,'CACHE_DIR',root):
                    self.assertEqual(survey.inputs(src,identity,length,video,audio)[0][0].resolve(),proxy)
                survey.render(src,video,[0,5],root,0)
                self.assertTrue((root/'page-00000.jpg').stat().st_size)
                (root/'page-00000.jpg').unlink()
                self.assertEqual(media.source_identity(src),identity)

    def test_small_hdr_mp4_still_uses_review_conversion(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp)/'small.mp4'
            src.write_bytes(b'fixture')
            video = dict(codec_name='h264',color_transfer='arib-std-b67')
            args = SimpleNamespace(proxy=False,max_mib=24,cache_dir=Path(tmp)/'cache')
            with patch.object(media,'encode',side_effect=ValueError('needs HDR mapping')):
                with self.assertRaisesRegex(ValueError,'needs HDR mapping'):
                    media.prepare(args,src,media.source_identity(src),0,500000,500000,video,None)

    def test_local_survey_and_resume(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(survey, 'ROOT', Path(tmp)/'notes'):
            root = Path(tmp)
            src = root/"clip 'one'.mp4"
            subprocess.run([media.media_tool('ffmpeg'), '-nostdin','-v','error',
                '-f','lavfi','-i','color=black:s=240x136:d=2:r=25',
                '-f','lavfi','-i','color=white:s=240x136:d=2:r=25',
                '-filter_complex','[0:v][1:v]concat=n=2:v=1:a=0[v]',
                '-map','[v]','-c:v','mpeg4',str(src)],check=True)
            first = survey.scan(src, root)
            self.assertFalse(first['hit'])
            report = Path(first['report'])
            info = json.loads(report.read_text())
            self.assertFalse(info['has_audio'])
            self.assertEqual(info['cuts_us'],[2000000])
            self.assertEqual(survey.observations(report)['notes'],[])
            survey.observations(report,dict(text='Black then white',pages=[0]))
            self.assertNotIn(0,survey.observations(report)['pending_pages'])
            self.assertTrue(survey.scan(src,root)['hit'])
            with src.open('ab') as f:
                f.write(b'changed')
            with self.assertRaises(ValueError):
                survey.observations(report)

    def test_range_prepares_only_intersecting_parts(self):
        with tempfile.TemporaryDirectory() as tmp:
            from types import SimpleNamespace
            src = Path(tmp)/'input.mov'
            src.write_bytes(b'fixture')
            args = SimpleNamespace(proxy=True,max_mib=24,cache_dir=Path(tmp)/'cache')
            def encode(_, target, *rest):
                target.write_bytes(b'proxy')
            with patch.object(media,'encode',side_effect=encode) as enc, \
                 patch.object(media,'probe',return_value=(120000000,{},None)):
                def prepare(a,b):
                    return media.prepare(args,src,media.source_identity(src),a*1000000,b*1000000,3600000000,{},None)
                self.assertEqual(prepare(151,157)['input_origin_us'],120000000)
                self.assertTrue(prepare(152,154)['cache_hit'])
                self.assertEqual(enc.call_count,1)
                self.assertEqual(len(prepare(119,121)['parts']),2)
                self.assertEqual(enc.call_count,2)
