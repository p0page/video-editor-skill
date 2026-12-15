"""Translate selected visible and audible ChatCut placements into a portable cut plan."""


def placement(item):
    if any(item.get(k) for k in ('reverse','reversed','speedCurve','timeRemap','muted','hidden')):
        raise ValueError('Resolve muted, hidden, reversed or variable-rate media first')
    rate = item.get('playbackRate',item.get('speed',1))
    return dict(source=item['assetId'],frame=item['startFrame'],frames=item['durationFrames'],
                in_us=item['sourceIn'],rate=rate,fade_in=item.get('fadeInDurationFrames',0),
                fade_out=item.get('fadeOutDurationFrames',0),gain_db=item.get('volume',{}).get('level',0))


def plan(fps, sources, visible, audible, beats=(), roles=None):
    sound = []
    for item in audible:
        row = placement(item)
        if roles and item.get('id') in roles:
            row['role'] = roles[item['id']]
        sound.append(row)
    return dict(fps=fps, sources=sources, picture=[placement(x) for x in visible],
                sound=sound, beats=list(beats))
