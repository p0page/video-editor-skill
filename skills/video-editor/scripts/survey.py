#!/usr/bin/env python3
"""Local video survey and observation log. All stored times are source microseconds."""
import argparse
import bisect
from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile

import media
import storage

VERSION = 1
SECOND = 1_000_000
ROOT = Path.home() / "Library/Application Support/video-editor/observations"
PAGE = 16


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile('w', dir=path.parent, delete=False) as f:
        json.dump(data, f, ensure_ascii=False, allow_nan=False)
    os.replace(f.name, path)


def read_json(path):
    return json.loads(path.read_text())


def key_for(identity):
    return hashlib.sha256(json.dumps([VERSION, identity]).encode()).hexdigest()


def inputs(src, identity, length, video, sound):
    # Reuse an existing set of proxies, never populate a cold cache for a survey.
    limit = 24 * media.MIB
    span, files = media.proxy_layout(media.CACHE_DIR, identity, length, limit, sound, video)
    if all(p.is_file() and not p.is_symlink() and 0 < p.stat().st_size <= limit for p in files):
        parts = []
        try:
            for i, p in enumerate(files):
                actual, v, a = media.probe(p)
                size = min(span, length - i * span)
                if abs(actual - size) > 250000 or bool(sound) != bool(a) or not media.valid_proxy(video,v):
                    break
                os.utime(p, None)
                parts.append((p, i * span, size, v, a))
            else:
                return parts
        except (ValueError, OSError):
            pass
    return [(src, 0, length, video, sound)]


def values(file):
    with file.open() as f:
        for line in f:
            if not line.startswith('frame:'):
                raise ValueError('Unexpected FFmpeg metadata')
            t = round(float(line.split('pts_time:')[1]) * SECOND)
            yield t, float(next(f).split('=')[1])


def measure(file, video, sound):
    cmd = [media.media_tool('ffmpeg'), '-nostdin', '-v', 'error', '-threads', '3',
           '-i', str(file), '-map', '0:' + str(video['index']), '-vf',
           "scale=320:180:flags=fast_bilinear,select='gte(scene,0)',metadata=mode=print:key=lavfi.scene_score:file=v"]
    if sound:
        cmd += ['-map', '0:' + str(sound['index']), '-af',
                'aresample=8000,asetnsamples=n=2000:p=0,astats=metadata=1:reset=1:measure_perchannel=none:measure_overall=RMS_level,ametadata=mode=print:key=lavfi.astats.Overall.RMS_level:file=a']
    with tempfile.TemporaryDirectory() as d:
        result = subprocess.run(cmd + ['-f', 'null', '-'], cwd=d, capture_output=True, text=True)
        if result.returncode:
            raise ValueError(result.stderr[-600:])
        frames = list(values(Path(d)/'v'))
        levels = list(values(Path(d)/'a')) if sound else []
    if not frames:
        raise ValueError('No decodable video frames')
    return frames, levels


def plan(frames, levels, duration, step):
    times = [x[0] for x in frames]
    picks = {}
    def pick(t, reason):
        i = min(len(times)-1, bisect.bisect_left(times, t))
        if i and abs(times[i-1]-t) < abs(times[i]-t):
            i -= 1
        picks.setdefault(i, set()).add(reason)
    for t in range(0, duration, step):
        pick(t, 'base')
    pick(times[-1], 'tail')
    cuts = [t for t, s in frames if s >= .3]
    # Keep both sides of hard cuts. Seek separate local maxima within continuous takes.
    for t in cuts:
        pick(t-150000, 'before'); pick(t, 'cut'); pick(t+150000, 'after')
    for left, right in zip([0]+cuts, cuts+[duration]):
        if right > left:
            pick((left+right)//2, 'shot')
    peaks = {}
    for t, score in frames:
        bucket = t // (2*SECOND)
        if .025 <= score < .3 and score > peaks.get(bucket, (0,0))[1]:
            peaks[bucket] = (t,score)
    events = {}
    db = [max(-90, v) for _,v in levels]
    for i,(t,_) in enumerate(levels):
        if not i:
            continue
        delta = db[i]-statistics.median(db[max(0,i-4):i])
        bucket = t // (4*SECOND)
        if delta >= 8 and db[i] >= -45 and delta > events.get(bucket,(0,0))[1]:
            events[bucket] = (t,delta)
    def windows(candidates, reason):
        result = []
        for t,score in candidates.values():
            pick(t, reason)
            result.append([max(0,t-SECOND), min(duration,t+SECOND), t, round(score,4)])
        return result
    motion = windows(peaks, 'motion')
    sound = windows(events, 'sound')
    return sorted(picks), [sorted(picks[i]) for i in sorted(picks)], cuts, motion, sound


def render(file, video, indices, directory, start):
    # Select by decoded frame ordinal, so timestamps are valid even for VFR.
    pattern = directory / 'page-%05d.jpg'
    expr = '+'.join('eq(n,%d)' % i for i in indices)
    scale = media.review_scale(video,'scale=256:160:force_original_aspect_ratio=decrease')
    vf = ("select='"+expr+"',"+scale+
          ",pad=256:160:(ow-iw)/2:(oh-ih)/2,tile=4x4:padding=2:color=black")
    media.run([media.media_tool('ffmpeg'), '-v','error','-nostdin','-threads','3',
               '-i',str(file),'-map','0:'+str(video['index']),'-an','-vf',vf,
               '-fps_mode','vfr','-q:v','4','-start_number',str(start),str(pattern)])


def scan(src, dest, *, managed=False):
    src = Path(src).expanduser().resolve(strict=True)
    identity = media.source_identity(src)
    key = key_for(identity)
    folder = dest / key
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    report = folder / 'survey.json'
    with (folder/'.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        probed = None
        if report.exists():
            info = read_json(report)
            if 'video' not in info:
                probed = media.probe(src)
                if probed[1].get('color_transfer') not in media.HDR:
                    info['video'] = media.video_format(probed[1])
                    write_json(report, info)
            if 'video' in info and all((folder/p['file']).is_file() for p in info['pages']):
                return summary(report,info,True)
        length, v, a = probed or media.probe(src)
        step = 250000 if length <= 5*SECOND else 500000 if length <= 15*SECOND else SECOND if length <= 60*SECOND else 3*SECOND
        if managed:
            with storage.pool_lock(media.CACHE_DIR):
                parts = inputs(src, identity, length, v, a)
                if parts[0][0] != src:
                    storage.claim(dest, [p[0] for p in parts])
        else:
            parts = inputs(src, identity, length, v, a)
        info = dict(key=key,version=VERSION,source=str(src),duration_us=length,video=media.video_format(v),
                    has_audio=bool(a),audio_index=a['index'] if a else None,
                    audio_streams=a.get('stream_count',1) if a else 0,step_us=step,scanned_frames=0,pages=[],cuts_us=[],
                    motion=[],sound_events=[],seams_us=[],used_proxy=parts[0][0]!=src)
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            for file, origin, size, video, sound in parts:
                frames, levels = measure(file,video,sound)
                frames = [(max(0,min(size-1,t)),s) for t,s in frames]
                levels = [(t,s) for t,s in levels if 0<=t<size]
                indices,reasons,cuts,motion,events = plan(frames,levels,size,step)
                info['scanned_frames'] += len(frames)
                if origin:
                    info['seams_us'].append(origin)
                info['cuts_us'].extend(origin+t for t in cuts)
                for name, windows in [('motion',motion),('sound_events',events)]:
                    info[name].extend([origin+l,origin+r,origin+t,s] for l,r,t,s in windows)
                start = len(info['pages'])
                render(file,video,indices,Path(tmp),start)
                for i in range(0,len(indices),PAGE):
                    name = 'page-%05d.jpg' % len(info['pages'])
                    if not (Path(tmp)/name).is_file():
                        raise ValueError('Missing contact sheet '+name)
                    info['pages'].append(dict(file=name, times_us=[origin+frames[n][0] for n in indices[i:i+PAGE]],
                                              reasons=reasons[i:i+PAGE]))
            if media.source_identity(src)!=identity:
                raise ValueError('Source changed during analysis')
            for page in info['pages']:
                os.replace(Path(tmp)/page['file'], folder/page['file'])
            write_json(report,info)
        return summary(report,info,False)


def summary(report,info,hit):
    return dict(source=info['source'],report=str(report),hit=hit,
                pages=len(info['pages']),frames=info['scanned_frames'],
                samples=sum(len(p['times_us']) for p in info['pages']),
                proxy=info['used_proxy'])


def batch(args):
    sources = args.paths[:]
    if args.inventory:
        sources += [x if isinstance(x,str) else x['path'] for x in read_json(args.inventory)]
    if not sources:
        raise ValueError('Supply source paths or a JSON inventory')
    dest = args.out.expanduser().resolve()
    def run_one(path):
        try:
            return scan(path,dest,managed=bool(args.project))
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as e:
            return dict(source=path,error=str(e))
    with ThreadPoolExecutor(3) as pool:
        rows = list(pool.map(run_one,sources))
    write_json(dest/'index.json',rows)
    errors = [r for r in rows if 'error' in r]
    print(json.dumps(dict(index=str(dest/'index.json'),sources=len(rows),failed=len(errors),
                          errors=errors[:3],**{k:sum(r.get(k,0) for r in rows) for k in ['hit','pages','frames','samples','proxy']})))
    return int(bool(errors))


def observations(report, note=None):
    report = report.resolve()
    return source_notes(read_json(report), note, report.parent)


def source_notes(info, note=None, folder=None):
    """Shared by the native reader and offline surveys. Never run a scan here."""
    key = key_for(media.source_identity(Path(info['source'])))
    if key != info['key']:
        raise ValueError('Source or analysis version changed. Refresh the inventory.')
    ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = ROOT / (key + '.json')
    limit = info['duration_us']
    def valid(t):
        return type(t) is int and 0 <= t < limit
    with (ROOT/(key+'.lock')).open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        notes = read_json(path) if path.exists() else []
        if 'audio_streams' not in info and (any(n.get('heard_us') for n in notes)
                or (isinstance(note,dict) and note.get('heard_us'))):
            _, _, stream = media.probe(Path(info['source']))
            info = dict(info, audio_index=stream['index'] if stream else None,
                        audio_streams=stream.get('stream_count',1) if stream else 0)
        index = info.get('audio_index')
        multi = info.get('audio_streams',0) > 1
        if note is not None:
            if not isinstance(note,dict) or not isinstance(note.get('text'),str) or not note['text'].strip():
                raise ValueError('Supply a concise text observation')
            unknown = set(note)-{'text','pages','frames_us','heard_us','model','audio_index'}
            if unknown:
                raise ValueError('Unexpected fields: '+str(unknown))
            note = dict(note)
            pages = note.pop('pages',[])
            frames = note.get('frames_us',[])
            heard = note.get('heard_us',[])
            if not all(isinstance(x,list) for x in (pages,frames,heard)):
                raise ValueError('Expected arrays')
            frames = frames.copy()
            for i in pages:
                if type(i) is not int or not 0 <= i < len(info['pages']):
                    raise ValueError('Invalid page')
                frames.extend(info['pages'][i]['times_us'])
            if not all(valid(t) for t in frames):
                raise ValueError('Frame outside source')
            if not all(isinstance(w,list) and len(w)==2 and valid(w[0]) and
                       type(w[1]) is int and w[0] < w[1] <= limit for w in heard):
                raise ValueError('Invalid heard range')
            if not frames and not heard:
                raise ValueError('No observed frames or audio')
            note['frames_us'] = sorted(set(frames))
            if heard:
                selected = note.get('audio_index', None if multi else index)
                if type(selected) is not int or selected != index:
                    raise ValueError('Supply the actual original audio_index for heard intervals')
                note['audio_index'] = selected
            else:
                note.pop('audio_index',None)
            note['heard_us'] = heard
            if note not in notes:
                notes.append(note)
                write_json(path,notes)
        saved_count = len(notes)
        unverified = sum(1 for n in notes if multi and n.get('heard_us') and 'audio_index' not in n)
        # Mixed notes can contain speech in the free text. Never relabel it as visual evidence.
        notes = [n for n in notes if not n.get('heard_us')
                 or n.get('audio_index', None if multi else index) == index]
        seen = {t for note in notes for t in note['frames_us']}
        pending = [i for i,p in enumerate(info['pages']) if not set(p['times_us']) <= seen]
        out = dict(source=info['source'],notes=notes,pending_pages=pending)
        if unverified:
            out['unverified_audio'] = unverified
        if folder is not None and note is None and pending:
            page = info['pages'][pending[0]]
            out['page'] = dict(file=str(folder/page['file']), times_us=page['times_us'])
        if note is not None:
            out = dict(saved=saved_count,pending_pages=pending)
        return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest='cmd',required=True)
    s = sub.add_parser('scan')
    s.add_argument('paths',nargs='*')
    s.add_argument('--inventory',type=Path)
    target = s.add_mutually_exclusive_group(required=True)
    target.add_argument('--out',type=Path)
    target.add_argument('--project')
    for name in ('next','note'):
        sub.add_parser(name).add_argument('report',type=Path)
    args = parser.parse_args()
    try:
        if args.cmd == 'scan':
            with storage.workspace(args.project, args.out) as args.out:
                sys.exit(batch(args))
        with storage.resume(args.report.parent.parent):
            result = observations(args.report, json.load(sys.stdin) if args.cmd == 'note' else None)
        print(json.dumps(result,ensure_ascii=False))
    except (OSError, ValueError, KeyError, TypeError) as e:
        sys.exit('survey: '+str(e))
