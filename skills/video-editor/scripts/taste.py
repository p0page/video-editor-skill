#!/usr/bin/env python3
"""Private editorial defaults, project instructions and unconfirmed suggestions."""
import argparse
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
import fcntl
import json
from pathlib import Path
import sys
import uuid

from survey import read_json, write_json

ROOT = Path.home() / 'Library/Application Support/video-editor/preferences'
TYPES = ('preference', 'workflow', 'technique')
STATES = ('confirmed', 'candidate', 'rejected')


def clean(value, name, limit=600):
    if not isinstance(value, str) or not 0 < len(value.strip()) <= limit:
        raise ValueError('Invalid '+name)
    return value.strip()


def canonical_type(kind):
    # Accept the original name in stored records, JSON input and older commands.
    return 'technique' if kind == 'tip' else kind


def rule_type(row):
    # Old entries remain active until explicitly reclassified.
    default = 'workflow' if row.get('topic') == 'workflow' else 'preference'
    return canonical_type(row.get('type', default))


def rule_tags(row):
    tags = row.get('tags', [])
    if not isinstance(tags, list):
        raise ValueError('Expected tags as a list of strings')
    legacy = [row[key] for key in ('genre', 'topic') if key in row]
    return list(dict.fromkeys(clean(tag, 'tag', 128).casefold() for tag in legacy + tags))


def normalize(row):
    # Preserve the old workflow default before folding its topic into tags.
    value = dict(row, type=rule_type(row), tags=rule_tags(row))
    value.pop('genre', None)
    value.pop('topic', None)
    return value


def fields(entry, *, previous=None):
    if not isinstance(entry, dict) or set(entry) - {'type','tags','text','evidence','project','genre','topic'}:
        raise ValueError('Expected text, evidence and optional type, tags or project')
    kind = previous['type'] if previous and 'type' not in entry else rule_type(entry)
    if kind not in TYPES:
        raise ValueError('Unknown rule type')
    tags = rule_tags(entry)
    if previous and not {'tags', 'genre', 'topic'}.intersection(entry):
        tags = previous['tags']
    result = dict(type=kind, tags=tags, text=clean(entry.get('text'), 'text'),
                  evidence=clean(entry.get('evidence'), 'evidence', 300))
    if 'project' in entry:
        result['project'] = clean(entry['project'], 'project', 128)
    return result


def scoped(rows, project=None):
    visible = [r for r in rows if 'project' not in r or r['project'] == project]
    return sorted(visible, key=lambda r: 'project' in r, reverse=True)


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
            replacement = fields(entry, previous=item)
            if item.get('project') != replacement.get('project'):
                raise ValueError('Do not change scope during correction')
            item.update(replacement)
        item.update(status='rejected' if action == 'reject' else 'confirmed', updated=now)
        return dict(id=uid, status=item['status'])
    if action not in ('add', 'suggest'):
        raise ValueError('Unknown action')
    value = fields(entry)
    for row in rows:
        if (row.get('project') == value.get('project') and row['text'] == value['text']
                and set(row['tags']) == set(value['tags'])):
            # A checkpoint can never promote a candidate or revive a rejected rule.
            return dict(id=row['id'], status=row['status'], duplicate=True)
    status = 'candidate' if action == 'suggest' else 'confirmed'
    item = dict(value, id=uuid.uuid4().hex, status=status, updated=now)
    rows.append(item)
    return dict(id=item['id'], status=status)


@contextmanager
def locked_rules():
    """Publish one atomic update, including when splitting mixed entries."""
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = ROOT/'rules.json'
    with (ROOT/'.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        rows = read_json(db) if db.exists() else []
        if not isinstance(rows, list) or any(
                not isinstance(r, dict) or r.get('status') not in STATES or rule_type(r) not in TYPES
                for r in rows):
            raise ValueError('Unexpected rules format')
        before = deepcopy(rows)
        yield rows
        if rows != before:
            write_json(db, rows)


def run(action, *, project=None, entry=None, uid=None, kind=None):
    with locked_rules() as rows:
        if action not in ('read','review'):
            rows[:] = [normalize(r) for r in rows]
            return change(rows, action, entry, uid)
        kind = canonical_type(kind)
        selected = [normalize(r) for r in scoped(rows, project)
                    if kind is None or rule_type(r) == kind]
        if action == 'review':
            return dict(candidates=[r for r in selected if r['status']=='candidate'],
                        rejected=[r['text'] for r in selected if r['status']=='rejected'])
        return [{k:r[k] for k in ('id','type','project','tags','text') if k in r}
                for r in selected if r['status']=='confirmed' and (kind == 'technique' or r['type'] != 'technique')]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    for name in ('read','review'):
        p = sub.add_parser(name)
        p.add_argument('--project')
        p.add_argument('--genre', help=argparse.SUPPRESS)
        p.add_argument('--type', dest='kind', type=canonical_type, choices=TYPES,
                       help='Read one type. Techniques are opt-in for editing.')
        p.add_argument('--topic', help=argparse.SUPPRESS)
    for name in ('add','suggest','confirm','reject','forget','correct'):
        p = sub.add_parser(name)
        if name not in ('add','suggest'):
            p.add_argument('uid')
    args = vars(parser.parse_args())
    legacy_filters = (args.pop('genre', None), args.pop('topic', None))
    if any(value is not None for value in legacy_filters):
        print('taste: --genre and --topic no longer filter results. Use tags and text to judge relevance.',
              file=sys.stderr)
    try:
        if args['action'] in ('add','suggest','correct'):
            args['entry'] = json.load(sys.stdin)
        print(json.dumps(run(**args), ensure_ascii=False))
    except (OSError, TypeError, ValueError, KeyError) as exc:
        sys.exit('taste: '+str(exc))
