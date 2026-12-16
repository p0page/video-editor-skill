"""Shared timeline mapping. Preserve raw items for sync, fades and review."""
from fractions import Fraction
import math

SECOND = 1_000_000


def normalize(items, fps):
    result = []
    for row in items:
        c = dict(row)
        for key in ('frame','frames','in_us','fade_in','fade_out'):
            if type(c.get(key,0)) != int or c.get(key,0) < 0:
                raise ValueError('Expected nonnegative integer '+key)
        if c.get('role','unknown') not in ('unknown','dialogue','ambient'):
            raise ValueError('Expected dialogue, ambient or unknown role')
        rate = Fraction(str(c.get('rate',1)))
        if rate <= 0 or fps <= 0 or c['frames'] == 0 or not c['source']:
            raise ValueError('Expected positive constant rate, fps, length and source ID')
        if not math.isfinite(c.get('gain_db',0)):
            raise ValueError('Invalid gain')
        c['step'] = rate * SECOND / fps
        c['end_us'] = c['in_us'] + round(c['frames'] * c['step'])
        c['end'] = c['frame'] + c['frames']
        result.append(c)
    return sorted(result, key=lambda x:x['frame'])


def continuous(items, *, mapping_only=False, match_role=False):
    # A blade edit with no discontinuity does not break an action or a word.
    runs = []
    for c in items:
        prev = runs[-1] if runs else None
        if (prev and (not match_role or prev.get('role') == c.get('role'))
                and prev.get('track') == c.get('track')
                and prev.get('audio_index') == c.get('audio_index')
                and prev['source'] == c['source'] and prev['end'] == c['frame']
                and abs(prev['end_us']-c['in_us']) <= 1 and prev['step'] == c['step']
                and (mapping_only or (
                    not prev.get('fade_out') and not c.get('fade_in')
                    and prev.get('gain_db',0) == c.get('gain_db',0)
                    and prev.get('role') == c.get('role')))):
            prev.update(end=c['end'],end_us=c['end_us'],fade_out=c.get('fade_out',0))
            prev['frames'] += c['frames']
        else:
            runs.append(dict(c))
    return runs


def lanes(items):
    groups = {}
    for c in items:
        groups.setdefault(c.get('track'), []).append(c)
    return groups.values()


def dialogue(sound, extras):
    """A separate recorder can be dialogue without becoming linked production audio."""
    return sound + [c for c in extras if c.get('role') == 'dialogue']


def caption_runs(items, fps):
    for lane in lanes(normalize(items, fps)):
        for c in continuous(lane, mapping_only=True, match_role=True):
            yield c


def uncovered(clips, sources):
    """Only declared partial coverage is knowable. Never infer silence from missing rows."""
    for c in clips:
        ranges = sources[c['source']].get('transcript_ranges_us')
        if ranges is None:
            continue
        cursor = c['in_us']
        for a,b in sorted(ranges):
            if type(a) != int or type(b) != int or not 0 <= a < b:
                raise ValueError('Invalid transcript coverage')
            if a > cursor + 1:
                break
            cursor = max(cursor,b)
        if cursor + 1 < c['end_us']:
            yield dict(source=c['source'], frame=c['frame'], end=c['end'],
                       reason='partial_transcript', first_missing_us=cursor)
