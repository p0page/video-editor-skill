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
