"""PDF reading: per-page text, a rough "is this page visual?" signal, and page rendering."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import pymupdf as fitz

_LIGATURES = str.maketrans({"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "st", "ﬆ": "st", "\xa0": " "})


@dataclass
class PageText:
    index: int
    text: str
    visual: bool  # little extractable text, or big images / many vector drawings


def _clean(text: str) -> str:
    text = text.translate(_LIGATURES).replace("\u00ad", "")  # soft hyphen
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)  # words broken across lines
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def inspect_bytes(data: bytes, filename: str) -> tuple[int, str, bool]:
    """Open an uploaded PDF from memory: returns (page count, title, whether the title is a real one).

    A real title comes from the PDF metadata; otherwise it is derived from the file name and the
    pipeline may replace it with the one the LLM proposes.
    """
    with fitz.open(stream=data, filetype="pdf") as doc:
        pages = doc.page_count
        title = ((doc.metadata or {}).get("title") or "").strip()
    junk = ("microsoft word", "microsoft powerpoint", "untitled", "senza titolo", "slide", "presentazione")
    if len(title) >= 3 and not title.lower().startswith(junk) and not title.lower().endswith((".docx", ".pptx", ".doc")):
        return pages, title[:120], True
    stem = re.sub(r"[_\-]+", " ", Path(filename).stem).strip()
    return pages, (stem[:1].upper() + stem[1:] if stem else "Appunti")[:120], False


def extract_pages(path: Path) -> list[PageText]:
    pages: list[PageText] = []
    with fitz.open(path) as doc:
        for page in doc:
            text = _clean(page.get_text("text", sort=True))
            area = abs(page.rect) or 1.0
            image_area = 0.0
            for info in page.get_image_info():
                bbox = fitz.Rect(info.get("bbox", (0, 0, 0, 0)))
                image_area += abs(bbox & page.rect)
            drawings = len(page.get_drawings()) if len(text) < 4000 else 0
            visual = len(text) < 80 or image_area / area > 0.25 or drawings > 40
            pages.append(PageText(index=page.number, text=text, visual=visual))
    return pages


# Headings of pages that are not lecture content (searched in the first lines of a page).
_FRONT = re.compile(
    r"^(table of )?contents\b|^indice( generale)?\b|^sommario\b|^how to (read|use)\b|^come (leggere|usare)\b"
    r"|^preface\b|^prefazione\b|^premessa\b|^foreword\b|^acknowledg|^ringraziament|^list of (figures|tables)\b"
    r"|^elenco delle (figure|tabelle)\b|^copyright\b|^dedica\b|^about (this|the) (book|notes|author)",
    re.I,
)
_BACK = re.compile(r"^bibliograph|^bibliografia\b|^references\b|^riferimenti\b|^index\b|^indice analitico\b", re.I)
_DOT_LEADER = re.compile(r"(\.\s?){4,}\s*[\divxlc]+\s*$", re.I)
_TOC_LINE = re.compile(r"(\.\s?){4,}\s*[\divxlc]+\s*$|\s[\divxlc]{1,4}\s*$", re.I)


def suggest_skips(pages: list[PageText]) -> dict[int, str]:
    """Pages that are not content and should not be narrated by default: index -> reason shown to the user.

    Only looks at the first and last pages of the document, where covers, tables of contents,
    prefaces, bibliographies and analytic indexes live.
    """
    n = len(pages)
    skips: dict[int, str] = {}
    front = set(range(min(n, max(4, n // 6 + 3, 15 if n > 40 else 0))))
    back = set(range(max(0, n - max(3, n // 10)), n)) if n > 6 else set()
    for page in pages:
        lines = [ln.strip() for ln in page.text.splitlines() if ln.strip()]
        if not lines:
            if not page.visual or n > 2:
                skips[page.index] = "pagina vuota"
            continue
        head = " ".join(lines[:3]).lower()
        head = re.sub(r"^[\divxlc]{1,4}\s+", "", head)  # leading page number
        toc_lines = sum(1 for ln in lines if _TOC_LINE.search(ln))
        if page.index in front:
            if page.index == 0 and n > 3 and len(page.text.split()) < 70:
                skips[0] = "copertina"
            elif _FRONT.search(head) or any(_FRONT.search(ln.lower()) for ln in lines[:2]):
                kind = "indice" if re.search(r"contents|indice|sommario", head) else "premessa"
                skips[page.index] = kind
            elif len(lines) >= 8 and (
                sum(1 for ln in lines if _DOT_LEADER.search(ln)) / len(lines) > 0.3
                or (skips.get(page.index - 1) == "indice" and toc_lines / len(lines) > 0.5)
            ):
                skips[page.index] = "indice"
        elif page.index in back and (_BACK.search(head) or any(_BACK.search(ln.lower()) for ln in lines[:2])):
            skips[page.index] = "bibliografia" if re.search(r"bibliogra|references|riferimenti", head) else "indice analitico"
    # a back-matter section runs to the end of the document
    first_back = min((i for i in skips if i in back and skips[i] != "pagina vuota"), default=None)
    if first_back is not None:
        for i in range(first_back, n):
            skips.setdefault(i, skips[first_back])
    return skips


def render_page_png(path: Path, index: int, width: int) -> bytes:
    with fitz.open(path) as doc:
        page = doc[index]
        zoom = max(0.2, min(6.0, width / page.rect.width))
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
        return pix.tobytes("png")


def page_count(path: Path) -> int:
    with fitz.open(path) as doc:
        return doc.page_count
