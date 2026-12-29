"""Find an editing operation, its typed inputs and a working example in the installed library."""
import argparse
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parent
EXE = ROOT/'pulse'

# Intent and examples are editorial. Signatures, defaults, styles and controls come from the compiler.
ENTRIES = {
    'triangular_array': ('Prove a triangular sum by rotating a copy into a rectangle',
                         'films/library/stairs.pulse', 'count', 'Draw rows, pair the halves, measure the rectangle and reveal the sum.'),
    'balance': ('Explain torque by balancing unequal stacks on a lever', 'films/library/lever.pulse', 'result',
                'Changing either distance updates the two turning effects and tilts the beam.'),
    'canal_routes': ('Compare travel time by sea with a shortcut through a canal on a schematic map',
                     'films/library/canal.pulse', 'reckon', 'Trace two routes, reveal the wait and highlight the faster journey.'),
    'thrust_path': ('Open a thrust bearing and follow the load through the contacts',
                    'films/library/bearing.pulse', 'cutaway.spin', 'Separate the rings, seat them and turn the loaded shaft in 3D.'),
    'teardown': ('Separate, inspect and reassemble a posed diagram or scene', 'films/library/stairs.pulse', 'proof.separate',
                 'Visit a second pose on a line, hold it still for inspection and return on the next cue.'),
    'predict_pose': ('Ask a question, protect a channel and answer by driving a pose',
                     'films/odd/borders.pulse', 'first.show', 'Wait for a prediction before revealing the next layer.'),
    'controlled_pair': ('Compare a trial with a fixed reference at matching scale',
                        'films/library/lever.pulse', 'test.compare', 'In a stacked layout, change one independent variable on a spoken cue.'),
    'graduated_strip': ('Find a fraction of a changing whole on a number line', 'films/halfway/trails.pulse', 'creek',
                        'Travel to the quarter, halfway or end pose. Track the cursor and reveal the nearest mark.'),
    'play_to': ('Play a marked recording to a key during a line', 'films/studio/scrub.pulse', 'play.show',
                'One shot, one cue and a forward drive. Override the start, destination and fill.'),
    'predict_and_watch': ('Ask for a prediction, pause, then insert a complete experiment with sound',
                          'films/intercut/twins.pulse', 'test.result', 'The source mix replaces host speech for the duration of the test.'),
    'compare_motion': ('Compare two motions at equal scale and time', 'films/rolling/path.pulse', 'roll.compare',
                       'A matched row drives both panels on one cue. For a fixed reference use keep, as in the example.'),
    'tile_floor': ('Vary one dimension and measure area beside a reference', 'films/squares/estimate.pulse', 'count',
                   'A named pose sets one dimension. Derived tile counts follow on every frame.'),
    'predict': ('Protect a prediction while the viewer thinks', 'films/squares/double.pulse', 'bid.guess',
                'Lock the answer until the pause ends.'),
    'demonstrate': ('Test a prediction by changing one variable', 'examples/dispatch.pulse', 'first.show',
                    'A timed reveal follows the protected question.'),
    'round_trip': ('Trace a journey and compare signed displacement with distance', 'films/intercut/ride.pulse', 'sum',
                   'The chart binds position and distance to its two legs.'),
    'measure': ('Track a part of a rolling wheel and compare two vertical components', 'examples/two-pens.pulse', 'proof.detail',
                'A close view and staggered arrows share a named spoken cue.'),
    'spread': ('Arrange diagrams in a row below a heading', 'films/graphics/type.pulse', 'start.open',
               'Set the panel names and the gap. Each piece stays addressable.'),
    'introduce': ('Move from a heading to a comparison', 'films/graphics/type.pulse', 'start.open',
                  'The reveal follows the second caption and staggers the two drawings.'),
}
OPERATIONS = (
    ('label', 'Track a moving part with a label', 'films/rolling/path.pulse', 'line',
     'label rim.pen "Level" during level from left', 'Choose line or sketch. The ring tracks a public point through the cue.'),
    ('insert', 'Insert a complete scene with optional source audio', 'films/intercut/ride.pulse', 'tally',
     'insert legs as tally audio source reveals guess', 'A fresh instance plays once at native speed. The previous camera and state resume.'),
    ('cutaway', 'Cover a narrated phrase with a silent cutaway', 'films/intercut/ride.pulse', 'endpoint',
     'insert ruler from 200ms during net', 'Keep speech and captions. Trim the tail at 1×.'),
    ('drive', 'Land an editable scene on a word and hold the key', 'films/intercut/ride.pulse', 'drop',
     'drive car from summit to landing before arrival over 400ms', 'Retain original easing. Use during to fit a passage to a phrase.'),
    ('retake', 'Fit a marked recording to a longer reading', 'films/studio/tempo.pulse', 'repeat',
     'drive screen from ready to headline during again', 'Compare tempo-longer.pulse. One extra word gives the same passage 36 frames instead of 24.'),
    ('pose', 'Drive a bundle of controls on a painter or library subject', 'films/squares/estimate.pulse', 'count',
     'pose plan.pieces = (split = 1)', 'Drive a named pose with smooth, linear, in or out easing.'),
    ('return', 'Return to the same camera without rewinding the subject', 'films/studio/scrub.pulse', 'navigate',
     'return to play.show', 'Reuse the framing of the referenced view. Each new instance has a separate clock.'),
    ('compare', 'Compare at equal scale while holding every other input fixed', 'films/squares/estimate.pulse', 'deepen',
     'keep plan fixed except down', 'Use match scale on a row, column or grid to share units and align cells.'),
    ('cell', 'Cite a table cell in speech and a checked claim', 'films/squares/estimate.pulse', 'price',
     'let side = cell(rooms, floor, side)', 'Pin the local table. A revised quantity propagates into speech and dependent controls.'),
)


def compiled(*args):
    return json.loads(subprocess.check_output([EXE, *args]))


def entry(name, kind, summary, file, turn, motion, **extra):
    source = ROOT/file
    return dict(name=name, kind=kind, intent=summary, example=str(source), turn=turn, motion=motion, **extra)


def entries():
    for name, summary, file, turn, sample, motion in OPERATIONS:
        yield entry(name, 'direction', summary, file, turn, motion, example_line=sample)
    for path in sorted((ROOT/'templates').glob('*.pulse')):
        for template in compiled('templates', path)['templates']:
            name = template['name']
            title, file, turn, motion = ENTRIES.get(name, (name, str(path), '', ''))
            call = re.search(rf'^use {re.escape(name)} as \w+(?:\n[ \t]+[^\n]+)*',
                             (ROOT/file).read_text(), re.MULTILINE)
            yield entry(name, 'template', title, file, turn, motion, definition=str(path),
                        import_line=f'import "std:{path.stem}"', example_use=call[0] if call else None,
                        definition_line=template['line'], inputs=template['inputs'])
    graphics = compiled('graphics')
    for name in graphics['kinds']:
        yield entry(name, 'graphic', name.replace('_',' '), 'films/graphics/type.pulse', 'start.open',
                    'Animate the whole layer with progress and opacity. Use a painter for editable parts.',
                    styles=graphics['styles'], aspects=graphics['aspects'], inline=name in graphics['inline'],
                    fields=graphics['rows'].get(name), overrides=['progress', 'opacity', 'style', 'aspect', 'take'])


def main(args):
    cli = argparse.ArgumentParser(prog='pulse catalog', description=__doc__)
    cli.add_argument('terms', nargs='*')
    cli.add_argument('--kind', choices=('direction','template','graphic'))
    cli.add_argument('--details', action='store_true', help='Include the example cast and all public controls')
    cli.add_argument('--preview', type=Path, help='Render the unique example passage, with sound when recorded')
    opt = cli.parse_args(args)
    phrase = ' '.join(opt.terms).lower()
    terms = set(re.findall('[a-z0-9]+', phrase)) - {'a','at','the','an','to','of','on','for','with','and'}
    matches = []
    for item in entries():
        if opt.kind and item['kind'] != opt.kind:
            continue
        target = ' '.join([item['name'], item['intent'], item['motion'], item.get('import_line', '')]).lower()
        rank = sum(1 for token in terms if token in target)
        if not terms or rank:
            matches.append((rank + 2*int(phrase in item['intent'].lower()),item))
    exact = [m for m in matches if m[1]['name'] == phrase]
    results = [m[1] for m in sorted(exact or matches, key=lambda m: -m[0])]
    if opt.details:
        cache = {}
        for item in results:
            file = item['example']
            if not item['turn']:
                continue
            if file not in cache:
                cache[file] = compiled('parts',file)['cast']
            item['cast'] = cache[file]
    if opt.preview:
        if len(results) != 1 or not results[0]['turn']:
            cli.error('Select a single entry with a named example turn for --preview')
        item = results[0]
        if item['kind'] == 'graphic':
            cli.error('Graphic entries share an authoring example. Preview its spread or introduce template instead.')
        item['preview'] = compiled('preview',item['example'],'--turn',item['turn'],'-o',opt.preview)
    print(json.dumps(dict(schema='pulse.catalog/1', query=phrase, results=results), indent=2))
    return 0
