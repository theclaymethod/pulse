"""Preview from the final score or make a checked local delivery package. Never publishes."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from archive import copy_script

from editor import ROOT, build, checked, fingerprint, write
from media import document, movie, project, sha
from recorder import checked_path, digest


def frames(value, fps):
    parsed = re.fullmatch(r'(\d+(?:\.\d+)?)(f|ms|s)', value)
    if not parsed:
        raise ValueError('Handles need a duration, for example 400ms, 1s or 12f')
    amount, unit = parsed.groups()
    n = Fraction(amount)
    if unit == 'f':
        if n.denominator != 1:
            raise ValueError('Handles need a whole frame count')
        return int(n)
    return int(n*fps/(1000 if unit == 'ms' else 1) + Fraction(1, 2))


def preview_range(s, opt):
    selected = []
    if opt.cue:
        selected = [(c['start'], c['end']) for b in s['turns'] for c in b['phrases']
                    if opt.cue == b['name'] + '.' + c['name']]
    elif opt.turn:
        selected = [(b['start'], b['start']+b['frames']) for b in s['turns'] if b['name'] == opt.turn]
    elif opt.chapter:
        selected = [(b['start'], b['end']) for b in s['chapters'] if b['name'] == opt.chapter]
    if len(selected) != 1:
        raise ValueError('Choose an unambiguous turn, chapter or TURN.CUE from pulse score')
    start, end = selected[0]
    lead = frames(opt.handles, s['fps'])
    # Include an action attached before a cue, a shot already in motion and the
    # held landing. Never let handles truncate the very move being checked.
    for a in s['actions']:
        if a['kind'] not in ('view', 'drive', 'change'):
            continue
        linked = ((opt.cue and a['cue'] and opt.cue == a['turn']+'.'+a['cue']) or
                  (opt.turn and opt.turn == a['turn']))
        if linked or (a['at'] < selected[0][1] and a['end'] >= selected[0][0]):
            start = min(start, a['at'])
            end = max(end, a['end']+1)
    return selected[0], (max(0, start-lead), min(s['frames'], end+lead))


def verify_master(path, score, count, audio):
    fps, found, size, sound = movie(path)
    if count != found or score['fps'] != fps or [score['width'], score['height']] != size:
        raise ValueError(f'{path.name} has {found} pictures at {fps} fps on {size}. '
                         f"Expected {count} at {score['fps']} fps on {score['width']}×{score['height']}.")
    if audio and not sound:
        raise ValueError(f'{path.name} lacks a continuous mix covering all {count} frames.')
    # A packet count cannot detect an undecodable frame or a corrupt audio stream.
    subprocess.run(['ffmpeg', '-v', 'error', '-xerror', '-nostdin', '-i', path, '-map', '0:v:0',
                    '-map', '0:a?', '-f', 'null', '-'], check=True)
    return dict(frames=found, fps=fps, size=size, audio=sound, sha256=sha(path))


def audible(s, start, end):
    return (any(b['wav'] and b['start'] < end and start < b['speech_end'] for b in s['turns']) or
            any(p['audio'] == 'source' and p['at'] < end and start < p['end'] for p in s['placements']))


def preview(args):
    parser = argparse.ArgumentParser(prog='pulse preview', description='Review a passage with neighboring sound and picture.')
    parser.add_argument('film', type=Path)
    sel = parser.add_mutually_exclusive_group(required=True)
    sel.add_argument('--cue', help='Spoken phrase in the form TURN.CUE')
    sel.add_argument('--turn')
    sel.add_argument('--chapter')
    parser.add_argument('--handles', default='500ms')
    parser.add_argument('--revise', type=Path, help='Include edits and reuse unchanged host footage from a saved package')
    parser.add_argument('-o', '--out', type=Path, required=True)
    opt = parser.parse_args(args)
    if opt.out.exists() or opt.out.is_symlink() or opt.out.suffix.lower() != '.mp4':
        raise ValueError('Choose a new .mp4 output path for the preview')
    film = opt.film.resolve(strict=True)
    scene = checked(film)
    score = scene['score']
    request, (a,b) = preview_range(score, opt)
    if b-a < 2:
        raise ValueError('Use at least one frame of handles to preview a single frame')
    opt.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=opt.out.parent) as tmp:
        work = Path(tmp)
        parent = build(scene, film, work, previous=opt.revise, window=(a,b))
        path = work/'preview.mp4'
        project('render', parent, '--from', f'f{a}', '--to', f'f{b}', '-o', path)
        result = verify_master(path, score, b-a, audible(score,a,b))
        conformed = document(work/'conform.json')
        result.update(schema='pulse.preview/1', requested=request, interval=[a,b], movie=str(opt.out),
                      reused_native=conformed['reused_native'], native_rendered=conformed['native_rendered'])
        path.rename(opt.out)
    print(json.dumps(result))
    return 0


def srt_time(frame, fps):
    ms = (frame*1000 + fps//2)//fps
    return f'{ms//3600000:02d}:{ms//60000%60:02d}:{ms//1000%60:02d},{ms%1000:03d}'


def captions(s):
    items = []
    missing = []
    sources = {src['name']: src['media'] for src in s['sources']}
    for b in s['turns']:
        cues = b['captions']
        for i, cue in enumerate(cues):
            end = cues[i+1]['start'] if i+1 < len(cues) else b['start']+b['frames']
            items.append((cue['start'], end, cue['text']))
    for p in s['placements']:
        if p['kind'] != 'insert':
            continue
        subs = sources[p['source']]['captions']
        if p['audio'] == 'source' and not subs:
            missing.append(p['turn'])
        if p['audio'] == 'source':
            for c in subs:
                items.append((p['at']+c['start'], p['at']+c['end'], c['text']))
    text, last = [], 0
    for i, (a,b,line) in enumerate(sorted(items), 1):
        if a < last or b <= a or b > s['frames']:
            raise ValueError(f'Invalid or overlapping caption at frame {a}')
        text.extend([str(i), f"{srt_time(a,s['fps'])} --> {srt_time(b,s['fps'])}", line, ''])
        last = b
    return '\n'.join(text)+'\n', missing


def inventory(scene, film):
    s = scene['score']
    assets = {}
    for t in scene['things']:
        stamp = t['digest'] or t['media']['digest']
        if stamp:
            assets['cast.'+t['name']] = stamp
    for cell in s['cells']:
        assets['table.'+cell['table']] = cell['digest']
    takes = []
    for row in s['recordings']:
        if not row['wav']:
            raise ValueError(f"Line {row['line']} in {row['turn']} is estimated. Record and align it before delivery.")
        wav = checked_path(film.parent/'takes', row)
        stamp = 'sha256:' + sha(wav)
        assets['voice.'+row['turn']] = stamp
        takes.append(dict(turn=row['turn'], model=row['model'], voice=row['voice'], rate=row['rate'],
                          request=digest(row), digest=stamp, duration=row['seconds']))
    return dict(schema='pulse.inputs/1', assets=assets, recordings=takes)


def public_clearance(rights, sources, missing):
    """Check the submitted attestations. Pulse cannot infer ownership from a file."""
    if not rights:
        raise ValueError('Public delivery needs --rights FILE. Use --inventory to list the source and voice pins.')
    data = document(rights)
    if data.get('schema') != 'pulse.rights/1' or not isinstance(data.get('assets'), dict):
        raise ValueError('Expected pulse.rights/1 and an assets map with a digest and permission for every input.')
    for name, expected in sources['assets'].items():
        row = data['assets'].get(name)
        if (not isinstance(row, dict) or row.get('digest') != expected or
                not isinstance(row.get('permission'), str) or not row['permission'].strip()):
            raise ValueError(f'Missing or outdated permission for {name} at {expected}')
    for row in sources['recordings']:
        attested = data['assets']['voice.'+row['turn']]
        if row['model'] == 'gemini-3.8-flash-tts':
            continue
        if row['model'] != 'recorded' or attested.get('approved_recording') is not True:
            raise ValueError(f"Turn {row['turn']} needs full gemini-3.8-flash-tts or an approved recorded take for public delivery.")
    silent = data.get('no_dialogue', [])
    if not isinstance(silent, list) or not all(isinstance(name, str) and name.strip() for name in silent):
        raise ValueError('no_dialogue must be a list of named inserts without speech.')
    for name in missing:
        if name not in silent:
            raise ValueError(f'Insert {name} needs timed source captions or a no_dialogue attestation.')
    return data


def deliver(args):
    parser = argparse.ArgumentParser(prog='pulse deliver', description=__doc__)
    parser.add_argument('film', type=Path)
    parser.add_argument('-o', '--out', type=Path)
    parser.add_argument('--revise', type=Path)
    parser.add_argument('--public', action='store_true', help='Require attested inputs and public voice provenance')
    parser.add_argument('--rights', type=Path)
    parser.add_argument('--inventory', action='store_true', help='List input pins without rendering')
    opt = parser.parse_args(args)
    film = opt.film.resolve(strict=True)
    if not opt.inventory and (not opt.out or opt.out.exists() or opt.out.is_symlink()):
        raise ValueError('Choose a new delivery directory with -o DIR')
    if opt.rights and not opt.public:
        parser.error('--rights applies to --public delivery')
    scene = checked(film)
    s = scene['score']
    inputs = inventory(scene, film)
    text, missing = captions(s)
    if opt.inventory:
        print(json.dumps(inputs, indent=2))
        return 0
    rights = public_clearance(opt.rights, inputs, missing) if opt.public else None
    if opt.public and opt.revise:
        raise ValueError('Adopt artist changes in the pinned cast before public delivery. A hand edit has no rights pin.')
    opt.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=opt.out.parent) as work:
        dest = Path(work)/'delivery'
        dest.mkdir()
        parent = build(scene, film, dest, previous=opt.revise)
        copy_script(film, scene, dest)
        output = dest/'cut.mp4'
        project('render', parent, '-o', output)
        verification = verify_master(output, s, s['frames'], audible(s,0,s['frames']))
        (dest/'captions.srt').write_text(text, encoding='utf-8')
        write(dest/'inputs.json', inputs)
        write(dest/'score.json', s)
        if rights:
            write(dest/'rights.json', rights)
        write(dest/'evidence.json', json.loads(subprocess.check_output([ROOT/'pulse', 'evidence', film])))
        # Recompile after rendering so a concurrent source edit can't produce a mixed receipt.
        if json.loads(subprocess.check_output([ROOT/'pulse', 'score', film])) != s:
            raise ValueError('The script or a checked source changed during delivery. Repeat with one revision.')
        shutil.copyfile(film, dest/'original.pulse')
        receipt = dict(schema='pulse.delivery/1', profile='public' if opt.public else 'internal', master=verification,
                       source_audio_without_captions=missing, files=fingerprint(dest))
        write(dest/'delivery.json', receipt)
        dest.rename(opt.out)
    print(json.dumps(dict(delivery=str(opt.out), source_audio_without_captions=missing, **verification)))
    return 0
