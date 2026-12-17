"""Bind a judgment to the local edit and samples delivered from a composed preview."""
import hashlib
import json
from fractions import Fraction

from survey import SECOND


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()[:24]


def context(plan, identities, frame, end):
    """Only changes in the affected scene and its immediate neighbors invalidate review."""
    radius = round(2 * Fraction(str(plan['fps'])))
    lo, hi = max(0, frame-radius), end+radius
    snapshot = plan.get('snapshot', {})
    layers = [c for c in snapshot.get('layers', []) if c['frame'] < hi and c['end'] > lo]
    # Saved layers already bind independent recordings and track IDs to the mix.
    lanes = ('picture','sound') if snapshot else ('picture','sound','additional_sound')
    ignored = {'review_context','track'} if snapshot else {'review_context'}
    clips = [{k:v for k,v in c.items() if k not in ignored}
             for lane in lanes for c in plan.get(lane,[])
             if c['frame'] < hi and c['frame'] + c['frames'] > lo]
    sources = sorted({c['source'] for c in layers+clips if c.get('source')})
    media = []
    for s in sources:
        meta = plan['sources'].get(s,{})
        row = [s, identities.get(s), meta.get('audio_index')]
        if 'playback_audio_index' in meta:
            row.append(meta['playback_audio_index'])
        media.append(row)
    return fingerprint([snapshot.get('backend'), snapshot.get('work_id'), snapshot.get('timeline_id'), layers, clips, media])


def sampled(receipt, target, timeline, fps):
    """Check for nearby delivered modalities. A receipt cannot certify interpretation."""
    if not isinstance(receipt, dict):
        return False
    preview = receipt.get('preview')
    if not isinstance(preview, dict) or preview.get('timeline_id') != timeline['timeline_id']:
        return False
    start = preview.get('from_frame')
    if (type(start) is not int or start < 0 or not isinstance(preview.get('ids'),list)
            or target['id'] not in preview['ids'] or not isinstance(preview.get('media_ids'),list)
            or not any(isinstance(x,str) and x for x in preview['media_ids'])):
        return False
    f = target['frame']
    t = round((f-start)*SECOND/fps)
    if t < 0:
        return False
    frames = receipt.get('frames_us', [])
    audio = receipt.get('heard_us', [])
    if not isinstance(frames, list) or not isinstance(audio, list):
        return False
    samples = [v for v in frames if type(v) is int and v >= 0 and abs(v-t) <= SECOND]
    if not samples or (f > 0 and min(samples) >= t) or (f < timeline['duration'] and max(samples) < t):
        return False
    if target['kind'] in ('context', 'omission'):
        return True
    # Audio is half-open. At the last frame, a window ending at the boundary suffices.
    # Require at least one project frame of sound on each available side.
    a = round((max(0,f-1)-start)*SECOND/fps)
    b = round((min(timeline['duration'],f+1)-start)*SECOND/fps)
    cursor = a
    intervals = [w for w in audio if isinstance(w,list) and len(w)==2
                 and all(type(v) is int for v in w) and 0 <= w[0] < w[1]]
    for left,right in sorted(intervals):
        if left <= cursor:
            cursor = max(cursor,right)
    return cursor >= b


def assess(plan, identities, kind, evidence, frame, end=None):
    scene = context(plan, identities, frame, frame if end is None else end)
    key = fingerprint([plan['fps'], kind, scene, evidence])
    target = dict(id=key, kind=kind, frame=frame)
    if end is not None:
        target['end'] = end
    decision = plan.get('decisions',{}).get(key)
    reason = decision.get('reason') if isinstance(decision,dict) else decision
    target['status'] = 'pending'
    if isinstance(reason,str) and reason.strip():
        if 'snapshot' not in plan:
            target['status'] = 'explained_draft'
        elif isinstance(decision,dict) and sampled(decision.get('receipt'), target,
                                                  plan['snapshot'], Fraction(str(plan['fps']))):
            target['status'] = 'reviewed_sample'
        else:
            target['status'] = 'needs_preview'
    return target
