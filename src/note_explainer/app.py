"""Local HTTP API + static frontend."""

from __future__ import annotations

import re
import shutil
import tempfile
from collections.abc import Callable
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from starlette.background import BackgroundTask
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import __version__
from .bundle import BundleError, export_bundle, import_bundle
from .config import STATIC_DIR, data_dir, load_settings, update_settings
from .llm import Ollama
from .pdf import extract_pages, inspect_bytes, render_page_png, suggest_skips
from .prompts import MAX_INSTRUCTIONS
from .store import Store, summary
from .tts import list_voices, voice_for_language
from .worker import ACTIVE_STATES, Job, Setup, Worker

store = Store()
worker = Worker(store)
setup = Setup()

@asynccontextmanager
async def lifespan(_app: FastAPI):
    worker.start()
    yield
    worker.shutdown()  # server stopped (Ctrl+C, app window closed): keep progress, free the GPU


app = FastAPI(title="Note Explainer", version=__version__, lifespan=lifespan)


def _project(pid: str) -> dict[str, Any]:
    try:
        return store.load(pid)
    except KeyError:
        raise HTTPException(404, "Progetto non trovato") from None


# In the desktop window this asks the user where to save a file (a native "Save as" dialog):
# (suggested file name, file-type label such as "Audio MP3 (*.mp3)") -> chosen path, or None if cancelled.
# Left as None when the app runs in a browser: exports are then plain downloads.
save_dialog: Callable[[str, str], str | None] | None = None


# ---------------------------------------------------------------------------
# Status, settings, setup
# ---------------------------------------------------------------------------


@app.get("/api/status")
def status() -> dict[str, Any]:
    return {
        "version": __version__,
        "setup": setup.check(),
        "worker": worker.state(),
        "data_dir": str(data_dir()),
        "desktop": save_dialog is not None,
    }


@app.get("/api/worker")
def worker_state() -> dict[str, Any]:
    return worker.state()


@app.get("/api/settings")
def get_settings() -> dict[str, Any]:
    return asdict(load_settings())


class SettingsPatch(BaseModel):
    llm_model: str | None = None
    ollama_url: str | None = None
    voice: str | None = None
    style: str | None = None
    follow_along: bool | None = None
    language: str | None = None
    use_vision: bool | None = None
    verify_audio: bool | None = None
    think: bool | None = None


@app.put("/api/settings")
def put_settings(patch: SettingsPatch) -> dict[str, Any]:
    return asdict(update_settings(patch.model_dump(exclude_none=True)))


@app.get("/api/models")
def models() -> list[dict[str, Any]]:
    ollama = Ollama(load_settings().ollama_url)
    if ollama.version() is None:
        return []
    out = []
    for m in ollama.list_models():
        name = m.get("name", "")
        if "embed" in name:
            continue
        out.append(
            {
                "name": name,
                "size_gb": round((m.get("size") or 0) / 1e9, 1),
                "vision": "vision" in ollama.capabilities(name),
            }
        )
    return out


@app.post("/api/setup/{kind}")
def start_setup(kind: str) -> dict[str, Any]:
    if kind not in ("llm", "tts", "asr"):
        raise HTTPException(400, "kind")
    setup.start(kind)
    return setup.snapshot()


# ---------------------------------------------------------------------------
# Voices
# ---------------------------------------------------------------------------


@app.get("/api/voices")
def voices() -> list[dict[str, Any]]:
    return [v.public() for v in list_voices()]


@app.get("/api/voices/{voice_id}/sample")
def voice_sample(voice_id: str) -> FileResponse:
    for v in list_voices():
        if v.id == voice_id:
            return FileResponse(v.ref_audio, media_type="audio/wav")
    raise HTTPException(404)


# ---------------------------------------------------------------------------
# Projects
# ---------------------------------------------------------------------------


@app.get("/api/projects")
def projects() -> list[dict[str, Any]]:
    return [summary(p) for p in store.list()]


@app.post("/api/projects")
async def create_project(
    file: UploadFile = File(...),
    style: str = Form(""),
    voice: str = Form(""),
    language: str = Form(""),
    follow_along: str = Form(""),
    instructions: str = Form(""),
    start: str = Form("0"),
) -> dict[str, Any]:
    """Add a PDF. It opens as a draft (pages read, non-content pages pre-skipped) unless start=1."""
    data = await file.read()
    if not data.startswith(b"%PDF"):
        raise HTTPException(400, "Il file non sembra un PDF valido.")
    settings = load_settings()
    options = {
        "style": style or settings.style,
        "voice": voice or settings.voice,
        "language": language or settings.language,
        "follow_along": follow_along == "1" if follow_along else settings.follow_along,
        "instructions": instructions.strip()[:MAX_INSTRUCTIONS],
        "llm_model": settings.llm_model,
        "use_vision": settings.use_vision,
        "verify_audio": settings.verify_audio,
    }
    filename = Path(file.filename or "Appunti.pdf").name
    try:
        pages, title, real_title = inspect_bytes(data, filename)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, f"Non riesco ad aprire il PDF: {exc}") from None
    if pages == 0:
        raise HTTPException(400, "Il PDF non ha pagine.")
    autostart = start == "1"
    project = store.create(data, filename, title, pages, options, status="queued" if autostart else "draft")
    texts = extract_pages(store.pdf_path(project["id"]))
    skips = suggest_skips(texts)

    def apply(p: dict[str, Any]) -> None:
        p["title_auto"] = not real_title
        p["read"] = True
        for info in texts:
            page = p["pages"][info.index]
            page.update(text=info.text, visual=info.visual)
            if info.index in skips and len(skips) < len(texts):
                page.update(skip=True, skip_reason=skips[info.index])

    project = store.update(project["id"], apply)
    if autostart:
        worker.submit(Job(project["id"], "full"))
    return summary(project)


class StartBody(BaseModel):
    style: str | None = None
    voice: str | None = None
    follow_along: bool | None = None
    instructions: str | None = None
    skip: list[int] | None = None  # 0-based pages not to narrate


@app.post("/api/projects/{pid}/start")
def start_project(pid: str, body: StartBody) -> dict[str, Any]:
    """Start a draft: apply the options and page selection chosen in the draft view."""
    project = _project(pid)
    if project["status"] != "draft":
        raise HTTPException(409, "Questo documento è già stato avviato.")
    if body.skip is not None and len({i for i in body.skip if 0 <= i < project["page_count"]}) >= project["page_count"]:
        raise HTTPException(400, "Hai escluso tutte le pagine: lasciane almeno una.")

    def apply(p: dict[str, Any]) -> None:
        opts = p["options"]
        if body.style in ("amico", "fedele", "ripasso"):
            opts["style"] = body.style
        if body.voice:
            opts["voice"] = body.voice
        if body.follow_along is not None:
            opts["follow_along"] = body.follow_along
        if body.instructions is not None:
            opts["instructions"] = body.instructions.strip()[:MAX_INSTRUCTIONS]
        if body.skip is not None:
            chosen = set(body.skip)
            for page in p["pages"]:
                skip = page["index"] in chosen
                reason = page.get("skip_reason") if page.get("skip") and skip else ("scelta tua" if skip else "")
                page.update(skip=skip, skip_reason=reason or "")
        p["status"] = "queued"
        p["error"] = None

    project = store.update(pid, apply)
    worker.submit(Job(pid, "full"))
    return summary(project)


@app.post("/api/projects/{pid}/pages/{index}/exclude")
def exclude_page(pid: str, index: int) -> dict[str, Any]:
    """Stop narrating a page: its script and audio are dropped."""
    project = _project(pid)
    if not 0 <= index < project["page_count"]:
        raise HTTPException(404)
    if project["status"] in ACTIVE_STATES:
        raise HTTPException(409, "Aspetta che finisca di lavorare, poi riprova.")
    if sum(1 for p in project["pages"] if not p.get("skip")) <= 1 and not project["pages"][index].get("skip"):
        raise HTTPException(400, "Deve restare almeno una pagina.")

    def apply(p: dict[str, Any]) -> None:
        p["pages"][index].update(
            skip=True, skip_reason="scelta tua", script="", sentences=[], audio=None, duration=0.0, status="pending"
        )
        if p["status"] not in ("draft", "error", "cancelled"):
            included = [pg for pg in p["pages"] if not pg.get("skip")]
            p["status"] = "ready" if all(pg.get("audio") or not pg["script"].strip() for pg in included) else "partial"

    return summary(store.update(pid, apply))


@app.post("/api/projects/{pid}/pages/{index}/include")
def include_page(pid: str, index: int) -> dict[str, Any]:
    """Narrate a page that was skipped: in a draft it is just selected, otherwise it is written and voiced now."""
    project = _project(pid)
    if not 0 <= index < project["page_count"]:
        raise HTTPException(404)
    project = store.update(pid, lambda p: p["pages"][index].update(skip=False, skip_reason=""))
    if project["status"] != "draft":
        worker.submit(Job(pid, "rewrite_page", index))
    return summary(project)


@app.get("/api/projects/{pid}")
def get_project(pid: str) -> dict[str, Any]:
    return _project(pid)


class ProjectPatch(BaseModel):
    title: str | None = None
    last_position: dict[str, float] | None = None


@app.patch("/api/projects/{pid}")
def patch_project(pid: str, patch: ProjectPatch) -> dict[str, Any]:
    _project(pid)

    def apply(p: dict[str, Any]) -> None:
        if patch.title is not None and patch.title.strip():
            p["title"] = patch.title.strip()[:120]
            p["title_auto"] = False
        if patch.last_position is not None:
            p["last_position"] = {
                "page": int(patch.last_position.get("page", 0)),
                "time": float(patch.last_position.get("time", 0.0)),
            }

    return summary(store.update(pid, apply))


@app.delete("/api/projects/{pid}")
def delete_project(pid: str) -> dict[str, bool]:
    _project(pid)
    worker.cancel(pid)
    store.delete(pid)
    return {"ok": True}


@app.post("/api/projects/{pid}/cancel")
def cancel_project(pid: str) -> dict[str, bool]:
    _project(pid)
    worker.cancel(pid)
    project = store.load(pid)
    if project["status"] in ACTIVE_STATES and (worker.state()["active"] or {}).get("pid") != pid:
        store.update(pid, lambda p: p.update(status="cancelled"))
    return {"ok": True}


@app.post("/api/projects/{pid}/resume")
def resume_project(pid: str) -> dict[str, Any]:
    project = _project(pid)
    def apply(p: dict[str, Any]) -> None:
        p.update(status="queued", error=None)
        p.pop("paused", None)

    store.update(pid, apply)
    worker.submit(Job(pid, "full"))
    return summary(project)


@app.post("/api/projects/{pid}/pages/{index}/rewrite")
def rewrite_page(pid: str, index: int) -> dict[str, bool]:
    project = _project(pid)
    if not 0 <= index < project["page_count"]:
        raise HTTPException(404)
    worker.submit(Job(pid, "rewrite_page", index))
    return {"ok": True}


class ScriptBody(BaseModel):
    script: str


@app.put("/api/projects/{pid}/pages/{index}/script")
def put_script(pid: str, index: int, body: ScriptBody) -> dict[str, bool]:
    project = _project(pid)
    if not 0 <= index < project["page_count"]:
        raise HTTPException(404)

    def apply(p: dict[str, Any]) -> None:
        p["pages"][index]["script"] = body.script.strip() or " "
        p["pages"][index]["status"] = "written"

    store.update(pid, apply)
    worker.submit(Job(pid, "voice_page", index))
    return {"ok": True}


class VoiceBody(BaseModel):
    voice: str


@app.post("/api/projects/{pid}/revoice")
def revoice(pid: str, body: VoiceBody) -> dict[str, bool]:
    _project(pid)

    def apply(p: dict[str, Any]) -> None:
        # remember which voice the existing audio has, so an interrupted change can be finished later
        old = voice_for_language(p["options"].get("voice") or "", p.get("language") or "it")
        for page in p["pages"]:
            if page.get("audio") and not page.get("voice") and old is not None:
                page["voice"] = old.id
        p["options"]["voice"] = body.voice

    store.update(pid, apply)
    worker.submit(Job(pid, "voice_all"))
    return {"ok": True}


class RewriteBody(BaseModel):
    style: str | None = None
    follow_along: bool | None = None
    instructions: str | None = None


@app.post("/api/projects/{pid}/rewrite")
def rewrite_all(pid: str, body: RewriteBody) -> dict[str, bool]:
    """Write the whole script again (e.g. with new instructions), then voice it."""
    project = _project(pid)
    if project.get("status") in ACTIVE_STATES:
        raise HTTPException(409, "Sto ancora lavorando su questo documento: interrompi prima di riscriverlo.")

    def apply(p: dict[str, Any]) -> None:
        opts = p["options"]
        if body.style in ("amico", "fedele", "ripasso"):
            opts["style"] = body.style
        if body.follow_along is not None:
            opts["follow_along"] = body.follow_along
        if body.instructions is not None:
            opts["instructions"] = body.instructions.strip()[:MAX_INSTRUCTIONS]
        for page in p["pages"]:
            page.update(script="", sentences=[], audio=None, duration=0, status="pending")
        p["status"] = "queued"
        p["error"] = None

    store.update(pid, apply)
    worker.submit(Job(pid, "full"))
    return {"ok": True}


@app.get("/api/projects/{pid}/pages/{index}/image")
def page_image(pid: str, index: int, w: int = 900) -> Response:
    project = _project(pid)
    if not 0 <= index < project["page_count"]:
        raise HTTPException(404)
    width = max(120, min(2400, (w // 60) * 60))  # bucket widths so the cache stays small
    cached = store.cache_dir(pid) / f"p{index:03d}_{width}.png"
    if not cached.exists():
        cached.write_bytes(render_page_png(store.pdf_path(pid), index, width))
    return FileResponse(cached, media_type="image/png", headers={"Cache-Control": "max-age=31536000"})


@app.get("/api/projects/{pid}/audio/{index}")
def page_audio(pid: str, index: int) -> FileResponse:
    project = _project(pid)
    if not 0 <= index < project["page_count"]:
        raise HTTPException(404)
    name = project["pages"][index].get("audio")
    if not name:
        raise HTTPException(404, "Audio non ancora pronto")
    return FileResponse(store.audio_dir(pid) / name, media_type="audio/mpeg")


@app.get("/api/projects/{pid}/pdf")
def project_pdf(pid: str) -> FileResponse:
    _project(pid)
    return FileResponse(store.pdf_path(pid), media_type="application/pdf")


def _safe_name(title: str) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", title).strip().rstrip(".")
    return name[:80] or "Note Explainer"


def _build_mp3(project: dict[str, Any], dest: Path) -> None:
    files = [store.audio_dir(project["id"]) / p["audio"] for p in project["pages"] if p.get("audio") and not p.get("skip")]
    if not files:
        raise HTTPException(400, "Non c'è ancora audio da esportare.")
    with dest.open("wb") as out:
        for f in files:  # MP3 frames can simply be concatenated
            out.write(f.read_bytes())


def _build_zip(project: dict[str, Any], dest: Path) -> None:
    if project.get("status") in ACTIVE_STATES:
        raise HTTPException(409, "Aspetta che finisca di lavorare su questo documento, poi esportalo.")
    export_bundle(store, project["id"], dest, _script_text)


_EXPORTS: dict[str, tuple[str, str, Callable[[dict[str, Any], Path], None]]] = {
    "mp3": ("audio/mpeg", "Audio MP3 (*.mp3)", _build_mp3),
    "zip": ("application/zip", "Note Explainer (*.zip)", _build_zip),
}


def _build(pid: str, kind: str) -> tuple[Path, str]:
    if kind not in _EXPORTS:
        raise HTTPException(404)
    project = _project(pid)
    tmp = Path(tempfile.mkdtemp(prefix="note-explainer-"))
    path = tmp / f"{_safe_name(project['title'])}.{kind}"
    try:
        _EXPORTS[kind][2](project, path)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return path, path.name


@app.post("/api/projects/{pid}/save/{kind}")
def save_export(pid: str, kind: str) -> dict[str, Any]:
    """Desktop: build the MP3 or the document .zip and save it where the user chooses."""
    if save_dialog is None:
        raise HTTPException(400, "download")
    path, name = _build(pid, kind)
    try:
        target = save_dialog(name, _EXPORTS[kind][1])
        if not target:
            return {"saved": False}
        shutil.copyfile(path, target)
        return {"saved": True, "name": Path(target).name}
    finally:
        shutil.rmtree(path.parent, ignore_errors=True)


@app.get("/api/projects/{pid}/download/{kind}")
def download_export(pid: str, kind: str) -> FileResponse:
    """Browser: the same file as a normal download."""
    path, name = _build(pid, kind)
    return FileResponse(
        path,
        media_type=_EXPORTS[kind][0],
        filename=name,
        background=BackgroundTask(shutil.rmtree, path.parent, ignore_errors=True),
    )


@app.post("/api/import")
async def import_document(file: UploadFile = File(...)) -> dict[str, Any]:
    """Add a document exported by Note Explainer (the .zip from /bundle) to the library."""
    try:
        project = import_bundle(store, await file.read())
    except BundleError as exc:
        raise HTTPException(400, str(exc)) from None
    return summary(project)


def _script_text(project: dict[str, Any]) -> str:
    lines = [project["title"], ""]
    for p in project["pages"]:
        if p["script"].strip():
            lines += [f"— Pagina {p['index'] + 1} —", p["script"].strip(), ""]
    return "\n".join(lines)


@app.get("/api/projects/{pid}/script.txt")
def script_txt(pid: str) -> PlainTextResponse:
    return PlainTextResponse(_script_text(_project(pid)))


# ---------------------------------------------------------------------------
# Frontend
# ---------------------------------------------------------------------------

if STATIC_DIR.exists():
    app.mount("/assets", StaticFiles(directory=STATIC_DIR / "assets"), name="assets")


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str) -> Response:
    if path.startswith("api/"):
        raise HTTPException(404)
    target = (STATIC_DIR / path).resolve()
    if path and target.is_file() and STATIC_DIR.resolve() in target.parents:
        return FileResponse(target)
    index = STATIC_DIR / "index.html"
    if index.exists():
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
    return JSONResponse(
        {"error": "Frontend non compilato. Esegui: cd frontend && npm install && npm run build"}, status_code=503
    )
