"""Read-only caption evidence from timeline cards and independently timed source rows."""
from collections import Counter, defaultdict
from fractions import Fraction
import re
import unicodedata

from placements import caption_runs

SECOND = 1_000_000


def key(text):
    return ''.join(c for c in unicodedata.normalize('NFKC', text).casefold() if c.isalnum())


def project(sound, transcripts, fps):
    """Map whole source words to each actual sound occurrence, never to picture."""
    runs, unavailable, spans = [], [], []
    for clip in caption_runs(sound, fps):
        source = clip['source']
        origin = clip['in_us']
        base = clip['frame'] * SECOND / fps
        rate = clip['step'] * fps / SECOND
        end = clip['end_us']
        spans.append((round(base), round(clip['end'] * SECOND / fps)))
        if clip.get('role') == 'ambient':
            continue
        rows = transcripts.get(source, [])
        if not rows:
            unavailable.append(dict(source=source, frame=clip['frame'], reason='no_rows'))
            continue
        words = []
        for row in rows:
            a, b, text = row['start_us'], row['end_us'], row['text']
            normalized = key(text)
            if re.search(r'\[[^\]]*silent\]', text, re.I) or not normalized:
                continue
            if type(a) != int or type(b) != int or not 0 <= a < b:
                raise ValueError('Invalid transcript interval')
            if origin <= a and b <= end + 1:
                words.append((a, b, normalized, row.get('precision') == 'word'))
        # Avoid manufacturing timing for a partial token, even in a long sentence.
        parts, starts, ends = [], {}, {}
        pos = 0
        for a, b, text, precise in sorted(words):
            starts[pos] = (round(base + (a-origin)/rate), precise)
            parts.append(text)
            pos += len(text)
            ends[pos] = (round(base + (b-origin)/rate), precise)
        if parts:
            runs.append((''.join(parts), starts, ends, source, clip['frame']))
    return runs, unavailable, spans


def match(phrase, runs):
    if len(phrase) < 2:
        return dict(status='short')
    hit = None
    for text, starts, ends, source, frame in runs:
        pos = text.find(phrase)
        while pos >= 0:
            stop = pos + len(phrase)
            if pos in starts and stop in ends:
                if hit is not None:
                    return dict(status='ambiguous')
                a, first = starts[pos]
                b, last = ends[stop]
                hit = dict(status='word' if first and last else 'segment',
                           speech_us=[a,b], source=source, source_frame=frame)
            pos = text.find(phrase, pos+1)
    return hit or dict(status='unmatched')


def check_order(rows):
    # An exact phrase can belong to another take. Do not pick a winner in an
    # inversion or assign the same speech occurrence to two separate cards.
    anchors = [r for r in rows if 'speech_us' in r]
    for left, right in zip(anchors, anchors[1:]):
        if left['speech_us'][0] >= right['speech_us'][0]:
            for row in (left, right):
                row['status'] = 'order_conflict'


def groups(rows):
    """Summarize consecutive same-direction offsets within a single track."""
    group = []
    for row in rows + [None]:
        sign = row.get('direction') if row else None
        if group and group[-1]['direction'] != sign:
            if len(group) > 1:
                yield dict(track=group[0]['track'], count=len(group), direction=group[0]['direction'],
                           range_us=[group[0]['start_us'], group[-1]['end_us']],
                           first_delta_us=group[0]['delta_us'], last_delta_us=group[-1]['delta_us'])
            group = []
        if sign:
            group.append(row)


def audit(cards, sound, transcripts, fps, duration, *, threshold_us=500_000, incomplete=()):
    """All times in microseconds except fps, timeline duration and placement frames."""
    fps = Fraction(str(fps))
    if fps <= 0 or type(threshold_us) != int or threshold_us <= 0:
        raise ValueError('Expected positive fps and integer threshold_us')
    limit = round(duration * SECOND / fps)
    runs, unavailable, spans = project(sound, transcripts, fps)
    by_track = defaultdict(list)
    for card in cards:
        by_track[card['track']].append(card)
    evidence, shifts = [], []
    for track, items in by_track.items():
        previous_end = None
        rows = []
        for card in sorted(items, key=lambda c:c['start_us']):
            a, b = card['start_us'], card['end_us']
            if type(a) != int or type(b) != int:
                raise ValueError('Expected integer caption times in microseconds')
            flags = []
            row = dict(id=card['id'], track=track, start_us=a, end_us=b, flags=flags)
            rows.append(row)
            if b <= a:
                flags.append('invalid_interval')
                row['status'] = 'invalid'
                continue
            if a < 0 or b > limit:
                flags.append('out_of_bounds')
            if previous_end is not None and a < previous_end:
                flags.append('overlap')
            previous_end = max(previous_end, b) if previous_end is not None else b
            if not any(x < b and a < y for x,y in spans):
                flags.append('no_mapped_audio')
            row['frame'] = max(0, round(a * fps / SECOND))
            if any(g['frame']*SECOND < b*fps and g['end']*SECOND > a*fps for g in incomplete):
                row['status'] = 'partial_transcript'
            else:
                row.update(match(key(card['text']), runs))
        check_order(rows)
        for row in rows:
            if row['status'] in ('word', 'segment'):
                a, b = row['start_us'], row['end_us']
                x, y = row['speech_us']
                row['delta_us'] = [a-x, b-y]
                # Segment timing remains coarse evidence. Never promote it to word precision.
                if row['status'] == 'word' and max(abs(a-x), abs(b-y)) >= threshold_us:
                    row['flags'].append('offset')
                    if min(a-x, b-y) >= threshold_us:
                        row['direction'] = 'late'
                    elif max(a-x, b-y) <= -threshold_us:
                        row['direction'] = 'early'
        shifts.extend(groups(rows))
        evidence.extend(rows)
    summary = dict(cards=len(cards), matches=dict(Counter(r['status'] for r in evidence)),
                   flags=dict(Counter(f for r in evidence for f in r['flags'])),
                   shifted=dict(Counter(r['direction'] for r in evidence if 'direction' in r)),
                   shift_groups=len(shifts), placements_without_rows=len(unavailable))
    return dict(summary=summary, threshold_us=threshold_us, groups=shifts,
                unavailable=unavailable, cards=evidence)
