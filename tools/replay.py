#!/usr/bin/env python3
"""Explicit development-only replay of a supplied private fixture."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/video-editor/scripts'))
import boundaries
import joins
from survey import read_json, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--snapshot', type=Path)
    parser.add_argument('--tuning', type=Path, required=True)
    args = parser.parse_args()
    config = boundaries.settings(read_json(args.tuning))
    result = joins._analyze(joins.load_plan(args.plan, args.snapshot), args.out, False, config)
    write_json(args.out/'replay.json', result)
    print(json.dumps(result['summary']))


if __name__ == '__main__':
    main()
