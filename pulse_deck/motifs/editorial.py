"""Map annotation treatments for the two editorial styles."""
from .base import Motif


class Newsroom(Motif):
    name = "vox"

    def map_pin(self, x, y, width, height, color):
        return (f'<rect x="{x}" y="{y}" width="{width}" height="{height}" fill="{self.colors["marker"]}"/>'
                f'<path d="M{x} {y+height}h{width}" stroke="{color}" stroke-width="4"/>')


class Aviation(Motif):
    name = "wendover"

    def map_pin(self, x, y, width, height, color):
        return (f'<rect x="{x}" y="{y}" width="{width}" height="{height}" fill="{self.colors["paper"]}"/>'
                f'<path d="M{x} {y}v{height}" stroke="{color}" stroke-width="5"/>')


VOX = Newsroom()
WENDOVER = Aviation()
