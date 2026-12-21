"""Make LLM output safe to speak, and split it into sentences for synthesis and sync."""

from __future__ import annotations

import re
from dataclasses import dataclass

_SYMBOLS = {
    "it": {
        "→": " porta a ", "⇒": " implica ", "⇔": " se e solo se ", "↔": " equivale a ",
        "≈": " circa ", "≠": " diverso da ", "≤": " minore o uguale a ", "≥": " maggiore o uguale a ",
        "±": " più o meno ", "×": " per ", "÷": " diviso ", "∞": " infinito ", "√": " radice di ",
        "∑": " sommatoria ", "∫": " integrale ", "∆": " delta ", "Δ": " delta ", "π": " pi greco ",
        "%": " per cento", "&": " e ", "°C": " gradi ", "°": " gradi", "€": " euro", "+": " più ",
        "=": " uguale a ", "<": " minore di ", ">": " maggiore di ", "−": " meno ", "->": " porta a ",
        "=>": " implica ", "∈": " appartenente a ", "∉": " non appartenente a ", "∀": " per ogni ",
        "∃": " esiste ", "⊂": " contenuto in ", "⊆": " contenuto in ", "∪": " unione ", "∩": " intersezione ",
        "∂": " de ", "ℝ": " erre ", "ℕ": " enne ", "ℤ": " zeta ", "ℚ": " cu ", "ℂ": " ci ",
        "α": " alfa ", "β": " beta ", "γ": " gamma ", "δ": " delta ", "ε": " epsilon ", "θ": " teta ",
        "λ": " lambda ", "μ": " mi ", "σ": " sigma ", "Σ": " sigma ", "τ": " tau ", "φ": " fi ", "Φ": " fi ",
        "ω": " omega ", "Ω": " omega ", "ρ": " ro ", "η": " eta ", "ξ": " csi ", "ψ": " psi ",
    },
    "en": {
        "→": " leads to ", "⇒": " implies ", "⇔": " if and only if ", "↔": " is equivalent to ",
        "≈": " approximately ", "≠": " not equal to ", "≤": " less than or equal to ",
        "≥": " greater than or equal to ", "±": " plus or minus ", "×": " times ", "÷": " divided by ",
        "∞": " infinity ", "√": " square root of ", "∑": " sum ", "∫": " integral ", "∆": " delta ",
        "Δ": " delta ", "π": " pi ", "%": " percent", "&": " and ", "°C": " degrees ", "°": " degrees",
        "€": " euros", "+": " plus ", "=": " equals ", "<": " less than ", ">": " greater than ",
        "−": " minus ", "->": " leads to ", "=>": " implies ", "∈": " in ", "∉": " not in ", "∀": " for every ",
        "∃": " there exists ", "⊂": " subset of ", "⊆": " subset of ", "∪": " union ", "∩": " intersection ",
        "∂": " partial ", "ℝ": " R ", "ℕ": " N ", "ℤ": " Z ", "ℚ": " Q ", "ℂ": " C ",
        "α": " alpha ", "β": " beta ", "γ": " gamma ", "δ": " delta ", "ε": " epsilon ", "θ": " theta ",
        "λ": " lambda ", "μ": " mu ", "σ": " sigma ", "Σ": " sigma ", "τ": " tau ", "φ": " phi ", "Φ": " phi ",
        "ω": " omega ", "Ω": " omega ", "ρ": " rho ", "η": " eta ", "ξ": " xi ", "ψ": " psi ",
    },
}

_ABBREV = {
    "it": [
        (r"\bes\.\s", "ad esempio "), (r"\bp\.\s?es\.\s", "per esempio "), (r"\becc\.", "eccetera"),
        (r"\bpag\.\s", "pagina "), (r"\bpagg\.\s", "pagine "), (r"\bcap\.\s", "capitolo "),
        (r"\bfig\.\s", "figura "), (r"\bcfr\.\s", "confronta "), (r"\bvs\.?\s", "contro "),
        (r"\bdott\.\s", "dottor "), (r"\bprof\.\s", "professor "), (r"\bca\.\s", "circa "),
    ],
    "en": [
        (r"\be\.g\.,?\s", "for example "), (r"\bi\.e\.,?\s", "that is "), (r"\betc\.", "and so on"),
        (r"\bfig\.\s", "figure "), (r"\bvs\.?\s", "versus "), (r"\bp\.\s", "page "),
        (r"\bDr\.\s", "Doctor "), (r"\bProf\.\s", "Professor "), (r"\bapprox\.\s", "approximately "),
    ],
}


# Italian names of letters, for single-letter variables ("f di x" -> "effe di ics").
# a, e, i, o are skipped: they are also Italian words.
_IT_LETTERS = {
    "b": "bi", "c": "ci", "d": "di", "f": "effe", "g": "gi", "h": "acca", "j": "i lunga", "k": "cappa",
    "l": "elle", "m": "emme", "n": "enne", "p": "pi", "q": "cu", "r": "erre", "s": "esse", "t": "ti",
    "u": "u", "v": "vu", "w": "doppia vu", "x": "ics", "y": "ipsilon", "z": "zeta",
}
_LONE_LETTER = re.compile(r"(?<![\w'’])([b-df-hj-np-zB-DF-HJ-NP-Z])(?![\w'’])")

# Math function names written as in formulas ("sin x", "ln(x)"), only when an argument follows.
_FUNCTIONS = {
    "it": {
        "sin": "seno di", "sen": "seno di", "cos": "coseno di", "tan": "tangente di", "tg": "tangente di",
        "cot": "cotangente di", "arcsin": "arcoseno di", "arccos": "arcocoseno di", "arctan": "arcotangente di",
        "sinh": "seno iperbolico di", "cosh": "coseno iperbolico di", "ln": "logaritmo naturale di",
        "log": "logaritmo di", "exp": "esponenziale di", "lim": "limite", "max": "massimo di", "min": "minimo di",
    },
    "en": {
        "sin": "sine of", "cos": "cosine of", "tan": "tangent of", "cot": "cotangent of", "arcsin": "arcsine of",
        "arccos": "arccosine of", "arctan": "arctangent of", "sinh": "hyperbolic sine of",
        "cosh": "hyperbolic cosine of", "ln": "natural log of", "log": "log of", "exp": "exponential of",
        "lim": "limit", "max": "maximum of", "min": "minimum of",
    },
}
_FUNC_RE = re.compile(
    r"\b(arcsin|arccos|arctan|sinh|cosh|sin|sen|cos|tan|tg|cot|ln|log|exp|lim|max|min)"
    r"(?:\^\s*([23])|\b)(?=\s*[(\w])"
)

_MATH = {
    "it": {
        2: " al quadrato", 3: " al cubo", "pow": " alla ", "neg": "meno ", "minus": " meno ", "over": " fratto ",
        "tends": " che tende a ", "abs": "valore assoluto di ", "root": "radice di ", "of": "di",
        "primes": ("primo", "secondo", "terzo"), "dd": r"de \1 su de \2",
    },
    "en": {
        2: " squared", 3: " cubed", "pow": " to the ", "neg": "minus ", "minus": " minus ", "over": " over ",
        "tends": " tends to ", "abs": "the absolute value of ", "root": "the square root of ", "of": "of",
        "primes": ("prime", "double prime", "triple prime"), "dd": r"d \1 d \2",
    },
}
_SUPERSCRIPT = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺ⁿⁱ", "0123456789-+ni")
_SUBSCRIPT = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")
_TOKEN = r"(\d+|[a-zA-Z])"  # a number or a single-letter variable
_NOT_WORD = r"(?![\w'’])"


def _power(exp: str, lang: str) -> str:
    w = _MATH[lang]
    neg = exp.lstrip().startswith("-")
    core = exp.strip().lstrip("-").strip()
    if not neg and core in ("2", "3"):
        return w[int(core)]
    if core.isdigit() and not neg:
        try:
            from num2words import num2words

            core = num2words(int(core), lang=lang, to="ordinal")
            core = core[:-1] + "a" if lang == "it" and core.endswith("o") else core
        except Exception:  # noqa: BLE001 - keep the digits
            pass
    return f"{w['pow']}{w['neg'] if neg else ''}{core}"


def _verbalize_math(t: str, lang: str) -> str:
    """Read formulas the way a person says them: "f'(x²)" -> "effe primo di ics al quadrato"."""
    w = _MATH[lang]
    t = re.sub(r"[⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺ⁿⁱ]+", lambda m: "^" + m.group(0).translate(_SUPERSCRIPT) + " ", t)
    t = t.translate(_SUBSCRIPT)
    if lang == "it":
        t = re.sub(r"\be/o\b", "e o", t)
    t = t.replace("√", w["root"])

    def func(m: re.Match[str]) -> str:
        name = _FUNCTIONS[lang].get(m.group(1), m.group(1))
        if not m.group(2):
            return name
        base, _, of = name.rpartition(" ")
        power = w[int(m.group(2))]
        return f"{base}{power} {of}" if of in ("di", "of") else name + power

    t = _FUNC_RE.sub(func, t)
    t = re.sub(r"\s*\^\s*\(([^()]{1,30})\)", lambda m: f"{w['pow']}{m.group(1)}", t)
    t = re.sub(r"\s*\^\s*(-?\s*\w+)", lambda m: _power(m.group(1), lang), t)
    t = re.sub(
        r"(?<![\w'’])([fghuvyFGHUVY])('{1,3}|’{1,3}|′|″)(?=[\s(,.;:]|$)",
        lambda m: f"{m.group(1)} {w['primes'][min(3, len(m.group(2)) * (2 if m.group(2) == '″' else 1)) - 1]}",
        t,
    )
    t = re.sub(r"\|([^|\n]{1,30})\|", lambda m: f"{w['abs']}{m.group(1).strip()}", t)
    pattern = re.compile(
        r"(?<![\w'’])([a-zA-Z])((?: (?:" + "|".join(w["primes"]) + r"))?)\(([^()]{1,40})\)"
    )
    for _ in range(3):  # f(g(x)) -> f di g di x
        t, n = pattern.subn(lambda m: f"{m.group(1)}{m.group(2)} {w['of']} {m.group(3)}", t)
        if not n:
            break
    t = re.sub(r"\b(di|of) ?\(([^()]{1,40})\)", r"\1 \2", t)  # "seno di (x)" -> "seno di x"
    t = re.sub(r"(?<![\w'’])([a-zA-Z])_?(\d{1,2})" + _NOT_WORD, r"\1 \2", t)  # x0, x_1
    t = re.sub(r"\bd([a-z])\s*/\s*d([a-z])\b", w["dd"], t)
    t = re.sub(r"(?<![\w'’])([a-z])\s*(?:→|->)\s*(?=[-+−]?\s*(?:\d|∞|[a-z](?![a-zA-Z])))", r"\1" + w["tends"], t)

    def minus(m: re.Match[str]) -> str:
        if m.group(2) == "-" and m.group(1).isdigit() and m.group(3).isdigit():
            return m.group(0)  # "1990-2000" is a range
        return m.group(1) + w["minus"]

    t = re.sub(r"\b(\d+)([xyzt])\b", r"\1 \2", t)  # "2x" -> "2 x"
    t = re.sub(r"(?<![\w'’])" + _TOKEN + r"\s*([-−])\s*(?=" + _TOKEN + _NOT_WORD + ")", minus, t)
    t = re.sub(r"(?<![\w'’])" + _TOKEN + r"\s*/\s*(?=" + _TOKEN + _NOT_WORD + ")", r"\1" + w["over"], t)
    t = re.sub(r"([\])])\s*/\s*", r"\1" + w["over"], t)
    return t


# Scripts the narrator voice cannot read in an Italian/English recording (CJK, Hangul, fullwidth forms).
FOREIGN_SCRIPT = re.compile(r"[\u3000-\u303f\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\uff00-\uffef]+")


def clean_for_speech(text: str, lang: str = "it") -> str:
    """Strip markdown/stage directions and verbalize stray symbols the LLM left behind."""
    lang = "en" if lang == "en" else "it"
    t = FOREIGN_SCRIPT.sub(" ", text.replace("\r\n", "\n"))
    t = re.sub(r"```.*?```", " ", t, flags=re.S)
    t = re.sub(r"^\s{0,3}#{1,6}\s*", "", t, flags=re.M)  # headings
    t = re.sub(r"^\s*(?:[-*•·▪◦]|\d+[.)])\s+", "", t, flags=re.M)  # list markers
    t = re.sub(r"\*\*|__|\*|`|~~", "", t)
    t = re.sub(r"\[(?:pausa|pause|ride|laughs?|music[a]?|sospiro)[^\]]*\]", " ", t, flags=re.I)
    t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t)  # markdown links
    t = re.sub(r"https?://\S+", "", t)
    t = _verbalize_math(t, lang)
    # parentheses become commas: speech has no brackets
    t = re.sub(r"\s*\(([^()]{1,200})\)\s*", r", \1, ", t)
    t = t.replace("(", ", ").replace(")", ", ")
    for pattern, repl in _ABBREV[lang]:
        t = re.sub(pattern, repl, t, flags=re.I)
    # symbols (longest first so "°C" wins over "°")
    for sym in sorted(_SYMBOLS[lang], key=len, reverse=True):
        if sym in "<>=+":
            # only verbalize math-like usage: surrounded by spaces/digits/letters, not inside words like "e-mail"
            t = re.sub(rf"(?<=[\w\s]){re.escape(sym)}(?=[\s\w])", _SYMBOLS[lang][sym], t)
        else:
            t = t.replace(sym, _SYMBOLS[lang][sym])
    t = re.sub(r"[\[\]{}|#^_\\]", " ", t)
    if lang == "it":
        t = _LONE_LETTER.sub(lambda m: _IT_LETTERS[m.group(1).lower()], t)
    t = t.replace("…", "...").replace("–", ", ").replace("—", ", ")
    t = re.sub(r"\s*;\s*", "; ", t)
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\s+([,.;:!?])", r"\1", t)
    t = re.sub(r",\s*,+", ",", t)
    t = re.sub(r"([.!?])\s*,", r"\1", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    lines = [ln.strip(" ,") for ln in t.split("\n")]
    return "\n".join(lines).strip()


@dataclass
class Sentence:
    text: str
    paragraph_end: bool = False


_PROTECT = re.compile(
    r"\b(?:ad es|p\.es|ecc|pag|fig|cfr|dott|prof|sig|e\.g|i\.e|etc|Dr|Mr|Mrs|vs|cap|n)\.",
    re.I,
)
_SPLIT = re.compile(r"(?<=[.!?…])[\"'»”]?\s+(?=[\"'«“]?[A-ZÀ-ÖØ-Ý0-9])")


def split_sentences(text: str, max_chars: int = 260, min_chars: int = 28) -> list[Sentence]:
    out: list[Sentence] = []
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n|\n", text) if p.strip()]
    for para in paragraphs:
        guarded = _PROTECT.sub(lambda m: m.group(0).replace(".", "\u2024"), para)
        raw = [s.replace("\u2024", ".").strip() for s in _SPLIT.split(guarded) if s.strip()]
        pieces: list[str] = []
        for s in raw:
            pieces.extend(_split_long(s, max_chars))
        merged: list[str] = []
        for s in pieces:
            if merged and (len(s) < min_chars or len(merged[-1]) < min_chars) and len(merged[-1]) + len(s) < max_chars:
                merged[-1] = f"{merged[-1]} {s}"
            else:
                merged.append(s)
        for i, s in enumerate(merged):
            if not re.search(r"[.!?…:;,]$", s):
                s += "."
            out.append(Sentence(text=s, paragraph_end=(i == len(merged) - 1)))
    return out


_BREAK = re.compile(r"[;:]\s+|,\s+(?:(ma|e|perché|quindi|però|but|and|so|because)\s+)?", re.I)


def _split_long(sentence: str, max_chars: int) -> list[str]:
    """Split an over-long sentence at the separator closest to its middle (; and : preferred)."""
    if len(sentence) <= max_chars:
        return [sentence]
    middle = len(sentence) / 2
    best: re.Match[str] | None = None
    best_score = float("inf")
    for m in _BREAK.finditer(sentence):
        pos = m.start()
        if not 40 < pos < len(sentence) - 40:
            continue
        score = abs(pos - middle) + (0 if sentence[pos] in ";:" else 15)
        if score < best_score:
            best, best_score = m, score
    if best is not None:
        mark = sentence[best.start()]
        head = sentence[: best.start()].rstrip(" ,;:") + mark
        tail = sentence[best.end() :].strip()
        if best.group(1):  # keep the conjunction with the second half
            tail = f"{best.group(1)} {tail}"
        return _split_long(head, max_chars) + _split_long(tail, max_chars)
    cut = sentence.rfind(" ", 0, max_chars)
    cut = cut if cut > 40 else max_chars
    return [sentence[:cut].strip() + ","] + _split_long(sentence[cut:].strip(), max_chars)


def expected_seconds(text: str, lang: str = "it") -> float:
    """Rough speaking time: ~14 chars/s in Italian, ~15 in English."""
    rate = 15.0 if lang == "en" else 14.0
    return max(0.8, len(text) / rate)
