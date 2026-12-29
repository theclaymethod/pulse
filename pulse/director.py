"""Propose a checked Pulse cut on a director's existing Bloodshot timeline.

The source parent is never written. The proposal contains a native operation
batch, its required base revision, and an editable, preflighted candidate.
"""
import argparse
import copy
from fractions import Fraction
import json
from pathlib import Path
import re
import tempfile

from editor import write
from media import document, probe, project, relocate_media, sha


def contents(path):
    """Compare links by target even when Bloodshot rebases a candidate's paths."""
    data = document(path)
    def absolute(link):
        return str((path.parent/link).resolve())
    clips = {c['id']: c for c in data['clips']}
    for clip in clips.values():
        if clip.get('pin'):
            clip['pin']['path'] = absolute(clip['pin']['path'])
    return dict(clips=clips,
                media={k: relocate_media(v,absolute) for k,v in data['media'].items()},
                markers=data.get('markers', {}))


def check_inputs(folder, baseline):
    """A parent revision alone does not identify the files its clips point at."""
    def local(path):
        source = (folder/path).resolve(strict=True)
        if not source.is_relative_to(folder):
            raise ValueError(f'Keep {path} inside the source-linked cut before placing it.')
        return source

    for name, digest in baseline['files']['native'].items():
        if sha(local(Path('native')/name)) != digest:
            raise ValueError(f'native/{name} has changed since export. Rebuild from its source before making a patch.')
    links = baseline['links']
    if not links:
        return
    # An artist may have graded a child before --revise. Use the actual packaged
    # pin, not the writer's original one or the pre-merge editing baseline.
    pins = document(folder/'pulse/locations.json')['pins']
    observed = {}
    for name, bundle in links.items():
        if name not in pins or pins[name]['path'] != bundle['path']:
            raise ValueError(f'No checked source for {name}. Re-export this cut with pulse project.')
        if bundle['path'] not in observed:
            data = {key: local(path) for key, path in bundle.items()}
            observed[bundle['path']] = probe(**data)['digest']
        if observed[bundle['path']] != pins[name]['packaged']:
            raise ValueError(f'The linked source for {name} changed after export. Use project --revise to check the edit before placing it.')


def scoped(folder, prefix, at, track):
    """Include only the generated tracks. Extra parent artwork stays with its owner."""
    baseline = document(folder/'generated.json')
    receipt = document(folder/'conform.json')
    if baseline.get('schema') != 'pulse.edit/1' or receipt.get('schema') != 'pulse.conform/1':
        raise ValueError('Use the output of pulse project or deliver as the cut.')
    path = folder/'project.json'
    meta = project('validate', path, '--preflight')
    if receipt['revision'] != meta['revision']:
        raise ValueError('The Pulse project has changed. Recheck it with project --revise before making a patch.')
    check_inputs(folder, baseline)
    source = contents(path)
    generated = baseline['project']
    clips, media, markers = {}, {}, {}
    for original in generated['clips']:
        c = copy.deepcopy(source['clips'][original['id']])
        if c.get('group') or c.get('matte') or c.get('transition'):
            raise ValueError(f"Adopt {c['id']}'s group, matte or transition in its source before placing the cut.")
        c.update(id=prefix+c['id'], src=prefix+c['src'], at=at+c['at'], track=track+c['track'])
        clips[c['id']] = c
    for name in generated['media']:
        link = source['media'][name]
        if not isinstance(link, str) and not (isinstance(link, dict) and link.get('type') == 'comp'):
            raise ValueError(f'Unsupported managed media type for {name}. Use a linked project or movie.')
        media[prefix+name] = link
    for name in generated['markers']:
        markers[prefix+name] = at+meta['markers'][name]
    return dict(clips=clips, media=media, markers=markers), meta, receipt


def propose(before, actual, fresh):
    """Three-way merge by owned ID. Never ripple another layer or a fixed marker."""
    remove, update, add = [], [], []
    for group in ('clips','media','markers'):
        for name in sorted(set(before[group]) | set(fresh[group])):
            old = before[group].get(name)
            now = actual[group].get(name)
            new = fresh[group].get(name)
            if old is None and now is not None:
                raise ValueError(f'{group} {name} already belongs to the director. Choose another --name or supply --previous.')
            if old == new:
                # A purely visual trim of this existing element is independent if
                # no corresponding change is proposed. Do not adopt a new clock.
                if now == old:
                    continue
                if group == 'clips' and now and all(now.get(k) == old.get(k) for k in
                        ('src','at','in','duration','audio','video','speed','ramp','track','clock','audio_offset_samples')):
                    continue
            if now != old and now != new:
                raise ValueError(f"Conflict on {group} {name}. Director {json.dumps(now)}. Pulse {json.dumps(new)}. "
                                 "The parent is unchanged. Adopt the hand edit in Pulse or restore that element before replacing it.")
            if now == new:
                continue
            if group == 'clips':
                if now is not None:
                    remove.append(dict(op='remove',id=name,ripple=False))
                if new is not None:
                    add.append(dict(op='add',clip=new))
            elif group == 'media':
                for c in actual['clips'].values():
                    if c.get('src') == name and c['id'] not in before['clips']:
                        raise ValueError(f"Director clip {c['id']} depends on {name}. Give it a separate media link first.")
                if new is None:
                    update.append(dict(op='unmedia',id=name))
                else:
                    update.append(dict(op='media',id=name,path=new if isinstance(new,str) else new['path']))
            else:
                if now is not None:
                    remove.append(dict(op='unmarker',name=name))
                if new is not None:
                    add.append(dict(op='marker',name=name,at=new))
    return remove+update+add


def sample(path, receipt, at, prefix):
    """Recheck every moved project sample at its new presentation frame."""
    count = 0
    for p in receipt['placements']:
        if p.get('method') != 'project.sample':
            continue
        name = prefix+p['clip']
        for start in range(p['at'],p['end'],16384):
            end = min(start+16384,p['end'])
            rows = project('sample',path,'--clip',name,'--from',str(at+start),'--to',str(at+end))
            cols = rows['columns']
            k = cols.index('comp_frame' if 'comp_frame' in cols else 'picture')
            actual = [(r[0],r[k]) for r in rows['rows']]
            expected = [(at+f,p['displayed'][f-p['at']]) for f in range(start,end)]
            if actual != expected:
                raise ValueError(f"{name} changed its timing on the director's timeline at f{at+start}..f{at+end}.")
            count += end-start
    return count


def main(args):
    cli = argparse.ArgumentParser(prog='pulse patch', description=__doc__)
    cli.add_argument('cut',type=Path,help='Checked project or delivery directory')
    cli.add_argument('--parent',type=Path,required=True,help='Existing Bloodshot project.json')
    cli.add_argument('--name',help='Owner prefix for this placement, e.g. lesson')
    cli.add_argument('--at',help='First presentation frame f120 or an existing marker')
    cli.add_argument('--track',type=int,help='First track occupied by this cut')
    cli.add_argument('--previous',type=Path,help='Prior patch directory when revising this placement')
    cli.add_argument('--base',help='Require this exact Bloodshot project revision')
    cli.add_argument('-o','--out',required=True,type=Path,help='New directory containing the proposal')
    opt = cli.parse_args(args)
    if opt.out.exists() or opt.out.is_symlink():
        cli.error('Choose a new output directory. No existing project will be replaced.')
    old = document(opt.previous/'patch.json') if opt.previous else {}
    if opt.previous and old.get('schema') != 'pulse.patch/1':
        cli.error('Use an earlier pulse.patch/1 directory as --previous')
    name = opt.name or old.get('name')
    if not name or not re.fullmatch('[A-Za-z][A-Za-z0-9_]{0,31}',name) or (old and name!=old['name']):
        cli.error('Use a simple --name and keep it across revisions.')
    parent = opt.parent.resolve(strict=True)
    cut = opt.cut.resolve(strict=True)
    checked = project('validate',parent,'--preflight')
    base = checked['revision']
    if opt.base and opt.base != base:
        cli.error(f'The director project changed. Expected {opt.base}, found {base}. Inspect the new revision.')
    anchor = opt.at or old.get('anchor','')
    at = checked['markers'].get(anchor)
    if at is None and re.fullmatch('f[0-9]+',anchor):
        at = int(anchor[1:])
    track = opt.track if opt.track is not None else old.get('track')
    if at is None or track is None or track < 0:
        cli.error('Give --at a frame or existing marker and --track a nonnegative first track.')
    prefix=name+'__'
    incoming, meta, receipt = scoped(cut,prefix,at,track)
    if meta['size'] != checked['size'] or Fraction(meta['rate']) != Fraction(checked['rate']):
        raise ValueError('Match the parent size and frame rate before placing this cut.')
    previous = old.get('managed',dict(clips={},media={},markers={}))
    if any(not key.startswith(prefix) for group in ('clips','media','markers') for key in previous[group]):
        raise ValueError('The previous placement contains IDs outside its namespace.')
    actual = contents(parent)
    ops = propose(previous,actual,incoming)
    opt.out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=opt.out.parent) as tmp:
        work = Path(tmp)
        plan = work/'ops.json'
        target = work/'project.json'
        write(plan,ops)
        changed = project('apply',parent,'--base',base,'--ops',plan,'--preflight','--compact','-o',target)
        result = project('validate',target,'--preflight')
        for group, rows in actual.items():
            saved = contents(target)[group]
            for key, value in rows.items():
                if key not in previous[group] and saved.get(key) != value:
                    raise ValueError(f'Patch would change the director’s {group} {key}. Keep this layer separate.')
        samples = sample(target,receipt,at,prefix)
        if project('validate',parent)['revision'] != base:
            raise ValueError('The director project changed while preparing the proposal. Recheck the new revision.')
        write(work/'patch.json',dict(schema='pulse.patch/1',name=name,anchor=anchor,at=at,track=track,
            base=base,parent=str(parent),candidate=result['revision'],cut=str(cut),revision=meta['revision'],
            managed=incoming,changes=changed['changes'],samples=samples,operations_sha256=sha(plan)))
        work.rename(opt.out)
    print(json.dumps(dict(project=str(opt.out/'project.json'),base=base,operations=len(ops),samples=samples)))
    return 0
