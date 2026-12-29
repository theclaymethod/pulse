"""Make a reproducible .pulse edit alongside the independent player and Bloodshot project."""
import json
from pathlib import Path
import re
import shutil
import subprocess

from media import document, probe, sha

ROOT = Path(__file__).resolve().parent


def copy_artwork(source, target, style):
    """Keep exactly the dependencies verified by the original .pulse checker."""
    from graphics import check
    from pulse_deck.demo_capture import load_manifest
    source = source.resolve(strict=True)
    deck, _ = check(source.read_text(), base=source.parent, style=style or None)
    dependencies = {}
    for ev in deck.evidence.values():
        path = Path(ev.path)
        dependencies[path] = ev.sha256
        if ev.kind == 'capture':
            data = load_manifest(path)
            for track in data['devices'].values():
                if plate := track.get('plate'):
                    dependencies[path.parent/plate['file']] = plate['sha256']
                for state in track['states']:
                    dependencies[path.parent/state['image']] = state['sha256']
    for path, digest in dependencies.items():
        resolved = path.resolve(strict=True)
        if not resolved.is_relative_to(source.parent):
            raise ValueError(f'{source.name} references {path} outside its folder. Put the evidence beside the graphic before exporting.')
        out = target.parent/resolved.relative_to(source.parent)
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(resolved,out)
        if sha(out) != digest:
            raise ValueError(f'{path} changed while collecting the graphic. Check it again before exporting.')


def semantic_cut(score):
    """Expansion changes source locations and packaging rebases child references."""
    def strip(value):
        if isinstance(value, list):
            return [strip(v) for v in value]
        if isinstance(value, dict):
            return {k: strip(v) for k, v in value.items()
                    if k not in ('line','view_line','source_line','table_line','writer','digest')}
        return value
    return {k: strip(score[k]) for k in ('fps','width','height','frames','turns','moves','shots','drives','poses',
                                         'actions','placements','signals','cells','quantities','chapters','recordings','leaders')}


def copy_script(film, scene, dest):
    """Rebase only typed file arguments in compiler-expanded rows. Leave spoken strings intact."""
    from editor import label, write
    script = dest/'pulse'
    script.mkdir()
    generated = document(dest/'generated.json')
    things = {t['name']: t for t in scene['things']}
    expanded = json.loads(subprocess.check_output([ROOT/'pulse', 'expand', film, '--map']))
    pins = {}
    rewritten = []
    section = None

    def copy(path, folder):
        original = Path(path)
        if not original.is_absolute():
            original = film.parent/original
        name = original.name
        if '"' in name or '\n' in name:
            raise ValueError(f'Cannot put {name!r} in a Pulse string')
        out = script/'inputs'/label(folder)/name
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(original, out)
        return str(out.relative_to(script))

    def replace_operand(row, prefix, value):
        match = re.search(prefix+r'"[^"]*"', row)
        if not match:
            raise ValueError(f'Cannot locate {prefix} in {row}')
        return row[:match.start()] + match.group(1) + '"' + value + '"' + row[match.end():]

    for item in expanded['rows']:
        line = item['text']
        if not line.startswith(' '):
            section = line.split()[0]
        if section == 'table':
            decl = re.fullmatch(r'table (\w+) = "([^"]+)"',line)
            if not decl:
                raise ValueError(f'Cannot package the table on line {item["line"]}')
            name, path = decl.groups()
            asset = copy(path, 'table_'+name)
            line = f'table {name} = "{asset}"'
            shutil.copyfile(film.parent/(name+'.pin'), script/(name+'.pin'))
        elif section == 'cast' and line.startswith(' '):
            name = line.strip().split(' ',1)[0]
            t = things[name]
            pin = t['digest']
            if t['kind'] in ('clip','scene'):
                bundle = generated['links'][name]
                linked = {key: dest/path for key,path in bundle.items()}
                source = probe(linked['path'], kind=t['kind'], cues=linked.get('cues'), mix=linked.get('mix'))
                pin = source['digest']
                pins[name] = dict(original=t['digest'], packaged=pin, path=bundle['path'])
                line = replace_operand(line, r'(\(\s*)', '../'+bundle['path'])
                for field in ('cues','mix'):
                    if field in bundle:
                        line = replace_operand(line, '('+field+r'\s*=\s*)', '../'+bundle[field])
            elif t['kind'] in ('source','blood','recording'):
                line = replace_operand(line, r'(\(\s*)', copy(t['path'], name))
            elif t['kind'] == 'graphic' and t['art']['source']:
                path = Path(t['art']['source'])
                if not path.is_absolute():
                    path = film.parent/path
                picture = copy(path,name)
                copy_artwork(path,script/picture,t['art']['style'])
                line = replace_operand(line,r'(\bfrom\s*=\s*)',picture)
            if pin:
                if '/' in name or name in ('..','.'):
                    raise ValueError('Use simple names for pinned cast members')
                (script/(name+'.pin')).write_text(pin+'\n')
        rewritten.append(line)
    (script/'film.pulse').write_text('\n'.join(rewritten)+'\n',encoding='utf-8')
    write(script/'locations.json', dict(schema='pulse.locations/1', film=film.name, pins=pins,
                                        rows=[{k:v for k,v in row.items() if k!='text'} for row in expanded['rows']]))
    required = {t['wav']: t['digest'] for t in scene['score']['recordings'] if t['wav']}
    if required:
        takes = document(film.parent/'takes/index.json')['takes']
        selected = [dict(t, digest=required[t['wav']]) for t in takes if t['wav'] in required]
        for name, stamp in required.items():
            out = script/'takes'/name
            out.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(dest/'native/takes'/name, out)
            if 'sha256:' + sha(out) != stamp or 'sha256:' + sha(film.parent/'takes'/name) != stamp:
                raise ValueError(f'Narration changed while packing {name}')
        write(script/'takes/index.json', dict(takes=selected))
    result = json.loads(subprocess.check_output([ROOT/'pulse','score',script/'film.pulse']))
    if semantic_cut(result) != semantic_cut(scene['score']):
        raise ValueError('The portable Pulse script changed the checked cut. Keep the originals and inspect the source references.')
    return script/'film.pulse'
