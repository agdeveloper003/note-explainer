"""Paths and user settings."""

from __future__ import annotations

import json
import os
import threading
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from platformdirs import user_documents_dir

APP_NAME = "Note Explainer"
PACKAGE_DIR = Path(__file__).resolve().parent
BUILTIN_VOICES_DIR = PACKAGE_DIR / "voices"
STATIC_DIR = PACKAGE_DIR / "static"

DEFAULT_LLM = "gemma4:12b"
TTS_MODEL_ID = "Qwen/Qwen3-TTS-12Hz-1.7B-Base"
ASR_MODEL_ID = "openai/whisper-large-v3-turbo"


def data_dir() -> Path:
    """Where projects and settings live. Override with NOTE_EXPLAINER_HOME."""
    env = os.environ.get("NOTE_EXPLAINER_HOME")
    base = Path(env) if env else Path(user_documents_dir()) / APP_NAME
    base.mkdir(parents=True, exist_ok=True)
    return base


def projects_dir() -> Path:
    path = data_dir() / "projects"
    path.mkdir(parents=True, exist_ok=True)
    return path


def custom_voices_dir() -> Path:
    path = data_dir() / "voices"
    path.mkdir(parents=True, exist_ok=True)
    return path


@dataclass
class Settings:
    llm_model: str = DEFAULT_LLM
    ollama_url: str = "http://127.0.0.1:11434"
    voice: str = "giulia"
    style: str = "amico"  # amico | fedele | ripasso
    follow_along: bool = False  # False: self-contained audio story; True: listener follows the PDF
    language: str = "auto"  # auto | it | en
    use_vision: bool = True
    verify_audio: bool = True
    think: bool = False


_lock = threading.Lock()


def _settings_file() -> Path:
    return data_dir() / "settings.json"


def load_settings() -> Settings:
    with _lock:
        path = _settings_file()
        if not path.exists():
            return Settings()
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return Settings()
        known = {f.name for f in fields(Settings)}
        return Settings(**{k: v for k, v in raw.items() if k in known})


def save_settings(settings: Settings) -> Settings:
    with _lock:
        path = _settings_file()
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(settings), indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
    return settings


def update_settings(patch: dict) -> Settings:
    current = asdict(load_settings())
    known = {f.name for f in fields(Settings)}
    for key, value in patch.items():
        if key in known and value is not None:
            current[key] = value
    return save_settings(Settings(**current))
