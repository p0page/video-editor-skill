"""Read existing bundle resources only. Explicit source rows always take priority."""
import json
from pathlib import Path


def saved(root, folder, asset):
    """Resource IDs are data. Never follow a path supplied by a project outside its bundle."""
    if not isinstance(asset, str) or not asset or Path(asset).name != asset:
        raise ValueError('Invalid resource ID')
    path = root / folder / (asset + '.json')
    if path.resolve() != path:
        raise ValueError('Unexpected resource path')
    return json.loads(path.read_text(encoding='utf-8'))


def transcript(asset, data):
    if data['assetId'] != asset:
        raise ValueError('Transcript source mismatch')
    rows = []
    for sentence in data['utterances']:
        tokens = sentence.get('tokens')
        for token in tokens or [sentence]:
            rows.append(dict(start_us=token['start'], end_us=token['end'], text=token['text'],
                             precision='word' if tokens else 'segment'))
    return rows


def bundle(path, timeline):
    file = Path(path).resolve()
    if file.parent.name == 'timelines' and file.name == timeline['id'] + '.json':
        return file.parent.parent


def attach(plan, root, sources):
    """Resolve once into a private inventory shared by all selected checks."""
    for source in sorted(sources):
        meta = plan['sources'][source]
        if 'rows' in meta:
            if meta.get('source_id', source) != source:
                raise ValueError('Transcript source mismatch')
            continue
        if root is None:
            continue
        try:
            rows = transcript(source, saved(root, 'assets/transcription', source))
            if any(type(r[k]) != int for r in rows for k in ('start_us','end_us')) or any(
                    not isinstance(r['text'], str) or not 0 <= r['start_us'] < r['end_us'] for r in rows):
                raise ValueError('Invalid saved transcript')
        except FileNotFoundError:
            continue
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            plan.setdefault('transcript_gaps', []).append(dict(source=source, reason='invalid_transcript'))
            continue
        plan['sources'][source] = dict(meta, rows=rows)
