#!/usr/bin/env python3
"""Check a proposed edit or fresh timeline snapshot without modifying the project."""
import argparse
from collections import Counter
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path

import audit_log
import boundaries
import captions
import media
import overview
import review
from survey import SECOND, key_for, read_json, write_json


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


def continuous(items, *, mapping_only=False):
    # A blade edit with no discontinuity does not break an action or a word.
    runs = []
    for c in items:
        prev = runs[-1] if runs else None
        if (prev and prev['source'] == c['source'] and prev['end'] == c['frame']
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


def story(beats, tracks):
    """Find the actual timeline occurrences, in order, within the intended scene."""
    missing = []
    for beat in beats:
        begin, stop = beat['within']
        if type(begin) != int or type(stop) != int or not 0 <= begin < stop or len(beat['steps']) < 2:
            raise ValueError('A beat needs a timeline window and at least two steps')
        cursor = begin
        for i,(kind,source,a,b) in enumerate(beat['steps']):
            if type(a) != int or type(b) != int or not 0 <= a < b:
                raise ValueError('Invalid action interval')
            options = []
            for c in tracks[kind]:
                if c['source'] != source or c['in_us'] > a or c['end_us'] < b:
                    continue
                start = c['frame'] + round((a-c['in_us'])/c['step'])
                end = c['frame'] + round((b-c['in_us'])/c['step'])
                if cursor <= start and end <= stop:
                    options.append(start)
            if options:
                cursor = min(options)
            else:
                missing.append(dict(name=beat['name'], step=i, kind=kind, source=source,
                                    required_us=[a,b], within=[begin,stop]))
    return missing


def picture_checks(items):
    checks = []
    last = {}
    for i,c in enumerate(items):
        left = items[i-1] if i else None
        earlier = last.get(c['source'])
        last[c['source']] = c
        if not left and not c['in_us']:
            continue
        at = c['in_us']
        row = dict(frame=c['frame'], source=c['source'], in_us=at, end_us=c['end_us'])
        if left:
            row.update(previous=left['source'], previous_in_us=left['in_us'], previous_out_us=left['end_us'],
                       spacing_frames=c['frame']-left['end'])
        if earlier and at > earlier['end_us']+1:
            row.update(omitted_us=[earlier['end_us'], at], prior_in_us=earlier['in_us'])
            row['kind'] = 'jump' if earlier is left else 'return'
        elif earlier and earlier is left:
            row['kind'] = 'continuous' if abs(earlier['end_us']-at)<=1 else 'repeat'
        else:
            row['kind'] = 'change' if left else 'opening'
        if c.get('review_context'):
            row['review_context'] = True
        checks.append(row)
    return checks


def make_sheets(checks, sources, out):
    """Two rows per omission. Outer cells are retained, six inner cells discarded."""
    tiles = {}
    def sample(source, a, b, fraction):
        if source not in tiles:
            ref = sources[source].get('report')
            tiles[source] = []
            if ref:
                path = Path(ref)
                info = read_json(path)
                original = Path(sources[source]['path']).resolve(strict=True)
                if info['key'] != key_for(media.source_identity(original)):
                    raise ValueError('Stale or mismatched source survey')
                tiles[source] = [(t, str(path.parent/page['file']), n)
                                 for page in info['pages'] for n,t in enumerate(page['times_us'])]
        candidates = [tile for tile in tiles[source] if a <= tile[0] < b]
        return min(candidates, key=lambda x:abs(x[0]-(a+(b-a)*fraction)), default=None)

    # Show retained context in actual order even across different camera files.
    retained = []
    for row in checks:
        if 'previous' not in row:
            continue
        a,b = row['previous_in_us'],row['previous_out_us']
        c,d = row['in_us'],row['end_us']
        cells = [sample(row['previous'],max(a,b-2*SECOND),b,f) for f in (0,1)]
        cells += [sample(row['source'],c,min(d,c+2*SECOND),f) for f in (0,1)]
        if None in cells or cells[0]==cells[1] or cells[2]==cells[3]:
            row['inspect_join'] = True
        if None not in cells:
            retained.append((row,cells))
    pack(retained,8,'joins',out)

    groups = []
    for row in checks:
        if 'omitted_us' not in row:
            continue
        a,b = row['omitted_us']
        source = row['source']
        cells = [sample(source,row['prior_in_us'],a,1)]
        cells += [sample(source,a,b,(i+.5)/6) for i in range(6)]
        cells += [sample(source,b,row['end_us'],0)]
        if None in cells:
            row['inspect_source'] = True
            continue
        if len(set(x[0] for x in cells[1:-1])) < 3 or b-a > 18*SECOND:
            row['inspect_source'] = True
        row['sample_us'] = [x[0] for x in cells]
        groups.append((row,cells))
    pack(groups,4,'gaps',out)


def pack(groups, size, prefix, out):
    stripes = (['0x24ccac'] + ['0xf79c47']*6 + ['0x24ccac'] if prefix == 'gaps'
               else ['0x24ccac']*2 + ['0x68a9ff']*2)
    for n in range(0,len(groups),size):
        group = groups[n:n+size]
        cells = [cell for _,batch in group for cell in batch]
        key = hashlib.sha256(json.dumps([stripes,cells]).encode()).hexdigest()[:24]
        file = out/(prefix+'-'+key+'.jpg')
        if not file.exists():
            overview.compose(cells,file,stripes*len(group))
        for i,(row,_) in enumerate(group):
            if prefix == 'gaps':
                row.update(sheet=str(file), row_pair=i)
            else:
                row.update(join_sheet=str(file), join_row=i, join_samples_us=[x[0] for x in group[i][1]])


def sound_checks(items, sources, cache, config):
    edges, unavailable, data, streams = [], {}, {}, {}
    for c in items:
        source = c['source']
        if source not in data:
            meta = sources[source]
            samples = []
            if meta.get('path'):
                try:
                    streams[source] = {}
                    samples = boundaries.levels(meta['path'], cache, meta.get('audio_index'),
                                                stream_info=streams[source])
                except (OSError,ValueError) as error:
                    unavailable[source] = str(error)
            else:
                unavailable[source] = 'No audio path'
            data[source] = boundaries.Evidence(meta.get('rows',[]), samples, config)
        for incoming, key in [(True,'fade_in'),(False,'fade_out')]:
            e = data[source].edge(c,incoming,round(c.get(key,0)*c['step']))
            e.update(source=source,frame=c['frame'] if incoming else c['end'],role=c.get('role','unknown'))
            if e['rms_db'] is not None:
                e['rms_db'] = round(e['rms_db']+c.get('gain_db',0),1)
            edges.append(e)
    for left,right in zip(edges[1::2],edges[2::2]):
        spacing = right['frame']-left['frame']
        if spacing:
            right['spacing_frames'] = spacing
            right['risks'].append('overlap' if spacing < 0 else 'gap')
        elif left['rms_db'] is not None and right['rms_db'] is not None:
            delta = round(right['rms_db']-left['rms_db'],1)
            if abs(delta) >= config['level_jump_db']:
                right['change_db'] = delta
                right['risks'].append('level_jump')
    return edges, unavailable, [s for s,d in data.items() if not d.words], streams


def crosses_exchange(row, beats):
    """A removal can split a protected interaction without deleting either anchor."""
    a, b = row['omitted_us']
    for beat in beats:
        start, end = beat['within']
        if not start < row['frame'] < end:
            continue
        steps = [(l,r) for _,src,l,r in beat['steps'] if src == row['source']]
        if steps and min(l for l,_ in steps) < b and max(r for _,r in steps) > a:
            return True
    return False


def review_windows(picture, audio, missing, sources, priority):
    """Source ranges for the native reader. Never open or register the media here."""
    requests = []
    rank = {f:i for i,f in enumerate(priority)}

    def add(frame, source, start, end, reason):
        start = max(0, start)
        end = min(end, sources.get(source, {}).get('duration_us', end))
        if end > start:
            requests.append(dict(frame=frame, source=source, start_us=start, end_us=end, reason=reason))

    for step in missing:
        a, b = step['required_us']
        add(None, step['source'], a-SECOND, b+SECOND, 'missing_step')
    for row in picture:
        f = row['frame']
        if f not in rank:
            continue
        if row.get('context_risk') and 'omitted_us' in row:
            a,b = row['omitted_us']
            add(f, row['source'], a-SECOND, b+SECOND, 'trace_action')
        elif row.get('context_risk'):
            if 'previous' in row:
                t = row['previous_out_us']
                add(f, row['previous'], t-2*SECOND, t+SECOND, 'outgoing')
            t = row['in_us']
            add(f, row['source'], t-SECOND, t+2*SECOND, 'incoming')
    for edge in audio:
        if edge['frame'] in rank and edge['risks']:
            t = edge['source_us']
            add(edge['frame'], edge['source'], t-2*SECOND, t+2*SECOND, 'sound_'+edge['side'])
    return sorted(requests, key=lambda r: rank.get(r['frame'], -1))


def sync_checks(tracks):
    """Compare the actual lanes before continuous() coalesces edit boundaries."""
    def evidence(c):
        return [c['source'], c['frame'], c['frames'], c['in_us'], str(c['step'])]

    events = {}
    for lane, clips in tracks.items():
        for i, c in enumerate(clips):
            events.setdefault(c['frame'], []).append((lane, i, c))
            events.setdefault(c['end'], []).append((lane, i, None))
    active = {k:{} for k in tracks}
    cuts = sorted(events)
    silent = None
    for f, end in zip(cuts, cuts[1:]):
        for lane, i, c in events[f]:
            if c is None:
                del active[lane][i]
            else:
                active[lane][i] = c
        v, a = (list(active[k].values()) for k in ('picture','sound'))
        # A contiguous montage needs one coverage decision. Keep every shot in its fingerprint.
        if len(v) == 1 and not a:
            if silent is None:
                silent = dict(frame=f, reasons=['coverage'], picture=[], sound=[])
            silent['end'] = end
            silent['picture'].append(evidence(v[0]))
            continue
        if silent is not None:
            yield silent
            silent = None
        if not v and not a:
            continue
        reasons = []
        if len(v) != 1 or len(a) != 1:
            reasons.append('coverage')
        else:
            x, y = v[0], a[0]
            if x['source'] != y['source']:
                reasons.append('source')
            if x['step'] != y['step']:
                reasons.append('rate')
            # Compare at the shared frame, allowing independent microsecond rounding.
            def at(c):
                return c['in_us'] + (f-c['frame'])*c['step']
            if abs(at(x)-at(y)) > 1:
                reasons.append('offset')
            if 'linked_audio' in x and y['item_id'] not in x['linked_audio']:
                reasons.append('unlinked')
        if reasons:
            yield dict(frame=f, end=end, reasons=reasons, picture=list(map(evidence,v)),
                       sound=list(map(evidence,a)))
    if silent is not None:
        yield silent


def audit(plan, out, sheets=False):
    result = _analyze(plan, out, sheets, boundaries.settings())
    audit_log.record(plan, result, out)
    return result


def _analyze(plan, out, sheets, config):
    out.mkdir(parents=True, exist_ok=True, mode=0o700)
    fps = Fraction(str(plan['fps']))
    sources = plan['sources']
    tracks = {k:normalize(plan[k],fps) for k in ('picture','sound')}
    if not (any(tracks.values()) or plan.get('snapshot',{}).get('gaps')
            or (plan.get('snapshot') and plan.get('additional_sound') and plan.get('captions'))):
        raise ValueError('Empty edit or no enabled audio/video placements')
    for track in tracks.values():
        for clip in track:
            if clip['source'] not in sources:
                raise ValueError('Unknown source '+clip['source'])
            length = sources[clip['source']].get('duration_us')
            if length is not None and (type(length) is not int or clip['end_us'] > length+1):
                raise ValueError('Placement exceeds source duration: '+clip['source'])
    picture = picture_checks(tracks['picture'])
    runs = {kind:continuous(items, mapping_only=True) for kind,items in tracks.items()}
    audio, unavailable, unknown, streams = sound_checks(continuous(tracks['sound']),sources,out,config)
    missing = story(plan.get('beats',[]),runs)
    risks = Counter(code for edge in audio for code in edge['risks'])
    priority = {'inside_word':5,'fade_on_word':4,'tight_word':3,'unknown_dialogue':3,'segment_overlap':3,
                'active_edge':2,'level_jump':1}
    queue = {}
    for edge in audio:
        if edge['risks']:
            f = edge['frame']
            score = max(priority.get(code,1) for code in edge['risks'])
            if edge['role'] == 'dialogue' and score >= 3:
                score += 5
            elif edge['role'] == 'ambient':
                score -= 2
            queue[f] = max(queue.get(f,-2),score)
    # Keep all gaps available for inspection. Routine ellipses need no written waiver.
    for row in picture:
        gap = 'omitted_us' in row
        if (row.get('review_context') or row['kind'] == 'repeat' or row.get('spacing_frames') or
                (gap and crosses_exchange(row, plan.get('beats', [])))):
            row['context_risk'] = True
            queue[row['frame']] = max(6, queue.get(row['frame'], 0))
    sync = list(sync_checks(tracks))
    for row in sync:
        queue[row['frame']] = 12
    order = sorted(queue,key=lambda f:(-queue[f], f))
    windows = review_windows(picture, audio, missing, sources, order)
    for row in sync:
        for lane in ('picture','sound'):
            for source, frame, _, origin, step in row[lane]:
                at = origin + round((max(frame,row['frame'])-frame)*Fraction(step))
                stop = min(at+2*SECOND, sources[source].get('duration_us',at+2*SECOND))
                windows.append(dict(frame=max(frame,row['frame']),source=source,
                                    start_us=max(0,at-2*SECOND),end_us=stop,reason='sync_'+lane))
    reviews = []
    fingerprints = {}
    snapshot = plan.get('snapshot', {})
    for source, meta in sources.items():
        if meta.get('path'):
            try:
                fingerprints[source] = key_for(media.source_identity(Path(meta['path']).resolve(strict=True)))
            except OSError:
                fingerprints[source] = 'unavailable'

    def require(kind, evidence, frame, end=None):
        reviews.append(review.assess(plan, fingerprints, kind, evidence, frame, end))
    for row in picture:
        if row.get('context_risk'):
            require('omission' if 'omitted_us' in row else 'context',row,row['frame'])
    for row in sync:
        require('sync',row,row['frame'],row['end'])
    if sheets:
        make_sheets(picture,sources,out)
    for i,edge in enumerate(audio):
        if set(edge['risks']) & {'inside_word','fade_on_word','tight_word','unknown_dialogue','segment_overlap','gap','overlap'}:
            # Include the opposite side so replacing a neighbor invalidates approval.
            pair = audio[i:i+2] if i%2 else audio[max(0,i-1):i+1]
            kind = 'spacing' if set(edge['risks']) & {'gap','overlap'} else 'speech'
            require(kind,[edge['side'],pair],edge['frame'])
    pending = [r for r in reviews if r['status'] in ('pending','needs_preview')]
    gaps = list(snapshot.get('gaps', []))
    for source in sorted({c['source'] for c in tracks['sound']}):
        meta = sources[source]
        info = streams.get(source, {})
        if (info.get('count',meta.get('audio_streams',1)) > 1 and
                (type(meta.get('playback_audio_index')) is not int or
                 meta['playback_audio_index'] != info.get('index',meta.get('audio_index')))):
            spans = [[c['frame'],c['end']] for c in tracks['sound'] if c['source']==source]
            gaps.append(dict(source=source, reason='editor_audio_stream_unverified', intervals=spans))
    summary = dict(scope='snapshot' if snapshot else 'draft',
                   story='declared_steps' if plan.get('beats') else 'not_assessed',
                   mapping_gaps=len(gaps), reviewed_samples=sum(r['status']=='reviewed_sample' for r in reviews),
                   sync_risks=len(sync), picture_clips=len(tracks['picture']), omissions=sum('omitted_us' in p for p in picture),
                   audio_edges=len(audio), flags=dict(risks), unmeasured_sources=len(unavailable),
                   no_words=len(unknown), beats=len(plan.get('beats',[])), missing_steps=len(missing),
                   review_frames=len(order),pending=len(pending))
    length = snapshot['duration'] if snapshot else max(c['end'] for lane in tracks.values() for c in lane)
    radius = round(2*fps)
    previews = [dict(frame=f, from_frame=max(0,f-radius), to_frame=min(length,f+radius),
                     ids=[r['id'] for r in pending if r['frame']==f]) for f in order]
    result = dict(summary=summary, settings=config, audio_streams=streams, mapping_gaps=gaps,
                tracks=snapshot.get('tracks',[]), layers=snapshot.get('layers',[]),
                reviews=reviews, preview_windows=previews,
                sync=sync,pending=pending,missing_steps=missing,review_frames=order,
                native_windows=windows,picture=picture,
                sound=audio,unmeasured=unavailable,no_words=unknown)
    if plan.get('captions') or plan.get('caption_gaps'):
        sound = tracks['sound'] + normalize(plan.get('additional_sound', []), fps)
        rows = {k:v.get('rows', []) for k,v in sources.items()}
        rows.update(plan.get('caption_rows', {}))
        report = captions.audit(plan.get('captions', []), sound, rows, fps, length,
                                threshold_us=plan.get('caption_threshold_us', 500_000))
        report['gaps'] = plan.get('caption_gaps', [])
        report['summary']['gaps'] = len(report['gaps'])
        summary['captions'] = report['summary']
        result['captions'] = report
    return result


def load_plan(path, timeline=None):
    plan = read_json(path)
    if timeline:
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'adapters'))
        from chatcut_plan import snapshot
        from chatcut_captions import attach
        state = read_json(timeline)
        fresh = snapshot(plan['fps'], plan['sources'], state,
                         beats=plan.get('beats',[]), roles=plan.get('roles'),
                         review_ids=plan.get('review_ids',[]))
        attach(fresh, state, timeline, plan.get('caption_snapshot'))
        if 'caption_threshold_us' in plan:
            fresh['caption_threshold_us'] = plan['caption_threshold_us']
        fresh['decisions'] = plan.get('decisions',{})
        plan = fresh
    return plan


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan', type=Path)
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--snapshot',type=Path,help='Full ChatCut timeline JSON for a fresh readback')
    parser.add_argument('--sheets',action='store_true')
    parser.add_argument('--check',action='store_true',help='Also fail for pending sync, context or speech risks, unmeasured sound or caption mapping gaps')
    args = parser.parse_args()
    plan = load_plan(args.plan,args.snapshot)
    result = audit(plan,args.out,args.sheets)
    write_json(args.out/'joins.json',result)
    print(json.dumps(result['summary']))
    if result['missing_steps']:
        raise SystemExit(2)
    if args.check and (result['pending'] or result['mapping_gaps'] or result['unmeasured'] or
                       result.get('captions', {}).get('gaps') or
                       'unmeasured_edge' in result['summary']['flags']):
        raise SystemExit(3)
