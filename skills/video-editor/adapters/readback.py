"""Dispatch one immutable timeline read. Never infer another editor on failure."""
import hashlib
from pathlib import Path


def load(timeline, plan, checks, caption_revision=None):
    path = Path(timeline)
    if path.suffix.lower() == '.fcpxmld':
        path = path/'Info.fcpxml'
    xml = path.suffix.lower() == '.fcpxml'
    backend = 'fcp' if xml else 'chatcut'
    if plan.get('backend', backend) != backend:
        raise ValueError('Snapshot belongs to another backend')
    if xml:
        from fcp_plan import readback
    else:
        if 'fps' not in plan or 'sources' not in plan:
            raise ValueError('ChatCut readback needs a plan with fps and sources')
        from chatcut_plan import readback
    before = hashlib.sha256(path.read_bytes()).digest()
    fresh = readback(path, plan, checks, caption_revision)
    if hashlib.sha256(path.read_bytes()).digest() != before:
        raise ValueError('Timeline changed during readback. Refresh before review.')
    snap = fresh['snapshot']
    if plan.get('timeline_id', snap['timeline_id']) != snap['timeline_id']:
        raise ValueError('Snapshot belongs to another timeline')
    if plan.get('work_id'):
        snap['work_id'] = plan['work_id']
    return fresh


if __name__ == '__main__':
    import argparse
    import json
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
    from survey import read_json
    parser = argparse.ArgumentParser(description='Inspect a snapshot without opening an editor')
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('--plan', type=Path, help='ChatCut inventory or optional FCP bindings')
    parser.add_argument('--check-media',action='store_true',help='Probe trusted local FCP originals and compare asset formats')
    args = parser.parse_args()
    plan = read_json(args.plan) if args.plan else {}
    view = load(args.snapshot, plan, {'picture','sync','captions'})
    if args.check_media:
        if view['snapshot']['backend'] != 'fcp':
            parser.error('--check-media requires FCPXML or FCPXMLD')
        from fcp_plan import check_media
        view['media_issues'] = check_media(view)
    print(json.dumps(view, ensure_ascii=False, allow_nan=False))
