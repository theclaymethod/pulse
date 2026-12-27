from __future__ import annotations

from dataclasses import dataclass, field

from .diagnostics import Span


@dataclass(frozen=True)
class Str:
    value: str
    span: Span


@dataclass(frozen=True)
class Num:
    value: float
    unit: str
    span: Span


@dataclass(frozen=True)
class Ref:
    path: tuple[str, ...]
    span: Span


@dataclass(frozen=True)
class Bin:
    op: str
    left: "Expr"
    right: "Expr"
    span: Span


@dataclass(frozen=True)
class Named:
    name: str
    value: "Expr"
    span: Span


@dataclass(frozen=True)
class Call:
    name: str
    args: tuple["Expr | Named", ...]
    span: Span


@dataclass(frozen=True)
class Tup:
    items: tuple["Expr", ...]
    span: Span


@dataclass(frozen=True)
class Arrow:
    span: Span


Expr = Str | Num | Ref | Bin | Call | Tup
Item = Expr | Arrow | Named


@dataclass(frozen=True)
class Prop:
    name: str
    items: tuple[Item, ...]
    span: Span


@dataclass(frozen=True)
class Beat:
    kind: str
    items: tuple[Item, ...]
    props: tuple[Prop, ...]
    span: Span


@dataclass(frozen=True)
class Capture:
    """Browser steps run by `beat demo capture`. The deck itself never performs them."""
    name: Str
    steps: tuple[Prop, ...]
    span: Span


@dataclass(frozen=True)
class Use:
    name: str
    source: Expr
    span: Span


@dataclass(frozen=True)
class Let:
    name: str
    expr: Expr
    span: Span


@dataclass(frozen=True)
class Voice:
    name: str
    tempo: Num | None
    span: Span


@dataclass(frozen=True)
class Style:
    name: str
    span: Span


@dataclass(frozen=True)
class Theme:
    name: str
    span: Span


@dataclass(frozen=True)
class WelchStage:
    props: tuple[Prop, ...]
    span: Span
    end_line: int


@dataclass(frozen=True)
class Music:
    name: str
    span: Span


@dataclass(frozen=True)
class Emit:
    targets: tuple[Ref, ...]
    span: Span


@dataclass(frozen=True)
class Publish:
    card_id: Str
    span: Span


@dataclass(frozen=True)
class Op:
    name: str
    params: tuple[tuple[str, str], ...]
    returns: str


@dataclass(frozen=True)
class EffectDecl:
    name: str
    ops: tuple[Op, ...]
    span: Span


@dataclass
class Deck:
    title: Str
    span: Span
    aspect: str | None = None
    aspect_span: Span | None = None
    budget: tuple[Num, Num] | None = None
    stmts: list = field(default_factory=list)


@dataclass
class Program:
    effects: list[EffectDecl] = field(default_factory=list)
    captures: list[Capture] = field(default_factory=list)
    deck: Deck | None = None
