"""Compare observed facts against one optional baseline. Never infer authorship or edit a project."""
import argparse
from collections import Counter
from difflib import SequenceMatcher
import json
from pathlib import Path
import sys

import storage
from survey import read_json, write_json
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'adapters'))
import readback


def summarize(view):
    snap = view['snapshot']
    rows = []
    for item in snap['layers']:
        # XML node paths, lane numbers and runtime handles can change on a plain undo.
        row = {k:item[k] for k in ('source','group','state','connected','in_us','rate','gain_db',
               'audio','video','audio_role','volume','volume_keys','text','components',
               'fade_in','fade_out','linked','sampling','spatial_conform','color_conform','hdr_tools') if k in item}
        if snap['backend'] == 'chatcut':
            row.update(id=item['id'],track=item.get('track'))
        row.update(frame=item['frame'], frames=item['end']-item['frame'])
        if 'audio_frame' in item:
            row.update(audio_offset=item['audio_frame']-item['frame'],
                       audio_frames=item['audio_end']-item['audio_frame'])
        rows.append(row)
    return dict(backend=snap['backend'], timeline_id=snap['timeline_id'], fps=str(view['fps']),
                duration=snap['duration'], layers=rows, gaps=snap.get('gaps',[]))


def compare(before, after):
    if any(before[k] != after[k] for k in ('backend','timeline_id','fps')):
        raise ValueError('Target or frame rate changed. Inspect independently.')
    def key(c):
        return (c['group'],c.get('id') or c.get('source'),c.get('connected'))
    a,b = before['layers'], after['layers']
    old,new = list(map(key,a)),list(map(key,b))
    counts = Counter(old) | Counter(new)
    changes = []
    for op,i,j,k,l in SequenceMatcher(None,old,new,autojunk=False).get_opcodes():
        if op != 'equal':
            changes.append(dict(check='structure',before=[i,j],after=[k,l]))
            continue
        for x,y in zip(range(i,j),range(k,l)):
            fields = sorted(f for f in a[x].keys() | b[y].keys()
                            if f!='frame' and a[x].get(f)!=b[y].get(f))
            shift = b[y]['frame']-a[x]['frame']
            if not fields and not shift:
                continue
            ambiguous = counts[new[y]] > 1 or new[y][1] is None
            if (not ambiguous and not fields and changes and 'check' not in changes[-1]
                    and changes[-1].get('frame_shift')==shift and changes[-1]['after'][1]==y):
                changes[-1]['after'][1] += 1
                changes[-1]['before'][1] += 1
                continue
            row = dict(before=[x,x+1], after=[y,y+1])
            if fields:
                row.update(fields=fields, frame=b[y]['frame'])
            else:
                row['frame_shift'] = shift
            if ambiguous:
                row['check'] = 'ambiguous_match'
            changes.append(row)
    return dict(duration_frames=[before['duration'],after['duration']],changes=changes,
                mapping_gaps=[before['gaps'],after['gaps']])


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('action',choices=('save','compare'))
    cli.add_argument('snapshot',type=Path)
    cli.add_argument('--project',required=True)
    cli.add_argument('--plan',type=Path)
    args = cli.parse_args()
    try:
        plan = read_json(args.plan) if args.plan else {}
        current = summarize(readback.load(args.snapshot,plan,{'picture','sync'}))
        with storage.workspace(args.project) as folder:
            baseline = folder/'baseline.json'
            if baseline.is_symlink():
                raise ValueError('Unexpected baseline link')
            previous = read_json(baseline) if baseline.exists() else None
            if args.action == 'save':
                if previous and any(previous[k] != current[k] for k in ('backend','timeline_id')):
                    raise ValueError('Use a separate project ID for a different timeline')
                write_json(baseline,current)
                print(json.dumps(dict(saved=True,bytes=baseline.stat().st_size)))
            elif previous:
                print(json.dumps(compare(previous,current),ensure_ascii=False))
            else:
                sys.exit('No baseline for this project')
    except (OSError,ValueError,KeyError) as error:
        sys.exit('changes: '+str(error))
