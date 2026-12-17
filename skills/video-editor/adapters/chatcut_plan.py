"""Translate a complete ChatCut snapshot or a proposed edit into a portable plan."""


def placement(item):
    if any(item.get(k) for k in ('reverse','reversed','speedCurve','timeRemap','muted','hidden')):
        raise ValueError('Resolve muted, hidden, reversed or variable-rate media first')
    rate = item.get('playbackRate',item.get('speed',1))
    return dict(source=item['assetId'],frame=item['startFrame'],frames=item['durationFrames'],
                in_us=item['sourceIn'],rate=rate,fade_in=item.get('fadeInDurationFrames',0),
                fade_out=item.get('fadeOutDurationFrames',0),gain_db=item.get('volume',{}).get('level',0))


def plan(fps, sources, visible, audible, beats=(), roles=None, review_ids=(), *, relations=None):
    links = {}
    for group in relations or ():
        if group['kind'] == 'media-link':
            for member in group['itemIds']:
                links.setdefault(member,set()).update(group['itemIds'])
    sound = []
    for item in audible:
        row = placement(item)
        if item.get('trackId') is not None:
            row['track'] = item['trackId']
        if relations is not None:
            row['item_id'] = item['id']
        if roles and item.get('id') in roles:
            row['role'] = roles[item['id']]
        sound.append(row)
    picture = []
    for item in visible:
        row = placement(item)
        if relations is not None:
            row['item_id'] = item['id']
            row['linked_audio'] = sorted(links.get(item['id'],set()) - {item['id']})
        if item.get('id') in review_ids:
            row['review_context'] = True
        picture.append(row)
    return dict(fps=fps, sources=sources, picture=picture, check_sync=True,
                sound=sound, beats=list(beats))


def snapshot(fps, sources, timeline, *, beats=(), roles=None, review_ids=()):
    """Ingest an unfiltered ChatCut timeline. Preserve other layers as mix evidence."""
    import hashlib
    import json

    def digest(data):
        return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:24]

    if not isinstance(timeline['audioItems'], list) or not isinstance(timeline['videoItems'], list):
        raise ValueError('Expected complete videoItems and audioItems')
    tracks = {t['id']: t for t in timeline['tracks']}
    relations = timeline['relations']
    if not isinstance(relations,list) or not timeline.get('id'):
        raise ValueError('Expected timeline ID and full relations')
    videos = {v['assetId'] for v in timeline['videoItems'] if v.get('assetId')}
    linked = {i for r in relations if r['kind'] == 'media-link' for i in r['itemIds']}
    # The source inventory describes original videos, including off-screen takes.
    videos.update(k for k, v in sources.items() if v.get('kind', 'video') == 'video')
    visible, sound, layers, gaps, additional = [], [], [], [], []
    inventory = dict(sources)
    for group, items in timeline.items():
        if not group.endswith('Items') or not isinstance(items, list):
            continue
        for item in items:
            track = tracks.get(item.get('trackId'))
            lane = group in ('videoItems', 'audioItems')
            audio = group == 'audioItems'
            start = item.get('startFrame', 0)
            end = start + item.get('durationFrames', timeline['durationFrames'])
            asset = item.get('assetId')
            row = dict(group=group, id=item.get('id'), track=item.get('trackId'),
                       source=asset, frame=start, end=end, version=digest([item,track]))
            layers.append(row)
            if not lane:
                row['state'] = 'composite'
                continue
            def unknown(reason):
                row['state'] = 'unknown'
                gaps.append(dict(item=row['id'], frame=start, end=end, reason=reason))
            if track is None or not asset:
                unknown('missing_track_or_asset')
                continue
            if any(obj.get('disabled') or obj.get('enabled') is False or
                   obj.get('muted' if audio else 'hidden') for obj in (item, track)):
                row['state'] = 'disabled'
                continue
            if asset not in sources:
                unknown('missing_asset_metadata')
                inventory[asset] = {}
            row.update(in_us=item.get('sourceIn'),rate=item.get('playbackRate',item.get('speed',1)))
            if audio:
                row.update(volume=item.get('volume', {}), fade_in=item.get('fadeInDurationFrames',0),
                           fade_out=item.get('fadeOutDurationFrames',0), linked=item['id'] in linked)
            try:
                mapped = placement(item)
            except (ValueError, KeyError, TypeError):
                unknown('unsupported_mapping')
                continue
            if audio and asset not in videos and item['id'] not in linked and sources.get(asset, {}).get('kind') == 'audio':
                row['state'] = 'additional_audio'
                if roles and item['id'] in roles:
                    mapped['role'] = roles[item['id']]
                additional.append(dict(mapped, item_id=item['id'], track=item['trackId']))
                continue
            if row.get('state') != 'unknown':
                row['state'] = 'sound' if audio else 'picture'
            (sound if audio else visible).append(item)
    result = plan(fps, inventory, visible, sound, beats, roles, review_ids, relations=relations)
    result['additional_sound'] = additional
    result['snapshot'] = dict(backend='chatcut', timeline_id=timeline['id'], duration=timeline['durationFrames'],
                              tracks=list(tracks.values()), layers=layers, gaps=gaps)
    return result


def readback(timeline, plan, checks, caption_revision):
    from survey import read_json
    import chatcut_captions, chatcut_transcripts
    from placements import dialogue
    state = read_json(timeline)
    fresh = snapshot(plan['fps'], plan['sources'], state,
                     beats=plan.get('beats',[]), roles=plan.get('roles'),
                     review_ids=plan.get('review_ids',[]))
    connected = set(plan.get('connected_ids', []))
    if connected - {c['item_id'] for c in fresh['picture']}:
        raise ValueError('Refresh connected_ids from the current picture items')
    for c in fresh['picture']:
        if c['item_id'] in connected:
            c['connected'] = True
            c['track'] = c['item_id']
    root = chatcut_transcripts.bundle(timeline, state)
    if 'captions' in checks:
        chatcut_captions.attach(fresh, state, root, plan.get('caption_snapshot'), caption_revision)
    wanted = dialogue(fresh['sound'], fresh['additional_sound']) if 'speech' in checks else []
    if fresh.get('captions'):
        wanted = wanted + [c for c in fresh['sound'] + fresh['additional_sound']
                           if c.get('role') != 'ambient']
    if wanted:
        chatcut_transcripts.attach(fresh, root, {c['source'] for c in wanted})
    return fresh
