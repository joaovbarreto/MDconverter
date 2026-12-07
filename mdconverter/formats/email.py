from __future__ import annotations

import email
import re
import tempfile
from email import policy
from pathlib import Path

from ..mdtext import finalize
from ..result import Conversion, ConversionError
from .html import html_to_markdown

# Anexos que viram texto no mesmo .md. Imagens (logos, assinaturas) ficam de fora.
_DOCUMENTS = {".pdf", ".docx", ".docm", ".doc", ".odt", ".rtf", ".txt", ".csv", ".tsv", ".xlsx", ".xlsm", ".xls",
              ".ods", ".pptx", ".ppt", ".odp", ".html", ".htm", ".eml"}
_MAX_ATTACHMENT = 30 * 1024 * 1024


def _demote(markdown: str, levels: int) -> str:
    """Titulos do anexo descem de nivel (ficam abaixo de "## Anexo: ...")."""
    out, fence = [], False
    for line in markdown.splitlines():
        if line.startswith("```"):
            fence = not fence
        elif not fence and re.match(r"^#{1,6} ", line):
            hashes = len(line) - len(line.lstrip("#"))
            line = "#" * min(6, hashes + levels) + line[hashes:]
        out.append(line)
    return "\n".join(out)


def _attachment_sections(msg, depth: int) -> list[str]:  # noqa: ANN001 - mensagem do pacote email
    from . import converter_for

    sections = []
    for k, part in enumerate(msg.iter_attachments(), 1):
        if part.get_content_type() == "message/rfc822":
            inner = part.get_payload()
            data = inner[0].as_bytes() if isinstance(inner, list) and inner else None
            name = part.get_filename() or f"mensagem encaminhada {k}.eml"
            if not name.lower().endswith(".eml"):
                name += ".eml"
        else:
            name = part.get_filename() or ""
            data = part.get_payload(decode=True)
        ext = Path(name).suffix.lower()
        if ext not in _DOCUMENTS or not data or len(data) > _MAX_ATTACHMENT or (ext == ".eml" and depth >= 2):
            continue
        safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", Path(name).name)[:120] or f"anexo{k}{ext}"
        with tempfile.TemporaryDirectory(prefix="alltomd-anexo-") as tmp:
            file = Path(tmp) / safe
            file.write_bytes(data)
            try:
                conv = convert_eml(file, depth + 1) if ext == ".eml" else converter_for(file)(file)  # type: ignore[misc]
                body = _demote(conv.markdown, 2)
            except ConversionError as exc:
                body = f"(não foi possível converter este anexo: {exc})"
            except Exception:  # noqa: BLE001 - anexo problematico nao derruba o e-mail
                body = "(não foi possível converter este anexo)"
        sections.append(f"## Anexo: {name}\n\n{body}")
    return sections


def convert_eml(path: Path, depth: int = 0) -> Conversion:
    try:
        msg = email.message_from_bytes(path.read_bytes(), policy=policy.default)
    except Exception as exc:  # noqa: BLE001
        raise ConversionError("Não foi possível ler o e-mail (.eml).") from exc
    subject = str(msg.get("subject", "") or "").strip() or path.stem
    lines = [f"# {subject}", ""]
    for label, key in (("De", "from"), ("Para", "to"), ("Cc", "cc"), ("Data", "date")):
        value = msg.get(key)
        if value:
            lines.append(f"- **{label}:** {' '.join(str(value).split())}")
    attachments = [part.get_filename() or "(sem nome)" for part in msg.iter_attachments()]
    if attachments:
        lines.append(f"- **Anexos:** {', '.join(attachments)}")
    body = msg.get_body(preferencelist=("plain", "html"))
    text = ""
    if body is not None:
        try:
            content = body.get_content()
        except (LookupError, UnicodeDecodeError):
            content = body.get_payload(decode=True).decode("latin-1", "replace")
        if body.get_content_type() == "text/html":
            text = html_to_markdown(content)
        else:
            text = content.replace("\r\n", "\n").strip()
    lines += ["", text or "(e-mail sem corpo de texto)"]
    sections = _attachment_sections(msg, depth)
    md = "\n".join(lines)
    if sections:
        md += "\n\n" + "\n\n".join(sections)
    n = len(sections)
    details = f"{n} anexo convertido" if n == 1 else (f"{n} anexos convertidos" if n else "")
    return Conversion(finalize(md), details)
