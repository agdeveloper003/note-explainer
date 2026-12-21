"""Background pipeline: read the PDF, write the spoken script with the LLM, voice it with TTS."""

from __future__ import annotations

import json
import logging
import queue
import re
import threading
import traceback
from dataclasses import dataclass
from typing import Any

import numpy as np

from . import prompts
from .config import ASR_MODEL_ID, TTS_MODEL_ID, load_settings
from .llm import Ollama, OllamaError, image_b64
from .pdf import extract_pages, render_page_png
from .speech import FOREIGN_SCRIPT, clean_for_speech, expected_seconds, split_sentences
from .store import Project, Store
from .tts import SpeechEngine, Voice, download_model, encode_mp3, model_downloaded, silence, voice_for_language
from .verify import Verifier, similarity

log = logging.getLogger(__name__)

ACTIVE_STATES = ("queued", "reading", "writing", "speaking")
SENTENCE_GAP = 0.28
PARAGRAPH_GAP = 0.62
LEAD_IN = 0.2
MIN_SIMILARITY = 0.8
NUM_CTX = 20480  # same for every call, so Ollama never reloads the model between them


class Cancelled(Exception):
    pass


class PipelineError(RuntimeError):
    """An error with a message meant for the user."""


@dataclass
class Job:
    pid: str
    kind: str  # full | rewrite_page | voice_page | voice_all
    page: int | None = None


class Worker:
    def __init__(self, store: Store) -> None:
        self.store = store
        self.engine = SpeechEngine()
        self.verifier = Verifier()
        self._queue: queue.Queue[Job] = queue.Queue()
        self._pending: list[Job] = []
        self._cancel: set[str] = set()
        self._lock = threading.Lock()
        self.active: dict[str, Any] | None = None
        self._thread = threading.Thread(target=self._loop, name="pipeline", daemon=True)

    # -- public API -----------------------------------------------------------
    def start(self) -> None:
        self._thread.start()
        for project in self.store.list():  # resume work interrupted by a restart
            if project["status"] in ACTIVE_STATES:
                self.submit(Job(project["id"], "full"))

    def submit(self, job: Job) -> None:
        with self._lock:
            self._cancel.discard(job.pid)
            self._pending.append(job)
        self._queue.put(job)

    def cancel(self, pid: str) -> None:
        with self._lock:
            self._cancel.add(pid)
            self._pending = [j for j in self._pending if j.pid != pid]

    def state(self) -> dict[str, Any]:
        with self._lock:
            return {
                "active": dict(self.active) if self.active else None,
                "queued": [j.pid for j in self._pending if not self.active or j.pid != self.active.get("pid")],
            }

    # -- loop -----------------------------------------------------------------
    def _loop(self) -> None:
        while True:
            job = self._queue.get()
            with self._lock:
                if job not in self._pending:
                    continue  # cancelled while waiting
                self._pending.remove(job)
                self.active = {
                    "pid": job.pid, "kind": job.kind, "stage": "", "detail": "", "progress": 0.0, "live": "", "page": None
                }
            try:
                self._run(job)
            except Cancelled:
                self._set_status(job.pid, "cancelled", None)
            except KeyError:
                log.info("project %s was deleted while working on it", job.pid)
            except PipelineError as exc:
                self._set_status(job.pid, "error", str(exc))
            except Exception as exc:  # noqa: BLE001
                log.error("job failed: %s", traceback.format_exc())
                self._set_status(job.pid, "error", f"Errore imprevisto: {exc}")
            finally:
                with self._lock:
                    self.active = None
                    self._cancel.discard(job.pid)

    def _run(self, job: Job) -> None:
        try:
            project = self.store.load(job.pid)
        except KeyError:
            return
        if job.kind == "full":
            self._run_full(project)
        elif job.kind == "rewrite_page" and job.page is not None:
            self._rewrite_page(project, job.page)
        elif job.kind == "voice_page" and job.page is not None:
            self._voice(project, [job.page])
        elif job.kind == "voice_all":
            self._voice(project, [p["index"] for p in project["pages"] if not p.get("skip")])

    # -- helpers ----------------------------------------------------------------
    def _check_cancel(self, pid: str) -> None:
        if pid in self._cancel:
            raise Cancelled()

    def _progress(
        self, stage: str, detail: str, progress: float, live: str | None = None, page: int | None = None
    ) -> None:
        with self._lock:
            if self.active is None:
                return
            self.active.update(
                stage=stage, detail=detail, progress=round(max(0.0, min(1.0, progress)), 4), page=page
            )
            if live is not None:
                self.active["live"] = live

    def _set_live(self, text: str) -> None:
        with self._lock:
            if self.active is not None:
                self.active["live"] = text

    def _append_live(self, piece: str) -> None:
        with self._lock:
            if self.active is not None:
                self.active["live"] = (self.active.get("live", "") + piece)[-6000:]

    def _set_status(self, pid: str, status: str, error: str | None) -> None:
        def apply(p: Project) -> None:
            p["status"] = status
            p["error"] = error

        try:
            self.store.update(pid, apply)
        except KeyError:
            pass

    def _free_gpu_for_llm(self) -> None:
        self.engine.unload()
        self.verifier.unload()

    # -- stages -----------------------------------------------------------------
    def _run_full(self, project: Project) -> None:
        pid = project["id"]
        settings = load_settings()
        opts = project["options"]
        pdf = self.store.pdf_path(pid)

        # 1. read
        if not project.get("read"):
            self._set_status(pid, "reading", None)
            self._progress("reading", "Leggo il PDF", 0.0)
            pages = extract_pages(pdf)

            def apply_text(p: Project) -> None:
                for info in pages:
                    p["pages"][info.index]["text"] = info.text
                    p["pages"][info.index]["visual"] = info.visual
                p["read"] = True

            project = self.store.update(pid, apply_text)

        # 2. write
        if any(not p["script"].strip() and not p.get("skip") for p in project["pages"]):
            self._set_status(pid, "writing", None)
            project = self._write_all(self.store.load(pid), settings, opts)

        # 3. voice
        project = self.store.load(pid)
        todo = [p["index"] for p in project["pages"] if not p.get("audio") and p["script"].strip() and not p.get("skip")]
        self._voice(project, todo)

    def _ollama(self, settings) -> Ollama:
        ollama = Ollama(settings.ollama_url)
        if ollama.version() is None:
            raise PipelineError("Ollama non risponde. Avvia Ollama e riprova.")
        return ollama

    def _write_all(self, project: Project, settings, opts: dict[str, Any]) -> Project:
        pid = project["id"]
        model = opts.get("llm_model") or settings.llm_model
        ollama = self._ollama(settings)
        if not ollama.has_model(model):
            raise PipelineError(f"Il modello {model} non è installato in Ollama. Scaricalo dalle impostazioni.")
        self._free_gpu_for_llm()
        included = [p["index"] for p in project["pages"] if not p.get("skip")]
        texts = [project["pages"][i]["text"] for i in included]

        lang = opts.get("language") or "auto"
        if lang not in ("it", "en"):
            lang = prompts.guess_language(" ".join(texts))

        if not project.get("outline"):
            self._progress("writing", "Capisco di cosa parlano gli appunti", 0.0, live="")
            outline = self._outline(ollama, model, lang, texts, settings)
            if opts.get("language", "auto") == "auto" and outline.get("lang") in ("it", "en"):
                lang = outline["lang"]

            topics = [""] * project["page_count"]  # the outline only saw included pages: map its topics back
            for i, topic in zip(included, outline["topics"]):
                topics[i] = topic
            outline["topics"] = topics

            def apply_outline(p: Project) -> None:
                p["outline"] = {k: v for k, v in outline.items() if k != "lang"}
                p["language"] = lang
                if outline.get("title") and p.get("title_auto", True):
                    p["title"] = outline["title"]

            project = self.store.update(pid, apply_outline)
        lang = project.get("language") or lang

        vision = bool(opts.get("use_vision", True)) and "vision" in ollama.capabilities(model)
        total = len(included)
        for n, i in enumerate(included):
            page = project["pages"][i]
            if page["script"].strip():
                continue
            self._check_cancel(pid)
            self._progress("writing", f"Scrivo la spiegazione · pagina {i + 1} ({n + 1} di {total})", n / total, live="", page=i)
            script = self._write_page(ollama, model, project, i, lang, vision, settings)

            def apply_script(p: Project, i: int = i, script: str = script) -> None:
                p["pages"][i]["script"] = script
                p["pages"][i]["status"] = "written"

            project = self.store.update(pid, apply_script)
        self._progress("writing", "Copione pronto", 1.0)
        ollama.unload(model)
        return project

    def _outline(self, ollama: Ollama, model: str, lang: str, texts: list[str], settings) -> dict[str, Any]:
        try:
            raw = ollama.chat(
                model,
                [{"role": "user", "content": prompts.outline_prompt(lang, texts)}],
                fmt=prompts.OUTLINE_SCHEMA,
                options={"temperature": 0.2, "num_ctx": NUM_CTX, "num_predict": 1500},
                think=False,
            )
            data = json.loads(raw)
        except (OllamaError, json.JSONDecodeError) as exc:
            log.warning("outline failed: %s", exc)
            data = {}
        topics = [str(t) for t in (data.get("argomenti") or [])][: len(texts)]
        topics += [""] * (len(texts) - len(topics))
        return {
            "title": str(data.get("titolo") or "").strip()[:120],
            "subject": str(data.get("materia") or "").strip()[:120],
            "overview": str(data.get("panoramica") or "").strip(),
            "topics": topics,
            "lang": data.get("lingua"),
        }

    def _write_page(
        self, ollama: Ollama, model: str, project: Project, i: int, lang: str, vision: bool, settings
    ) -> str:
        opts = project["options"]
        page = project["pages"][i]
        outline = project.get("outline") or {}
        included = [p["index"] for p in project["pages"] if not p.get("skip") or p["index"] == i]
        position = included.index(i)
        prev = project["pages"][included[position - 1]]["script"] if position > 0 else ""
        voice = voice_for_language(opts.get("voice") or settings.voice, lang)
        ctx = prompts.PageContext(
            title=project["title"],
            subject=outline.get("subject", ""),
            overview=outline.get("overview", ""),
            # nearby topics only: on long documents the full list would crowd the context
            topics=[t if abs(k - i) <= 6 else "" for k, t in enumerate(outline.get("topics", []))],
            page_no=position + 1,  # intro on the first narrated page, closing on the last one
            page_total=len(included),
            text=page["text"],
            has_image=vision,
            previous_tail=_tail(prev),
            narrator=voice.name if voice else "Giulia",
        )
        style = opts.get("style") or settings.style
        follow_along = bool(opts.get("follow_along", False))
        message: dict[str, Any] = {
            "role": "user",
            "content": prompts.page_prompt(lang, ctx, style, page["visual"], follow_along),
        }
        if vision:
            message["images"] = [image_b64(render_page_png(self.store.pdf_path(project["id"]), i, 1280))]
        system = prompts.system_prompt(lang, style, ctx.narrator, follow_along, opts.get("instructions", ""))
        messages = [{"role": "system", "content": system}, message]
        script = ""
        for temperature in (0.7, 0.4):  # the model sometimes slips a CJK word in: write the page again, cooler
            self._set_live("")
            raw = ollama.chat(
                model,
                messages,
                options={"temperature": temperature, "top_p": 0.9, "num_ctx": NUM_CTX, "num_predict": 2500},
                think=bool(settings.think),
                on_token=self._append_live,
            )
            script = _strip_meta(raw)
            if not FOREIGN_SCRIPT.search(script):
                break
        script = FOREIGN_SCRIPT.sub("", script)
        if not script and not page["text"].strip():
            return " "  # blank page: nothing to say, but mark as written
        return script or " "

    def _rewrite_page(self, project: Project, i: int) -> None:
        pid = project["id"]
        settings = load_settings()
        opts = project["options"]
        model = opts.get("llm_model") or settings.llm_model
        ollama = self._ollama(settings)
        self._free_gpu_for_llm()
        lang = project.get("language") or "it"
        vision = bool(opts.get("use_vision", True)) and "vision" in ollama.capabilities(model)
        self._set_status(pid, "writing", None)
        self._progress("writing", f"Riscrivo la pagina {i + 1}", 0.0, live="", page=i)
        script = self._write_page(ollama, model, project, i, lang, vision, settings)
        ollama.unload(model)

        def apply(p: Project) -> None:
            p["pages"][i]["script"] = script
            p["pages"][i]["status"] = "written"

        self.store.update(pid, apply)
        self._voice(self.store.load(pid), [i])

    # -- voice ------------------------------------------------------------------
    def _voice(self, project: Project, indices: list[int]) -> None:
        pid = project["id"]
        settings = load_settings()
        opts = project["options"]
        lang = project.get("language") or "it"
        voice = voice_for_language(opts.get("voice") or settings.voice, lang)
        if voice is None:
            raise PipelineError("Nessuna voce disponibile.")
        if not model_downloaded(TTS_MODEL_ID):
            raise PipelineError("Il modello vocale non è ancora stato scaricato. Completa la configurazione iniziale.")
        verify = bool(opts.get("verify_audio", settings.verify_audio)) and model_downloaded(ASR_MODEL_ID)
        self._set_status(pid, "speaking", None)

        plan = []
        for i in indices:
            sentences = split_sentences(clean_for_speech(project["pages"][i]["script"], lang))
            plan.append((i, sentences))
        total = sum(len(s) for _, s in plan) or 1
        done = 0
        self._progress("speaking", "Preparo la voce", 0.0, live="")
        self.engine.load()
        if verify:
            self.verifier.load()

        for i, sentences in plan:
            self._check_cancel(pid)
            label = f"Registro la pagina {i + 1}"
            clips: list[np.ndarray] = []
            for start in range(0, len(sentences), 6):
                self._check_cancel(pid)
                batch = sentences[start : start + 6]
                self._progress("speaking", label, done / total, live=batch[0].text, page=i)
                clips.extend(self._synth_checked([s.text for s in batch], lang, voice, verify))
                done += len(batch)
            self._save_page_audio(project, i, sentences, clips)
            project = self.store.load(pid)
        self._progress("speaking", "Fatto", 1.0)
        narrated = [p for p in project["pages"] if not p.get("skip")]
        complete = all(p.get("audio") or not p["script"].strip() for p in narrated)
        complete = complete and all(p["script"] for p in narrated)
        self._set_status(pid, "ready" if complete else "partial", None)

    def _synth_checked(self, texts: list[str], lang: str, voice: Voice, verify: bool) -> list[np.ndarray]:
        clips = self.engine.synthesize(texts, lang, voice)
        sr = self.engine.sample_rate
        scores = self._score(texts, clips, sr, lang, verify)
        for attempt in range(2):
            bad = [k for k, s in enumerate(scores) if s < MIN_SIMILARITY]
            if not bad:
                break
            log.info("retrying %d/%d clips (attempt %d)", len(bad), len(texts), attempt + 1)
            retry = self.engine.synthesize([texts[k] for k in bad], lang, voice, temperature=0.7 - 0.15 * attempt)
            new_scores = self._score([texts[k] for k in bad], retry, sr, lang, verify)
            for k, clip, score in zip(bad, retry, new_scores):
                if score > scores[k]:
                    clips[k], scores[k] = clip, score
        return clips

    def _score(self, texts: list[str], clips: list[np.ndarray], sr: int, lang: str, verify: bool) -> list[float]:
        scores = []
        for text, clip in zip(texts, clips):
            seconds = clip.size / sr
            expected = expected_seconds(text, lang)
            ok_len = expected * 0.35 <= seconds <= expected * 2.4 + 1.5
            scores.append(1.0 if ok_len else 0.0)
        if verify:
            heard = self.verifier.transcribe(clips, sr, lang)
            scores = [min(s, similarity(t, h, lang)) for s, t, h in zip(scores, texts, heard)]
        return scores

    def _save_page_audio(self, project: Project, i: int, sentences, clips: list[np.ndarray]) -> None:
        pid = project["id"]
        sr = self.engine.sample_rate
        parts = [silence(LEAD_IN, sr)]
        t = LEAD_IN
        timings = []
        for s, clip in zip(sentences, clips):
            start = t
            parts.append(clip)
            t += clip.size / sr
            timings.append({"text": s.text, "start": round(start, 3), "end": round(t, 3), "p": s.paragraph_end})
            gap = PARAGRAPH_GAP if s.paragraph_end else SENTENCE_GAP
            parts.append(silence(gap, sr))
            t += gap
        name = f"page_{i + 1:03d}.mp3"
        duration = 0.0
        if clips:
            wav = np.concatenate(parts)
            encode_mp3(wav, sr, self.store.audio_dir(pid) / name)
            duration = round(wav.size / sr, 3)

        def apply(p: Project) -> None:
            page = p["pages"][i]
            page["sentences"] = timings
            page["audio"] = name if clips else None
            page["duration"] = duration
            page["status"] = "voiced"
            page["version"] = page.get("version", 0) + 1

        self.store.update(pid, apply)


# ---------------------------------------------------------------------------
# Setup (model downloads)
# ---------------------------------------------------------------------------


class Setup:
    def __init__(self) -> None:
        self.tasks: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()
        self._cached: dict[str, bool] = {}

    def check(self) -> dict[str, Any]:
        settings = load_settings()
        ollama = Ollama(settings.ollama_url)
        version = ollama.version()
        models = []
        if version:
            try:
                models = [m["name"] for m in ollama.list_models()]
            except Exception:  # noqa: BLE001
                models = []
        for key, repo in (("tts", TTS_MODEL_ID), ("asr", ASR_MODEL_ID)):
            if not self._cached.get(key):
                self._cached[key] = model_downloaded(repo)
        wanted = settings.llm_model if ":" in settings.llm_model else settings.llm_model + ":latest"
        return {
            "ollama": {"running": version is not None, "version": version},
            "llm": {"model": settings.llm_model, "installed": wanted in models, "available": models},
            "tts": {"model": TTS_MODEL_ID, "installed": self._cached["tts"]},
            "asr": {"model": ASR_MODEL_ID, "installed": self._cached["asr"]},
            "gpu": gpu_info(),
            "tasks": self.snapshot(),
        }

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {k: dict(v) for k, v in self.tasks.items()}

    def start(self, kind: str) -> None:
        with self._lock:
            if self.tasks.get(kind, {}).get("status") == "running":
                return
            self.tasks[kind] = {"status": "running", "progress": 0.0, "detail": "Avvio download"}
        threading.Thread(target=self._run, args=(kind,), daemon=True, name=f"setup-{kind}").start()

    def _update(self, kind: str, **fields: Any) -> None:
        with self._lock:
            self.tasks.setdefault(kind, {}).update(fields)

    def _run(self, kind: str) -> None:
        try:
            if kind == "llm":
                settings = load_settings()

                def on(status: str, frac: float | None) -> None:
                    self._update(kind, detail=status, **({"progress": frac} if frac is not None else {}))

                Ollama(settings.ollama_url).pull(settings.llm_model, on)
            elif kind in ("tts", "asr"):
                repo = TTS_MODEL_ID if kind == "tts" else ASR_MODEL_ID
                download_model(repo, lambda f: self._update(kind, progress=f, detail="Download in corso"))
                self._cached[kind] = True
            self._update(kind, status="done", progress=1.0, detail="Completato")
        except Exception as exc:  # noqa: BLE001
            log.error("setup %s failed: %s", kind, traceback.format_exc())
            self._update(kind, status="error", detail=str(exc))


_gpu: dict[str, Any] | None = None


def gpu_info() -> dict[str, Any]:
    global _gpu
    if _gpu is None:
        try:
            import torch

            if torch.cuda.is_available():
                props = torch.cuda.get_device_properties(0)
                _gpu = {"cuda": True, "name": props.name, "vram_gb": round(props.total_memory / 1024**3, 1)}
            else:
                _gpu = {"cuda": False, "name": "CPU", "vram_gb": 0}
        except Exception:  # noqa: BLE001
            _gpu = {"cuda": False, "name": "CPU", "vram_gb": 0}
    return _gpu


# ---------------------------------------------------------------------------
# Text utilities
# ---------------------------------------------------------------------------

_META = re.compile(
    r"^\s*(?:certo|ecco|ok(?:ay)?|sure|here(?:'s| is)|perfetto|va bene)\b[^\n]{0,120}:\s*$",
    re.I,
)


def _strip_meta(text: str) -> str:
    """Remove chatty preambles ("Ecco la spiegazione:") and wrapping quotes."""
    t = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    lines = t.split("\n")
    while lines and (_META.match(lines[0]) or not lines[0].strip()):
        lines.pop(0)
    t = "\n".join(lines).strip()
    if len(t) > 2 and t[0] in "\"«“" and t[-1] in "\"»”":
        t = t[1:-1].strip()
    return t


def _tail(script: str, chars: int = 500) -> str:
    s = script.strip()
    if len(s) <= chars:
        return s
    cut = s[-chars:]
    m = re.search(r"[.!?]\s+", cut)
    return cut[m.end() :] if m else cut
