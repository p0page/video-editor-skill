#!/usr/bin/env python3
"""Check a macOS install without opening projects, uploading media or changing settings."""
import argparse
import json
import platform
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace

import install

sys.path[:0] = [str(install.SOURCE/name) for name in ('scripts','adapters')]
REQUIRED = ('list_projects','read_project','inspect_asset','push_asset','edit_item','preview_timeline')


def configuration():
    if not shutil.which('codex'):
        return 'manual','No Codex CLI on PATH. Check chatcut_desktop in the host.'
    proc = subprocess.run(['codex','mcp','get','chatcut_desktop','--json'],capture_output=True,
                          text=True,timeout=10)
    if proc.returncode:
        return 'manual','CLI could not confirm chatcut_desktop. Check the active profile and reload.'
    obj = json.loads(proc.stdout)
    if not isinstance(obj,dict) or any(obj.get(k) is not None and
            (not isinstance(obj[k],list) or not all(isinstance(v,str) for v in obj[k]))
            for k in ('enabled_tools','disabled_tools')):
        return 'manual','Unexpected CLI response. Check the actual host tool list.'
    if not obj.get('enabled'):
        return 'fail','chatcut_desktop is disabled in the CLI profile.'
    blocked = set(obj.get('disabled_tools') or [])
    allowed = obj.get('enabled_tools')
    missing = [t for t in REQUIRED if t in blocked or (allowed is not None and t not in allowed)]
    if missing:
        return 'fail','Blocked by CLI profile: '+', '.join(missing)
    scope = 'client block present' if 'manage_memory' in blocked else 'adapter block only'
    return 'pass','Configured in CLI profile, '+scope+'. Live connection still requires a host check.'


def smoke(folder):
    import media
    from boundaries import levels
    ff = media.media_tool('ffmpeg')
    media.media_tool('ffprobe')
    src = folder/'synthetic.mov'
    media.run([ff,'-nostdin','-v','error','-f','lavfi','-i','color=c=blue:s=320x180:r=30:d=2',
               '-f','lavfi','-i','sine=frequency=523:sample_rate=48000:duration=2',
               '-c:v','mpeg4','-c:a','pcm_s16le',str(src)])
    d,v,a = media.probe(src)
    args = SimpleNamespace(proxy=True,cache_dir=folder/'cache',max_mib=24)
    def prepare():
        return media.prepare(args,src,media.source_identity(src),0,d,d,v,a)
    first, second = prepare(), prepare()
    proxy = Path(first['path'])
    length,video,audio = media.probe(proxy)
    if (not second['cache_hit'] or first['path'] != second['path'] or video['codec_name']!='h264'
            or not audio or audio['codec_name']!='aac' or abs(length-d)>250000
            or max(value for _,value in levels(proxy,folder)) < -50):
        raise ValueError('Synthetic proxy, audio or cache reuse check failed')
    return proxy


def writable(folder):
    parent = folder
    while not parent.exists():
        parent = parent.parent
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        (Path(tmp)/'probe').write_bytes(b'ok')


def check(keep=False, backend='local', live=False):
    results = []
    def add(name,status,detail):
        results.append(dict(check=name,status=status,detail=detail))
    def test(name,fn):
        try:
            add(name,*fn())
        except (OSError, ValueError, RuntimeError, ImportError, subprocess.TimeoutExpired) as exc:
            add(name,'fail',str(exc)[:400])

    def link():
        path = install.destination()
        status = install.state(path)
        if status != 'linked' or not (path/'SKILL.md').is_file():
            return 'fail',f'{status} at {path}. Run tools/install.py --dry-run.'
        return 'pass',str(path)
    def storage():
        import media
        writable(media.CACHE_DIR)
        writable(Path.home()/'Library/Application Support/video-editor')
        return 'pass','Temporary writes in cache and app support locations succeeded.'
    def proxy():
        import media
        from storage import MIN_FREE
        parent = media.CACHE_DIR
        while not parent.exists():
            parent = parent.parent
        if shutil.disk_usage(parent).free < MIN_FREE+24*media.MIB:
            return 'fail','Proxy cache needs 10 GiB free plus space for a part.'
        with tempfile.TemporaryDirectory(dir=parent) as tmp:
            sample = smoke(Path(tmp))
            if keep:
                target = Path(tempfile.mkdtemp(prefix='video-editor-check-'))/'sample.mp4'
                shutil.copyfile(sample,target)
                return 'pass',str(target)
        return 'pass',('H.264/AAC, audio measurement and cache hit verified. '
                               +media.media_tool('ffmpeg')+' | '+media.media_tool('ffprobe'))
    mac = platform.mac_ver()[0]
    add('macOS','pass' if mac and int(mac.split('.')[0])>=13 else 'fail',mac or 'macOS 13+ required')
    add('Python','pass' if sys.version_info >= (3,9) else 'fail',platform.python_version())
    test('Skill link',link)
    test('Local storage',storage)
    test('Proxy',proxy)
    if backend in ('chatcut','both'):
        app = next((p for p in [Path('/Applications/ChatCut.app'),Path.home()/'Applications/ChatCut.app']
                    if (p/'Contents/Info.plist').is_file()),None)
        add('ChatCut Desktop','pass' if app else 'manual',str(app or 'Check Desktop location or install ChatCut.'))
        test('MCP configuration',configuration)
    if backend in ('fcp','both'):
        import splicekit
        from os import access, X_OK
        tool = next((root/'Final Cut Pro.app/Contents/MacOS/fcptool'
                     for root in (Path('/Applications'), Path.home()/'Applications/SpliceKit')
                     if access(root/'Final Cut Pro.app/Contents/MacOS/fcptool', X_OK)), None)
        add('FCPXML','pass' if tool else 'manual',str(tool or 'XML readback available. Check fcptool for library import.'))
        server = splicekit.SERVER
        add('SpliceKit MCP','pass' if access(server, X_OK) else 'manual',
            str(server) if access(server, X_OK) else 'Offline FCPXML only. Check SPLICEKIT_MCP for live access.')
        if live:
            def bridge():
                p = subprocess.run([sys.executable,'-B',splicekit.__file__,'status'],
                                   text=True,capture_output=True,timeout=15)
                return ('pass',p.stdout.strip()) if p.returncode==0 else ('fail',p.stderr.strip()[:300])
            test('Live FCP',bridge)
    if backend != 'fcp' or not live:
        add('Live verification','manual','Check selected host capabilities in docs/installation.md.')
    return results


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json',action='store_true')
    parser.add_argument('--sample',action='store_true',help='Keep a private synthetic MP4 for host testing')
    parser.add_argument('--backend',choices=('local','chatcut','fcp','both'),default='local')
    parser.add_argument('--live',action='store_true',help='Probe the running SpliceKit bridge read-only')
    args = parser.parse_args()
    if args.live and args.backend not in ('fcp','both'):
        parser.error('--live requires --backend fcp or both')
    rows = check(args.sample, args.backend, args.live)
    if args.json:
        print(json.dumps(rows))
    else:
        for row in rows:
            print('[{status}] {check} — {detail}'.format(**row))
    sys.exit(int(any(r['status']=='fail' for r in rows)))
