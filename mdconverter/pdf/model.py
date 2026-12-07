from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class Char:
    c: str
    x0: float
    y0: float
    x1: float
    y1: float
    ox: float
    oy: float
    size: float
    font: str
    bold: bool
    italic: bool
    mono: bool = False
    sup: bool = False
    link: str | None = None


@dataclass
class Run:
    """Trecho de texto com um unico estilo (codigo/negrito/sobrescrito/link)."""

    text: str
    code: bool = False
    bold: bool = False
    sup: bool = False
    link: str | None = None


@dataclass
class Line:
    chars: list[Char]
    page: int
    soft_hyphen_end: bool = False
    bullet_x0: float | None = None

    def __post_init__(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        chars = self.chars
        self.x0 = min(ch.x0 for ch in chars)
        self.x1 = max(ch.x1 for ch in chars)
        self.y0 = min(ch.y0 for ch in chars)
        self.y1 = max(ch.y1 for ch in chars)
        oys = sorted(ch.oy for ch in chars)
        self.baseline = oys[len(oys) // 2]
        visible = [ch for ch in chars if not ch.c.isspace()] or chars
        prose = [ch for ch in visible if not ch.mono] or visible
        sizes: dict[float, int] = {}
        for ch in prose:
            key = round(ch.size * 2) / 2
            sizes[key] = sizes.get(key, 0) + 1
        self.size = max(sizes.items(), key=lambda kv: (kv[1], kv[0]))[0]
        self.max_size = max(sizes)
        n = len(visible)
        self.mono_ratio = sum(ch.mono for ch in visible) / n
        self.bold_ratio = sum(ch.bold for ch in visible) / n
        self.italic_ratio = sum(ch.italic for ch in visible) / n
        self.text = "".join(ch.c for ch in chars)

    @property
    def is_mono(self) -> bool:
        return self.mono_ratio >= 0.9

    @property
    def is_bold(self) -> bool:
        return self.bold_ratio >= 0.8

    @property
    def height(self) -> float:
        return self.y1 - self.y0

    def runs(self) -> list[Run]:
        runs: list[Run] = []
        for ch in self.chars:
            code, bold, sup = ch.mono, ch.bold, ch.sup and ch.c.isdigit()
            if ch.c.isspace() and runs and not runs[-1].sup:
                runs[-1].text += ch.c
                continue
            if runs and runs[-1].code == code and runs[-1].bold == bold and runs[-1].sup == sup \
                    and runs[-1].link == ch.link:
                runs[-1].text += ch.c
            else:
                runs.append(Run(ch.c, code, bold, sup, ch.link))
        return runs


@dataclass
class Row:
    """Linha visual: um ou mais campos lado a lado na mesma altura.

    Cada campo e uma lista de segmentos (linhas do PDF) unidos por espaco; campos
    diferentes sao separados por " | " (ex.: "Operador: X | Cliente: Y").
    """

    fields: list[list[Line]]
    page: int
    marker: str | None = None
    marker_x0: float | None = None
    badge: str | None = None
    sep: str = " | "  # separador entre campos (": " em listas rotulo-valor)

    def __post_init__(self) -> None:
        self.refresh()

    @property
    def segments(self) -> list[Line]:
        return [seg for f in self.fields for seg in f]

    def refresh(self) -> None:
        segs = self.segments
        self.x0 = min(s.x0 for s in segs)
        self.x1 = max(s.x1 for s in segs)
        self.y0 = min(s.y0 for s in segs)
        self.y1 = max(s.y1 for s in segs)
        main = max(segs, key=lambda s: len(s.text.strip()))
        self.baseline = main.baseline
        self.size = max(s.size for s in segs)
        total = sum(len(s.text.strip()) for s in segs) or 1
        self.mono_ratio = sum(s.mono_ratio * len(s.text.strip()) for s in segs) / total
        self.bold_ratio = sum(s.bold_ratio * len(s.text.strip()) for s in segs) / total
        self.italic_ratio = sum(s.italic_ratio * len(s.text.strip()) for s in segs) / total
        self.soft_hyphen_end = segs[-1].soft_hyphen_end
        self.bullet_x0 = segs[0].bullet_x0

    @property
    def is_fields(self) -> bool:
        return len(self.fields) > 1 and self.sep == " | "

    @property
    def text(self) -> str:
        return self.sep.join(" ".join(s.text.strip() for s in f) for f in self.fields)

    @property
    def is_mono(self) -> bool:
        first = next((ch for ch in self.segments[0].chars if not ch.c.isspace()), None)
        return self.mono_ratio >= 0.9 and first is not None and first.mono

    @property
    def is_bold(self) -> bool:
        return self.bold_ratio >= 0.8

    def runs(self) -> list[Run]:
        out: list[Run] = []
        for fi, f in enumerate(self.fields):
            if fi:
                out.append(Run(self.sep))
            for si, seg in enumerate(f):
                if si:
                    out.append(Run(" "))
                out.extend(seg.runs())
        return out


@dataclass
class Table:
    rows: list[list[str]]
    x0: float
    y0: float
    x1: float
    y1: float
    page: int
    ncols: int = 0
    kind: str = "table"  # "cards": fileira de indicadores, vira lista "- **valor** — legenda"

    def __post_init__(self) -> None:
        self.ncols = max((len(r) for r in self.rows), default=0)


@dataclass
class Block:
    kind: str  # heading | para | item | code | table | fields | note
    page: int
    runs: list[Run] = field(default_factory=list)
    level: int = 0
    marker: str = ""
    code_lines: list[str] = field(default_factory=list)
    table: Table | None = None
    x0: float = 0.0
    x1: float = 0.0
    text_x0: float = 0.0
    y0: float = 0.0
    y1: float = 0.0
    last_baseline: float = 0.0
    last_x1: float = 0.0
    size: float = 0.0
    code_raw: list[tuple[float, str, float]] = field(default_factory=list)
    bold_line: bool = False
    soft_end: bool = False
    toc: bool = False

    def plain(self) -> str:
        return "".join(r.text for r in self.runs).strip()
