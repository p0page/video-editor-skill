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
DEFAULTS = dict(margin_ms=100, quiet_db=-38, search_ms=1000, level_jump_db=10)


def settings(overrides=None):
    if overrides is not None and not isinstance(overrides, dict):
        raise ValueError('Expected a JSON object for analysis settings')
    values = {**DEFAULTS, **(overrides or {})}
    bounds = dict(margin_ms=(0, 1000), quiet_db=(-90, 0), search_ms=(1, 5000), level_jump_db=(1, 90))
    for k, v in values.items():
        if k not in bounds or type(v) not in (float, int) or not bounds[k][0] <= v <= bounds[k][1]:
            raise ValueError('Invalid analysis setting: '+k)
    return values


def levels(path, cache, audio_index=None, *, stream_info=None):
    path = Path(path).resolve(strict=True)
    identity = media.source_identity(path)
    # Cache the resolved stream too. A cache hit requires no new probe.
    if audio_index is not None and (type(audio_index) is not int or audio_index < 0):
        raise ValueError('Invalid audio stream')
    stream_key = cache / ('audio-v2-' + survey.key_for([identity, audio_index]) + '.json')
    if stream_key.is_file():
        info = survey.read_json(stream_key)
    else:
        _, _, selected = media.probe(path, audio_index, require_video=False)
        if not selected:
            raise ValueError('No audio stream')
        info = dict(index=selected['index'], count=selected['stream_count'])
        survey.write_json(stream_key, info)
    audio_index = info['index']
    if stream_info is not None:
        stream_info.update(info)
    dest = cache / ('rms20-v2-' + survey.key_for([identity, audio_index]) + '.json')
    if dest.is_file():
        return survey.read_json(dest)
    with tempfile.TemporaryDirectory() as tmp:
        raw = Path(tmp) / 'measurements'
        # Keep actual timestamps, including stream offsets. Do not extract or save PCM.
        cmd = [media.media_tool('ffmpeg'), '-v', 'error', '-nostdin',
               '-i', str(path), '-map', f'0:{audio_index}', '-vn', '-af',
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
    def __init__(self, rows, samples, config=None):
        self.config = settings(config)
        self.pad = round(self.config['margin_ms'] * 1000)
        self.search = round(self.config['search_ms'] * 1000)
        # A provider must explicitly attest word precision.
        self.segments = [(w['start_us'], w['end_us'], w['text']) for w in rows
                         if w.get('precision') != 'word' and not re.search(r'\[[^\]]*silent\]', w['text'], re.I)
                         and any(c.isalnum() for c in w['text'])]
        self.words = sorted((w['start_us'], w['end_us'], w['text']) for w in rows
                            if w.get('precision') == 'word' and not re.search(r'\[[^\]]*silent\]', w['text'], re.I)
                            and any(c.isalnum() for c in w['text']))
        if any(type(a) != int or type(b) != int or not 0 <= a < b for a,b,_ in self.words + self.segments):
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
        guard = max(self.pad, fade)
        nearby = [(s,e) for s,e,_ in self.words if s < t+self.search+guard and e > t-self.search-guard]
        current = self.level(t-30_000,t+30_000)
        for direction in (-1, 1):
            candidates = []
            for n in range(1, math.floor(self.search/step)+1):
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
                if db is not None and (db <= self.config["quiet_db"] or (current is not None and db <= current-3)):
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
        coarse = [(a,b,w) for a,b,w in self.segments if a < end and b > start]
        if coarse:
            item['segment_text'] = ' '.join(w for _,_,w in coarse)[:180]
            if any(a < t < b for a,b,_ in coarse):
                risks.append('segment_overlap')
        if not kept and not coarse and clip.get('role') == 'dialogue':
            risks.append('unknown_dialogue')
        if kept:
            a,b,w = min(kept) if incoming else max(kept, key=lambda row:row[1])
            pad = a-t if incoming else t-b
            if pad < max(self.pad,fade) and not (incoming and t == 0 and fade == 0 and pad >= 0):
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
            candidates = [] if {'unknown_dialogue','segment_overlap'}.intersection(risks) else self.alternatives(
                t,clip['step'],fade,incoming,limit)
            item['candidates'] = [x for x in candidates if incoming or x['source_us'] > start]
        return item
