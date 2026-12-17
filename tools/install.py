#!/usr/bin/env python3
"""Manage only the user skill link for this checkout."""
import argparse
import json
import os
from pathlib import Path
import re
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'skills/video-editor'


def locations():
    home = Path.home()
    codex = Path(os.environ.get('CODEX_HOME') or home/'.codex')
    if not codex.is_absolute():
        raise ValueError('CODEX_HOME must be absolute')
    # Two names can refer to the same physical parent in a shared skill store.
    parents = [(home/'.agents/skills').resolve(), (codex/'skills').resolve()]
    return [folder/'video-editor' for folder in dict.fromkeys(parents)]


def destination():
    paths = locations()
    found = [p for p in paths if os.path.lexists(p)]
    if len(found) > 1:
        raise ValueError('Multiple installs. Inspect both before proceeding: ' + ', '.join(map(str,found)))
    return found[0] if found else paths[0]


def state(path):
    if not path.is_symlink():
        return 'conflict' if os.path.lexists(path) else 'absent'
    if path.resolve() == SOURCE:
        return 'linked'
    return 'conflict' if path.exists() else 'broken'


def change(*, dry_run=False, repair=False, uninstall=False):
    path = destination()
    status = state(path)
    if status == 'conflict':
        raise ValueError(f'Preserving a different install at {path}. Inspect its owner and target.')
    if uninstall:
        if status == 'absent':
            return 'Already absent'
        if status != 'linked':
            raise ValueError('Refusing to remove a link that does not point at this checkout.')
        if not dry_run:
            path.unlink()
        return f'Remove link {path}'
    for relative in ('SKILL.md','scripts/media.py','adapters/readback.py'):
        if not (SOURCE/relative).is_file():
            raise ValueError('Incomplete checkout: '+relative)
    if status == 'linked':
        return f'Already linked: {path}'
    if status == 'broken' and not repair:
        raise ValueError(f'Broken link at {path} -> {os.readlink(path)}. Inspect before using --repair.')
    if not dry_run:
        path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        if status == 'broken':
            with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
                staged = Path(tmp)/'link'
                staged.symlink_to(SOURCE, target_is_directory=True)
                if state(path) != 'broken':
                    raise ValueError('Destination changed during repair')
                staged.replace(path)
        else:
            path.symlink_to(SOURCE, target_is_directory=True)
        if not (path/'SKILL.md').samefile(SOURCE/'SKILL.md'):
            raise ValueError('Cannot verify installed SKILL.md')
    return f'Link {path} -> {SOURCE}'


def guide_config():
    # Print a proposal for this installation. Never edit global TOML here.
    folder = (Path.home()/'.agents/skills').resolve()
    manifest = folder/'.chatcut-desktop-skills.json'
    entries = json.loads(manifest.read_text())['entries']
    if not isinstance(entries,dict):
        raise ValueError('Unexpected ChatCut guide manifest')
    rows = []
    for name in sorted(entries):
        guide = folder/name/'SKILL.md'
        if re.fullmatch('chatcut-[a-z0-9-]+',name) and guide.is_file() and guide.resolve() == guide:
            rows.append('[[skills.config]]\npath = '+json.dumps(str(guide),ensure_ascii=False)+'\nenabled = false')
    if not rows:
        raise ValueError('No managed ChatCut guides found. Check the Desktop installation.')
    return '\n\n'.join(rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--repair',action='store_true',help='Replace a dangling link only')
    action.add_argument('--uninstall',action='store_true',help='Remove this checkout’s link only')
    action.add_argument('--guide-config',action='store_true',help='Print optional ChatCut guide rules only')
    parser.add_argument('--dry-run',action='store_true',help='Check without changing anything')
    opts = parser.parse_args()
    try:
        if opts.guide_config:
            print(guide_config())
        else:
            print('Preview: ' if opts.dry_run else '', change(dry_run=opts.dry_run,
                  repair=opts.repair,uninstall=opts.uninstall), sep='')
    except (ValueError, OSError, KeyError, RuntimeError) as exc:
        sys.exit(str(exc))
