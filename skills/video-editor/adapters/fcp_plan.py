"""Map an FCP project to read-only evidence. Never rebuild a project from this view."""
from fractions import Fraction
from hashlib import sha256
from math import ceil, floor
from pathlib import Path
from urllib.parse import urlsplit, unquote
import xml.etree.ElementTree as ET


def seconds(value):
    if not value or not value.endswith('s'):
        raise ValueError('Expected rational FCP time in seconds')
    return Fraction(value[:-1])


def us(value):
    return round(value * 1_000_000)


def digest(data):
    return sha256(data).hexdigest()[:24]


def original(asset):
    rep = asset.find("media-rep[@kind='original-media']")
    uri = urlsplit(rep.get('src', '') if rep is not None else asset.get('src', ''))
    if uri.scheme == 'file' and uri.netloc in ('', 'localhost') and uri.path.startswith('/'):
        return unquote(uri.path)


def video_format(fmt):
    if fmt is None:
        return {}
    result = {k:fmt.get(k) for k in ('width','height','colorSpace','frameDuration') if fmt.get(k)}
    if 'frameDuration' in result:
        interval = seconds(result['frameDuration'])
        if interval > 0:
            result['fps'] = str(1/interval)
    return result


def retimed(node):
    # scaleEnabled defaults to 1. With scaling explicitly off, sampling changes
    # the displayed frame, not the elapsed time or the clock of attached items.
    return node.find('timeMap') is not None or any(
        c.get('scaleEnabled') != '0' for c in node.findall('conform-rate'))


def project_start(start, fps, *, origin, duration, length):
    """Align a generated normal-speed video in-point on the absolute sequence grid."""
    first = ceil(origin * fps)
    last = floor((origin + duration - length) * fps)
    if first > last:
        raise ValueError('No project-aligned in-point fits the source handles')
    return Fraction(min(last, max(first, round(start * fps)))) / fps


def hdr_tool(effect, resources):
    ref = resources.get(effect.get('ref'), {})
    return (ref.get('uid','').upper() == 'FXPLUG:7E2022A5-202B-4EEB-A311-AC2B585D01B1'
            or (ref.get('name') or effect.get('name')) in ('HDR Tools', 'HDR 工具'))


def check_media(view):
    """Opt-in check of trusted originals against their asset formats, never the sequence size."""
    import media
    issues = []
    for src, meta in view['sources'].items():
        if meta.get('kind') != 'video':
            continue
        path = Path(meta.get('path') or '')
        if not path.is_file():
            issues.append(dict(source=src,reason='original_unavailable'))
            continue
        try:
            _, stream, _ = media.probe(path)
        except (OSError,ValueError):
            issues.append(dict(source=src,reason='original_probe_failed'))
            continue
        video = meta['original_video'] = media.video_format(stream)
        fmt = meta['format']
        size = (str(video['width']),str(video['height']))
        sizes = [size]
        if video.get('rotation',0) % 180:
            sizes.append(size[::-1])
        if (fmt.get('width'),fmt.get('height')) not in sizes:
            issues.append(dict(source=src,reason='check_asset_dimensions'))
        nominal = video.get('r_frame_rate')
        if nominal and nominal != '0/0' and (fmt.get('fps') or stream.get('nb_frames') != '1'):
            if not fmt.get('fps') or abs(Fraction(fmt['fps'])-Fraction(nominal)) > Fraction(1,1000):
                issues.append(dict(source=src,reason='check_asset_frame_rate'))
        transfer = video.get('color_transfer')
        code = {'arib-std-b67':'9-18-9','smpte2084':'9-16-9'}.get(transfer)
        declared = fmt.get('colorSpace','').partition(' ')[0]
        if (code and declared != code) or (transfer == 'bt709' and declared in ('9-18-9','9-16-9')):
            issues.append(dict(source=src,reason='check_asset_color_space'))
        if 'dolby_vision' in video and not code:
            issues.append(dict(source=src,reason='check_dolby_vision_transfer'))
    return issues


def readback(path, plan, checks, caption_revision=None):
    if caption_revision is not None:
        raise ValueError('Detached caption revisions are only for ChatCut')
    data = path.read_bytes()
    if b'<!ENTITY' in data or b'\x00' in data:
        raise ValueError('Unexpected entity declaration')
    root = ET.fromstring(data)
    # FCP regenerates opaque security bookmarks on every export. Keep the
    # original URL and asset identity, excluding just the transient payload.
    for bookmark in root.iter('bookmark'):
        bookmark.text = None
    revision = digest(ET.tostring(root))
    projects = [p for p in root.iter('project') if p.find('sequence') is not None
                and (not plan.get('project_uid') or p.get('uid') == plan['project_uid'])]
    if len(projects) != 1:
        raise ValueError('Select exactly one FCP project with project_uid')
    project = projects[0]
    seq = project.find('sequence')
    spine = seq.find('spine')
    resources = {c.attrib['id']: c for c in root.findall('./resources/*') if 'id' in c.attrib}
    fmt = resources.get(seq.get('format'))
    if fmt is None or not fmt.get('frameDuration'):
        raise ValueError('Missing project frame duration')
    frame_duration = seconds(fmt.get('frameDuration'))
    if frame_duration <= 0:
        raise ValueError('Invalid project frame duration')
    fps = 1 / frame_duration
    if Fraction(str(plan.get('fps', fps))) != fps:
        raise ValueError('Project frame rate mismatch')
    base = seconds(seq.get('tcStart', '0s'))
    duration = round(seconds(seq.attrib['duration'])*fps)
    event = next((e for e in root.iter('event') if project in e), None)
    lib = root.find('library')
    library = lib.get('location') if lib is not None else None
    uid = project.get('uid')
    key = digest(((library or '')+'\n'+uid).encode()) if uid else revision
    layers, gaps, cards, picture, sound, extra = [], [], [], [], [], []
    alignment = []
    supplied = plan.get('sources', {})
    sources = {}
    by_path = {m['path']:k for k,m in supplied.items() if m.get('path')}
    if len(by_path) != sum(bool(m.get('path')) for m in supplied.values()):
        raise ValueError('Ambiguous source paths')
    caption_titles = plan.get('caption_titles', [])
    if not isinstance(caption_titles, list):
        raise ValueError('Expected caption_titles as a list of title IDs')

    def gap(layer, reason, kind=None):
        gaps.append(dict(item=layer['id'], frame=layer['frame'], end=layer['end'],
                         kind=kind, reason=reason))

    def asset_clip(node, layer, start, time, connected):
        ref = node.get('ref')
        asset = resources.get(ref)
        if asset is None or asset.tag != 'asset':
            gap(layer, 'missing_asset')
            return
        filename = original(asset)
        src = by_path.get(filename) or 'fcp-'+digest((filename or asset.get('uid') or ref).encode())
        meta = dict(supplied.get(src, {}))
        if meta.get('path', filename) != filename or meta.get('source_id', src) != src:
            raise ValueError('FCP original does not match supplied source')
        origin = seconds(asset.get('start','0s'))
        meta.update(path=filename, kind='video' if asset.get('hasVideo')=='1' else 'audio',
                    asset_uid=asset.get('uid'), start_us=us(origin))
        if asset.get('hasVideo') == '1':
            meta['format'] = video_format(resources.get(asset.get('format')))
        if 'duration' in asset.attrib:
            meta['declared_duration_us'] = us(seconds(asset.get('duration')))
        sources[src] = meta
        layer.update(source=src, in_us=us(start-origin))
        if layer['state'] == 'disabled':
            return
        if not filename or not Path(filename).is_file():
            gap(layer, 'original_unavailable')
        if asset.get('hasVideo') == '1' and node.get('srcEnable') != 'audio':
            spatial = node.find('adjust-conform')
            if spatial is not None and spatial.get('type','fit') != 'fit':
                layer['spatial_conform'] = spatial.get('type')
            rate = node.find('conform-rate')
            if rate is not None:
                layer['sampling'] = rate.get('frameSampling','floor')
            color = node.find('adjust-colorConform')
            if color is not None:
                layer['color_conform'] = dict(color.attrib)
            tools = [fx for fx in node.findall('filter-video')
                     if fx.get('enabled','1') != '0' and hdr_tool(fx,resources)]
            if tools:
                layer['hdr_tools'] = [[p.get('value') for p in fx.findall('param')] for fx in tools]
            if color is not None and color.get('enabled','1') != '0':
                conversion = color.get('conformType','conformNone')
                auto = color.get('autoOrManual','automatic') == 'automatic'
                if tools and (conversion != 'conformNone' or auto):
                    gap(layer, 'check_stacked_hdr_conversion', 'picture')
                if not auto and conversion in ('conformHLGtoSDR','conformPQtoSDR'):
                    expected = '9-18-9' if conversion == 'conformHLGtoSDR' else '9-16-9'
                    if (not meta['format'].get('colorSpace','').startswith(expected)
                            or not fmt.get('colorSpace','').startswith('1-1-1')):
                        gap(layer, 'check_color_conversion_direction', 'picture')
        if retimed(node):
            gap(layer, 'unsupported_retime')
            return
        pos, stop = layer['frame'], layer['end']
        if start < origin or stop <= pos or pos < 0 or stop > duration:
            gap(layer, 'outside_media_or_sequence')
            return
        if ('duration' in asset.attrib and
                start-origin+seconds(node.get('duration')) > seconds(asset.get('duration'))):
            gap(layer, 'outside_declared_asset')
        mode = node.get('srcEnable','all')
        video = asset.get('hasVideo') == '1' and mode != 'audio'
        channels = node.findall('audio-channel-source')
        live = [c for c in channels if c.get('enabled','1') != '0']
        audio = asset.get('hasAudio') == '1' and mode != 'video' and (not channels or bool(live))
        layer.update(video=video, audio=audio, components=[dict(c.attrib) for c in channels])
        if mode == 'video' and asset.get('hasAudio') == '1' and (not channels or live):
            gap(layer, 'verify_source_mute_in_render', 'sound')
        if not video and not audio and asset.get('hasAudio') != '1' and asset.get('hasVideo') != '1':
            gap(layer, 'unknown_asset_streams')
        if video:
            # A subframe start on a mixed-rate primary clip can create a one-frame
            # tail on import. Suggest a writer-side correction, never shift readback.
            rate = meta['format'].get('fps')
            if (not connected and rate and Fraction(rate) != fps and (start * fps).denominator != 1
                    and 'duration' in asset.attrib):
                try:
                    aligned = project_start(start, fps, origin=origin, duration=seconds(asset.get('duration')),
                                            length=seconds(node.get('duration')))
                except ValueError:
                    aligned = None
                alignment.append(dict(item=layer['id'],frame=pos,start=node.get('start'),
                                      suggested_start=str(aligned)+'s' if aligned is not None else None))
            picture.append(dict(source=src, frame=pos, frames=stop-pos, in_us=us(start-origin),
                                item_id=layer['id'], track=layer['track'], connected=connected,
                                sync_expected=audio, review_context=layer['id'] in plan.get('review_ids',[])))
        if not audio:
            return
        if (len(live)>1 or int(asset.get('audioSources','1'))>1 or
                (live and len(live) < len(channels)) or
                any('start' in c.attrib or 'duration' in c.attrib for c in live)):
            gap(layer, 'unverified_audio_components', 'sound')
            return
        a = seconds(node.get('audioStart', node.get('start','0s')))
        length = seconds(node.get('audioDuration',node.attrib['duration']))
        first = round((time+a-start)*fps)
        last = round((time+a-start+length)*fps)
        if first < 0 or last > duration or a < origin or last <= first:
            gap(layer, 'unsupported_audio_range', 'sound')
            return
        label = (live[0].get('role') if live else None) or node.get('audioRole','')
        label = label.split('.')[0].lower()
        role = {'dialogue':'dialogue','music':'ambient','effects':'ambient'}.get(label,'unknown')
        if live and live[0].find('adjust-volume') is not None:
            gap(layer, 'unverified_component_mix', 'sound')
        volume = node.find('adjust-volume')
        gain = 0
        if volume is not None:
            level = volume.get('amount','0dB').removesuffix('dB')
            if level == '-inf':
                layer['audio'] = False
                if video:
                    picture[-1]['sync_expected'] = False
                return
            gain = float(level)
            layer['volume_keys'] = [dict(k.attrib) for k in volume.iter('keyframe')]
        layer.update(audio_role=label, gain_db=gain, audio_frame=first, audio_end=last)
        clip = dict(source=src, frame=first, frames=last-first, in_us=us(a-origin),
                    track=layer['track'], item_id=layer['id'], gain_db=gain,
                    role=plan.get('roles',{}).get(layer['id'],role))
        if video and not connected:
            if 'audioStart' in node.attrib or 'audioDuration' in node.attrib:
                # An explicit split edit has a separate audio range by design.
                # Compare its overlap with its own picture, not the adjacent shot.
                clip['split'] = picture[-1]['split'] = True
                layer['split'] = True
            sound.append(clip)
        else:
            extra.append(clip)

    def walk(parent, origin, parent_id, connected=False):
        cursor = Fraction(0) if parent is spine else origin
        for i,node in enumerate(parent):
            if node.tag not in ('gap','asset-clip','title','caption','video','audio','clip','mc-clip',
                                'ref-clip','sync-clip','audition','transition','spine','live-drawing'):
                continue
            at = origin+seconds(node.get('offset')) if 'offset' in node.attrib else cursor
            end = at+seconds(node.get('duration','0s'))
            lane = node.get('lane','0')
            attached = connected or lane != '0'
            if not attached:
                cursor = end
            start = seconds(node.get('start','0s'))
            layer = dict(id=parent_id+'/'+str(i), group=node.tag, name=node.get('name',''),
                         frame=round(at*fps), end=round(end*fps), track=lane,
                         version=digest(ET.tostring(node)), connected=attached)
            layers.append(layer)
            if node.get('enabled','1') == '0':
                layer['state'] = 'disabled'
                if node.tag == 'asset-clip':
                    asset_clip(node, layer, start, at, attached)
                continue
            layer['state'] = node.tag
            if node.tag == 'asset-clip':
                asset_clip(node, layer, start, at, attached)
                if retimed(node):
                    continue
            elif node.tag in ('title','caption'):
                text = ''.join(''.join(c.itertext()) for c in node.findall('text')).strip()
                layer['text'] = text
                if 'captions' in checks and (node.tag=='caption' or layer['id'] in caption_titles):
                    cards.append(dict(id=layer['id'], track=lane, start_us=us(at),
                                      end_us=us(end), text=text))
            elif node.tag != 'gap':
                gap(layer,'unsupported_'+node.tag)
                continue
            walk(node, at-start, layer['id'], True)

    if spine is None:
        raise ValueError('Missing project spine')
    walk(spine, -base, 'spine')
    if plan.get('roles') and plan.get('revision') != revision:
        raise ValueError('Role overrides need the current snapshot revision')
    if 'captions' in checks and set(caption_titles)-{c['id'] for c in cards}:
        raise ValueError('Refresh the selected title IDs from the current snapshot')
    if plan.get('caption_titles') and 'captions' in checks and plan.get('revision') != revision:
        raise ValueError('Title selection needs the current snapshot revision')
    snapshot = dict(backend='fcp', timeline_id='fcp:'+key, duration=duration, library=library,
                    project_uid=uid, project=project.get('name'), revision=revision,
                    event=event.get('name') if event is not None else None,
                    event_uid=event.get('uid') if event is not None else None,
                    format=video_format(fmt), start_alignment=alignment, layers=layers, gaps=gaps)
    return dict(fps=str(fps), sources=sources, picture=picture, sound=sound,
                additional_sound=extra, snapshot=snapshot, beats=plan.get('beats',[]), captions=cards)
