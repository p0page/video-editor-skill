"""Best-effort, local-only facts from completed join audits. No editorial labels."""
from contextlib import closing
from fractions import Fraction
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import time

ROOT = Path.home() / 'Library/Application Support/video-editor/audit-history'
MAX_AGE = 90 * 86400
MAX_BYTES = 64 * 1024**2
MAX_RUNS = 2000


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()[:24]


@lru_cache(maxsize=1)
def version():
    base = Path(__file__).resolve().parent
    h = hashlib.sha256()
    files = [base/name for name in ('joins.py', 'boundaries.py', 'review.py', 'media.py', 'placements.py', 'captions.py')]
    for path in files + sorted((base.parent/'adapters').glob('*.py')):
        h.update(path.read_bytes())
    return h.hexdigest()[:16]


def facts(plan, report):
    # Explicit projection. Never serialize the plan, report, free text or raw IDs.
    def placement(c):
        return [digest(c['source']), c['frame'], c['frames'], c['in_us'],
                str(Fraction(str(c.get('rate',1)))), c.get('gain_db',0),
                c.get('fade_in',0), c.get('fade_out',0)]

    edges = []
    for e in report['sound']:
        metrics = {k:e[k] for k in ('frame','side','source_us','rms_db','margin_us','fade_us',
                                    'spacing_frames','change_db','risks') if k in e}
        metrics['source'] = digest(e['source'])
        edges.append(metrics)

    checks = []
    for r in report['reviews']:
        check = dict(frame=r['frame'], kind=r['kind'], status=r['status'])
        if r['status'] == 'reviewed_sample':
            receipt = plan['decisions'][r['id']]['receipt']
            check['from_frame'] = receipt['preview']['from_frame']
            check['frames_us'] = [f for f in receipt['frames_us'] if type(f) is int and f >= 0]
            check['heard_us'] = [w for w in receipt.get('heard_us',[]) if isinstance(w,list)
                                 and len(w)==2 and all(type(v) is int for v in w) and 0 <= w[0] < w[1]]
        checks.append(check)
    return dict(schema=1, algorithm=version(), selected=report['summary']['checks'], fps=str(Fraction(str(plan['fps']))),
                settings=report['settings'], scope=report['summary']['scope'],
                picture=[placement(c) for c in plan['picture']],
                sound=[placement(c) for c in plan['sound']],
                edges=edges, checks=checks,
                sync=[[r['frame'],r['end'],r['reasons']] for r in report['sync']],
                streams={digest(k):[v.get('index'),v.get('count')] for k,v in report['audio_streams'].items()},
                mapping_gaps=len(report['mapping_gaps']), unmeasured=len(report['unmeasured']),
                declared_steps=sum(len(b['steps']) for b in plan.get('beats',[])),
                missing_steps=len(report['missing_steps']))


def _append(group, data, now):
    size = len(data)
    if size > MAX_BYTES:
        return
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = ROOT/'runs.sqlite3'
    if ROOT.is_symlink() or path.is_symlink():
        return
    if not path.exists():
        path.touch(mode=0o600, exist_ok=False)
    with closing(sqlite3.connect(path, timeout=0.025)) as db, db:
        db.execute('PRAGMA auto_vacuum=FULL')
        db.execute('BEGIN IMMEDIATE')
        db.execute('''CREATE TABLE IF NOT EXISTS runs (
            seq INTEGER PRIMARY KEY, recorded INTEGER, scope TEXT,
            fingerprint TEXT, bytes INTEGER, payload BLOB)''')
        db.execute('DELETE FROM runs WHERE recorded < ?', (now-MAX_AGE,))
        previous = db.execute('SELECT fingerprint FROM runs WHERE scope=? ORDER BY seq DESC LIMIT 1',
                              (group,)).fetchone()
        key = hashlib.sha256(data).hexdigest()
        if previous != (key,):
            db.execute('INSERT INTO runs(recorded,scope,fingerprint,bytes,payload) VALUES(?,?,?,?,?)',
                       (now,group,key,size,data))
            db.execute('''DELETE FROM runs WHERE seq IN (
                SELECT seq FROM (SELECT seq, row_number() OVER (ORDER BY seq DESC) n,
                    sum(bytes) OVER (ORDER BY seq DESC) total FROM runs)
                WHERE n > ? OR total > ?)''', (MAX_RUNS, MAX_BYTES))


def record(plan, report, out):
    if os.environ.get('VIDEO_EDITOR_AUDIT_HISTORY') == '0':
        return
    try:
        timeline = plan.get('snapshot',{}).get('timeline_id')
        backend = plan.get('snapshot',{}).get('backend','')
        group = digest(backend+':timeline:'+timeline if timeline else 'draft:'+str(out.resolve()))
        data = json.dumps(facts(plan,report), sort_keys=True, allow_nan=False,
                          separators=(',',':')).encode()
        _append(group, data, int(time.time()))
    except Exception:
        # An unavailable or incompatible history store must never block a cut.
        return
