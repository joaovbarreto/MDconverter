"""Utilitarios de Markdown compartilhados por todos os conversores."""

from __future__ import annotations

import re

# O Read do Claude Code ja truncou linhas acima de 2000 caracteres; ficamos bem abaixo.
MAX_LINE = 1000
MAX_TABLE_ROW = 1500


_ADDRESS_PREFIX = re.compile(r"^(?:https?://|mailto:|tel:)?(?:www\.)?", re.IGNORECASE)


def _bare_address(address: str) -> str:
    return _ADDRESS_PREFIX.sub("", address.strip()).rstrip("/").lower()


def markdown_link(label: str, address: str | None, shown: str | None = None) -> str:
    """`[texto](endereco)`. Quando o texto visivel ja e o proprio endereco, fica so o texto.

    `label` e o texto ja formatado (negrito/codigo); `shown`, o texto visivel puro.
    """
    address = (address or "").strip()
    if not address or address.startswith("#"):
        return label
    visible = (label if shown is None else shown).strip("<>()[]\"'“”‘’ ")
    if _bare_address(visible) == _bare_address(address):
        return label
    if " " in visible and _bare_address(visible.replace(" ", "")) == _bare_address(address):
        # endereco visivel quebrado no fim da linha ("androi d.pdf"): vale o endereco do link
        return label.replace(visible, address) if visible in label else address
    if not label.startswith("`"):
        label = label.replace("[", "\\[").replace("]", "\\]")
    target = f"<{address}>" if re.search(r"[\s()<>]", address) else address
    return f"[{label}]({target})"


def inline_code(text: str) -> str:
    if not text:
        return ""
    longest = max((len(m) for m in re.findall(r"`+", text)), default=0)
    fence = "`" * (longest + 1)
    pad = " " if text.startswith("`") or text.endswith("`") else ""
    return f"{fence}{pad}{text}{pad}{fence}"


def code_fence(code: str, lang: str = "") -> str:
    longest = max((len(m) for m in re.findall(r"`{3,}", code)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}{lang}\n{code.rstrip()}\n{fence}"


def escape_cell(text: str) -> str:
    text = re.sub(r"\s*\n\s*", " <br> ", str(text).strip())
    text = re.sub(r"(?<!\\)\|", r"\\|", text)
    return re.sub(r"[ \t]+", " ", text)


def render_table(rows: list[list[str]], header: bool = True) -> str:
    """Tabela GFM; se uma linha ficaria longa demais, usa um registro por linha."""
    rows = [[escape_cell(c) for c in r] for r in rows]
    rows = [r for r in rows if any(c for c in r)]
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    keep = [k for k in range(width) if any(r[k] for r in rows)]
    rows = [[r[k] for k in keep] for r in rows]
    width = len(keep)
    if width == 1:
        return "\n".join(f"- {r[0]}" for r in rows)
    head = rows[0] if header else [f"Coluna {k + 1}" for k in range(width)]
    body = rows[1:] if header else rows
    lines = ["| " + " | ".join(head) + " |", "|" + "|".join(["---"] * width) + "|"]
    lines += ["| " + " | ".join(r) + " |" for r in body]
    if max(len(ln) for ln in lines) <= MAX_TABLE_ROW:
        return "\n".join(lines)
    return _records(head, body)


def _records(head: list[str], body: list[list[str]]) -> str:
    names = [h or f"Coluna {k + 1}" for k, h in enumerate(head)]
    out = []
    for n, row in enumerate(body, 1):
        out.append(f"**Registro {n}**")
        out += [f"- {name}: {value}" for name, value in zip(names, row) if value]
        out.append("")
    return "\n".join(out).strip()


def _wrap(line: str, limit: int) -> list[str]:
    out = []
    while len(line) > limit:
        window = line[:limit]
        cut = max(window.rfind(". "), window.rfind("? "), window.rfind("! "), window.rfind("; "))
        if cut < limit // 3:
            cut = window.rfind(" ")
        if cut < limit // 3:
            cut = limit - 1
        out.append(line[:cut + 1].rstrip())
        line = line[cut + 1:].lstrip()
    out.append(line)
    return out


def finalize(markdown: str) -> str:
    """Normaliza o Markdown final: sem espacos sobrando, sem linhas longas demais."""
    out: list[str] = []
    fence: str | None = None
    for line in markdown.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = line.rstrip()
        stripped = line.lstrip()
        m = re.match(r"(`{3,}|~{3,})", stripped)
        if m and (fence is None or stripped.startswith(fence)):
            fence = None if fence else m.group(1)
            out.append(line)
            continue
        if len(line) <= MAX_LINE or stripped.startswith("|"):
            out.append(line)
            continue
        if fence:
            out += _wrap(line, MAX_LINE)
            continue
        indent = line[: len(line) - len(stripped)]
        bullet = re.match(r"([-*+]|\d+[.)])\s+", stripped)
        cont = indent + (" " * len(bullet.group(0)) if bullet else "")
        parts = _wrap(stripped, MAX_LINE - len(cont))
        out.append(indent + parts[0])
        out += [cont + p for p in parts[1:]]
    text = "\n".join(out)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text + "\n"
