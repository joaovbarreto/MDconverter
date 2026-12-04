from __future__ import annotations

import email
from email import policy
from pathlib import Path

from ..mdtext import finalize
from ..result import Conversion, ConversionError
from .html import html_to_markdown


def convert_eml(path: Path) -> Conversion:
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
    return Conversion(finalize("\n".join(lines)), "")
