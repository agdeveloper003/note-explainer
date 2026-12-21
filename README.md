<div align="center">

<img src="src/note_explainer/assets/icon.png" width="72" alt="">

# Note Explainer

**Turn your PDF study notes into a calm spoken explanation — like a podcast episode made from your own notes.**
Runs 100% on your computer. No account, no cloud, no upload.

[Download for Windows](../../releases/latest) · [Listen to a demo](docs/demo-pagina-1.mp3) · [Italiano](#italiano)

<img src="docs/screenshots/project.png" alt="Note Explainer playing a page of calculus notes, with the spoken sentence highlighted" width="100%">

</div>

## Why

Text-to-speech readers sound flat and stumble on formulas. Podcast generators sound great but summarize and generalize, so you can't follow along with your notes.
Note Explainer sits in between. It goes through **your** notes in order, the way a person would. By default it tells them like a calm podcast episode you can follow without looking: diagrams and formulas are described in words. If you'd rather keep the PDF open, switch on *I follow the PDF while listening* and it will point you around the page: *"look at the box in the middle"*, *"the dashed line is the secant"*.

## Features

- **You decide what gets narrated.** Dropping a PDF doesn't start anything. You see every page first: the cover, table of contents and front matter are already left out, and you can click any page in or out (<kbd>Shift</kbd>-click for a range). Then pick style and voice, add notes for the narrator, and press *Start*.
- **A script written for the ear.** A local LLM reads every page, both the text and the image of the page, so it sees diagrams and boxes. It then writes a narration that follows the notes in order. It doesn't summarize or skip.
- **Three styles.**
  - *Explanation*: explains like a friend, with examples.
  - *Guided reading*: stays close to the text and reads formulas in words.
  - *Review*: a brisk review of the key points.
- **Two ways to listen.** A self-contained audio story (default), or a guided walk through the PDF you have open.
- **Your own instructions.** Before generating, tell the narrator what you want, for example *"go slowly through the proofs"* or *"skip the exercises"*. You can rewrite the whole script later with new instructions.
- **A natural, calm voice.** Eight built-in narrators (four Italian, including a neutral assistant-style voice, and four English) with an unhurried, audiobook-like delivery, synthesized with Qwen3-TTS voice cloning.
- **Pronunciation check.** Every sentence is transcribed back with Whisper and compared to the script. Anything that doesn't match is generated again.
- **Formulas spoken properly.** For example, `f'(x²)` becomes *"effe primo di ics al quadrato"* and `h → 0` becomes *"acca che tende a zero"*.
- **Read along.**
  - The spoken sentence is highlighted and the PDF page follows the audio.
  - Click any sentence to jump there.
  - Your position is saved, and you can change the speed.
- **Make it yours.**
  - Edit a page's script and only that page is voiced again.
  - Rewrite a single page, or the whole script with new style and instructions.
  - Switch voice for the whole document.
  - Leave a page out, or bring a skipped one back, even after the script is written.
- **Export and import.** Save the audio as one MP3, or the whole document (PDF, script and audio) as a `.zip` that anyone can open again with *Import*.
- **Progress at a glance.** Each document shows reading, script and voice progress with percentages.
- English and Italian interface, light and dark theme, keyboard shortcuts (<kbd>Space</kbd>, <kbd>←</kbd>/<kbd>→</kbd>, <kbd>PgUp</kbd>/<kbd>PgDn</kbd>).

<img src="docs/screenshots/draft.png" alt="Choosing the pages to narrate: cover and table of contents are already left out" width="100%">

<img src="docs/screenshots/library.png" alt="Home: drop zone, settings and your notes with per-phase progress" width="49%"> <img src="docs/screenshots/project-dark.png" alt="Dark theme" width="49%">

## How it works

```
PDF ──► PyMuPDF: text + page images
          │
          ▼
     Gemma 4 12B (Ollama, vision): outline of the whole document, then a script per page,
          │                        written with the page image and the end of the previous page
          ▼
     Text normalization: symbols, formulas, letters and abbreviations turned into words
          │
          ▼
     Qwen3-TTS 1.7B: voice cloning from the chosen narrator, in batches
          │
          ▼
     Whisper large-v3-turbo: listens back, retries sentences that don't match
          │
          ▼
     MP3 per page + sentence timings for the synced highlight
```

The LLM and the voice model never sit in GPU memory at the same time: the LLM is unloaded before the voice starts.
On an RTX 5070 Ti, the voice runs at about 0.6× real time: 5 minutes of audio take under 3 minutes.
Projects survive restarts. If you close the app in the middle of a job, it picks up where it stopped.

## Requirements

| | |
|---|---|
| OS | Windows 10/11 64-bit (developed and tested on Windows 11) |
| GPU | NVIDIA with **12 GB+ VRAM** recommended (developed on an RTX 5070 Ti 16 GB) |
| RAM | 16 GB+ |
| Disk | ~25 GB: models ≈ 14 GB, Python environment with PyTorch CUDA ≈ 6 GB |
| Other | [Ollama](https://ollama.com). Internet only for the first download of the models. |

## Install (Windows)

1. Download `NoteExplainer-<version>-windows.zip` from [Releases](../../releases/latest) and extract it.
2. Double-click **`Installa Note Explainer.cmd`**. It:
   - installs [uv](https://docs.astral.sh/uv/) if it's missing;
   - creates a Python 3.12 environment with PyTorch CUDA;
   - offers to install Ollama;
   - adds Start menu and desktop shortcuts.
3. Open **Note Explainer**. On first launch, a short checklist downloads the models: the Gemma 4 LLM, the voice model and the pronunciation checker. Then drop a PDF.

To uninstall, run `uninstall.ps1` from the install folder (`%LOCALAPPDATA%\Programs\Note Explainer`). Your documents stay in `Documents\Note Explainer`.

## Run from source

```powershell
git clone https://github.com/agdeveloper003/note-explainer.git
cd note-explainer
uv sync                                   # Python 3.12 + PyTorch CUDA
cd frontend; npm ci; npm run build; cd ..  # builds the UI into src/note_explainer/static
uv run note-explainer                     # opens the app window
```

- `uv run note-explainer --browser` opens the app in your browser instead of a window.
- `uv run note-explainer --server` only starts the API on port 8765. Use it with `npm run dev` in `frontend/` for hot reload.
- `uv run pytest` runs the tests.
- `scripts/build_release.ps1` builds the release zip.

## Where your data lives

Everything is in `Documents\Note Explainer`. Set `NOTE_EXPLAINER_HOME` to use another folder.

| | |
|---|---|
| `projects/` | one folder per PDF: the original file, scripts, audio, page images |
| `voices/` | your own voices (see below) |
| `settings.json`, `note-explainer.log` | settings and log |

**Your own voice.** Put a clean WAV of 10–15 seconds of speech in `voices/` and describe it in `voices/voices.json`. Use the same format as [the built-in list](src/note_explainer/voices/voices.json): `id`, `name`, `lang`, `gender`, `description`, `file`, plus `ref_text`, the exact words spoken in the clip. Only use voices you have the right to use.

## Credits and licenses

- Note Explainer is released under the [MIT license](LICENSE).
- Models are downloaded separately, and each one keeps its own license:
  - [Qwen3-TTS](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-Base) (Apache-2.0)
  - [Whisper large-v3-turbo](https://huggingface.co/openai/whisper-large-v3-turbo) (MIT)
  - [Gemma 4](https://ollama.com/library/gemma4) (Google's Gemma terms)
- The built-in narrators are synthetic voices designed with Qwen3-TTS VoiceDesign. They are not recordings of real people.
- Built with FastAPI, PyMuPDF, pywebview, React and Vite.

---

## Italiano

**Note Explainer trasforma i tuoi appunti PDF in una spiegazione a voce, raccontata con calma come una puntata di podcast.** Funziona tutto in locale, sul tuo computer.

- Un modello linguistico locale legge ogni pagina, testo e immagine, quindi vede anche schemi e riquadri. Poi scrive un copione che segue gli appunti nell'ordine, senza riassumere né generalizzare.
- Di base è un racconto pacato, come una puntata di podcast, da ascoltare anche senza guardare. Se tieni il PDF aperto, attiva *Seguo il PDF* e ti indica dove guardare.
- Trascinare un PDF non avvia niente: prima vedi tutte le pagine, con copertina, indice e premesse già escluse, scegli quali raccontare, lo stile, la voce e le tue indicazioni al narratore (per esempio "spiega con calma le dimostrazioni"), poi premi *Avvia*.
- Tre stili:
  - **Spiegazione**: come un amico, con esempi;
  - **Lettura guidata**: fedele al testo;
  - **Ripasso**: rapido, sui punti chiave.
- Otto voci calme e naturali: quattro italiane, compresa una neutra stile assistente vocale, e quattro inglesi.
- Ogni frase viene riascoltata con Whisper e rigenerata se la pronuncia non torna.
- Le formule si leggono come le direbbe una persona.
- Mentre ascolti, la frase pronunciata è evidenziata e la pagina del PDF segue l'audio. Puoi:
  - modificare il copione;
  - riscrivere una pagina;
  - cambiare voce;
  - escludere o riprendere singole pagine;
  - esportare l'audio in MP3, o tutto il documento in un `.zip` da riaprire con *Importa*.
- Interfaccia in italiano e inglese, tema chiaro e scuro; ogni documento mostra l'avanzamento di lettura, copione e voce.

**Installazione (Windows):** scarica lo zip dalle [Release](../../releases/latest), estrailo e fai doppio clic su **`Installa Note Explainer.cmd`**. Al primo avvio l'app scarica i modelli, circa 14 GB.
Serve una GPU NVIDIA, consigliati 12 GB di VRAM o più, e [Ollama](https://ollama.com).
