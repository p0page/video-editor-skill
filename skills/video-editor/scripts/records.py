#!/usr/bin/env python3
"""Read or append private source observations without decoding any frames."""
import argparse
import json
from pathlib import Path
import sys

import media
import survey


def describe(src, audio_index=None):
    path = Path(src).expanduser().resolve(strict=True)
    key = survey.key_for(media.source_identity(path))
    duration, video, audio = media.probe(path, audio_index)
    return dict(source=str(path), key=key, duration_us=duration, video=media.video_format(video),
                has_audio=audio is not None, pages=[],
                audio_index=audio.get('index') if audio else None,
                audio_streams=audio.get('stream_count', 1) if audio else 0)


def record(src, key, note):
    index = note.get('audio_index') if isinstance(note,dict) else None
    info = describe(src, index)
    if info['key'] != key:
        raise ValueError('Source changed since viewing. Refresh and inspect again.')
    if not isinstance(note, dict) or 'pages' in note:
        raise ValueError('Expected a text note with original timestamps')
    if note.get('heard_us') and not info['has_audio']:
        raise ValueError('No sound stream in this source')
    return survey.source_notes(info, note)['saved']


def lookup(src, find=None, summary=False, audio_index=None):
    info = describe(src, audio_index)
    saved = survey.source_notes(info)
    info['notes'] = saved['notes']
    if saved.get('unverified_audio'):
        info['unverified_audio'] = saved['unverified_audio']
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
    read.add_argument('--audio-index', type=int, help='Absolute original audio stream to recall')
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
        paths.extend(survey.read_json(args.inventory))
    if not paths:
        parser.error('Supply originals or --inventory')
    failed = False
    for entry in paths:
        src = entry if isinstance(entry, str) else entry['path']
        index = args.audio_index
        if index is None and isinstance(entry, dict):
            index = entry.get('playback_audio_index', entry.get('audio_index'))
        try:
            row = lookup(src, args.find, args.summary, index)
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
