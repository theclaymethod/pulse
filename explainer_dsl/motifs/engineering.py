"""An exploded assembly with projected surfaces and screen-aligned callouts."""
from .base import Motif, Stage


class Engineering(Motif):
    name = "real_engineering"
    em = .68


ENGINEERING = Engineering()


def _surface(index: int, count: int) -> str:
    """Draw in part coordinates. The same projection applies to every etched detail."""
    if index == 0:
        paths = ''.join(f'<path d="M{50 + indent} {y}h{length}"/>'
                        for y, indent, length in [(46, 0, 85), (67, 24, 140), (88, 24, 100),
                                                  (109, 46, 152), (130, 46, 80), (151, 24, 115), (172, 0, 65)])
        return f'<g stroke="#285469" stroke-width="8">{paths}</g>'
    if index == count - 1:
        return (''.join(f'<rect x="{x}" y="38" width="78" height="134" rx="4" fill="#203545"/>'
                        for x in (33, 121, 209)) +
                ''.join(f'<path d="M{x} 17h12 M{x} 193h12" stroke="#293f49" stroke-width="8"/>'
                        for x in range(32, 290, 24)) +
                '<path d="M136 141l16-43 15 12 13-34v65z" fill="#ffcb81"/>')
    tracks = ''.join(f'<path d="M{x} {y}h{dx}l{dy} {dy}h{dx}" fill="none"/><circle cx="{x}" cy="{y}" r="3"/>'
                     for x, dx in ((39, 34), (281, -34)) for y, dy in ((48, 26), (77, 14), (133, -14), (162, -26)))
    return (f'<g stroke="#edc991" stroke-width="3">{tracks}</g>'
            '<rect x="106" y="54" width="108" height="102" rx="5" fill="#122533" stroke="#cae3de" stroke-width="3"/>'
            '<rect x="120" y="67" width="80" height="76" fill="#385566"/>'
            '<path d="M137 104l17 16 33-34" fill="none" stroke="#ffca80" stroke-width="8"/>')


@ENGINEERING.stage("flow", share=.82, owns_content=True)
def exploded_layers(scene: Stage) -> str:
    nodes = scene.card["nodes"]
    n = len(nodes)
    # A common viewBox keeps the angle, strokes and labels consistent across formats.
    height = 820 if n == 3 else 630
    spacing = (height - 288) / (n - 1)
    parts = [f'<svg width="100%" height="100%" viewBox="0 0 940 {height}">',
             f'<path d="M34 114v{height-288} M307 254v{height-288} M550 105v{height-288}" '
             'stroke="#acc6cf" stroke-width="2" stroke-dasharray="6 8" opacity=".6"/>']
    for i in reversed(range(n)):
        y = 144 + spacing * i
        top, edge, side = (("#f5ead4", "#a99e88", "#d4c5ae") if not i else
                           ("#f7b760", "#a36030", "#db8738") if i == n-1 else
                           ("#427884", "#2c4b58", "#5f94a3"))
        motion = label = line = ""
        if scene.animate:
            offset = (height / 2 - y) * .81
            motion = f' style="--offset:{offset}px;animation:separate 1.35s cubic-bezier(.26,.02,.18,1) both"'
            delay = .72 + .19*i
            line = f' style="animation:leader .55s ease-out {delay}s both"'
            label = f'animation:fadeIn .45s ease-out {delay+.24}s both'
        parts.append(f'<g transform="translate(0 {y})"><g{motion}>'
                     f'<path d="M10 -25L318 115V138L10 -2Z" fill="{edge}"/>'
                     f'<path d="M318 115L576 25V48L318 138Z" fill="{side}"/>'
                     '<g transform="matrix(.9625 .4375 -1.22857 .42857 268 -115)">'
                     f'<rect width="320" height="210" fill="{top}" stroke="#f6eddb" stroke-width="2"/>'
                     f'{_surface(i, n)}')
        for x in (16, 304):
            for v in (16, 194):
                parts.append(f'<circle cx="{x}" cy="{v}" r="6" fill="#162838" stroke="#fff0d2" stroke-width="2"/>')
        parts.append('</g></g>'
                     f'<path d="M513 20l70 -63h55" pathLength="1" stroke="#ffbd65" stroke-width="2" stroke-dasharray="1" fill="none"{line}/>'
                     f'<g style="{label}"><circle cx="513" cy="20" r="6" fill="#ffbd65"/>')
        parts.append(ENGINEERING.text(650, -29, nodes[i].replace("*", ""), 49, span=285, weight=600))
        parts.append('</g></g>')
    return ''.join(parts) + '</svg>'
