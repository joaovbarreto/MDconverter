from __future__ import annotations

import csv
import io
from pathlib import Path

from ..mdtext import finalize, render_table
from ..result import Conversion, ConversionError
from .text import decode_bytes

_DELIMITERS = ";,\t|"


def _guess_delimiter(sample: str) -> str:
    """Separador que aparece o mesmo numero de vezes (e mais de uma) nas primeiras linhas."""
    lines = [ln for ln in sample.splitlines()[:30] if ln.strip()]
    best, best_score = ",", -1.0
    for d in _DELIMITERS:
        counts = [ln.count(d) for ln in lines]
        if not counts or max(counts) == 0:
            continue
        mode = max(set(counts), key=counts.count)
        score = counts.count(mode) / len(counts) + (0.01 * mode if mode else 0)
        if mode > 0 and score > best_score:
            best, best_score = d, score
    return best


def convert_delimited(path: Path) -> Conversion:
    text = decode_bytes(path.read_bytes())
    if not text.strip():
        raise ConversionError("O arquivo está vazio.")
    sample = text[:50000]
    if path.suffix.lower() == ".tsv":
        delimiter = "\t"
    else:
        try:
            delimiter = csv.Sniffer().sniff(sample, delimiters=_DELIMITERS).delimiter
        except csv.Error:
            delimiter = _guess_delimiter(sample)
        if delimiter not in _DELIMITERS:
            delimiter = _guess_delimiter(sample)
    rows = [r for r in csv.reader(io.StringIO(text), delimiter=delimiter) if any(c.strip() for c in r)]
    if not rows:
        raise ConversionError("O arquivo não tem linhas com dados.")
    md = f"# {path.stem}\n\n{render_table(rows)}"
    n = len(rows) - 1
    return Conversion(finalize(md), f"{n} linha" + ("s" if n != 1 else ""))
