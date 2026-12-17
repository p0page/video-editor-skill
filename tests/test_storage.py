"""Only disposable directories are ever eligible for cleanup in this suite."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1]/'skills/video-editor/scripts'
sys.path.insert(0,str(SCRIPTS))
import media
import storage


class StorageTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.root = self.home/'pool'
        self.root.mkdir()
        for context in (patch.multiple(storage,CACHE_DIR=self.root,ROOT=self.root,
                                       LEGACY=self.home/'old',SUPPORT=self.home/'keep'),
                        patch.object(media,'CACHE_DIR',self.root)):
            context.start()
            self.addCleanup(context.stop)

    def age(self, file, days=2):
        old = time.time()-days*86400
        os.utime(file,(old,old))

    def proxy(self, key):
        p = self.root/('v2-'+key*64+'-0000.mp4')
        p.write_bytes(b'proxy')
        self.age(p)
        return p

    def test_shared_and_unmanaged(self):
        a,b = self.proxy('a'),self.proxy('b')
        with storage.workspace('first') as folder:
            storage.claim(folder,[a,b])
            sheet = folder/('a'*64)/'page-00000.jpg'
            sheet.parent.mkdir()
            sheet.write_bytes(b'sheet')
            other = folder/'final.mov'
            other.write_bytes(b'original')
            (folder/'joins.json').symlink_to(other)
            (folder/('b'*64)).symlink_to(self.home)
            with (folder/'.proxies').open('a') as f:
                f.write('../final.mov\n')
        with storage.workspace('second') as second:
            storage.claim(second,[b])
        preview = storage.clean('first')
        self.assertEqual(preview['shared'],1)
        self.assertTrue(sheet.exists() and a.exists())
        self.assertEqual(preview['bytes'],storage.clean('first',apply=True)['bytes'])
        self.assertFalse(sheet.exists() or a.exists())
        self.assertTrue(b.exists())
        self.assertTrue(other.exists() and (folder/'joins.json').is_symlink())
        self.assertEqual({p['project']:p['proxy_bytes'] for p in storage.inventory()['projects']},
                         {'first':0,'second':5})
        storage.clean('second',apply=True)
        self.assertFalse(b.exists() or second.exists())
        self.assertTrue(other.exists())

    def test_cleanup_releases_shared_claims_during_read_grace_period(self):
        shared, private = self.proxy('a'), self.proxy('b')
        os.utime(shared,None)
        os.utime(private,None)
        with storage.workspace('first') as first:
            storage.claim(first,[shared])
        with storage.workspace('second') as second:
            storage.claim(second,[shared,private])
        with storage.workspace('last') as last:
            storage.claim(last,[shared])
        storage.clean('first',apply=True)
        self.assertFalse(first.exists())
        preview = storage.clean('second')
        self.assertEqual((preview['shared'],preview['leased']),(1,1))
        self.assertEqual(storage.references(second),{shared.name,private.name})
        storage.clean('second',apply=True)
        self.assertEqual(storage.references(second),{private.name})
        self.assertTrue(shared.exists() and private.exists())
        self.age(shared)
        self.age(private)
        storage.clean('last',apply=True)
        self.assertFalse(shared.exists() or last.exists())
        self.assertTrue(private.exists())
        storage.clean('second',apply=True)
        self.assertFalse(private.exists() or second.exists())

    def test_lease_active_and_cache_age(self):
        a,b = self.proxy('a'),self.proxy('b')
        os.utime(a,None)
        with storage.workspace('busy') as folder:
            storage.claim(folder,[a,b])
            (folder/'index.json').touch()
            self.assertEqual(storage.clean('busy',apply=True)['busy'],['busy'])
            self.assertTrue(b.exists())
        result = storage.clean('busy',apply=True)
        self.assertEqual(result['leased'],1)
        self.assertTrue(a.exists())
        self.assertFalse(b.exists())
        self.age(a,31)
        self.assertEqual(storage.clean(stale=True)['files'],0)
        self.age(folder/'.project',31)
        self.assertEqual(storage.clean(stale=True)['files'],0)
        self.assertTrue(a.exists())
        storage.clean(stale=True,apply=True)
        self.assertTrue(a.exists())
        storage.clean('busy',apply=True)
        self.assertFalse(a.exists())

    def test_proxy_priority_and_scratch_expiry_are_independent(self):
        a,b,orphan = [self.proxy(c) for c in 'abc']
        for p in (a,b):
            self.age(p,90)
        with storage.workspace('film') as folder:
            storage.claim(folder,[a,b])
            (folder/'index.json').touch()
        last = (folder/'.project').stat().st_mtime
        cutoff = last + 72*3600
        with patch.object(storage.time,'time',return_value=cutoff-1), storage.pool_lock(self.root):
            self.assertTrue(storage.inventory()['projects'][0]['proxy_priority'])
            self.assertEqual(storage.clean(stale=True)['files'],0)
            storage.reserve_space(self.root,set())
            self.assertTrue(all(p.exists() for p in (a,b,orphan)))
            with patch.object(storage,'CACHE_LIMIT',10):
                storage.reserve_space(self.root,set())
            self.assertFalse(orphan.exists())
            self.assertTrue(a.exists() and b.exists())
        with patch.object(storage.time,'time',return_value=cutoff):
            self.assertFalse(storage.inventory()['projects'][0]['proxy_priority'])
            storage.clean(stale=True,apply=True)
            with storage.pool_lock(self.root):
                storage.reserve_space(self.root,set())
            self.assertTrue((folder/'index.json').exists())
            self.assertTrue(a.exists() and b.exists())
        with patch.object(storage.time,'time',return_value=last+30*86400+1):
            storage.clean(stale=True,apply=True)
            self.assertFalse((folder/'index.json').exists())
            self.assertTrue(a.exists() and b.exists())
            self.assertEqual(storage.references(folder),{a.name,b.name})

    def test_reopen_prioritizes_whole_project_and_shared_files(self):
        a,b,shared = [self.proxy(c) for c in 'abc']
        self.age(shared,70)
        self.age(a,60)
        with storage.workspace('returning') as returning:
            storage.claim(returning,[a,shared])
        with storage.workspace('other') as other:
            storage.claim(other,[b,shared])
        self.age(returning/'.project',40)
        self.age(other/'.project',2)
        storage.clean(stale=True,apply=True)
        with storage.workspace('returning'), patch.object(storage,'CACHE_LIMIT',10), storage.pool_lock(self.root):
            storage.reserve_space(self.root,set())
            self.assertTrue(a.exists() and shared.exists())
            self.assertFalse(b.exists())

    def test_expired_project_uses_normal_proxy_lru(self):
        old,other = self.proxy('a'),self.proxy('b')
        self.age(old,60)
        with storage.workspace('old') as folder:
            storage.claim(folder,[old])
        self.age(folder/'.project',4)
        with patch.object(storage,'CACHE_LIMIT',5), storage.pool_lock(self.root):
            storage.reserve_space(self.root,set())
        self.assertFalse(old.exists())
        self.assertTrue(other.exists())

    def test_priority_does_not_override_capacity(self):
        a,b = self.proxy('a'),self.proxy('b')
        self.age(a,7)
        with storage.workspace('current') as folder:
            storage.claim(folder,[a,b])
        with patch.object(storage,'CACHE_LIMIT',5), storage.pool_lock(self.root):
            storage.reserve_space(self.root,set())
        self.assertFalse(a.exists())
        self.assertTrue(b.exists())

    def test_disk_reserve_triggers_eviction_below_pool_limit(self):
        recent_project,other = self.proxy('a'),self.proxy('b')
        self.age(recent_project,10)
        with storage.workspace('film') as folder:
            storage.claim(folder,[recent_project])
        def disk_usage(root):
            from types import SimpleNamespace
            return SimpleNamespace(free=storage.MIN_FREE + (0 if other.exists() else 5))
        with patch.object(storage.shutil,'disk_usage',disk_usage), storage.pool_lock(self.root):
            storage.reserve_space(self.root,set(),1)
        self.assertTrue(recent_project.exists())
        self.assertFalse(other.exists())

    def test_evict_only_unused_proxies_under_pressure(self):
        first,second,recent = [self.proxy(c) for c in 'abc']
        os.utime(recent,None)
        with patch.object(storage,'CACHE_LIMIT',11), storage.pool_lock(self.root):
            storage.reserve_space(self.root,{second},1)
            self.assertFalse(first.exists())
            self.assertTrue(recent.exists() and second.exists())
            with self.assertRaises(ValueError):
                storage.reserve_space(self.root,{second},2)

    def test_expire_only_known_scratch(self):
        proxy = self.proxy('a')
        self.age(proxy,31)
        with storage.workspace('old') as folder:
            (folder/'baseline.json').touch()
            (folder/'movie.fcpxml').touch()
            (folder/'clip.fcpbundle').mkdir()
            (folder/'clip.fcpbundle/index.json').touch()
        self.age(folder/'.project',31)
        self.age(folder.parent/'.swept',2)
        with storage.workspace('next'):
            self.assertFalse((folder/'baseline.json').exists())
            self.assertTrue((folder/'clip.fcpbundle/index.json').exists())
            self.assertTrue((folder/'movie.fcpxml').exists())
            self.assertTrue(proxy.exists())

    def test_paths_and_links(self):
        outside = self.home/'outside'
        outside.mkdir()
        target = outside/'index.json'
        target.write_bytes(b'saved')
        (self.root/'projects').symlink_to(outside)
        with self.assertRaises(ValueError), storage.workspace('../outside'):
            pass
        (self.root/'projects').unlink()
        os.link(target,self.root/('v2-'+'d'*64+'-0000.mp4'))
        self.age(target)
        (self.root/('v2-'+'c'*64+'-0000.mp4')).symlink_to(target)
        self.assertEqual(storage.clean(proxies=True,apply=True)['bytes'],0)
        self.assertEqual(target.stat().st_nlink,2)
        self.assertEqual(target.read_bytes(),b'saved')

    def test_real_cli_cache_reuse_and_closeout(self):
        src = self.home/'sample.mov'
        subprocess.run([media.media_tool('ffmpeg'),'-v','error','-f','lavfi','-i',
                        'color=black:s=160x120:r=24:d=1','-c:v','mpeg4',str(src)],check=True)
        def call(script,*args):
            return subprocess.check_output([sys.executable,'-B',str(SCRIPTS/script),*args],
                env=dict(os.environ,HOME=str(self.home)),text=True,timeout=30).strip()
        def prepare(key):
            return json.loads(call('media.py','prepare',src,'--proxy','--project',key))
        first = prepare('a')
        self.assertEqual(first['path'],prepare('b')['path'])
        self.assertTrue(prepare('b')['cache_hit'])
        info = json.loads(call('survey.py','scan','--project','a',src))
        self.assertEqual(info['failed'],0)
        call('overview.py',info['index'])
        folder = Path(info['index']).parent
        self.assertEqual(folder,Path(call('storage.py','path','--project','a')))
        self.assertTrue((folder/'overview.json').exists())
        proxy = Path(first['path'])
        self.age(proxy)
        report = json.loads(call('storage.py','clean','--project','a','--apply'))
        self.assertEqual(report['shared'],1)
        self.assertTrue(proxy.exists())
        self.assertFalse(folder.exists())
        call('storage.py','clean','--project','b','--apply')
        self.assertFalse(proxy.exists())
        self.assertTrue(src.is_file())
