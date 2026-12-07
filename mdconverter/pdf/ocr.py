"""OCR de paginas digitalizadas com o Tesseract que ja vem dentro do PyMuPDF.

So precisa do modelo de idioma (mdconverter/tessdata/por.traineddata): nada para instalar e
funciona offline em qualquer Windows. A imagem passa por filtro de ruido e ajuste de contraste
antes do OCR; o texto reconhecido, com as posicoes, segue pelo mesmo motor de layout dos PDFs.
"""

from __future__ import annotations

import io
import re
import statistics
from pathlib import Path

import pymupdf

from .extract import TEXT_FLAGS, chars_from_rawdict
from .model import Char

DPI = 300
TESSDATA = Path(__file__).resolve().parents[1] / "tessdata"
_WORDS = re.compile(r"[^\W\d_]{3,}")
_USEFUL = re.compile(r"[^\W\d_]{3}|\d{2}|\d[.,]\d")
_SYMBOL = re.compile(r"[eoa*+«»•°©®·>.,;:\-—–'‘’“”\"]{1,3}")
# Codigo entre colchetes em que o OCR perdeu o sublinhado: "[CFG. LIMCRED]" -> "[CFG_LIMCRED]".
_CODE_GAP = re.compile(r"(?<=\[)([A-Z][A-Z0-9]{1,7})( ?[.,] ?| )(?=[A-Z0-9]{3,}\])")
# Marcadores de lista que o OCR le como letras ou simbolos ("e Validar", "« Exigir", "* Usar").
_BULLET = re.compile(r"^(?:[eo*+«»•°©®·>]|[«»]\*|\*\*)\s+(?=[A-ZÀ-Ý0-9\"“(])")


def available() -> bool:
    return (TESSDATA / "por.traineddata").exists()


def _skew_angle(img) -> float:  # noqa: ANN001 - imagem do Pillow em tons de cinza
    """Inclinacao do escaneamento: o angulo que deixa as linhas de texto mais "nitidas" na horizontal."""
    from PIL import Image

    small = img.resize((max(1, img.width // 4), max(1, img.height // 4)))
    ink = small.point(lambda v: 255 if v < 140 else 0)

    def sharpness(angle: float) -> float:
        rot = ink.rotate(angle, resample=Image.NEAREST, fillcolor=0)
        w = rot.width
        data = rot.tobytes()
        rows = [sum(data[y * w:(y + 1) * w]) / 255 for y in range(rot.height)]
        return sum((rows[k + 1] - rows[k]) ** 2 for k in range(len(rows) - 1))

    best, best_score = 0.0, sharpness(0.0)
    for step in (0.5, 0.1):
        center = best
        for k in range(-6 if step == 0.5 else -5, 7 if step == 0.5 else 6):
            angle = center + k * step
            if angle == center or abs(angle) > 3.5:
                continue
            score = sharpness(angle)
            if score > best_score * 1.0005:
                best, best_score = angle, score
    return best


def _clean(pix: pymupdf.Pixmap, deskew: bool = True) -> bytes:
    from PIL import Image, ImageFilter, ImageOps

    img = Image.frombytes("L", (pix.width, pix.height), pix.samples)
    angle = _skew_angle(img.filter(ImageFilter.MedianFilter(3))) if deskew else 0.0
    if abs(angle) >= 0.2:  # pagina torta: endireita (o OCR acerta melhor e as linhas se alinham)
        img = img.rotate(angle, resample=Image.BICUBIC, fillcolor=255, expand=False)
    img = img.filter(ImageFilter.MedianFilter(3))  # pontos de sujeira do escaneamento
    img = ImageOps.autocontrast(img, cutoff=1)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def _recognize(png: bytes, width: float, height: float) -> list[list[Char]]:
    doc = pymupdf.open()
    try:
        page = doc.new_page(width=width, height=height)
        page.insert_image(page.rect, stream=png)
        tp = page.get_textpage_ocr(flags=TEXT_FLAGS, language="por", dpi=DPI, full=True, tessdata=str(TESSDATA))
        lines, _ = chars_from_rawdict(page.get_text("rawdict", textpage=tp, flags=TEXT_FLAGS), [])
        return lines
    finally:
        doc.close()


def _words(lines: list[list[Char]]) -> int:
    """Palavras com cara de texto de verdade: minusculas, com vogal (lixo de OCR costuma ser "ÂNES", "XxX")."""
    text = " ".join("".join(ch.c for ch in ln) for ln in lines)
    return sum(1 for w in re.findall(r"[^\W\d_]{4,}", text) if w.islower() and re.search(r"[aeiouáéíóúâêôãõà]", w))


def _tidy(lines: list[list[Char]]) -> list[list[Char]]:
    if not lines:
        return []
    # A altura que o OCR estima varia de linha para linha; so linhas bem maiores ficam maiores (titulos).
    sizes = sorted(statistics.median(ch.size for ch in ln) for ln in lines
                   if _WORDS.search("".join(ch.c for ch in ln)))
    if not sizes:
        return []
    body = sizes[len(sizes) // 2]
    out = []
    symbols = []  # marcadores que o OCR separou do texto ("e" sozinho a esquerda do item)
    for chars in lines:
        size = statistics.median(ch.size for ch in chars)
        size = body if size < 1.3 * body else round(size * 2) / 2
        for ch in chars:
            ch.font, ch.mono, ch.bold, ch.italic, ch.sup, ch.size = "OCR", False, False, False, False, size
        text = "".join(ch.c for ch in chars).strip()
        if not _USEFUL.search(text):
            if _SYMBOL.fullmatch(text) and re.search(r"[eoa*+«»•°©®·>\-—–“”\"]", text):
                symbols.append(chars)
            continue  # fragmento de ruido (": « LL)")
        while chars and chars[0].c in "“”\"'‘’" and sum(ch.c in "“”\"" for ch in chars) == 1:
            chars = chars[1:]  # aspas soltas que o OCR inventa no lugar de um marcador
        while chars and chars[0].c == " ":
            chars = chars[1:]
        if not chars:
            continue
        joined = "".join(ch.c for ch in chars)
        for m in reversed(list(_CODE_GAP.finditer(joined))):
            a, b = m.start(2), m.end(2)
            gap = chars[a]
            chars = chars[:a] + [Char("_", gap.x0, gap.y0, chars[b - 1].x1, gap.y1, gap.ox, gap.oy, size, "OCR",
                                      False, False, False)] + chars[b:]
        text = "".join(ch.c for ch in chars)
        for k in range(len(chars) - 2):  # "1.CLIENTE" -> "1. CLIENTE"
            if chars[k].c.isdigit() and chars[k + 1].c == "." and chars[k + 2].c.isupper() and \
                    (k == 0 or not chars[k - 1].c.isalnum()):
                dot = chars[k + 1]
                chars = chars[:k + 2] + [Char(" ", dot.x1, dot.y0, dot.x1, dot.y1, dot.x1, dot.oy, size, "OCR",
                                              False, False, False)] + chars[k + 2:]
                break
        m = _BULLET.match(text)
        if m:
            first = chars[0]
            symbol = len(m.group(0).rstrip())
            body_start = next((ch for ch in chars[symbol:] if ch.c != " "), first)
            if body_start.x0 - first.x1 > 1.6 * first.size:
                chars = chars[len(m.group(0)):]  # sujeira longe do texto, nao e o marcador do item
            else:
                x0 = max(first.x0, chars[symbol - 1].x1 - 0.6 * first.size)
                chars = [Char("•", x0, first.y0, chars[symbol - 1].x1, first.y1, x0, first.oy, first.size,
                              first.font, False, False, False)] + chars[symbol:]
        out.append(chars)
    used: set[int] = set()
    for chars in out:
        first = chars[0]
        if first.c == "•":
            continue
        best = None
        for k, sym in enumerate(symbols):
            sx1 = max(ch.x1 for ch in sym)
            sy = sum((ch.y0 + ch.y1) / 2 for ch in sym) / len(sym)
            if k not in used and first.y0 - 2 <= sy <= first.y1 + 2 and 0 <= first.x0 - sx1 <= 3 * first.size \
                    and (best is None or sx1 > max(ch.x1 for ch in symbols[best])):
                best = k  # o simbolo mais perto do inicio da linha
        if best is not None:
            used.add(best)
            sym = symbols[best]
            sx1 = max(ch.x1 for ch in sym)
            sx0 = max(sym[0].x0, sx1 - 0.6 * first.size)  # caixa do simbolo pode vir larga demais
            chars.insert(0, Char("•", sx0, first.y0, sx1, first.y1, sx0, first.oy, first.size, "OCR",
                                 False, False, False))
            chars.insert(1, Char(" ", sx1, first.y0, first.x0, first.y1, sx1, first.oy, first.size, "OCR",
                                 False, False, False))
    return out


def _render(page: pymupdf.Page, angle: int, dpi: int, deskew: bool = True) -> tuple[bytes, float, float]:
    zoom = dpi / 72
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom).prerotate(angle), colorspace=pymupdf.csGRAY)
    w, h = page.rect.width, page.rect.height
    if angle in (90, 270):
        w, h = h, w
    return _clean(pix, deskew), w, h


def ocr_page(page: pymupdf.Page) -> tuple[list[list[Char]], float]:
    """Linhas de caracteres reconhecidas e a altura da pagina usada (deitada, se foi girada)."""
    if not available():
        return [], page.rect.height
    png, w, h = _render(page, 0, DPI)
    best, best_h = _recognize(png, w, h), h
    if _words(best) < 20:
        # Pouco texto reconhecivel: a pagina pode estar deitada ou de cabeca para baixo. Testa as outras
        # orientacoes numa resolucao menor (rapido) e le em 300 dpi so a que funcionar.
        base = max(_words(best), 3)
        trial: dict[int, int] = {}
        for angle in (90, 270, 180):
            trial[angle] = _words(_recognize(*_render(page, angle, 120, deskew=False)))
            if trial[angle] >= 20 and trial[angle] > 2 * base:
                break  # orientacao clara: nao precisa testar as outras
        angle = max(trial, key=trial.get)
        if trial[angle] > 2 * base:
            png, w, h = _render(page, angle, DPI)
            best, best_h = _recognize(png, w, h), h
    return _tidy(best), best_h


def image_to_pdf(path: Path) -> bytes:
    """Imagem (PNG, JPG, TIFF de varias paginas...) vira um PDF com uma pagina por quadro."""
    from PIL import Image, ImageOps, ImageSequence

    doc = pymupdf.open()
    with Image.open(path) as img:
        for frame in ImageSequence.Iterator(img):
            frame = ImageOps.exif_transpose(frame)  # foto de celular: aplica a orientacao gravada na foto
            frame = frame.convert("RGB") if frame.mode not in ("L", "RGB") else frame.copy()
            # Pagina dimensionada para o OCR (300 dpi) enxergar a imagem pelo menos em 2000 px de largura.
            scale = max(frame.width, 2000) / frame.width
            page = doc.new_page(width=frame.width * scale * 72 / DPI, height=frame.height * scale * 72 / DPI)
            buf = io.BytesIO()
            frame.save(buf, "PNG")
            page.insert_image(page.rect, stream=buf.getvalue())
    data = doc.tobytes()
    doc.close()
    return data
