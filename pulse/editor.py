"""Package Pulse's checked placements for the installed Bloodshot project compositor."""
import argparse
import copy
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import wave
from archive import copy_script

from media import document, probe, project, relocate_media, sha
from recorder import checked_path

ROOT = Path(__file__).resolve().parent


def write(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def checked(film):
    return json.loads(subprocess.check_output([ROOT/'pulse', 'export', film, '--to', 'bloodshot']))


def external(scene):
    return any(t['kind'] in ('scene', 'clip') for t in scene['things'])


def portable_player(scene, film, dest, links=None):
    """Keep the exact checked painter bytes, plate sources and real takes with this cut."""
    from linker import player_sources, write_player
    scene = copy.deepcopy(scene)
    write_player(dest/'src', player_sources(scene))
    shutil.copyfile(ROOT/'native/README.md', dest/'README.md')
    shutil.copyfile(ROOT/'build.sh', dest/'build.sh')
    shutil.copyfile(ROOT/'stack.lock.json', dest/'stack.lock.json')
    (dest/'build.sh').chmod(0o755)
    takes = (film.parent/'takes').resolve()
    for recorded in scene['score'].get('recordings', []):
        if recorded['wav']:
            checked_path(takes, recorded)
    for turn in scene['score']['turns']:
        if not turn['wav']:
            continue
        wav = (takes/turn['wav']).resolve(strict=True)
        if not wav.is_relative_to(takes) or wav.suffix.lower() != '.wav':
            raise ValueError(f"Invalid narration file on line {turn['line']}")
        turn['wav'] = str(wav.relative_to(takes))
        target = dest/'takes'/turn['wav']
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(wav, target)
    for recorded in scene['score'].get('recordings', []):
        if recorded['wav']:
            checked_path(dest/'takes', recorded)
    for i, thing in enumerate(scene['things']):
        if thing['kind'] == 'blood':
            thing['code'] = ''
            thing['path'] = f"src/shot_{thing['module']}.blood"
        elif thing['kind'] in ('recording', 'graphic'):
            original = Path(thing['path'])
            if thing['kind'] == 'graphic':
                thing['art']['source'] = ''
            thing['path'] = f'media/plate-{i}{original.suffix}'
            (dest/'media').mkdir(exist_ok=True)
            shutil.copyfile(original, dest/thing['path'])
        elif thing['kind'] == 'source':
            thing['path'] = ''  # The selected excerpt and its digest are embedded.
        elif thing['kind'] in ('scene', 'clip'):
            for field, path in links[thing['name']].items():
                thing[field] = '../' + path
    write(dest/'scene.json', scene)


def label(name):
    # Keep plain cast names readable. Qualifiers such as "demo.show" and "demo-show"
    # must never be mistaken for a third subject named "demo_show".
    clean = re.sub(r'[^a-zA-Z0-9_]', '_', name)
    return name if clean == name else clean + '_' + hashlib.sha256(name.encode()).hexdigest()[:8]


def collect(scene, dest):
    """Two casts may share editable bytes, never a playback clock."""
    root = dest/'sources'
    root.mkdir()
    links = {}
    shared = {}
    for t in scene['things']:
        if t['kind'] not in ('scene', 'clip'):
            continue
        original = Path(t['path']).resolve(strict=True)
        key = (original, t['digest'])
        if key in shared:
            links[t['name']] = shared[key]
            continue
        folder = root/label(t['name'])
        folder.mkdir()
        bundle = {}
        if t['kind'] == 'scene':
            project('package', original, '-o', folder/'child')
            bundle['path'] = str((folder/'child/project.json').relative_to(dest))
        else:
            file = folder/('picture' + original.suffix)
            shutil.copyfile(original, file)
            bundle['path'] = str(file.relative_to(dest))
        for field in ('cues', 'mix'):
            if t[field]:
                file = folder/(field + Path(t[field]).suffix)
                shutil.copyfile(t[field], file)
                bundle[field] = str(file.relative_to(dest))
        # Packaging can rewrite relative paths in a project. Verify the selected revision
        # at both ends of the copy and preflight the actual portable result below.
        observed = probe(original, kind=t['kind'], mix=t['mix'], cues=t['cues'])
        if observed['digest'] != t['digest']:
            raise ValueError(f"Line {t['line']} {original} changed while packaging. Check the pin and rebuild.")
        for key_name, relative in bundle.items():
            if key_name == 'path' and t['kind'] == 'scene':
                continue  # project package rebases dependencies
            if sha(dest/relative) != sha(Path(t[key_name])):
                raise ValueError(f"Line {t['line']} packaged {key_name} differs from its checked source.")
        links[t['name']] = shared[key] = bundle
    return links


def unique(stem, taken):
    name = stem
    index = 1
    while name in taken:
        index += 1
        name = f'{stem}_{index}'
    taken.add(name)
    return name


def assemble(scene, links, voice):
    """Only serialize resolved spans and rationals. The editor never infers a beat."""
    score = scene['score']
    things = {t['name']: t for t in scene['things']}
    media = {'pulse_picture': 'native/pulse.mp4'}
    clips = [dict(id='pulse_picture', src='pulse_picture', track=0, at=0, duration=score['frames'],
                  audio=False, **{'in': 0})]
    if voice:
        media['pulse_voice'] = 'native/pulse.mp4.narration.wav'
        clips.append(dict(id='pulse_voice', src='pulse_voice', track=1, at=0, duration=score['frames'],
                          video=False, audio=True, **{'in': 0}))
    markers = {}
    names = set()
    for chapter in score.get('chapters', []):
        markers[unique('chapter_' + label(chapter['name']), names)] = chapter['start']
    for turn in score['turns']:
        name = unique('turn_' + label(turn['name']), names)
        markers[name] = turn['start']
        for phrase in turn['phrases']:
            markers[unique(name + '_' + label(phrase['name']), names)] = phrase['start']
    for drive in score['drives']:
        name = label(drive['target'] + '_' + drive['to_key'])
        markers[unique('start_' + name, names)] = drive['at']
        markers[unique('land_' + name, names)] = drive['at'] + drive['over']
    ids = {clip['id'] for clip in clips}
    tracks = {t['name']: 2+2*i for i, t in enumerate(t for t in scene['things'] if t['name'] in links)}
    placed = {}
    for p in score['placements']:
        t = things[p['source']]
        if t['kind'] not in ('clip', 'scene'):
            continue
        ref = links[t['name']]
        src = 'source_' + label(t['name'])
        media[src] = dict(type='comp', path=ref['path']) if t['kind'] == 'scene' else ref['path']
        track = tracks[t['name']]
        stem = label(f"{t['name']}_{p['turn']}_{p['kind']}")
        clip_id = unique(stem, ids)
        placed[clip_id] = p
        speed = str(Fraction(p['numerator'], p['denominator']))
        audible = p['audio'] == 'source'
        clip = dict(id=clip_id, src=src, track=track, at=p['at'], duration=p['end']-p['at'],
                    rect=p['rect'], speed=speed, fit='contain', audio=audible and 'mix' not in ref,
                    **{'in': p['local_from']})
        clips.append(clip)
        if audible and 'mix' in ref:
            mix = 'mix_' + label(t['name'])
            media[mix] = ref['mix']
            clips.append(dict(id=unique(clip_id + '_mix', ids), src=mix, track=track+1,
                              at=clip['at'], duration=clip['duration'], video=False, audio=True, **{'in': 0}))
    return dict(version=1, rate=str(score['fps']), size=[score['width'], score['height']],
                media=media, clips=clips, markers=markers), placed


def audit(parent, scene, placed):
    """Compare every actual displayed source frame to the integer mapping, including freezes."""
    score = scene['score']
    info = project('validate', parent, '--preflight')
    if (info['frames'] != score['frames'] or Fraction(info['rate']) != score['fps']
            or info['size'] != [score['width'], score['height']]):
        raise ValueError('Parent changed the Pulse frame count, rate or canvas.')
    rows = []
    for name, p in placed.items():
        samples = []
        for start in range(p['at'], p['end'], 16384):
            end = min(p['end'], start+16384)
            data = project('sample', parent, '--clip', name, '--from', str(start), '--to', str(end))
            columns = data['columns']
            index = columns.index('comp_frame' if 'comp_frame' in columns else 'picture')
            if len(data['rows']) != end-start:
                raise ValueError(f'{name} did not display every frame in [{start},{end}).')
            for f, row in enumerate(data['rows'], start):
                expected = p['local_from'] + (f-p['at'])*p['numerator']//p['denominator']
                if row[0] != f or row[index] != expected:
                    raise ValueError(f"Line {p['line']} {name} at frame {f} displays {row[index]}, expected {expected}.")
                samples.append(row[index])
        rows.append(dict(**p, clip=name, method='project.sample', displayed=samples))
    # A native Seq lives inside the host layer. Ask its linked player to exercise
    # the clock used by draw_native, even when the host movie was reused.
    external_ids = {p['id'] for p in placed.values()}
    local = {p['id']: p for p in score['placements'] if p['id'] not in external_ids}
    if local:
        from linker import linked_program
        data = parent.parent/'native/scene.json'
        checks = json.loads(subprocess.check_output(
            [linked_program(scene, data.parent/'src'), '--compiled', data, data, '--sample-clocks']))
        for item in checks:
            p = local.pop(item['id'], None)
            if p is None or len(item['displayed']) != p['end'] - p['at']:
                raise ValueError(f"Missing or ambiguous native run {item['id']}. Rebuild this shot.")
            for f, sample in enumerate(item['displayed'], p['at']):
                expected = p['local_from'] + (f-p['at'])*p['numerator']//p['denominator']
                if sample != expected:
                    raise ValueError(f"Line {p['line']} {p['source']} at frame {f} samples {sample}, expected {expected}.")
            rows.append(dict(**p, clip='pulse_picture', method='native.player', displayed=item['displayed']))
        if local:
            raise ValueError(f"Missing native samples for {', '.join(local)}.")
    if len(rows) != len(score['placements']):
        raise ValueError('Not every source interval has an independent playback receipt.')
    rows.sort(key=lambda p: p['at'])
    return dict(schema='pulse.conform/1', revision=info['revision'], frames=info['frames'],
                fps=score['fps'], placements=rows)


def native(scene, film, dest, flags=()):
    from linker import linked_program
    main = dest/'native'
    program = linked_program(scene, main/'src')
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        source = Path(tmp)/'input.json'
        write(source, scene)
        args = [program, '--compiled', source, film, *flags, '-o', main/'pulse.mp4']
        subprocess.run(args, check=True, stdout=sys.stderr)
    voice = main/'pulse.mp4.narration.wav'
    if any(t['wav'] for t in scene['score']['turns']):
        with wave.open(str(voice)) as w:
            fps = scene['score']['fps']
            expected = (scene['score']['frames']*48000+fps//2)//fps
            if w.getframerate() != 48000 or w.getnframes() != expected:
                raise ValueError(f'Expected {expected} narration samples at 48 kHz. Rebuild the native layer.')
    return voice.exists()


def native_key(root, flags):
    """Derive the layer from the portable bytes. An artist's child grade needn't rerender the host."""
    hashes = fingerprint(root)
    data = document(root/'scene.json')
    hashes.pop('scene.json')
    external_names = set()
    for t in data['things']:
        if t['kind'] in ('clip', 'scene'):
            external_names.add(t['name'])
            for key in ('path', 'digest', 'mix', 'cues', 'media'):
                t.pop(key, None)
    s = data['score']
    for key in ('recordings', 'notes', 'quantities', 'cells', 'sources', 'poses', 'drives', 'chapters', 'actions'):
        s.pop(key, None)
    # Claims and reviews document the checked pictures. A new pin on a child
    # must update that evidence without repainting an unchanged native layer.
    # Rendered content still contributes through the resolved labels, signals,
    # narration, cameras, control samples and the actual packaged drawing bytes.
    for turn in s['turns']:
        turn.pop('evidence', None)
        turn.pop('reviews', None)
    s['placements'] = [p for p in s['placements'] if p['source'] not in external_names or
                       p['kind'] in ('insert', 'cutaway')]
    s['moves'] = [m for m in s['moves'] if m['target'].split('.')[0] not in external_names]
    revision = [data, hashes, flags, os.environ.get('BLOODSHOT_SDK', ''), sha(ROOT/'stack.lock.json')]
    return hashlib.sha256(json.dumps(revision, sort_keys=True).encode()).hexdigest()


def edit_summary(previous, generated, parent):
    """List changes against the actual saved parent for inspection before adoption."""
    edited = document(previous/'project.json')
    def keyed(rows):
        return {row['id']: row for row in rows}
    before, after = keyed(edited['clips']), keyed(parent['clips'])
    owned = keyed(generated['clips'])
    changes = [dict(id=name, before=before.get(name), after=after.get(name))
               for name in sorted(set(before) | set(after)) if before.get(name) != after.get(name)]
    return dict(schema='pulse.revision/1', base=project('validate', previous/'project.json', '--preflight')['revision'],
                changes=changes, preserved_layers=sorted(set(after) - set(owned)))


def build(scene, film, dest, flags=(), previous=None, window=None):
    links = collect(scene, dest)
    layer = dest/'native'
    portable_player(scene, film, layer, links)
    key = native_key(layer, flags)
    voice = any(t['wav'] for t in scene['score']['turns'])
    parent, placed = assemble(scene, links, voice)
    generated = copy.deepcopy(parent)
    sources = {folder.name: fingerprint(folder) for folder in (dest/'sources').iterdir()}
    reused = False
    if previous:
        previous = previous.resolve(strict=True)
        old = merge(previous, dest, parent, links, scene)
        write(dest/'revision.json', edit_summary(previous, generated, parent))
        if old.get('native_key') == key:
            for name in ['pulse.mp4'] + (['pulse.mp4.narration.wav'] if voice else []):
                shutil.copyfile(previous/'native'/name, layer/name)
            reused = True
    # A rehearsal can paint only the requested pictures. Keep the full project
    # clock, sound and all source placements, so before-word moves and the
    # compositor receive exactly the same absolute samples as a full delivery.
    painted = None
    picture = next(c for c in parent['clips'] if c['id'] == 'pulse_picture')
    if window and not reused and picture == generated['clips'][0]:
        a, b = window
        if not 0 <= a < b <= scene['score']['frames']:
            raise ValueError(f'Invalid preview interval [{a}, {b}).')
        if b-a < scene['score']['frames'] and voice:
            flags = [*flags, '--from', f'f{a}', '--to', f'f{b}']
            picture.update(at=a, duration=b-a)
            painted = [a,b]
    if not reused and native(scene, film, dest, flags) != voice:
        raise ValueError('The voice track does not match the checked takes.')
    files = dict(native=fingerprint(layer), sources=sources)
    path = dest/'project.json'
    write(path, parent)
    receipt = audit(path, scene, placed)
    receipt['reused_native'] = reused
    if painted:
        for start in range(a,b,16384):
            end = min(b,start+16384)
            frames = project('sample',path,'--clip','pulse_picture','--from',str(start),'--to',str(end))
            col = frames['columns'].index('picture')
            if [(row[0],row[col]) for row in frames['rows']] != [(f,f-a) for f in range(start,end)]:
                raise ValueError(f'Native preview lost its position at f{start}..f{end}.')
    receipt['native_rendered'] = [] if reused else (painted or [0,scene['score']['frames']])
    write(dest/'conform.json', receipt)
    write(dest/'generated.json', dict(schema='pulse.edit/1', project=generated, links=links, files=files, native_key=key,
                                     sources={t['name']: t['digest'] for t in scene['things'] if t['name'] in links}))
    shutil.copyfile(ROOT/'native/PARENT.md', dest/'README.md')
    return path


def pack(film, out, *, previous=None, movie=False, force_parent=False):
    if out.exists() or out.is_symlink():
        raise ValueError(f'{out} already exists. Choose a new directory. Use --revise OLD_DIR to carry across edits.')
    film = film.resolve(strict=True)
    scene = checked(film)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'film'
        dest.mkdir()
        if force_parent or previous or movie or external(scene):
            path = build(scene, film, dest, previous=previous)
            copy_script(film, scene, dest)
            if movie:
                project('render', path, '-o', dest/'cut.mp4')
        else:
            portable_player(scene, film, dest)
        dest.rename(out)
    return out/'project.json' if (out/'project.json').is_file() else out/'scene.json'


def main(args, force_parent=True):
    parser = argparse.ArgumentParser(description='Export a source-linked film without overwriting an existing edit.')
    parser.add_argument('film', type=Path)
    if force_parent:
        parser.add_argument('-o', '--out', type=Path, required=True)
    else:
        parser.add_argument('out', type=Path)
    parser.add_argument('--revise', type=Path, help='Carry edits from a previous project into a NEW directory')
    parser.add_argument('--movie', action='store_true', help='Also render cut.mp4')
    options = parser.parse_args(args)
    path = pack(options.film, options.out, previous=options.revise, movie=options.movie, force_parent=force_parent)
    print(path)
    return 0


def fingerprint(root):
    return {str(file.relative_to(root)): sha(file) for file in sorted(root.rglob('*')) if file.is_file()
            and not file.name.startswith('.') and '.build' not in file.relative_to(root).parts and file.name != 'film'}


def merge(previous, dest, parent, links, scene):
    """Carry forward independent artist edits. Never modify the source or the previous export."""
    old = document(previous/'generated.json')
    if old.get('schema') != 'pulse.edit/1' or 'files' not in old:
        raise ValueError('The previous package has no edit baseline. Keep it and export to a fresh directory.')
    before = old['project']
    edited = document(previous/'project.json')

    def conflict(name, action):
        raise ValueError(f'Edit conflict in {name}. {action} The previous directory is unchanged.')

    def keyed(rows):
        by_id = {x['id']: x for x in rows}
        if len(by_id) != len(rows):
            conflict('clip IDs', 'Give each manually added clip a unique name.')
        return by_id

    # Each generated placement is an edit unit. Merging per-property would hide a
    # disagreement such as a retake against a frame-local crop key.
    def carry(key, base, manual, fresh):
        missing = object()
        for name in set(base) | set(manual):
            a, b, c = (d.get(name, missing) for d in (base, manual, fresh))
            if a == b or b == c:
                continue
            if a != c:
                def show(x):
                    return 'deleted' if x is missing else json.dumps(x, ensure_ascii=False)
                conflict(f'{key} {name}', f'Both Pulse and the editor changed this item. Editor {show(b)}. Pulse {show(c)}. '
                         'Keep the edit as a named source or rebuild without --revise.')
            if b is missing:
                conflict(f'{key} {name}', 'A generated item was deleted. Remove the corresponding direction in Pulse or restore the item.')
            if key == 'clip' and a is not missing:
                for field in ('src', 'at', 'duration', 'speed', 'in', 'clock', 'audio', 'video', 'audio_offset_samples', 'ramp'):
                    if a.get(field) != b.get(field):
                        conflict(f'clip {name}', f'The edit changed {field}. Adopt the timing in Pulse or restore the generated placement.')
            if key == 'media' and a is not missing:
                conflict(f'media {name}', 'A generated source was relinked. Adopt that source in the cast or restore the link.')
            fresh[name] = copy.deepcopy(b)

    clips = keyed(parent['clips'])
    carry('clip', keyed(before['clips']), keyed(edited['clips']), clips)
    parent['clips'] = list(clips.values())
    for key in ('markers', 'media', 'groups'):
        values = parent.get(key, {})
        carry(key, before.get(key, {}), edited.get(key, {}), values)
        if values:
            parent[key] = values
    for key in set(edited) - {'clips', 'markers', 'media', 'groups'}:
        if edited[key] != before.get(key):
            if key in ('size', 'rate', 'version'):
                conflict(key, 'Change the film header in Pulse for a new canvas or rate.')
            parent[key] = edited[key]
    # Resolve artist-added local media by packaging the previous project once.
    extra = set(edited['media']) - set(before['media'])
    pinned = {name for name, clip in clips.items() if clip.get('pin')}
    if extra or pinned:
        artist = dest/'artist'
        project('package', previous/'project.json', '-o', artist)
        archived = document(artist/'project.json')
        for name in extra:
            parent['media'][name] = relocate_media(archived['media'][name], lambda path: 'artist/' + path)
        saved = keyed(archived['clips'])
        for name in pinned:
            pin = saved[name]['pin']
            clips[name]['pin'] = {**pin, 'path': 'artist/' + pin['path']}

    prior = old['files']
    for filename, digest in prior['native'].items():
        path = previous/'native'/filename
        if not path.resolve().is_relative_to(previous/'native') or not path.is_file() or sha(path) != digest:
            conflict(f'native/{filename}', 'The exported native layer changed. Bring edits back to the pinned painter or take before revising.')
    sources = {t['name']: t for t in scene['things'] if t['name'] in links}
    copied = set()
    for name, ref in old['links'].items():
        linked = (previous/ref['path']).resolve(strict=True)
        folder = linked.relative_to(previous/'sources').parts[0]
        if folder in copied:
            continue
        copied.add(folder)
        source = previous/'sources'/folder
        if fingerprint(source) == prior['sources'][folder]:
            continue
        if any((source/p).is_symlink() for p in fingerprint(source)):
            conflict(name, 'A child contains a linked file. Package its media before revising.')
        if name not in sources or links[name] != ref:
            conflict(name, 'The artist edited a source the script removed or reassigned. Keep it under its original name or adopt the new cut separately.')
        if sources[name]['digest'] != old['sources'][name]:
            # A portable script can already point to the graded child. This is
            # the same edit on both sides, including the selected mix and cues.
            artist = probe(**{key: previous/path for key, path in ref.items()})['digest']
            if artist == sources[name]['digest']:
                continue
            conflict(name, f"Both the artist and the cast changed this source. Artist {artist}. Pulse {sources[name]['digest']}. Pin the chosen revision explicitly.")
        if sources[name]['kind'] != 'scene':
            conflict(name, 'A linked movie, cue sheet or mix was changed. Use the new file and update its pin in Pulse.')
        # A new grade, layer or curve is independent of a retake if its clock contract holds.
        child = previous/ref['path']
        meta = project('validate', child, '--preflight')
        declared = sources[name]['media']
        if (meta['frames'] != declared['frames'] or Fraction(meta['rate']) != declared['fps'] or
                meta['size'] != [declared['width'], declared['height']] or
                any(meta['markers'].get(m['name']) != m['frame'] for m in declared['keys'])):
            conflict(name, 'A child marker, canvas or clock changed. Re-pin that child as a source before directing it.')
        for field in ('mix', 'cues'):
            if field in ref and sha(previous/ref[field]) != sha(dest/ref[field]):
                conflict(name, 'A source mix or cue sheet changed. Re-pin that file in the cast.')
        target = (dest/links[name]['path']).parent
        # target is the newly collected copy in the temporary export only.
        shutil.rmtree(target)
        project('package', child, '-o', target)
    return old


def render(scene, film, args, work):
    """Render, lint or sample the actual parent. Never show uncomposited placeholders."""
    parser = argparse.ArgumentParser(prog='pulse render FILM', description=__doc__)
    output = parser.add_mutually_exclusive_group(required=True)
    output.add_argument('-o', '--render', type=Path)
    output.add_argument('--still', type=Path)
    output.add_argument('--stills', type=Path)
    output.add_argument('--lint', action='store_true')
    parser.add_argument('--at', default='f0')
    parser.add_argument('--from', dest='first')
    parser.add_argument('--to', dest='end')
    parser.add_argument('--pulse', help='Render just one named turn or insert')
    parser.add_argument('--backend', choices=['auto', 'ffmpeg', 'avfoundation'], default='auto',
                        help='Encoder for the native layer. The parent uses Bloodshot Metal.')
    parser.add_argument('--shutter-samples')
    parser.add_argument('--shutter-deg')
    parser.add_argument('--shutter-kernel')
    parser.add_argument('--no-audio', action='store_true')
    parser.add_argument('--frame-hashes', action='store_true')
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--replace', action='store_true')
    opts = parser.parse_args(args)
    flags = ['--backend', opts.backend]
    for key in ('shutter_samples', 'shutter_deg', 'shutter_kernel'):
        if getattr(opts, key) is not None:
            flags += ['--' + key.replace('_', '-'), getattr(opts, key)]
    if opts.turn:
        turn = next((t for t in scene['score']['turns'] if t['name'] == opts.turn), None)
        if not turn:
            raise ValueError(f'Unknown turn {opts.turn}')
        opts.first = opts.first or f"f{turn['start']}"
        opts.end = opts.end or f"f{turn['start']+turn['frames']}"
    path = build(scene, film, work, flags)
    options = ['--replace'] if opts.replace else []
    if opts.lint:
        result = project('validate', path, '--preflight')
    elif opts.render:
        for flag, value in [('--from', opts.first), ('--to', opts.end)]:
            if value:
                options.extend([flag, value])
        if opts.no_audio:
            options.append('--no-audio')
        if opts.frame_hashes:
            options.append('--frame-hashes')
        result = project('render', path, '-o', opts.render, *options)
    elif opts.still:
        result = project('still', path, '--at', opts.at, '-o', opts.still, *options)
    else:
        opts.stills.mkdir(parents=True, exist_ok=True)
        result = []
        for item in opts.at.split(','):
            if not re.fullmatch(r'f?\d+', item):
                parser.error('--stills takes comma-separated frames such as --at f12,f60')
            file = opts.stills/f"f{int(item.removeprefix('f'))}.png"
            result.append(project('still', path, '--at', item, '-o', file, *options))
    if opts.json or opts.frame_hashes:
        print(json.dumps(result))
    else:
        print(f"{film} · {scene['score']['frames']} frames conformed · {opts.render or opts.still or opts.stills or 'Bloodshot preflight passed'}")
    return 0
