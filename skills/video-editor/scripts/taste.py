#!/usr/bin/env python3
"""Private editorial defaults, project instructions and unconfirmed suggestions."""
import argparse
from datetime import datetime, timezone
import fcntl
import json
from pathlib import Path
import sys
import uuid

from survey import read_json, write_json

ROOT = Path.home() / 'Library/Application Support/video-editor/preferences'
TOPICS = ('selection', 'pacing', 'story', 'music', 'workflow', 'delivery')
STATES = ('confirmed', 'candidate', 'rejected')


def clean(value, name, limit=600):
    if not isinstance(value, str) or not 0 < len(value.strip()) <= limit:
        raise ValueError('Invalid '+name)
    return value.strip()


def fields(entry):
    if not isinstance(entry, dict) or set(entry) - {'topic','text','evidence','project','genre'}:
        raise ValueError('Expected topic, text, evidence and optional genre or project')
    if entry.get('topic') not in TOPICS:
        raise ValueError('Unknown topic')
    result = dict(topic=entry['topic'], text=clean(entry.get('text'), 'text'),
                  evidence=clean(entry.get('evidence'), 'evidence', 300))
    for key in ('project', 'genre'):
        if key in entry:
            result[key] = clean(entry[key], key, 128)
    if 'genre' in result:
        result['genre'] = result['genre'].casefold()
    return result


def scoped(rows, project=None, genre=None):
    # A project rule precedes a genre default, which precedes a general rule.
    visible = [r for r in rows if ('project' not in r or r['project'] == project)
               and ('genre' not in r or r['genre'] == (genre or '').casefold())]
    return sorted(visible, key=lambda r: ('project' in r, 'genre' in r), reverse=True)


def change(rows, action, entry=None, uid=None):
    now = datetime.now(timezone.utc).isoformat(timespec='seconds')
    if action in ('confirm','reject','forget','correct'):
        item = next((r for r in rows if r['id'] == uid), None)
        if item is None:
            raise ValueError('Unknown item')
        if action == 'forget':
            rows.remove(item)
            return dict(id=uid, status='forgotten')
        if action == 'correct':
            replacement = fields(entry)
            if any(item.get(k) != replacement.get(k) for k in ('project','genre')):
                raise ValueError('Do not change scope during correction')
            item.update(replacement)
        item.update(status='rejected' if action == 'reject' else 'confirmed', updated=now)
        return dict(id=uid, status=item['status'])
    if action not in ('add', 'suggest'):
        raise ValueError('Unknown action')
    value = fields(entry)
    for row in rows:
        if all(row.get(k) == value.get(k) for k in ('project','genre','topic','text')):
            # A checkpoint can never promote a candidate or revive a rejected rule.
            return dict(id=row['id'], status=row['status'], duplicate=True)
    status = 'candidate' if action == 'suggest' else 'confirmed'
    item = dict(value, id=uuid.uuid4().hex, status=status, updated=now)
    rows.append(item)
    return dict(id=item['id'], status=status)


def run(action, *, project=None, genre=None, entry=None, uid=None):
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = ROOT/'rules.json'
    with (ROOT/'.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        rows = read_json(db) if db.exists() else []
        if not isinstance(rows, list) or any(not isinstance(r, dict) or r.get('status') not in STATES for r in rows):
            raise ValueError('Unexpected rules format')
        if action in ('read','review'):
            selected = scoped(rows, project, genre)
            if action == 'review':
                return dict(candidates=[r for r in selected if r['status']=='candidate'],
                            rejected=[r['text'] for r in selected if r['status']=='rejected'])
            return [{k:r[k] for k in ('id','project','genre','topic','text') if k in r}
                    for r in selected if r['status']=='confirmed']
        result = change(rows, action, entry, uid)
        if not result.get('duplicate'):
            write_json(db, rows)
        return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    for name in ('read','review'):
        p = sub.add_parser(name)
        p.add_argument('--project')
        p.add_argument('--genre')
    for name in ('add','suggest','confirm','reject','forget','correct'):
        p = sub.add_parser(name)
        if name not in ('add','suggest'):
            p.add_argument('uid')
    args = vars(parser.parse_args())
    try:
        if args['action'] in ('add','suggest','correct'):
            args['entry'] = json.load(sys.stdin)
        print(json.dumps(run(**args), ensure_ascii=False))
    except (OSError, TypeError, ValueError, KeyError) as exc:
        sys.exit('taste: '+str(exc))
