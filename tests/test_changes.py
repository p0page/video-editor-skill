"""Compare disposable snapshots without opening an editor."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1]/'skills/video-editor/scripts'
sys.path.insert(0,str(SCRIPTS))
from changes import compare, summarize


class ChangesTest(unittest.TestCase):
    def view(self, *sources):
        rows = [dict(group='asset-clip',source=s,frame=i*10,end=i*10+10,track='1',id=str(i))
                for i,s in enumerate(sources)]
        return summarize(dict(fps=30,snapshot=dict(backend='fcp',timeline_id='one',
                               duration=len(rows)*10,layers=rows)))

    def test_insert_and_ripple(self):
        old = self.view('a','b')
        new = self.view('x','a','b')
        self.assertEqual(compare(old,new)['changes'],[
            dict(check='structure',before=[0,0],after=[0,1]),
            dict(frame_shift=10,before=[0,2],after=[1,3])])
        for field in ('timeline_id','backend','fps'):
            with self.assertRaises(ValueError):
                compare(old,dict(new,**{field:'other'}))

    def test_unresolved_and_repeated(self):
        old,new = self.view('a','a'), self.view('a','a')
        old['layers'][0]['volume_keys'] = [[0,-6]]
        new['gaps'] = [dict(reason='unsupported_retime')]
        diff = compare(old,new)
        self.assertEqual(diff['changes'][0]['fields'],['volume_keys'])
        self.assertEqual(diff['changes'][0]['check'],'ambiguous_match')
        self.assertEqual(diff['mapping_gaps'],[[],new['gaps']])

    def test_cli_both_backends(self):
        with tempfile.TemporaryDirectory() as home:
            plan = Path(home)/'plan.json'
            plan.write_text('{"fps":30,"sources":{}}')
            def call(action, snapshot, project):
                return json.loads(subprocess.check_output([sys.executable,'-B',str(SCRIPTS/'changes.py'),
                    action,str(snapshot),'--project',project,'--plan',str(plan)],env=dict(os.environ,HOME=home)))
            xml = Path(home)/'sample.fcpxml'
            xml.write_text('<fcpxml><resources><format id="f" frameDuration="1/30s"/></resources>'
                '<project uid="one"><sequence format="f" duration="1s"><spine>'
                '<title duration="1s"><text>first</text></title></spine></sequence></project></fcpxml>')
            self.assertTrue(call('save',xml,'fcp')['saved'])
            xml.write_text(xml.read_text().replace('first','second'))
            for _ in range(2):
                self.assertEqual(call('compare',xml,'fcp')['changes'][0]['fields'],['text'])
            chat = Path(home)/'timeline.json'
            chat.write_text(json.dumps(dict(id='chat',durationFrames=40,tracks=[],relations=[],
                audioItems=[],videoItems=[],titleItems=[dict(id='t',startFrame=0,durationFrames=30)])))
            call('save',chat,'chat')
            self.assertEqual(call('compare',chat,'chat')['changes'],[])
            chat.write_text(chat.read_text().replace('"startFrame": 0','"startFrame": 1'))
            self.assertEqual(call('compare',chat,'chat')['changes'][0]['frame_shift'],1)
