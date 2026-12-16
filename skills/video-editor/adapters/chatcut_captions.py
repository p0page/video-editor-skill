"""Translate visible ChatCut cards into independent timeline intervals."""
from chatcut_transcripts import saved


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


def attach(plan, timeline, root, supplied=None, revision=None):
    """Prefer the bound resource. Detached reads need a separately refreshed revision."""
    settings = timeline.get('captionSettings') or {}
    if settings.get('enabled') is False:
        return
    asset = settings.get('assetId')
    if root is not None and (asset or settings.get('captionTracksPath')):
        try:
            if not asset or settings.get('captionTracksPath') != f'captions/{asset}.json':
                raise ValueError('Inconsistent caption binding')
            cards, gaps = cards_from_tracks(saved(root, 'captions', asset))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            plan['caption_gaps'] = [dict(reason='caption_snapshot_unavailable')]
            return
    elif supplied is not None and root is None:
        if supplied['timeline_id'] != timeline['id']:
            raise ValueError('Caption snapshot belongs to another timeline')
        if not revision or supplied.get('revision') != revision or supplied.get('complete') is not True:
            plan['caption_gaps'] = [dict(reason='caption_revision_unverified')]
            return
        cards, gaps = supplied['cards'], []
    elif asset or settings.get('captionTracksPath'):
        plan['caption_gaps'] = [dict(reason='caption_snapshot_unavailable')]
        return
    else:
        return
    if cards or gaps:
        plan.update(captions=cards, caption_gaps=gaps)
