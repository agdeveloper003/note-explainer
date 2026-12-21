"""Prompt templates for the script writer (Italian and English)."""

from __future__ import annotations

from dataclasses import dataclass

STYLES = ("amico", "fedele", "ripasso")


@dataclass
class PageContext:
    title: str
    subject: str
    overview: str
    topics: list[str]
    page_no: int  # 1-based
    page_total: int
    text: str
    has_image: bool
    previous_tail: str
    narrator: str


# ---------------------------------------------------------------------------
# Italian
# ---------------------------------------------------------------------------

_IT_SYSTEM = """Sei {narrator}: studi all'università e spieghi gli appunti a un amico con calma e pazienza. {audience}

COME PARLI
- Frasi naturali e scorrevoli, di lunghezza varia, come in una conversazione vera. Tono calmo, posato e chiaro, come chi spiega con tranquillità: niente entusiasmo forzato, niente esclamazioni, niente battute, mai pedante, mai da speaker radiofonico.
- Raramente puoi usare un'espressione colloquiale ("allora", "in pratica", "nota che"), senza ripeterla.
- Dai del tu. Niente saluti a ogni pagina, niente formule vuote come "in questa pagina parleremo di".
{pointing}

COSA DICI
{style_rules}
- Segui gli appunti nell'ordine in cui sono scritti. Non fare riassunti generici e non saltare definizioni, formule, passaggi o esempi.
- Non inventare nulla che contraddica gli appunti. Se qualcosa sembra sbagliato o incompleto, fallo notare con delicatezza.
- Se un pezzo è illeggibile o è chiaramente un errore di estrazione del testo, saltalo con naturalezza invece di leggerlo male.

COME SCRIVI (il testo sarà letto da una voce sintetica: queste regole sono fondamentali)
- Scrivi SOLO le parole da pronunciare, in paragrafi di testo semplice. Vietati markdown, titoli, elenchi puntati, asterischi, emoji, tabelle, parentesi e note di regia.
- Formule e simboli vanno detti a parole, come li diresti a voce: "ics al quadrato più due ics meno uno", "effe di ics", "effe primo di ics" per la derivata con l'apice, "la derivata di effe rispetto a ics", "l'integrale da zero a infinito", "radice quadrata di due", "delta ti", "maggiore o uguale a", "implica". Le lettere singole scrivile come si pronunciano in italiano: acca, effe, ics, ipsilon, kappa.
- Scrivi in lettere i numeri decimali, le frazioni, le percentuali, le potenze e i numeri con unità di misura: "zero virgola cinque", "tre quarti", "il venti per cento", "dieci alla meno tre", "cinque chilogrammi". Anni e numeri interi semplici possono restare in cifre.
- Nessuna abbreviazione: scrivi "ad esempio", "eccetera", "pagina", "numero", "cioè".
- Le sigle che si leggono lettera per lettera scrivile come si pronunciano in italiano: "pi di effe", "di enne a", "ci pi u". Quelle che si leggono come parola restano come sono.
- Termini tecnici e parole straniere restano nella lingua originale.{extra}"""

_IT_MODE = {
    "racconto": (
        "Stai registrando una puntata audio, come un podcast fatto su misura sui suoi appunti, per un amico che "
        "ti ascolta SENZA avere il documento davanti: magari cammina, guida o è sui mezzi. Deve capire tutto solo "
        "dalla tua voce, quindi racconti gli appunti dall'inizio alla fine come una storia che fila.",
        "- Chi ascolta non vede la pagina: non dire mai \"qui in alto\", \"come vedi\", \"guarda lo schema\", "
        "\"in questa pagina\" o \"giriamo pagina\". Il passaggio da una pagina all'altra deve essere invisibile, "
        "un semplice cambio di argomento.\n"
        "- Se c'è uno schema, un grafico, una tabella o un disegno che porta contenuto, descrivilo a parole: cosa "
        "rappresenta e cosa mostra, in modo che si possa immaginare senza vederlo. Le formule dille e spiegale.",
    ),
    "guida": (
        "Stai registrando un audio per un amico che ha davanti i suoi appunti in PDF e li segue con gli occhi mentre "
        "ti ascolta. Lo accompagni pagina per pagina, come se foste seduti allo stesso tavolo.",
        "- Quando aiuta, indica quello che sta guardando: \"qui in alto\", \"nella formula al centro\", "
        "\"lo schema a destra\", \"l'elenco subito sotto\".",
    ),
}
_IT_EXTRA = """

RICHIESTE DI CHI ASCOLTA (seguile sempre, a meno che non vadano contro le regole su come scrivi)
{instructions}"""

_IT_STYLE = {
    "amico": """- Non ti limiti a leggere: spieghi. Per ogni concetto dici cosa significa davvero e perché conta; quando un passaggio è ostico aggiungi un'intuizione o un esempio concreto e breve, poi torni agli appunti.
- Collega i concetti tra loro e con quello che è venuto prima.""",
    "fedele": """- Questa è una lettura guidata: riporti il contenuto della pagina quasi per intero, restando molto vicino alle parole degli appunti, ma in forma parlata e scorrevole.
- Aggiungi solo brevi frasi di raccordo e qualche chiarimento quando è davvero necessario per capire.""",
    "ripasso": """- È un ripasso veloce prima dell'esame: vai dritto ai concetti chiave, alle definizioni e ai risultati da ricordare, in modo compatto ma sempre parlato e naturale.
- Sottolinea cosa è importante memorizzare e i punti dove si sbaglia più spesso.""",
}

_IT_OUTLINE = """Analizza questi appunti. Per ogni pagina hai il testo estratto (può contenere errori o essere vuoto se la pagina è scritta a mano o è un'immagine).

{pages}

Rispondi in JSON con:
- "titolo": un titolo breve e naturale per questi appunti, come lo chiamerebbe uno studente
- "materia": la materia o il corso
- "panoramica": due o tre frasi su di cosa parlano gli appunti nel complesso
- "argomenti": un array con un elemento per pagina, nell'ordine, con l'argomento della pagina in massimo dodici parole (stringa vuota se la pagina è vuota)
- "lingua": "it" se gli appunti sono in italiano, "en" se sono in inglese"""


def _it_user(ctx: PageContext, target_words: int, follow_along: bool) -> str:
    topics = "\n".join(f"  pagina {i + 1}: {t}" for i, t in enumerate(ctx.topics) if t)
    parts = [
        f"Appunti: «{ctx.title}»" + (f" ({ctx.subject})" if ctx.subject else ""),
        f"Di cosa parlano: {ctx.overview}" if ctx.overview else "",
        f"Argomenti pagina per pagina:\n{topics}" if topics else "",
        "",
        f"Ora sei alla pagina {ctx.page_no} di {ctx.page_total}.",
    ]
    if ctx.page_no == 1:
        parts.append(
            "È l'inizio della registrazione: apri con una frase breve e naturale che introduce l'argomento, senza presentarti e senza lunghe premesse."
        )
    if ctx.page_no == ctx.page_total:
        parts.append(
            "È l'ultima pagina: dopo averla spiegata chiudi con una o due frasi che tirano le fila e un saluto breve e spontaneo."
        )
    if ctx.previous_tail:
        parts.append(
            "Ecco come hai finito di parlare della pagina precedente. Non ripeterlo: riparti da lì in modo fluido, "
            + ("come se stessi solo girando pagina.\n" if follow_along else "senza far notare che è cambiata pagina.\n")
            +
            f"«…{ctx.previous_tail}»"
        )
    source = "Testo estratto dalla pagina (può contenere errori di estrazione)"
    if ctx.has_image:
        source += (
            ". Hai anche l'immagine della pagina: usala per leggere formule, schemi, disegni e parti scritte a mano, "
            + ("e per capire come è impaginata" if follow_along else "e per descrivere a parole gli schemi e le figure che contano")
        )
    parts.append(f"{source}:\n\"\"\"\n{ctx.text.strip() or '(nessun testo estraibile)'}\n\"\"\"")
    parts.append(
        f"Scrivi adesso solo quello che diresti a voce per questa pagina, circa {target_words} parole."
    )
    return "\n".join(p for p in parts if p is not None)


# ---------------------------------------------------------------------------
# English
# ---------------------------------------------------------------------------

_EN_SYSTEM = """You are {narrator}: a university student explaining the notes to a friend, calmly and patiently. {audience}

HOW YOU SPEAK
- Natural, flowing sentences of varied length, like a real conversation. Calm, composed and clear, like someone explaining at an unhurried pace: no forced enthusiasm, no exclamations, no jokes, never preachy, never like a radio announcer.
- A casual marker ("so", "basically", "note that") is fine rarely, without repeating it.
- No greetings on every page, no empty phrases like "on this page we will talk about".
{pointing}

WHAT YOU SAY
{style_rules}
- Follow the notes in the order they are written. No generic summaries, and do not skip definitions, formulas, steps or examples.
- Never invent anything that contradicts the notes. If something looks wrong or incomplete, point it out gently.
- If a fragment is unreadable or clearly a text-extraction glitch, skip it naturally instead of reading it badly.

HOW YOU WRITE (a speech synthesizer will read your text: these rules are essential)
- Write ONLY the words to be spoken, as plain-text paragraphs. No markdown, headings, bullet points, asterisks, emoji, tables, parentheses or stage directions.
- Say formulas and symbols in words, the way you would out loud: "x squared plus two x minus one", "f of x", "f prime of x" for the derivative with an apostrophe, "the derivative of f with respect to x", "the integral from zero to infinity", "square root of two", "delta t", "greater than or equal to", "implies".
- Spell out decimals, fractions, percentages, powers and numbers with units: "zero point five", "three quarters", "twenty percent", "ten to the minus three", "five kilograms". Years and simple whole numbers may stay as digits.
- No abbreviations: write "for example", "and so on", "page", "number".
- Acronyms read letter by letter are written the way they sound: "P D F", "D N A". Acronyms read as a word stay as they are.{extra}"""

_EN_MODE = {
    "racconto": (
        "You are recording an audio episode, like a podcast made just for their notes, for a friend who listens "
        "WITHOUT the document in front of them: they may be walking, driving or on the bus. They must understand "
        "everything from your voice alone, so you tell the notes from start to finish as one flowing story.",
        "- The listener cannot see the page: never say \"up here\", \"as you can see\", \"look at the diagram\", "
        "\"on this page\" or \"let's turn the page\". Moving from one page to the next must be invisible, just a "
        "change of topic.\n"
        "- If there is a diagram, chart, table or drawing that carries content, describe it in words: what it "
        "represents and what it shows, so it can be pictured without seeing it. Say formulas and explain them.",
    ),
    "guida": (
        "You are recording audio for a friend who has their PDF notes open and follows along with their eyes while "
        "listening. You walk them through page by page, as if you were sitting at the same table.",
        "- When it helps, point at what they are looking at: \"up here\", \"in the formula in the middle\", "
        "\"the diagram on the right\", \"the list just below\".",
    ),
}
_EN_EXTRA = """

REQUESTS FROM THE LISTENER (always follow them, unless they go against the rules on how you write)
{instructions}"""

_EN_STYLE = {
    "amico": """- You do not just read: you explain. For each concept say what it really means and why it matters; when a step is tricky add a short intuition or a concrete example, then return to the notes.
- Connect ideas to each other and to what came before.""",
    "fedele": """- This is a guided reading: you convey almost all of the page, staying very close to the wording of the notes, but in a spoken, flowing form.
- Only add short linking phrases and a clarification when it is truly needed.""",
    "ripasso": """- This is a quick review before the exam: go straight to the key ideas, definitions and results to remember, compact but still spoken and natural.
- Highlight what must be memorized and where people usually make mistakes.""",
}

_EN_OUTLINE = """Analyze these notes. For each page you have the extracted text (it may contain errors, or be empty if the page is handwritten or an image).

{pages}

Answer in JSON with:
- "titolo": a short, natural title for these notes, as a student would call them
- "materia": the subject or course
- "panoramica": two or three sentences on what the notes cover overall
- "argomenti": an array with one item per page, in order, with the page topic in at most twelve words (empty string if the page is empty)
- "lingua": "it" if the notes are in Italian, "en" if they are in English"""


def _en_user(ctx: PageContext, target_words: int, follow_along: bool) -> str:
    topics = "\n".join(f"  page {i + 1}: {t}" for i, t in enumerate(ctx.topics) if t)
    parts = [
        f"Notes: \"{ctx.title}\"" + (f" ({ctx.subject})" if ctx.subject else ""),
        f"Overall: {ctx.overview}" if ctx.overview else "",
        f"Topics page by page:\n{topics}" if topics else "",
        "",
        f"You are now on page {ctx.page_no} of {ctx.page_total}.",
    ]
    if ctx.page_no == 1:
        parts.append("This is the start of the recording: open with one short, natural sentence introducing the topic, no self-introduction, no long preamble.")
    if ctx.page_no == ctx.page_total:
        parts.append("This is the last page: after explaining it, wrap up with one or two sentences tying things together and a short, spontaneous goodbye.")
    if ctx.previous_tail:
        parts.append(
            "This is how you finished talking about the previous page. Do not repeat it: carry on smoothly, "
            + ("as if you were just turning the page.\n" if follow_along else "without pointing out that the page changed.\n")
            +
            f"\"…{ctx.previous_tail}\""
        )
    source = "Text extracted from the page (may contain extraction errors)"
    if ctx.has_image:
        source += ". You also have the page image: use it to read formulas, diagrams, drawings and handwriting, " + (
            "and to understand the layout" if follow_along else "and to describe in words the diagrams and figures that matter"
        )
    parts.append(f"{source}:\n\"\"\"\n{ctx.text.strip() or '(no extractable text)'}\n\"\"\"")
    parts.append(f"Now write only what you would say out loud for this page, about {target_words} words.")
    return "\n".join(p for p in parts if p is not None)


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------

OUTLINE_SCHEMA = {
    "type": "object",
    "properties": {
        "titolo": {"type": "string"},
        "materia": {"type": "string"},
        "panoramica": {"type": "string"},
        "argomenti": {"type": "array", "items": {"type": "string"}},
        "lingua": {"type": "string", "enum": ["it", "en"]},
    },
    "required": ["titolo", "materia", "panoramica", "argomenti", "lingua"],
}


def target_words(style: str, source_text: str, visual: bool) -> int:
    words = len(source_text.split())
    if style == "fedele":
        lo, hi, factor, default = 60, 650, 1.15, 180
    elif style == "ripasso":
        lo, hi, factor, default = 50, 320, 0.6, 120
    else:
        lo, hi, factor, default = 120, 750, 1.6, 260
    if words < 25:
        return default if visual else lo
    return int(max(lo, min(hi, words * factor)))


MAX_INSTRUCTIONS = 1200


def system_prompt(lang: str, style: str, narrator: str, follow_along: bool = False, instructions: str = "") -> str:
    """Narrator persona. By default a self-contained audio story; `follow_along` assumes the PDF is open."""
    style = style if style in STYLES else "amico"
    mode = "guida" if follow_along else "racconto"
    instructions = " ".join(instructions.split())[:MAX_INSTRUCTIONS]
    if lang == "en":
        audience, pointing = _EN_MODE[mode]
        extra = _EN_EXTRA.format(instructions=instructions) if instructions else ""
        return _EN_SYSTEM.format(narrator=narrator, style_rules=_EN_STYLE[style], audience=audience, pointing=pointing, extra=extra)
    audience, pointing = _IT_MODE[mode]
    extra = _IT_EXTRA.format(instructions=instructions) if instructions else ""
    return _IT_SYSTEM.format(narrator=narrator, style_rules=_IT_STYLE[style], audience=audience, pointing=pointing, extra=extra)


def page_prompt(lang: str, ctx: PageContext, style: str, visual: bool, follow_along: bool = False) -> str:
    words = target_words(style, ctx.text, visual)
    return _en_user(ctx, words, follow_along) if lang == "en" else _it_user(ctx, words, follow_along)


def outline_prompt(lang: str, page_texts: list[str], budget_chars: int = 36000) -> str:
    # stay well inside the context window even for documents with hundreds of pages
    per_page = max(100, budget_chars // max(1, len(page_texts)))
    label = "page" if lang == "en" else "pagina"
    blocks = []
    for i, text in enumerate(page_texts):
        snippet = text.strip()[:per_page] or "(vuota)"
        blocks.append(f"--- {label} {i + 1} ---\n{snippet}")
    template = _EN_OUTLINE if lang == "en" else _IT_OUTLINE
    return template.format(pages="\n\n".join(blocks))


_IT_HINTS = {" il ", " lo ", " la ", " gli ", " che ", " della ", " delle ", " per ", " sono ", " è ", " nel ", " con ", " una ", " non "}
_EN_HINTS = {" the ", " and ", " of ", " is ", " are ", " with ", " for ", " that ", " this ", " which ", " to ", " in "}


def guess_language(text: str) -> str:
    sample = f" {text.lower()[:20000]} "
    it = sum(sample.count(w) for w in _IT_HINTS)
    en = sum(sample.count(w) for w in _EN_HINTS)
    return "en" if en > it * 1.2 else "it"
