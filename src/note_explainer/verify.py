"""Listen back to synthesized speech with Whisper and flag clips that do not match the script."""

from __future__ import annotations

import difflib
import logging
import re
import unicodedata

import numpy as np

from .config import ASR_MODEL_ID

log = logging.getLogger(__name__)

_WHISPER_LANG = {"it": "italian", "en": "english"}


class Verifier:
    def __init__(self, model_id: str = ASR_MODEL_ID) -> None:
        self.model_id = model_id
        self.pipe = None

    @property
    def loaded(self) -> bool:
        return self.pipe is not None

    def load(self) -> None:
        if self.pipe is not None:
            return
        import torch
        from transformers import pipeline

        cuda = torch.cuda.is_available()
        self.pipe = pipeline(
            "automatic-speech-recognition",
            model=self.model_id,
            dtype=torch.float16 if cuda else torch.float32,
            device="cuda:0" if cuda else "cpu",
        )

    def unload(self) -> None:
        self.pipe = None
        from .tts import _free_cuda

        _free_cuda()

    def transcribe(self, clips: list[np.ndarray], sr: int, lang: str) -> list[str]:
        import librosa

        self.load()
        inputs = [
            {"raw": librosa.resample(c, orig_sr=sr, target_sr=16000) if sr != 16000 else c, "sampling_rate": 16000}
            for c in clips
        ]
        out = self.pipe(
            inputs,
            batch_size=8,
            generate_kwargs={"language": _WHISPER_LANG.get(lang, "italian"), "task": "transcribe"},
        )
        return [o["text"].strip() for o in out]


def _words(text: str, lang: str) -> list[str]:
    try:
        from num2words import num2words
    except ImportError:  # pragma: no cover
        num2words = None
    t = text.lower().replace("’", "'")
    if num2words is not None:
        def spell(m: re.Match[str]) -> str:
            try:
                return " " + num2words(int(m.group(0)), lang=lang if lang in ("it", "en") else "it") + " "
            except (ValueError, NotImplementedError, OverflowError):
                return m.group(0)

        t = re.sub(r"\d+", spell, t)
    t = unicodedata.normalize("NFKD", t)
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return [w for w in t.split() if w]


def similarity(expected: str, heard: str, lang: str = "it") -> float:
    a, b = _words(expected, lang), _words(heard, lang)
    if not a:
        return 1.0
    if not b:
        return 0.0
    # compare on characters of the joined words: robust to splits like "l'integrale" / "l integrale"
    return difflib.SequenceMatcher(None, "".join(a), "".join(b), autojunk=False).ratio()
