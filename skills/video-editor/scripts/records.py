#!/usr/bin/env python3
"""Read or append private source observations without decoding any frames."""
import argparse
import json
from pathlib import Path
import sys

import media
import survey


def describe(src):
    path = Path(src).expanduser().resolve(strict=True)
    key = survey.key_for(media.source_identity(path))
    duration, _, audio = media.probe(path)
    return dict(source=str(path), key=key, duration_us=duration,
                has_audio=audio is not None, pages=[],
                audio_index=audio.get('index') if audio else None,
                audio_streams=audio.get('stream_count', 1) if audio else 0)


def record(src, key, note):
    info = describe(src)
    if info['key'] != key:
        raise ValueError('Source changed since viewing. Refresh and inspect again.')
    if not isinstance(note, dict) or 'pages' in note:
        raise ValueError('Expected a text note with original timestamps')
    if note.get('heard_us') and not info['has_audio']:
        raise ValueError('No sound stream in this source')
    return survey.source_notes(info, note)['saved']


def lookup(src, find=None, summary=False):
    info = describe(src)
    info['notes'] = survey.source_notes(info)['notes']
    del info['pages']
    if find:
        info['notes'] = [n for n in info['notes'] if find.casefold() in n['text'].casefold()]
    if summary:
        notes = info.pop('notes')
        info.update(notes_count=len(notes), sampled_frames=len({t for n in notes for t in n['frames_us']}),
                    heard_intervals=sum(len(n['heard_us']) for n in notes))
    return info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    read = sub.add_parser('read')
    read.add_argument('paths', nargs='*')
    read.add_argument('--inventory', type=Path)
    read.add_argument('--find')
    read.add_argument('--summary', action='store_true')
    note = sub.add_parser('note')
    note.add_argument('path')
    note.add_argument('--key', required=True)
    args = parser.parse_args()
    if args.command == 'note':
        print(json.dumps(dict(saved=record(args.path, args.key, json.load(sys.stdin)))))
        return 0
    paths = args.paths
    if args.inventory:
        paths.extend(x if isinstance(x, str) else x['path'] for x in survey.read_json(args.inventory))
    if not paths:
        parser.error('Supply originals or --inventory')
    failed = False
    for src in paths:
        try:
            row = lookup(src, args.find, args.summary)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            failed = True
            row = dict(source=src, error=str(exc))
        print(json.dumps(row, ensure_ascii=False))
    return int(failed)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError) as exc:
        sys.exit('records: '+str(exc))
