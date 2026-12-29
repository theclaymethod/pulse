"""Build offline launch storyboards from Pulse's native film frames."""
from pathlib import Path
from base64 import b64encode
from html import escape
import subprocess

root = Path(__file__).resolve().parents[1]
out = root / 'out/pulse-v1'
out.mkdir(parents=True, exist_ok=True)
compiler = root / 'bin/pulse'
films = root / 'pulse/films'
demo = root / 'pulse/prototypes/reflow'
wheel = films / 'orbits/straight.pulse'
ride = films / 'intercut/ride.pulse'


def run(*args):
    subprocess.run(args, check=True, cwd=root)


def frames():
    for f in [220, 440, 580]:
        run(compiler, 'render', wheel, '--stills', out/'wheel', '--at', f'f{f}')
    run('python3', demo/'pack.py', out/'reflow')
    for skin in ('welch', 'xkcd'):
        run(compiler, 'render', out/f'reflow/{skin}.pulse', '--backend', 'ffmpeg',
            '-o', out/f'reflow/{skin}.mp4')
    run(compiler, 'project', ride, '-o', out/'ride', '--movie')
    (out/'frames').mkdir(exist_ok=True)
    for film, name in [('ride/cut','ride'), ('reflow/xkcd','sketch'), ('reflow/welch','dark')]:
        run('ffmpeg','-v','error','-y','-i',out/f'{film}.mp4','-vf','select=eq(mod(n\\,45)\\,20)',
            '-fps_mode','vfr',out/f'frames/{name}-%02d.png')


def line(source, prefix):
    return next(s.strip() for s in source.read_text().splitlines() if s.strip().startswith(prefix))


def board():
    routes = [
        ('The impossible line', 'Let the viewer solve a puzzle, then show the two lines that directed it.', [
            (0,'wheel/f220','“A pen on a wheel draws this.” Follow the red tip. Start with the wheel already moving.'),
            (3,'wheel/f440','“Increase the wheel’s radius to half the ring. What will it draw?” Hold the empty circle.'),
            (8,'wheel/f580','“A straight line.” Follow the pen left. Drop the sound for the instant it reaches the rim.'),
            (11,'code','Pull back. The line becomes the underline beneath the question. Show the pause the author wrote.',
             [line(wheel,'ask '),line(wheel,'think ')]),
            (16,'code','“The compiler checks the path.” Show the real constraint that keeps the pen on the diameter.',
             [line(wheel,'expect wheel.pen')]),
            (21,'end','The pen stops beside the name. “Pulse. Write what you want someone to understand.”')]),
        ('One word, two drawings', 'Make the spoken word “covers” land on the same pixel in two designs.', [
            (0,'sketch-01','A single keystroke. “When I type A, what does the screen actually get?”'),
            (3,'sketch-05','The outline meets the pixel grid. Push in toward one square on the diagonal.'),
            (6,'code','“Give the phrase a name.” Underline fill as the narrator reaches “covers”.',
             [line(demo/'lesson.pulse','say "The rasterizer'),line(demo/'lesson.pulse','grow steps.coverage')]),
            (11,'sketch-06','“Now change the drawing.” Hold the frame and its recording exactly still.'),
            (14,'dark-06','Match cut to gold on black. Replay the phrase. The same edge fills on the same word.'),
            (18,'end','Carry the gold pixel into the period. “Pulse. One script. Two designs.”')]),
        ('The elevator edit', 'Follow one spoken cue across a Bloodshot scene, an inserted clip and a live graph.', [
            (0,'ride-04','“Eight floors up.” Start at the top of the shaft. Let the lift drop on a mechanical click.'),
            (3,'ride-06','“Five down. How far did you travel?” Hold on floor three long enough to make a guess.'),
            (7,'code','“This elevator was built in Bloodshot.” Highlight the two named positions and their spoken cue.',
             [line(ride,'car = scene'),line(ride,'drive car from ground')]),
            (11,'ride-08','Cut into the standalone tally clip. The rising line retraces the elevator’s climb.'),
            (15,'ride-12','“Thirteen floors traveled. Three floors higher.” Return to the live graph for the sum.'),
            (21,'end','The last point becomes the period. “Pulse. Direct a scene with a sentence.”')])
    ]
    sections=[]
    for i,(title,idea,shots) in enumerate(routes):
        cards=[]
        for start,asset,caption,*extra in shots:
            if asset=='end':
                visual='<div class="end"><strong>Pulse<span>.</span></strong><div>v1</div></div>'
            elif asset=='code':
                text='\n\n'.join(extra[0])
                visual='<pre>'+escape(text)+'</pre>'
            else:
                file=out/((asset if '/' in asset else 'frames/'+asset)+'.png')
                visual='<img alt="'+escape(caption)+'" src="data:image/png;base64,'+b64encode(file.read_bytes()).decode()+'">'
            cards.append(f'<figure>{visual}<figcaption><time>0:{start:02}</time> {escape(caption)}</figcaption></figure>')
        sections.append(f'<section id="r{i}"'+(' hidden' if i else '')+f'><p>{idea}</p><article>{"".join(cards)}</article></section>')
    selector=''.join(f'<option>{title}</option>' for title,_,_ in routes)
    html=(Path(__file__).with_name('boards.html.in').read_text()
          .replace('OPTIONS',selector).replace('SECTIONS',''.join(sections)))
    (out/'storyboards.html').write_text(html)


if __name__ == '__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--render',action='store_true',help='Render all source films into a fresh out/pulse-v1 before assembling.')
    if parser.parse_args().render:
        frames()
    board()
