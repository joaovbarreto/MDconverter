from __future__ import annotations

from dataclasses import dataclass, field


class ConversionError(Exception):
    """Falha esperada, com mensagem pronta para mostrar ao usuario."""


@dataclass
class Conversion:
    markdown: str
    details: str = ""
    warnings: list[str] = field(default_factory=list)
