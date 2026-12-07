from __future__ import annotations

import json
import re

from ..mdtext import code_fence, inline_code, markdown_link, render_table
from .model import Block, Run

_SQL_START = re.compile(
    r"^\s*(SELECT|INSERT\s+INTO|UPDATE|DELETE\s+FROM|WITH|CREATE|ALTER|DROP|TRUNCATE|MERGE|EXEC|EXECUTE|GRANT|BEGIN\s+TRAN)\b",
    re.IGNORECASE,
)
_SQL_BODY = re.compile(r"\b(FROM|INTO|SET|TABLE|VALUES|WHERE|PROCEDURE|VIEW|INDEX|JOIN)\b", re.IGNORECASE)
SUP_OPEN, SUP_CLOSE = "\ue001", "\ue002"
_SMART_QUOTES = str.maketrans({"“": '"', "”": '"', "„": '"', "‘": "'", "’": "'", "´": "'"})


def is_sql(text: str) -> bool:
    m = _SQL_START.match(text)
    return bool(m) and m.group(1).isupper() and (bool(_SQL_BODY.search(text)) or "*" in text)


def split_sql(text: str) -> list[str]:
    parts = re.split(r";\s*(?=(?:SELECT|INSERT|UPDATE|DELETE|WITH|CREATE|ALTER|DROP|TRUNCATE|MERGE|EXEC)\b)", text,
                     flags=re.IGNORECASE)
    out = []
    for k, p in enumerate(parts):
        p = p.strip()
        if not p:
            continue
        out.append(p if k == len(parts) - 1 else p + ";")
    return out


def render_runs(runs: list[Run], allow_bold: bool = True, footnotes: set[str] | None = None) -> str:
    merged: list[Run] = []
    for r in runs:
        if not r.text:
            continue
        if merged and r.text.isspace() and not merged[-1].sup:
            merged[-1].text += r.text
            continue
        if merged and merged[-1].code == r.code and merged[-1].sup == r.sup and merged[-1].link == r.link \
                and (merged[-1].bold == r.bold or r.code):
            merged[-1].text += r.text
        elif merged and merged[-1].text.isspace() and len(merged) > 1 and not r.sup \
                and merged[-2].code == r.code and merged[-2].bold == r.bold and not merged[-2].sup \
                and merged[-2].link == r.link:
            ws = merged.pop().text
            merged[-1].text += ws + r.text
        else:
            merged.append(Run(r.text, r.code, r.bold, r.sup, r.link))
    out = []
    for k, r in enumerate(merged):
        text = re.sub(r"[ ]{2,}", " ", r.text) if not r.code else r.text
        core = text.strip()
        if not core:
            out.append(" " if text else "")
            continue
        lead = " " if text[:1].isspace() else ""
        trail = " " if text[-1:].isspace() else ""
        if r.sup and core.isdigit() and k > 0 and not lead:
            if footnotes is None:
                piece = SUP_OPEN + core + SUP_CLOSE  # resolvido depois, quando as notas forem conhecidas
            else:
                piece = f"[^{core}]" if core in footnotes else f"^{core}"
            out.append(piece + trail)
            continue
        if re.fullmatch(r"[,.;:!?()\[\]]+", core):
            out.append(lead + core + trail)
            continue
        prefix = punct = ""
        if r.link:  # pontuacao nas pontas fica fora do link: "em: [texto](url)."
            m = re.match(r"^([.,;:!?]+\s*)(.+)$", core)
            if m:
                prefix, core = m.group(1), m.group(2)
            m = re.match(r"^(.+?)([.,;:!?]+)$", core)
            if m:
                core, punct = m.group(1), m.group(2)
        if r.code:
            m = re.match(r"^(.{2,}?)([,;:.])$", core)
            if m and m.group(1)[-1] not in ",;:.":
                core, punct = m.group(1), m.group(2) + punct
            piece = inline_code(" ".join(core.split()))
        elif r.bold and allow_bold:
            piece = f"**{core}**"
        else:
            piece = core
        out.append(lead + prefix + markdown_link(piece, r.link, " ".join(core.split())) + punct + trail)
    text = "".join(out)
    text = text.replace("``", "` `") if "```" not in text else text
    # O fundo do codigo inline costuma gerar um espaco falso antes da pontuacao.
    text = re.sub(r"(`) ([,.;:!?)])", r"\1\2", text)
    # Rotulo em negrito colado no valor: "**Situação:**Em" -> "**Situação:** Em".
    text = re.sub(r"(:\*\*)(?=[^\s*|])", r"\1 ", text)
    return re.sub(r"[ ]{2,}", " ", text).strip()


def _code_language(lines: list[str]) -> str:
    text = "\n".join(lines).strip()
    if not text:
        return ""
    if text[0] in "{[" and re.search(r'"\s*:', text):
        return "json"
    if is_sql(text) or all(_SQL_START.match(ln) for ln in lines if ln.strip()):
        return "sql"
    if text.startswith("<") and ("</" in text or "/>" in text):
        return "xml"
    if re.search(r"\b(begin|end;|procedure|function)\b", text, re.IGNORECASE) and ":=" in text:
        return "delphi"
    if re.match(r"^(curl|GET|POST|PUT|PATCH|DELETE)\s", text):
        return "http" if not text.startswith("curl") else "bash"
    return ""


def _reindent_json(text: str) -> list[str]:
    """Reindenta JSON valido mantendo cada token como estava (ex.: 89.90 continua 89.90)."""
    out: list[str] = []
    line = ""
    depth = 0
    in_str = esc = False
    for c in text:
        if in_str:
            line += c
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
            continue
        if c.isspace():
            continue
        if c == '"':
            in_str = True
            line += c
        elif c in "{[":
            line += c
            depth += 1
            out.append(line)
            line = "  " * depth
        elif c in "}]":
            depth -= 1
            if line.strip():
                out.append(line)
            line = "  " * depth + c
        elif c == ",":
            out.append(line + ",")
            line = "  " * depth
        elif c == ":":
            line += ": "
        else:
            line += c
    if line.strip():
        out.append(line)
    # junta "{" + "}" vazios e colchetes curtos numa linha so
    return out


def _pretty_json(lines: list[str]) -> list[str] | None:
    text = "\n".join(lines).translate(_SMART_QUOTES)
    try:
        json.loads(text)
    except ValueError:
        return None
    if len(lines) >= 3 and all(len(ln) <= 160 for ln in lines):
        return [ln.translate(_SMART_QUOTES) for ln in lines]
    return _reindent_json(text)


def code_block(lines: list[str]) -> str:
    while lines and not lines[0].strip():
        lines = lines[1:]
    while lines and not lines[-1].strip():
        lines = lines[:-1]
    lang = _code_language(lines)
    if lang == "json":
        lines = _pretty_json(lines) or [ln.translate(_SMART_QUOTES) for ln in lines]
    elif lang == "sql":
        lines = [stmt for ln in lines for stmt in (split_sql(ln) if ln.count(";") > 1 else [ln])]
    return code_fence("\n".join(lines), lang)


def render_blocks(blocks: list[Block], footnotes: set[str] | None = None) -> list[str]:
    """Converte blocos em pedacos de Markdown (um por bloco; listas ficam juntas)."""
    out: list[str] = []
    i = 0
    while i < len(blocks):
        b = blocks[i]
        if b.kind == "heading":
            text = render_runs(b.runs, allow_bold=False, footnotes=footnotes)
            out.append("#" * b.level + " " + text)
        elif b.kind == "footnote":
            out.append(f"[^{b.marker}]: {render_runs(b.runs, footnotes=footnotes)}")
        elif b.kind == "code":
            lines = [ln for ln in b.code_lines if ln.strip()]
            if len(lines) == 1 and len(lines[0].strip()) <= 100 and not lines[0].strip().startswith(("{", "[", "<")):
                out.append(inline_code(lines[0].strip()))
            else:
                out.append(code_block(b.code_lines))
        elif b.kind == "table" and b.table is not None and b.table.kind == "cards":
            out.append("\n".join(f"- **{value}** — {label}" if label else f"- **{value}**"
                                  for value, label in b.table.rows))
        elif b.kind == "table" and b.table is not None:
            out.append(render_table(b.table.rows))
        elif b.kind == "note":
            out.append(b.marker)
        elif b.kind == "item":
            items = []
            while i < len(blocks) and blocks[i].kind == "item":
                it = blocks[i]
                indent = "  " * it.level
                items.append(f"{indent}{it.marker} {render_runs(it.runs, footnotes=footnotes)}")
                i += 1
            out.append("\n".join(items))
            continue
        elif b.kind == "sql":
            stmts = [st for ln in b.code_lines for st in (split_sql(ln) if ln.count(";") > 1 else [ln])]
            out.append(code_fence("\n".join(stmts), "sql"))
        else:
            text = render_runs(b.runs, footnotes=footnotes)
            if text.startswith(("#", ">", "+ ", "* ")) and b.kind == "para":
                text = "\\" + text
            out.append(text)
        i += 1
    return [o for o in out if o.strip()]
