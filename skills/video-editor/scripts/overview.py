#!/usr/bin/env python3
"""Compact row sheets built from a survey. Keep exact row/column times in the manifest."""
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import tempfile
import media
import storage
from survey import SECOND, read_json, write_json, observations


def rows(index):
    for number, entry in enumerate(read_json(index)):
        if 'error' in entry:
            continue
        report = Path(entry['report'])
        info = read_json(report)
        tiles = [(t, str(report.parent / page['file']), pos)
                 for page in info['pages'] for pos,t in enumerate(page['times_us'])]
        # Each row spans up to 45 seconds. Keep time order even on action-heavy takes.
        length = info['duration_us']
        count = math.ceil(length / (45*SECOND))
        for i in range(count):
            targets = [length*(i+f)/count for f in (.1,.36,.64,.9)]
            chosen = [min(tiles, key=lambda x:abs(x[0]-t)) for t in targets]
            row = dict(index=number, key=info['key'], times_us=[x[0] for x in chosen])
            if info.get('video',{}).get('color_transfer') in media.HDR:
                row['review_color'] = 'bt709'
            yield row, chosen


def compose(cells, path, stripes=None):
    cmd = [media.media_tool('ffmpeg'),'-v','error','-nostdin','-filter_complex_threads','2']
    filters, layout = [], []
    for n,(_,file,pos) in enumerate(cells):
        cmd += ['-threads','1','-i',file]
        width,height = (256,160) if stripes else (192,120)
        vf = f'[{n}:v]crop=256:160:{258*(pos%4)}:{162*(pos//4)},scale={width}:{height},setsar=1'
        if stripes:
            vf += f',pad=iw:ih+6:0:0:color={stripes[n]}'
        filters.append(vf+f'[c{n}]')
        layout.append(f'{(width+2)*(n%4)}_{(height+(10 if stripes else 4))*(n//4)}')
    labels = ''.join(f'[c{n}]' for n in range(len(cells)))
    filters.append(labels+'xstack=inputs='+str(len(cells))+':fill=black:layout='+'|'.join(layout))
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        out = Path(tmp)/'out.jpg'
        media.run(cmd+['-filter_complex',';'.join(filters),'-frames:v','1','-q:v','4',str(out)])
        os.replace(out,path)


def main(index):
    data = list(rows(index))
    result = []
    for i in range(0,len(data),8):
        chunk = data[i:i+8]
        entries = [item for item,_ in chunk]
        name = hashlib.sha256(json.dumps(entries).encode()).hexdigest()[:24]
        out = index.parent / ('overview-'+name+'.jpg')
        if not out.is_file():
            compose([tile for _,tiles in chunk for tile in tiles],out)
        result.append(dict(file=str(out),rows=entries))
    write_json(index.parent/'overview.json',result)
    print(json.dumps(dict(sheets=len(result),rows=len(data),manifest=str(index.parent/'overview.json'))))


def status(index):
    sources = read_json(index)
    sheets = read_json(index.parent/'overview.json')
    states = {}
    pending = []
    for i,page in enumerate(sheets):
        for j, row in enumerate(page['rows']):
            n = row['index']
            report = Path(sources[n]['report'])
            if row['key'] != report.parent.name:
                raise ValueError('Index changed. Regenerate overview.')
            if n not in states:
                states[n] = observations(report)
            seen = {t for note in states[n]['notes'] for t in note['frames_us']}
            if not set(row['times_us']) <= seen:
                pending.append([i,j])
    failed = [i for i,entry in enumerate(sources) if 'error' in entry]
    print(json.dumps(dict(sources=len(sources),failed=failed, pending_sheet_rows=pending,
                          notes=sum(len(st['notes']) for st in states.values()),
                          audio_sources=sum(any(n['heard_us'] for n in st['notes']) for st in states.values()))))


def search(index, phrase):
    # Return the evidence bounds, never label the full interval continuously observed.
    for i, source in enumerate(read_json(index)):
        if 'error' in source:
            continue
        state = observations(Path(source['report']))
        for note in state['notes']:
            if phrase.casefold() in note['text'].casefold():
                times = note['frames_us']
                print(json.dumps(dict(index=i,source=state['source'],text=note['text'],
                                      sample_bounds_us=[times[0],times[-1]] if times else [],
                                      heard_us=note['heard_us']),ensure_ascii=False))


def record(index, offset, texts):
    sources = read_json(index)
    pages = read_json(index.parent/'overview.json')
    entries = [row for page in pages[offset:] for row in page['rows']]
    if not isinstance(texts,list) or not texts or len(texts)>len(entries) or offset<0:
        raise ValueError('Supply observations in row order from the selected sheet')
    for row, text in zip(entries,texts):
        report = Path(sources[row['index']]['report'])
        if report.parent.name != row['key']:
            raise ValueError('Index changed. Regenerate overview.')
        if text:
            observations(report,dict(text=text,frames_us=row['times_us'][:]))
    print(json.dumps(dict(recorded_rows=sum(bool(t) for t in texts))))


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('index',type=Path)
    parser.add_argument('--record',type=int,help='First zero-based sheet. Read JSON text array, one note per viewed row, null to skip.')
    parser.add_argument('--status',action='store_true')
    parser.add_argument('--find',help='Literal search in source observations')
    args = parser.parse_args()
    with storage.resume(args.index.parent):
        if args.find:
            search(args.index,args.find)
        elif args.status:
            status(args.index)
        elif args.record is None:
            main(args.index.resolve(strict=True))
        else:
            record(args.index,args.record,json.load(sys.stdin))
