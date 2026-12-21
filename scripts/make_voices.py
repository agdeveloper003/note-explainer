"""Dev tool: design the built-in narrator voices with Qwen3-TTS VoiceDesign.

Generates a few takes per voice, keeps the one Whisper understands best, and writes
src/note_explainer/voices/<id>.wav plus voices.json. Run with:

    uv run python scripts/make_voices.py [--takes 3] [--only giulia,marco]
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from note_explainer.speech import expected_seconds  # noqa: E402
from note_explainer.tts import polish  # noqa: E402
from note_explainer.verify import Verifier, similarity  # noqa: E402

OUT = ROOT / "src" / "note_explainer" / "voices"

REF_IT = (
    "La derivata misura quanto cambia una funzione quando la variabile si sposta di pochissimo. "
    "È un'idea semplice, ma ha conseguenze enormi: ci permette di capire dove una curva cresce, "
    "dove scende e dove raggiunge un massimo. Vediamola con calma, un passo alla volta."
)
REF_EN = (
    "The derivative measures how much a function changes when the variable moves by a tiny amount. "
    "It's a simple idea, but its consequences are huge: it tells us where a curve rises, where it falls, "
    "and where it reaches a maximum. Let's go through it calmly, one step at a time."
)

# Shared delivery: calm and neutral, like an audiobook narrator. The cloned voice inherits the
# prosody of the reference clip, so anything cheerful here ends up in every recording.
CALM = (
    "Calm, neutral and composed delivery, steady unhurried pace, even intonation without exaggerated rises "
    "or emphasis, no smiling, cheerful or excited tone. Sounds like an experienced audiobook narrator reading "
    "a nonfiction book: warm but understated, pleasant to listen to for hours. Clear diction, natural pauses."
)


def _voice(vid: str, name: str, lang: str, gender: str, description: str, who: str) -> dict:
    return {"id": vid, "name": name, "lang": lang, "gender": gender, "description": description, "instruct": f"{who} {CALM}"}


_IT = "speaking standard Italian with a neutral accent."
_EN = "with a neutral accent."

VOICES = [
    _voice("giulia", "Giulia", "it", "f", "Chiara e riflessiva, come una brava docente",
           f"An Italian woman in her late thirties {_IT} Medium-low, clear and thoughtful voice, warm and steady, "
           "like a patient university lecturer explaining to one student."),
    _voice("aria", "Aria", "it", "n", "Neutra e nitida, stile assistente vocale",
           f"A gender-neutral, androgynous voice {_IT} Mid pitch halfway between male and female. Crisp, smooth "
           "and precise like a modern digital voice assistant: polished, friendly but neutral, perfectly even "
           "pacing and articulation, natural and never robotic."),
    _voice("marco", "Marco", "it", "m", "Pacato e rassicurante, ritmo tranquillo",
           f"An Italian man around thirty-five {_IT} Medium-low, warm and steady voice."),
    _voice("paolo", "Paolo", "it", "m", "Sobrio e chiaro, come un buon professore",
           f"An Italian man in his early forties {_IT} Medium-low, clear and thoughtful voice, like a patient teacher."),
    _voice("emma", "Emma", "en", "f", "Calm and clear, easy to follow",
           f"An American woman around thirty {_EN} Medium pitch, smooth and clear timbre."),
    _voice("claire", "Claire", "en", "f", "Soft and low, made for long sessions",
           f"A British woman in her late thirties {_EN} Soft, slightly low and velvety voice."),
    _voice("james", "James", "en", "m", "Calm and reassuring, easy to listen to for hours",
           f"An American man around thirty-five {_EN} Medium-low, warm and steady voice."),
    _voice("daniel", "Daniel", "en", "m", "Deep and unhurried, documentary style",
           f"A British man in his late forties {_EN} Deep, resonant and slow voice, like a documentary narrator."),
]


def pitch_spread(clip: np.ndarray, sr: int) -> float:
    """Standard deviation of the voiced pitch in semitones: lower means a calmer, less sing-song delivery."""
    import librosa

    audio = librosa.resample(clip, orig_sr=sr, target_sr=16000)
    f0, voiced, _ = librosa.pyin(audio, fmin=60, fmax=420, sr=16000, frame_length=1024)
    f0 = f0[voiced & ~np.isnan(f0)]
    if f0.size < 10:
        return 99.0
    semis = 12 * np.log2(f0 / np.median(f0))
    return float(np.std(semis))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--takes", type=int, default=4)
    parser.add_argument("--only", default="")
    parser.add_argument("--keep-dir", default="", help="also save every take here for listening")
    args = parser.parse_args()
    wanted = {v for v in args.only.split(",") if v}

    from qwen_tts import Qwen3TTSModel

    design = Qwen3TTSModel.from_pretrained(
        "Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign",
        device_map="cuda:0",
        dtype=torch.bfloat16,
        attn_implementation="sdpa",
    )
    verifier = Verifier()
    OUT.mkdir(parents=True, exist_ok=True)
    index_path = OUT / "voices.json"
    index = json.loads(index_path.read_text(encoding="utf-8")) if index_path.exists() else []
    known = {v["id"] for v in VOICES}
    index = [e for e in index if e["id"] in known]
    keep = Path(args.keep_dir) if args.keep_dir else None
    if keep:
        keep.mkdir(parents=True, exist_ok=True)

    for spec in VOICES:
        if wanted and spec["id"] not in wanted:
            continue
        ref = REF_EN if spec["lang"] == "en" else REF_IT
        lang_name = "English" if spec["lang"] == "en" else "Italian"
        wavs, sr = design.generate_voice_design(
            text=[ref] * args.takes, language=[lang_name] * args.takes, instruct=[spec["instruct"]] * args.takes
        )
        takes = [polish(np.asarray(w, dtype=np.float32), sr) for w in wavs]
        heard = verifier.transcribe(takes, sr, spec["lang"])
        expected = expected_seconds(ref, spec["lang"])
        best, best_key = 0, None
        for k, (clip, text) in enumerate(zip(takes, heard)):
            sim = similarity(ref, text, spec["lang"])
            dur = clip.size / sr
            spread = pitch_spread(clip, sr)
            # clear pronunciation first, then the calmest intonation, then a natural length
            key = (sim >= 0.95, -round(spread, 1), round(sim, 2), -abs(dur - expected))
            print(f"{spec['id']} take {k}: sim={sim:.3f} pitch_sd={spread:.2f}st dur={dur:.1f}s heard={text!r}")
            if keep:
                sf.write(keep / f"{spec['id']}_take{k}.wav", clip, sr)
            if best_key is None or key > best_key:
                best, best_key = k, key
        sf.write(OUT / f"{spec['id']}.wav", takes[best], sr)
        print(f"-> {spec['id']}: kept take {best}")
        entry = {k: spec[k] for k in ("id", "name", "lang", "gender", "description")}
        entry.update(file=f"{spec['id']}.wav", ref_text=ref)
        index = [e for e in index if e["id"] != spec["id"]] + [entry]

    order = {v["id"]: n for n, v in enumerate(VOICES)}
    index.sort(key=lambda e: order.get(e["id"], 99))
    index_path.write_text(json.dumps(index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if keep:
        shutil.copy(index_path, keep / "voices.json")


if __name__ == "__main__":
    main()
