"""Speech synthesis with Qwen3-TTS (Base model, cloning a designed narrator voice)."""

from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .config import BUILTIN_VOICES_DIR, TTS_MODEL_ID, custom_voices_dir

log = logging.getLogger(__name__)

LANG_NAMES = {"it": "Italian", "en": "English"}


# ---------------------------------------------------------------------------
# Voices
# ---------------------------------------------------------------------------


@dataclass
class Voice:
    id: str
    name: str
    lang: str
    gender: str
    description: str
    ref_text: str
    ref_audio: Path
    builtin: bool

    def public(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "lang": self.lang,
            "gender": self.gender,
            "description": self.description,
            "builtin": self.builtin,
        }


def _load_voice_dir(folder: Path, builtin: bool) -> list[Voice]:
    index = folder / "voices.json"
    if not index.exists():
        return []
    try:
        items = json.loads(index.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    voices = []
    for item in items:
        audio = folder / item["file"]
        if audio.exists():
            voices.append(
                Voice(
                    id=item["id"],
                    name=item["name"],
                    lang=item.get("lang", "it"),
                    gender=item.get("gender", ""),
                    description=item.get("description", ""),
                    ref_text=item["ref_text"],
                    ref_audio=audio,
                    builtin=builtin,
                )
            )
    return voices


def list_voices() -> list[Voice]:
    return _load_voice_dir(BUILTIN_VOICES_DIR, True) + _load_voice_dir(custom_voices_dir(), False)


def get_voice(voice_id: str, lang: str | None = None) -> Voice | None:
    voices = list_voices()
    for v in voices:
        if v.id == voice_id:
            return v
    for v in voices:  # fallback: first voice in the right language
        if lang is None or v.lang == lang:
            return v
    return voices[0] if voices else None


def voice_for_language(voice_id: str, lang: str) -> Voice | None:
    """Keep the chosen voice if it speaks `lang`, otherwise pick a same-gender voice that does."""
    chosen = get_voice(voice_id)
    if chosen and chosen.lang == lang:
        return chosen
    candidates = [v for v in list_voices() if v.lang == lang]
    if chosen:
        for v in candidates:
            if v.gender == chosen.gender:
                return v
    return candidates[0] if candidates else chosen


# ---------------------------------------------------------------------------
# Model weights
# ---------------------------------------------------------------------------


def model_downloaded(repo_id: str) -> bool:
    from huggingface_hub import snapshot_download

    try:
        snapshot_download(repo_id, local_files_only=True)
        return True
    except Exception:  # noqa: BLE001 - any failure means "not fully cached"
        return False


def download_model(repo_id: str, on_progress: Callable[[float], None]) -> None:
    """Download a Hugging Face repo, reporting byte progress by watching the cache folder."""
    from huggingface_hub import HfApi, constants, snapshot_download

    info = HfApi().model_info(repo_id, files_metadata=True)
    total = sum((s.size or 0) for s in (info.siblings or [])) or 1
    blobs = Path(constants.HF_HUB_CACHE) / ("models--" + repo_id.replace("/", "--")) / "blobs"
    done = threading.Event()
    error: list[BaseException] = []

    def run() -> None:
        try:
            snapshot_download(repo_id)
        except BaseException as exc:  # noqa: BLE001
            error.append(exc)
        finally:
            done.set()

    threading.Thread(target=run, daemon=True).start()
    while not done.wait(0.5):
        size = sum(f.stat().st_size for f in blobs.glob("*") if f.is_file()) if blobs.exists() else 0
        on_progress(min(0.99, size / total))
    if error:
        raise error[0]
    on_progress(1.0)


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------


class Interrupted(Exception):
    """Raised from inside generation when the job it belongs to was stopped."""


class SpeechEngine:
    def __init__(self, model_id: str = TTS_MODEL_ID) -> None:
        self.model_id = model_id
        self.model = None
        self.sample_rate = 24000
        self._prompts: dict[str, object] = {}
        self._lock = threading.Lock()
        # Polled before every decoding step, so a stop request lands within a fraction of a second
        # instead of after the whole batch (which can take a minute).
        self.should_stop: Callable[[], bool] = lambda: False

    @property
    def loaded(self) -> bool:
        return self.model is not None

    def load(self) -> None:
        if self.model is not None:
            return
        import torch
        from qwen_tts import Qwen3TTSModel

        cuda = torch.cuda.is_available()
        kwargs = {
            "device_map": "cuda:0" if cuda else "cpu",
            "dtype": torch.bfloat16 if cuda else torch.float32,
        }
        t0 = time.time()
        try:
            self.model = Qwen3TTSModel.from_pretrained(self.model_id, attn_implementation="sdpa", **kwargs)
        except (ValueError, TypeError, ImportError) as exc:
            log.warning("sdpa attention unavailable (%s), falling back to default", exc)
            self.model = Qwen3TTSModel.from_pretrained(self.model_id, **kwargs)
        log.info("TTS loaded in %.1fs", time.time() - t0)

        def check(_module, _args):
            if self.should_stop():
                raise Interrupted()

        self.model.model.talker.register_forward_pre_hook(check)

    def unload(self) -> None:
        if self.model is None:
            return
        self.model = None
        self._prompts.clear()
        _free_cuda()

    def _prompt(self, voice: Voice):
        key = f"{voice.id}:{voice.ref_audio.stat().st_mtime_ns}"
        if key not in self._prompts:
            self._prompts[key] = self.model.create_voice_clone_prompt(
                ref_audio=str(voice.ref_audio), ref_text=voice.ref_text, x_vector_only_mode=False
            )
        return self._prompts[key]

    def synthesize(
        self,
        texts: list[str],
        lang: str,
        voice: Voice,
        *,
        temperature: float | None = None,
    ) -> list[np.ndarray]:
        """Synthesize a batch of sentences. Returns cleaned float32 mono clips at self.sample_rate."""
        if not texts:
            return []
        self.load()
        with self._lock:
            prompt = self._prompt(voice)
            longest = max(len(t) for t in texts)
            # 12 Hz codec: ~1 token per 80 ms. Allow up to ~2.2x the expected speaking time.
            max_tokens = int(min(2048, 60 + longest * 1.9))
            kwargs = {"max_new_tokens": max_tokens}
            if temperature is not None:
                kwargs["temperature"] = temperature
                kwargs["subtalker_temperature"] = temperature
            wavs, sr = self.model.generate_voice_clone(
                text=texts,
                language=[LANG_NAMES.get(lang, "Italian")] * len(texts),
                voice_clone_prompt=prompt,
                **kwargs,
            )
        self.sample_rate = int(sr)
        return [polish(np.asarray(w, dtype=np.float32), self.sample_rate) for w in wavs]


# ---------------------------------------------------------------------------
# Audio helpers
# ---------------------------------------------------------------------------


def polish(wav: np.ndarray, sr: int) -> np.ndarray:
    """Trim silence at both ends, level the loudness and add tiny fades."""
    if wav.ndim > 1:
        wav = wav.mean(axis=-1)
    if wav.size == 0:
        return wav
    peak = float(np.max(np.abs(wav))) or 1.0
    frame = max(1, int(sr * 0.01))
    energy = np.sqrt(np.convolve(wav**2, np.ones(frame) / frame, mode="same"))
    voiced = np.where(energy > peak * 0.02)[0]
    if voiced.size:
        start = max(0, voiced[0] - int(sr * 0.03))
        end = min(wav.size, voiced[-1] + int(sr * 0.08))
        wav = wav[start:end]
    rms = float(np.sqrt(np.mean(wav**2))) or 1e-6
    wav = wav * (0.08 / rms)  # about -22 dBFS RMS
    peak = float(np.max(np.abs(wav))) or 1.0
    if peak > 0.95:
        wav = wav * (0.95 / peak)
    fade = min(int(sr * 0.012), wav.size // 4)
    if fade > 0:
        ramp = np.linspace(0.0, 1.0, fade, dtype=np.float32)
        wav[:fade] *= ramp
        wav[-fade:] *= ramp[::-1]
    return wav.astype(np.float32)


def silence(seconds: float, sr: int) -> np.ndarray:
    return np.zeros(int(seconds * sr), dtype=np.float32)


def encode_mp3(wav: np.ndarray, sr: int, path: Path, kbps: int = 96) -> None:
    import lameenc

    enc = lameenc.Encoder()
    enc.set_bit_rate(kbps)
    enc.set_in_sample_rate(sr)
    enc.set_channels(1)
    enc.set_quality(2)
    pcm = (np.clip(wav, -1.0, 1.0) * 32767).astype(np.int16).tobytes()
    data = enc.encode(pcm) + enc.flush()
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


def _free_cuda() -> None:
    import gc

    gc.collect()
    try:
        import torch

        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except ImportError:
        pass
