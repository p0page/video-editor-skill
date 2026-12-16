"""Translate saved ChatCut resources into timeline cards and source transcript rows."""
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


def cards_from_tracks(tracks):
    if not isinstance(tracks, list):
        raise ValueError('Expected saved caption tracks')
    cards, unsupported = [], []
    for track in tracks:
        if track.get('visible') is False:
            continue
        for card in track['cards']:
            timing = card['timing']
            if timing.get('kind') != 'timeline':
                unsupported.append(dict(track=track['id'], id=card['id'], reason='unsupported_clock'))
                continue
            cards.append(dict(id=card['id'], track=track['id'], start_us=timing['start'],
                              end_us=timing['end'], text=''.join(t['text'] for t in card['tokens'])))
    return cards, unsupported


def attach(plan, timeline, path, supplied=None):
    """Bind caption evidence to this readback only. Explicit rows, even empty, win."""
    settings = timeline.get('captionSettings') or {}
    if settings.get('enabled') is False:
        return
    root = None
    gaps = []
    if supplied is not None:
        if supplied['timeline_id'] != timeline['id']:
            raise ValueError('Caption snapshot belongs to another timeline')
        cards = supplied['cards']
    elif not settings.get('captionTracksPath') and not settings.get('assetId'):
        return
    else:
        file = Path(path).resolve()
        asset = settings.get('assetId')
        if (file.parent.name == 'timelines' and file.name == timeline['id'] + '.json'
                and asset and settings.get('captionTracksPath') == f'captions/{asset}.json'):
            root = file.parent.parent
        try:
            if not root:
                raise ValueError('Detached timeline')
            cards, gaps = cards_from_tracks(saved(root, 'captions', asset))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            plan['caption_gaps'] = [dict(reason='caption_snapshot_unavailable')]
            return
    if not cards and not gaps:
        return
    plan['captions'] = cards
    plan['caption_gaps'] = gaps
    # Keep saved transcript fallback separate from the input to speech/edge checks.
    plan['caption_rows'] = {}
    for clip in plan['sound'] + plan.get('additional_sound', []):
        source = clip['source']
        if source in plan['caption_rows'] or clip.get('role') == 'ambient':
            continue
        meta = plan['sources'][source]
        if 'rows' in meta:
            if meta.get('source_id', source) != source:
                raise ValueError('Transcript source mismatch')
            plan['caption_rows'][source] = meta['rows']
        elif root:
            try:
                data = saved(root, 'assets/transcription', source)
                plan['caption_rows'][source] = transcript(source, data)
            except FileNotFoundError:
                plan['caption_rows'][source] = []
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                plan['caption_rows'][source] = []
                gaps.append(dict(reason='invalid_transcript', source=source))
