"""Source-level audio evidence. A level dip is a candidate, never proof of silence."""
import bisect
import math
from pathlib import Path
import re
import statistics
import subprocess
import tempfile

import media
import survey

BIN = 20_000
PAD = 100_000


def levels(path, cache):
    path = Path(path).resolve(strict=True)
    identity = media.source_identity(path)
    dest = cache / ('rms20-v1-' + survey.key_for(identity) + '.json')
    if dest.is_file():
        return survey.read_json(dest)
    with tempfile.TemporaryDirectory() as tmp:
        raw = Path(tmp) / 'measurements'
        # Keep actual timestamps, including stream offsets. Do not extract or save PCM.
        cmd = [media.media_tool('ffmpeg'), '-v', 'error', '-nostdin',
               '-i', str(path), '-map', '0:a:0', '-vn', '-af',
               'aresample=16000,asetnsamples=n=320:p=0,'
               'astats=metadata=1:reset=1:measure_perchannel=none:measure_overall=RMS_level,'
               'ametadata=mode=print:key=lavfi.astats.Overall.RMS_level:file=measurements',
               '-f', 'null', '-']
        proc = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True)
        if proc.returncode:
            raise ValueError(proc.stderr[-300:])
        values = [[t, round(max(-90, db), 1)] for t, db in survey.values(raw)]
    if media.source_identity(path) != identity or not values:
        raise ValueError('Changed source or missing audio')
    survey.write_json(dest, values)
    return values


class Evidence:
    def __init__(self, rows, samples):
        self.words = sorted((w['start_us'], w['end_us'], w['text']) for w in rows
                            if not re.search(r'\[[^\]]*silent\]', w['text'], re.I)
                            and any(c.isalnum() for c in w['text']))
        if any(type(a) != int or type(b) != int or not 0 <= a < b for a,b,_ in self.words):
            raise ValueError('Invalid transcript interval')
        self.times = [x[0] for x in samples]
        self.db = [x[1] for x in samples]

    def level(self, start, end):
        a = bisect.bisect_right(self.times, start - BIN)
        b = bisect.bisect_left(self.times, end)
        if a < b:
            return round(statistics.median(self.db[a:b]), 1)

    def alternatives(self, t, step, fade, incoming, limit):
        # Search on the actual frame grid. Never use fixed padding to enter another word.
        found = []
        guard = max(PAD, fade)
        nearby = [(s,e) for s,e,_ in self.words if s < t+1_000_000+guard and e > t-1_000_000-guard]
        current = self.level(t-30_000,t+30_000)
        for direction in (-1, 1):
            candidates = []
            for n in range(1, math.floor(1_000_000/step)+1):
                delta = n*direction
                at = t + round(delta*step)
                if not 0 <= at <= limit:
                    continue
                left, right = (40_000, guard) if incoming else (guard, 40_000)
                # A local adjustment may include/exclude the partial token at t.
                # Crossing another complete word changes the content decision.
                if any((s < at+right and e > at-left) or
                       (min(t,at) <= s and e <= max(t,at)) for s,e in nearby):
                    continue
                db = self.level(at-30_000, at+30_000)
                if db is not None and (db <= -38 or (current is not None and db <= current-3)):
                    candidates.append((db + abs(at-t)/60_000, delta, at, db))
            if candidates:
                _, delta, at, db = min(candidates)
                found.append(dict(delta_frames=delta, source_us=at, rms_db=db))
        return found

    def edge(self, clip, incoming, fade):
        start, end = clip['in_us'], clip['end_us']
        t = start if incoming else end
        risks = []
        db = self.level(max(start,t-120_000), min(end,t+120_000))
        item = dict(side='in' if incoming else 'out', source_us=t, risks=risks,
                    fade_us=fade, rms_db=db)
        kept = [(a,b,w) for a,b,w in self.words if a < end and b > start]
        # Show retained and removed speech together, including the next speaker's onset.
        nearby = [w for a,b,w in kept if a < t+4_000_000 and b > t-4_000_000]
        adjacent = [w for a,b,w in self.words if
                    (t-3_000_000 < b <= t if incoming else t <= a < t+3_000_000)]
        if nearby or adjacent:
            item['kept_text'] = ' '.join(nearby[:16] if incoming else nearby[-16:])[:180]
            item['outside_text'] = ' '.join(adjacent[-12:] if incoming else adjacent[:12])[:140]
        if not kept and clip.get('role') == 'dialogue':
            risks.append('unknown_dialogue')
        if kept:
            a,b,w = min(kept) if incoming else max(kept, key=lambda row:row[1])
            pad = a-t if incoming else t-b
            if pad < max(PAD,fade) and not (incoming and t == 0 and fade == 0 and pad >= 0):
                item.update(word=w, word_us=[a,b], margin_us=pad)
                risks.append('inside_word' if pad < 0 else 'tight_word')
                if fade and pad < fade:
                    risks.append('fade_on_word')
        # Compare a small edge against the local sound floor, even without ASR.
        here = self.level(t-20_000,t+20_000)
        if self.times and (here is None or db is None):
            risks.append('unmeasured_edge')
        if here is not None:
            lo = bisect.bisect_left(self.times, t-700_000)
            hi = bisect.bisect_right(self.times, t+700_000)
            region = sorted(self.db[lo:hi])
            if region and here > -40 and here-region[len(region)//5] >= 9:
                risks.append('active_edge')
        if risks and self.times:
            limit = min(self.times[-1]+BIN, end-1) if incoming else self.times[-1]+BIN
            candidates = [] if 'unknown_dialogue' in risks else self.alternatives(
                t,clip['step'],fade,incoming,limit)
            item['candidates'] = [x for x in candidates if incoming or x['source_us'] > start]
        return item
