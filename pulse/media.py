"""Read local source capabilities. No rendering, code loading, or timing decisions here."""
import argparse
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys


def project(*args):
    cmd = ['bloodshot', 'project', *args]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode:
        raise ValueError((result.stdout or result.stderr).strip() or f'Bloodshot {args[0]} failed')
    return json.loads(result.stdout)


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def unique(pairs):
    fields = {}
    for k, v in pairs:
        if k in fields:
            raise ValueError(f'Duplicate field or marker "{k}"')
        fields[k] = v
    return fields


def document(path):
    value = json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=unique)
    if not isinstance(value, dict):
        raise ValueError(f'{path.name} needs a JSON object')
    return value


def relocate_media(source, relocate):
    """Rebase authored file links without treating built-in or installed faces as paths."""
    if isinstance(source, str):
        return relocate(source)
    if isinstance(source, dict):
        if isinstance(source.get('path'), str):
            return {**source, 'path': relocate(source['path'])}
        face = source.get('font')
        if source.get('type') == 'text' and isinstance(face, str) and face.lower().endswith(('.ttf', '.otf')):
            return {**source, 'font': relocate(face)}
    return source


def dependencies(path, doc):
    """Collect the file references of a single-level, portable child composition."""
    if not isinstance(doc.get('media'), dict) or 'clips' not in doc:
        raise ValueError(f'{path.name} must be a Bloodshot project with media and clips. A Pulse scene.json is a player document.')
    for name, source in sorted(doc['media'].items()):
        if isinstance(source, str):
            if source.lower().endswith('.json'):
                raise ValueError(f'{name} nests another project. Bloodshot supports one level. Render that layer explicitly first.')
            yield name, (path.parent / source).resolve(strict=True)
        elif isinstance(source, dict):
            if source.get('type') == 'comp':
                raise ValueError(f'{name} nests another project. Bloodshot supports one level. Render that layer explicitly first.')
            if source.get('type') in ('take', 'live_take', 'exr_sequence', 'stream_plate'):
                raise ValueError(f'Freeze or render {name} before using it as a child project.')
            if 'path' in source and isinstance(source['path'], str):
                yield name, (path.parent / source['path']).resolve(strict=True)
    for clip in doc['clips']:
        if isinstance(clip, dict) and isinstance(clip.get('pin'), dict) and clip['pin'].get('path'):
            yield 'pin/' + clip['id'], (path.parent / clip['pin']['path']).resolve(strict=True)


def movie(path):
    # An average rate alone cannot prove a 1:1 relationship with encoded pictures.
    data = project('probe', path)['sources'][0]
    if not data['video'] or not data['frames'] or data['frames'] < 2:
        raise ValueError('Use a movie with a known frame count. Show a still inside a timed Bloodshot project.')
    fps = Fraction(data['rate'])
    if fps <= 0 or fps.denominator != 1 or fps != Fraction(data['nominal_rate']):
        raise ValueError(f"Clip rate {fps} must be constant and a whole number. Conform the source explicitly.")
    info = subprocess.check_output([
        'ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
        'stream=time_base,start_time,duration_ts:packet=pts', '-of', 'json', path])
    probe = json.loads(info)
    stream = probe['streams'][0]
    base = Fraction(stream['time_base'])
    pts = sorted(int(p['pts']) for p in probe['packets'])
    if (len(pts) != data['frames'] or pts[0] != 0 or
            any(abs(pts_i * base * fps - i) > Fraction(1, 1000) for i, pts_i in enumerate(pts)) or
            abs(int(stream['duration_ts']) * base * fps - len(pts)) > Fraction(1, 1000)):
        raise ValueError('Clip must begin at zero with one picture per frame. Conform variable-rate footage before linking.')
    return int(fps), len(pts), data['display_size'], data['audio'] and full_mix(path, fps, len(pts))


def full_mix(path, fps, frames):
    """A stream flag cannot tell whether a mix begins late or stops halfway through."""
    info = json.loads(subprocess.check_output([
        'ffprobe', '-v', 'error', '-select_streams', 'a', '-show_entries',
        'stream=start_time,duration_ts,time_base,sample_rate:format=format_name', '-of', 'json', path]))
    streams = info['streams']
    if len(streams) != 1:
        return False
    audio = streams[0]
    if info.get('format', {}).get('format_name') == 'wav':
        # An ordinary WAV contains samples from zero and has no timestamp field.
        audio.setdefault('start_time', '0')
    if not all(k in audio for k in ('start_time', 'duration_ts', 'time_base', 'sample_rate')):
        return False
    length = int(audio['duration_ts']) * Fraction(audio['time_base'])
    return (Fraction(audio['start_time']) == 0 and
            abs(length - Fraction(frames, fps)) * int(audio['sample_rate']) <= 1)


def probe(path, *, kind=None, cues=None, mix=None):
    path = Path(path).resolve(strict=True)
    kind = kind or ('scene' if path.suffix.lower() == '.json' else 'clip')
    markers = {}
    captions = []
    stamps = {}
    if kind == 'scene':
        doc = document(path)
        for name, source in dependencies(path, doc):
            stamps['media/' + name] = sha(source)
        meta = project('validate', path, '--preflight')
        if meta['preflight'].get('custom_fonts'):
            # Inspect resolves both PostScript names and exact files. The authored
            # JSON contains only the name, so it cannot pin the actual glyphs.
            resolved = project('inspect', path)
            if resolved['revision'] != meta['revision']:
                raise ValueError(f'{path.name} changed while resolving its fonts. Probe again.')
            for name, entry in resolved['sources'].items():
                face = entry.get('font')
                if face:
                    if face.get('collection'):
                        raise ValueError(f'{name} uses a font collection. Package a standalone .ttf or .otf face.')
                    stamps['font/' + name] = face['sha256']
        fps, frames, size = Fraction(meta['rate']), meta['frames'], meta['size']
        if fps.denominator != 1:
            raise ValueError(f'Child rate {fps} must be a whole number. Conform explicitly before nesting.')
        if size[0]*size[1] > 3840*2160:
            raise ValueError(f'{path.name} exceeds the 3840 × 2160 nested canvas budget')
        markers = meta['markers']
        audio = False  # Child audio is deliberately excluded by Bloodshot.
    else:
        fps, frames, size, audio = movie(path)
    if cues:
        sheet = Path(cues).resolve(strict=True)
        doc = document(sheet)
        if (doc.get('schema') != 'pulse.cues/1' or doc.get('fps') != fps or doc.get('frames') != frames
                or not isinstance(doc.get('markers'), dict)):
            raise ValueError(f'{sheet.name} needs schema pulse.cues/1, fps {fps}, frames {frames} and markers')
        if kind == 'scene':
            if doc['markers']:
                raise ValueError('Name markers in the Bloodshot project. Use an empty markers map for its mix captions.')
            if not mix:
                raise ValueError('Provide the separate mix with the child captions, or omit cues.')
        else:
            markers = doc['markers']
        last = 0
        for caption in doc.get('captions', []):
            if (not isinstance(caption, dict) or type(caption.get('start')) is not int or
                    type(caption.get('end')) is not int or not last <= caption['start'] < caption['end'] <= frames or
                    not isinstance(caption.get('text'), str) or not caption['text'].strip()):
                raise ValueError(f'{sheet.name} needs ordered, non-overlapping captions inside the clip')
            captions.append({k: caption[k] for k in ('start', 'end', 'text')})
            last = caption['end']
        stamps['cues'] = sha(sheet)
    if mix:
        sound = Path(mix).resolve(strict=True)
        data = project('probe', sound)['sources'][0]
        if not data['audio'] or data['video'] or not full_mix(sound, fps, frames):
            raise ValueError(f'Provide one audio-only mix starting at zero and lasting exactly {frames} frames at {fps} fps.')
        stamps['mix'] = sha(sound)
        audio = True
    keys = []
    for name, frame in markers.items():
        if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_-]*', name) or type(frame) is not int or not 0 <= frame < frames:
            raise ValueError(f'Marker {name!r} needs a simple name and a frame in 0..{frames-1}')
        keys.append(dict(name=name, frame=frame))
    digest = sha(path)
    if stamps:
        # Include both the selected files and their roles. Moving a bundle preserves the pin.
        digest = hashlib.sha256(json.dumps([digest, stamps], sort_keys=True).encode()).hexdigest()
    return dict(engine='bloodshot' if kind == 'scene' else 'movie', frames=frames, fps=int(fps),
                width=size[0], height=size[1], audio=bool(audio), keys=keys, captions=captions,
                start='', digest='sha256:' + digest)


def main(args):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--kind', choices=['scene', 'clip'])
    parser.add_argument('--cues', type=Path)
    parser.add_argument('--mix', type=Path)
    parser.add_argument('--resolve', action='store_true', help=argparse.SUPPRESS)
    options = parser.parse_args(args)
    try:
        info = probe(options.source, kind=options.kind, cues=options.cues, mix=options.mix)
    except (OSError, ValueError, KeyError, IndexError, TypeError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f'{options.source}: cannot link media. {exc}\n')
    if options.resolve:
        # Use the same project identity as the packager even for aliased paths.
        info = dict(path=str(options.source.resolve()), media=info)
    else:
        frames = {k['frame'] for k in info['keys']}
        info.update(schema='pulse.media/1', insert=True, hold=bool(frames), drive=len(frames) > 1,
                    editable=info['engine'] == 'bloodshot')
        if info['engine'] == 'movie' and not info['audio']:
            info['audio_help'] = 'No single full-length mix at zero. Omit audio source or link a separate mix.'
    print(json.dumps(info))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
