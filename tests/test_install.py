"""Exercise actual checkout tools using disposable home directories."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT/'skills/video-editor'


class InstallTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="skill home ' ")
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.codex = self.home/'alternate profile'
        self.env = dict(os.environ,HOME=str(self.home),CODEX_HOME=str(self.codex))
        self.link = self.home/'.agents/skills/video-editor'
        self.old = self.codex/'skills/video-editor'
        self.codex.mkdir()
        self.config = self.codex/'config.toml'
        self.config.write_text('model = "fixture"\n')

    def run_tool(self,*args,ok=True,script='install.py'):
        result = subprocess.run([sys.executable,'-B',str(ROOT/'tools'/script),*args],
                                cwd=self.home,env=self.env,capture_output=True,text=True)
        self.assertEqual(result.returncode==0,ok,result.stdout+result.stderr)
        self.assertEqual(self.config.read_text(),'model = "fixture"\n')
        return result.stdout

    def test_fresh_repeat_update_uninstall(self):
        self.run_tool('--dry-run')
        self.assertFalse(self.link.parent.exists())
        self.run_tool()
        self.assertEqual(self.link.resolve(),SOURCE)
        self.assertTrue(self.link.is_symlink())
        original = self.link.lstat().st_ino
        self.run_tool()
        self.assertEqual(original,self.link.lstat().st_ino)
        self.run_tool('--uninstall','--dry-run')
        self.assertTrue(self.link.is_symlink())
        self.run_tool('--uninstall')
        self.assertFalse(os.path.lexists(self.link))
        self.run_tool('--uninstall')
        self.assertTrue((SOURCE/'SKILL.md').is_file())

    def test_legacy_profile_and_duplicate(self):
        self.old.parent.mkdir()
        self.old.symlink_to(SOURCE)
        self.run_tool()
        self.assertFalse(self.link.exists())
        self.link.parent.mkdir(parents=True)
        self.link.symlink_to(SOURCE)
        self.run_tool(ok=False)
        self.run_tool('--uninstall',ok=False)
        self.assertTrue(self.old.is_symlink() and self.link.is_symlink())

    def test_shared_parent_is_one_install(self):
        self.link.parent.mkdir(parents=True)
        self.old.parent.symlink_to(self.link.parent)
        self.run_tool()
        self.run_tool()
        self.assertEqual(self.link.resolve(),SOURCE)
        self.run_tool('--uninstall')
        self.assertTrue(self.old.parent.is_symlink())

    def test_dangling_requires_explicit_repair(self):
        self.link.parent.mkdir(parents=True)
        self.link.symlink_to(self.home/'missing')
        self.run_tool(ok=False)
        self.run_tool('--uninstall',ok=False)
        self.run_tool('--repair','--dry-run')
        self.assertFalse(self.link.exists())
        self.run_tool('--repair')
        self.assertEqual(self.link.resolve(),SOURCE)

    def test_conflict_preserves_files_and_links(self):
        self.link.mkdir(parents=True)
        original = self.link/'SKILL.md'
        original.write_text('not ours')
        for action in ['--repair','--uninstall','--dry-run']:
            self.run_tool(action,ok=False)
        self.assertEqual(original.read_text(),'not ours')
        other = self.home/'other'
        self.link.rename(other)
        self.link.symlink_to(other)
        self.run_tool('--repair',ok=False)
        self.run_tool('--uninstall',ok=False)
        self.assertEqual(self.link.resolve(),other)

    def test_guide_config_prints_only_managed_paths(self):
        folder = self.link.parent
        for name in ['chatcut-installed','chatcut-own','other']:
            (folder/name).mkdir(parents=True)
            (folder/name/'SKILL.md').touch()
        (folder/'.chatcut-desktop-skills.json').write_text(json.dumps(
            {'entries':{'chatcut-installed':'v','other':'v','chatcut-gone':'v'}}))
        out = self.run_tool('--guide-config')
        self.assertIn('chatcut-installed/SKILL.md',out)
        self.assertEqual(out.count('enabled = false'),1)
        self.assertFalse(self.link.exists())

    @unittest.skipUnless(sys.platform=='darwin','macOS setup smoke test')
    def test_doctor_real_proxy_with_isolated_cli(self):
        self.run_tool()
        cli = self.home/'codex'
        cli.write_text('#!/bin/sh\necho \'{"enabled":true,"transport":{"secret":"hide-me"}}\'\n')
        cli.chmod(0o700)
        self.env['PATH'] = str(self.home)+os.pathsep+self.env['PATH']
        raw = self.run_tool('--json','--backend','chatcut',script='doctor.py')
        self.assertNotIn('hide-me',raw)
        checks = {r['check']:r['status'] for r in json.loads(raw)}
        self.assertEqual(checks['Proxy'],'pass')
        self.assertEqual(checks['Live verification'],'manual')
        self.assertEqual(checks['MCP configuration'],'pass')
        cli.write_text('#!/bin/sh\necho \'{"enabled":true,"disabled_tools":["edit_item"]}\'\n')
        raw = self.run_tool('--json','--backend','chatcut',script='doctor.py',ok=False)
        self.assertIn('edit_item',raw)
        for backend in ('local','fcp'):
            raw = self.run_tool('--json','--backend',backend,script='doctor.py')
            self.assertNotIn('MCP configuration',raw)
            self.assertEqual('SpliceKit MCP' in raw, backend=='fcp')
