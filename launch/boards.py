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
    run(compiler, 'render', wheel, '--backend', 'ffmpeg', '-o', out/'wheel.mp4')
    run('python3', demo/'pack.py', out/'reflow')
    for skin in ('welch', 'xkcd'):
        run(compiler, 'render', out/f'reflow/{skin}.pulse', '--backend', 'ffmpeg',
            '-o', out/f'reflow/{skin}.mp4')
    run('python3', demo/'pack.py', out/'crimson')
    run(root/'pulse/build.sh', '--link', out/'crimson/native')
    run(out/'crimson/native/program', '--blood', '--backend', 'ffmpeg', '-o', out/'crimson/direct.mp4')
    run(root/'launch/themes.sh')
    run(compiler, 'project', ride, '-o', out/'ride', '--movie')
    (out/'frames').mkdir(exist_ok=True)
    for film, name in [('ride/cut','ride'), ('reflow/xkcd','sketch'), ('reflow/welch','dark')]:
        run('ffmpeg','-v','error','-y','-i',out/f'{film}.mp4','-vf','select=eq(mod(n\\,45)\\,20)',
            '-fps_mode','vfr',out/f'frames/{name}-%02d.png')


def line(source, prefix):
    return next(s.strip() for s in source.read_text().splitlines() if s.strip().startswith(prefix))


def board():
    # Each excerpt runs at source speed. Keep the guide track out of the proposed edit.
    clips = {
        'dots': ('wheel', 4056, 4125),
        'line': ('wheel', 4170, 4260),
        'mechanism': ('wheel', 3915, 4005),
        'type': ('reflow/xkcd', 5, 61),
        'row': ('crimson/direct', 0, 120),
        'themes': ('themes/keep-up', 0, 165),
        'gold': ('reflow/welch', 198, 242),
        'drop': ('ride/cut', 150, 190),
        'trace': ('ride/cut', 599, 650),
    }
    for name,(film,start,end) in clips.items():
        run('ffmpeg','-v','error','-y','-ss',str(start/30),'-i',out/f'{film}.mp4',
            '-frames:v',str(end-start),'-an','-c:v','libx264','-crf','17','-pix_fmt','yuv420p',
            '-movflags','+faststart',out/f'{name}.mp4')
    routes = [
        ('Keep up with your agents', 'Three project updates. One decision about what to ship.', [
            (0,'updates','“Three agents finished while you were in a meeting. What’s ready to ship?”'),
            (4,'type','“Here’s the layout change. The four labels slide into a row, making room for the letter.”'),
            (10,'code','“Your agent writes one line for that whole move. That saves tokens.”',
             [line(demo/'lesson.pulse','say "Press'),line(demo/'lesson.pulse','transform steps.reflow')]),
            (15,'bridge','“The Pulse compiler is written in Blood. Set the layouts in Bleed.”'),
            (20,'row','“Bloodshot uses the same code to move between them.” Match the Pulse shot to the standalone scene.'),
            (24,'themes','“Ship the new layout. What’s next?” Cut through every theme, return to Blood, then land on “Pulse. Keep up with your agents.”')]),
        ('The impossible line', '“Which of these dots is moving in a circle?” Let the viewer pick one before showing the path.', [
            (0,'dots','Open on the illusion. Give the viewer two seconds to follow the red dot.'),
            (2,'line','“None of them.” Draw one straight track through the spinning pattern.'),
            (5,'mechanism','“A wheel half the size of its ring does this.” Show the mechanism, then lift it away.'),
            (8,'error','“What if I wrote the wrong size?” Change the ratio from 2 to 3. Pulse catches the pen leaving its track.'),
            (12,'code','Restore the 2. The pen sweeps back along the diameter as the narrator says “straight”.',
             [line(wheel,'change wheel.ratio'),line(wheel,'expect wheel.pen')]),
            (16,'end','The red pen lands beside the name. “Pulse. A language for making explainers.”')]),
        ('One word, two drawings', 'Make the spoken word “covers” land on the same pixel in two designs.', [
            (0,'type','A single keystroke. “When I type A, what does the screen actually get?”'),
            (2,'sketch-05','“A grid of squares.” Follow one edge into one square. Keep the explanation on the single A.'),
            (4,'code','“Give the phrase a name.” Underline fill as the narrator reaches “covers”.',
             [line(demo/'lesson.pulse','say "The rasterizer'),line(demo/'lesson.pulse','grow steps.coverage')]),
            (8,'sketch-06','“Now change the drawing.” Hold the frame and its recording exactly still.'),
            (10,'gold','Match cut to gold on black. Replay the phrase. The same edge fills on the same word.'),
            (14,'end','Carry the gold pixel into the period. “Pulse. One script. Two designs.”')]),
        ('The elevator edit', 'Follow one spoken cue across a Bloodshot scene, an inserted clip and a live graph.', [
            (0,'drop','“Eight floors up. Five down. How far did we go?” Open in motion.'),
            (2,'ride-10','“Three floors higher.” The arrow measures only the gap between the start and finish.'),
            (4,'code','“This elevator was built in Bloodshot.” Highlight the two named positions and their spoken cue.',
             [line(ride,'car = scene'),line(ride,'drive car from ground')]),
            (8,'ride-08','Cut into the standalone tally clip. The rising line retraces the elevator’s climb.'),
            (11,'trace','“Thirteen floors traveled. Three floors higher.” Return to the live graph for the sum.'),
            (15,'end','The last point becomes the period. “Pulse. Direct a scene with a sentence.”')])
    ]
    sections=[]
    for i,(title,idea,shots) in enumerate(routes):
        cards=[]
        for start,asset,caption,*extra in shots:
            if asset in clips:
                data=b64encode((out/f'{asset}.mp4').read_bytes()).decode()
                visual=f'<video aria-label="{escape(caption)}" muted loop playsinline preload="auto" src="data:video/mp4;base64,{data}"></video>'
            elif asset=='updates':
                visual='<div class="updates">'+''.join(
                    '<video muted loop playsinline preload="auto" aria-label="'+name+'" src="data:video/mp4;base64,'+
                    b64encode((out/f'{name}.mp4').read_bytes()).decode()+'"></video>'
                    for name in ('dots','type','trace'))+'</div>'
            elif asset=='bridge':
                visual='<pre><span>Bleed · layout.bleed\n\nColumn → Row\n\n\nBlood · layout.blood\n\n'+escape(line(demo/'placement/layout.blood','pub fn between_slots').rstrip(' {'))+'</span></pre>'
            elif asset=='error':
                visual='<pre><span>change wheel.ratio\n  to <em>3</em> at swap\n  over 1s\n\n<em>Line 43 · T12</em>\nwheel.pen is outside the box at frame 698</span></pre>'
            elif asset=='end':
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
