"""Project storage: one folder per project with the source PDF, a JSON manifest and audio files."""

from __future__ import annotations

import json
import secrets
import shutil
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import projects_dir

Project = dict[str, Any]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self) -> None:
        self._lock = threading.RLock()

    @property
    def root(self) -> Path:
        return projects_dir()

    def folder(self, pid: str) -> Path:
        if not pid or any(c in pid for c in "/\\.:"):
            raise KeyError(pid)
        return self.root / pid

    def pdf_path(self, pid: str) -> Path:
        return self.folder(pid) / "source.pdf"

    def audio_dir(self, pid: str) -> Path:
        path = self.folder(pid) / "audio"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def cache_dir(self, pid: str) -> Path:
        path = self.folder(pid) / "cache"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def create(
        self, pdf: bytes, filename: str, title: str, page_count: int, options: dict[str, Any], status: str = "queued"
    ) -> Project:
        pid = datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(3)
        folder = self.root / pid
        folder.mkdir(parents=True)
        (folder / "source.pdf").write_bytes(pdf)
        project: Project = {
            "id": pid,
            "title": title,
            "title_auto": True,
            "filename": filename,
            "created": now_iso(),
            "updated": now_iso(),
            "page_count": page_count,
            "language": None,
            "options": options,
            "status": status,  # draft | queued | reading | writing | speaking | ready | partial | error | cancelled
            "error": None,
            "outline": None,
            "duration": 0.0,
            "last_position": {"page": 0, "time": 0.0},
            "pages": [
                {
                    "index": i,
                    "text": "",
                    "visual": False,
                    "script": "",
                    "sentences": [],
                    "audio": None,
                    "duration": 0.0,
                    "status": "pending",
                    "skip": False,  # not narrated (cover, table of contents, or the user's choice)
                    "skip_reason": "",
                }
                for i in range(page_count)
            ],
        }
        self.save(project)
        return project

    def load(self, pid: str) -> Project:
        path = self.folder(pid) / "project.json"
        with self._lock:
            if not path.exists():
                raise KeyError(pid)
            return json.loads(path.read_text(encoding="utf-8"))

    def save(self, project: Project) -> None:
        project["updated"] = now_iso()
        project["duration"] = round(sum(p.get("duration") or 0.0 for p in project["pages"]), 2)
        path = self.folder(project["id"]) / "project.json"
        with self._lock:
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(project, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(path)

    def update(self, pid: str, fn) -> Project:
        with self._lock:
            project = self.load(pid)
            fn(project)
            self.save(project)
            return project

    def list(self) -> list[Project]:
        items = []
        for folder in sorted(self.root.iterdir(), reverse=True):
            if (folder / "project.json").exists():
                try:
                    items.append(self.load(folder.name))
                except (KeyError, json.JSONDecodeError, OSError):
                    continue
        return items

    def delete(self, pid: str) -> None:
        with self._lock:
            shutil.rmtree(self.folder(pid), ignore_errors=True)


def summary(project: Project) -> dict[str, Any]:
    pages = project["pages"]
    return {
        "id": project["id"],
        "title": project["title"],
        "filename": project["filename"],
        "created": project["created"],
        "updated": project["updated"],
        "page_count": project["page_count"],
        "language": project.get("language"),
        "status": project["status"],
        "error": project.get("error"),
        "duration": project.get("duration", 0.0),
        "subject": (project.get("outline") or {}).get("subject", ""),
        "voiced_pages": sum(1 for p in pages if p.get("audio") and not p.get("skip")),
        "included_pages": sum(1 for p in pages if not p.get("skip")),
        # per-phase progress for the library tiles: reading (outline done), script, voice
        "written_pages": sum(1 for p in pages if p["script"].strip() and not p.get("skip")),
        "outlined": bool(project.get("outline")),
        "options": project.get("options", {}),
        "last_position": project.get("last_position"),
        "paused": project.get("paused"),  # "closed": the app was closed while working
    }
