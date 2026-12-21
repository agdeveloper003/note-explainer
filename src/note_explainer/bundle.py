"""Portable documents: one .zip with the PDF, the audio of every page, the script and the timings.

Layout of the archive:
    note-explainer.json   format marker {"format": "note-explainer", "version": 1, "app": ...}
    project.json          the project manifest (titles, options, scripts, sentence timings)
    source.pdf            the original notes
    audio/page_001.mp3    one MP3 per voiced page
    copione.txt           the script as plain text, for reading outside the app
"""

from __future__ import annotations

import io
import json
import re
import secrets
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from . import __version__
from .store import Project, Store, now_iso

FORMAT = "note-explainer"
VERSION = 1
MAX_UNPACKED = 2 * 1024**3  # refuse archives that would expand past 2 GB
_AUDIO_NAME = re.compile(r"^page_\d{3}\.mp3$")


class BundleError(ValueError):
    """The archive is not a Note Explainer document (message is shown to the user)."""


def export_bundle(store: Store, pid: str, dest: Path, script_text: Callable[[Project], str]) -> Path:
    project = store.load(pid)
    audio_dir = store.audio_dir(pid)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".tmp")
    with zipfile.ZipFile(tmp, "w") as zf:
        marker = {"format": FORMAT, "version": VERSION, "app": __version__, "exported": now_iso()}
        zf.writestr("note-explainer.json", json.dumps(marker, indent=1), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("project.json", json.dumps(project, ensure_ascii=False, indent=1), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("copione.txt", script_text(project), compress_type=zipfile.ZIP_DEFLATED)
        zf.write(store.pdf_path(pid), "source.pdf", compress_type=zipfile.ZIP_DEFLATED)
        for page in project["pages"]:
            name = page.get("audio")
            if name and _AUDIO_NAME.match(name) and (audio_dir / name).exists():
                zf.write(audio_dir / name, f"audio/{name}", compress_type=zipfile.ZIP_STORED)  # MP3 is already compressed
    tmp.replace(dest)
    return dest


def import_bundle(store: Store, data: bytes) -> Project:
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise BundleError("Il file non è un archivio .zip valido.") from None
    with zf:
        names = set(zf.namelist())
        if "project.json" not in names or "source.pdf" not in names:
            raise BundleError("Questo .zip non è un documento esportato da Note Explainer.")
        if sum(info.file_size for info in zf.infolist()) > MAX_UNPACKED:
            raise BundleError("L'archivio è troppo grande.")
        if "note-explainer.json" in names:
            marker = _json(zf, "note-explainer.json")
            if marker.get("format") != FORMAT or int(marker.get("version", 0)) > VERSION:
                raise BundleError("Il documento viene da una versione più recente di Note Explainer: aggiorna l'app.")
        project = _validate(_json(zf, "project.json"))
        pdf = zf.read("source.pdf")
        if not pdf.startswith(b"%PDF"):
            raise BundleError("Il PDF nell'archivio non è valido.")

        pid = datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(3)
        folder = store.root / pid
        (folder / "audio").mkdir(parents=True)
        (folder / "source.pdf").write_bytes(pdf)
        for page in project["pages"]:
            name = page.get("audio")
            member = f"audio/{name}" if name else ""
            if name and _AUDIO_NAME.match(name) and member in names:
                # only whitelisted names are ever written: no path from the archive reaches the disk
                (folder / "audio" / name).write_bytes(zf.read(member))
            else:
                page.update(audio=None, sentences=[], duration=0.0)
                if page.get("status") == "voiced":
                    page["status"] = "written" if page.get("script", "").strip() else "pending"

    voiced = sum(1 for p in project["pages"] if p.get("audio"))
    project.update(id=pid, error=None, created=now_iso(), status="ready" if voiced == project["page_count"] else "partial")
    project["last_position"] = {"page": 0, "time": 0.0}
    store.save(project)
    return project


def _json(zf: zipfile.ZipFile, name: str) -> dict[str, Any]:
    try:
        value = json.loads(zf.read(name).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise BundleError("I dati del documento sono illeggibili.") from None
    if not isinstance(value, dict):
        raise BundleError("I dati del documento sono illeggibili.")
    return value


def _validate(project: dict[str, Any]) -> Project:
    pages = project.get("pages")
    if not isinstance(pages, list) or not pages or not isinstance(project.get("title"), str):
        raise BundleError("I dati del documento sono incompleti.")
    clean_pages = []
    for i, page in enumerate(pages):
        if not isinstance(page, dict):
            raise BundleError("I dati del documento sono incompleti.")
        sentences = page.get("sentences") if isinstance(page.get("sentences"), list) else []
        clean_pages.append(
            {
                "index": i,
                "text": str(page.get("text", "")),
                "visual": bool(page.get("visual", False)),
                "script": str(page.get("script", "")),
                "sentences": [s for s in sentences if isinstance(s, dict)],
                "audio": page.get("audio") if isinstance(page.get("audio"), str) else None,
                "duration": float(page.get("duration") or 0.0),
                "status": str(page.get("status", "pending")),
                "version": int(page.get("version") or 0),
                "skip": bool(page.get("skip", False)),
                "skip_reason": str(page.get("skip_reason", "")),
            }
        )
    options = project.get("options") if isinstance(project.get("options"), dict) else {}
    outline = project.get("outline") if isinstance(project.get("outline"), dict) else None
    return {
        "title": project["title"].strip()[:120] or "Appunti",
        "title_auto": False,
        "filename": str(project.get("filename", "Appunti.pdf")),
        "updated": now_iso(),
        "page_count": len(clean_pages),
        "language": project.get("language") if project.get("language") in ("it", "en") else None,
        "options": options,
        "outline": outline,
        "read": bool(project.get("read", True)),
        "duration": 0.0,
        "pages": clean_pages,
    }
