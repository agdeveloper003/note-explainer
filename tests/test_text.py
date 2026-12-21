"""Tests for the text side of the pipeline: speech cleanup, sentence splitting, prompts, scoring, PDF intake."""

from pathlib import Path

import pytest

from note_explainer.pdf import extract_pages, inspect_bytes
from note_explainer.prompts import guess_language, outline_prompt, target_words
from note_explainer.speech import clean_for_speech, split_sentences
from note_explainer.verify import similarity
from note_explainer.worker import _strip_meta, _tail

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "derivate.pdf"


# -- clean_for_speech ---------------------------------------------------------------


def test_strips_markdown_and_lists():
    text = "## Titolo\n- **primo** punto\n1. secondo `punto`"
    assert clean_for_speech(text) == "Titolo\nprimo punto\nsecondo punto"


def test_lone_letters_are_spelled_in_italian():
    out = clean_for_speech("la derivata di f in x zero, con h che tende a zero")
    assert out == "la derivata di effe in ics zero, con acca che tende a zero"


def test_vowels_and_elisions_are_left_alone():
    out = clean_for_speech("l'esempio è a pagina tre e o l'uno o l'altro")
    assert out == "l'esempio è a pagina tre e o l'uno o l'altro"


def test_math_functions_are_verbalized():
    assert clean_for_speech("la derivata di sin x è cos x") == "la derivata di seno di ics è coseno di ics"
    assert clean_for_speech("ln(x) cresce") == "logaritmo naturale di ics cresce"
    assert clean_for_speech("cos'è una funzione?") == "cos'è una funzione?"


@pytest.mark.parametrize(
    ("formula", "spoken"),
    [
        ("f'(x) > 0", "effe primo di ics maggiore di 0"),
        ("x² + x³", "ics al quadrato più ics al cubo"),
        ("x^4 e x⁻¹", "ics alla quarta e ics alla meno 1"),
        ("e^x", "e alla ics"),
        ("tan² x", "tangente al quadrato di ics"),
        ("h → 0", "acca che tende a 0"),
        ("f(x0 + h) − f(x0)", "effe di ics 0 più acca meno effe di ics 0"),
        ("f(g(x)) = 2x - 1", "effe di gi di ics uguale a 2 ics meno 1"),
        ("1/x e dy/dx", "1 fratto ics e de ipsilon su de ics"),
        ("|x| < ε", "valore assoluto di ics minore di epsilon"),
    ],
)
def test_formulas_are_read_aloud(formula, spoken):
    assert clean_for_speech(formula) == spoken


def test_prose_is_not_mistaken_for_math():
    text = "Negli anni 1990-2000, pagine 3-4: l'e-mail e/o il sito. Un po' di tutto, cos'è?"
    assert clean_for_speech(text) == "Negli anni 1990-2000, pagine 3-4: l'e-mail e o il sito. Un po' di tutto, cos'è?"


def test_english_formulas():
    out = clean_for_speech("As x → 0, sin² x / x² tends to 1 and f'(x) = 2x - 1.", "en")
    assert out == "As x tends to 0, sine squared of x over x squared tends to 1 and f prime of x equals 2 x minus 1."


def test_symbols_are_verbalized():
    assert "maggiore o uguale a" in clean_for_speech("x ≥ 0")
    assert "per cento" in clean_for_speech("il 20% dei casi")
    assert "porta a" in clean_for_speech("A → B")


def test_english_cleanup_keeps_letters():
    out = clean_for_speech("f(x) ≈ 2, e.g. near zero", "en")
    assert "approximately" in out and "for example" in out
    assert " f" in f" {out}"


def test_parentheses_become_pauses():
    assert clean_for_speech("una funzione (continua) qui") == "una funzione, continua, qui"


def test_abbreviations_expand():
    assert clean_for_speech("vedi fig. 3, ecc.") == "vedi figura 3, eccetera"


# -- split_sentences --------------------------------------------------------------


def test_split_keeps_abbreviations_together():
    sents = split_sentences("Guarda ad es. la formula in alto a destra. Poi passiamo al resto della pagina.")
    assert [s.text for s in sents] == [
        "Guarda ad es. la formula in alto a destra.",
        "Poi passiamo al resto della pagina.",
    ]


def test_split_marks_paragraph_ends():
    sents = split_sentences("Prima frase abbastanza lunga.\n\nSeconda frase abbastanza lunga anche lei.")
    assert [s.paragraph_end for s in sents] == [True, True]


def test_short_sentences_are_merged():
    sents = split_sentences("Ok. Allora guardiamo insieme la definizione principale della pagina.")
    assert len(sents) == 1


def test_long_sentences_are_split_near_the_middle():
    long = (
        "La derivata misura quanto cambia una funzione quando la variabile si sposta di pochissimo, "
        "e questa idea, che sembra semplice, è alla base di tutta l'analisi, perché ci permette di "
        "studiare la pendenza, la crescita e la forma dei grafici senza disegnarli punto per punto."
    )
    sents = split_sentences(long, max_chars=150)
    assert len(sents) >= 2
    assert all(len(s.text) <= 150 for s in sents)
    assert " ".join(s.text for s in sents).count("derivata") == 1


def test_every_sentence_ends_with_punctuation():
    for s in split_sentences("Una frase senza punto finale\nUn'altra riga ancora senza punto"):
        assert s.text[-1] in ".!?…:;,"


# -- prompts ------------------------------------------------------------------------


def test_guess_language():
    assert guess_language("Il teorema dice che la funzione è continua nel punto") == "it"
    assert guess_language("The theorem states that the function is continuous at the point") == "en"


@pytest.mark.parametrize("style", ["amico", "fedele", "ripasso"])
def test_target_words_bounds(style):
    assert 50 <= target_words(style, "parola " * 10, visual=True) <= 800
    assert 50 <= target_words(style, "parola " * 5000, visual=False) <= 800


def test_outline_prompt_lists_every_page():
    prompt = outline_prompt("it", ["uno", "", "tre"])
    assert "uno" in prompt and "tre" in prompt


# -- verification ---------------------------------------------------------------------


def test_similarity_ignores_numbers_written_as_digits():
    assert similarity("la derivata di due x", "La derivata di 2 x.") > 0.9


def test_similarity_flags_missing_words():
    assert similarity("la derivata misura quanto cambia la funzione", "la derivata") < 0.6


# -- worker text helpers -------------------------------------------------------------


def test_strip_meta_removes_preambles():
    assert _strip_meta("Ecco la spiegazione per questa pagina:\n\nAllora, partiamo.") == "Allora, partiamo."


def test_tail_is_bounded():
    script = "Prima frase di prova. " * 80
    tail = _tail(script, chars=100)
    assert 0 < len(tail) <= 120 and script.rstrip().endswith(tail)


# -- PDF ----------------------------------------------------------------------------------


@pytest.mark.skipif(not EXAMPLE.exists(), reason="example PDF not built")
def test_example_pdf():
    pages, title, real = inspect_bytes(EXAMPLE.read_bytes(), "derivate.pdf")
    assert pages == 3 and real
    texts = extract_pages(EXAMPLE)
    assert len(texts) == 3 and all(t.text for t in texts)
    assert "ﬁ" not in "".join(t.text for t in texts)  # ligatures are expanded


def test_title_falls_back_to_filename():
    import pymupdf

    doc = pymupdf.open()
    doc.new_page()
    data = doc.tobytes()
    pages, title, real = inspect_bytes(data, "appunti_fisica-2.pdf")
    assert pages == 1 and not real
    assert title.lower().startswith("appunti fisica")


# -- narration modes ----------------------------------------------------------------


def _ctx(page_no: int = 2):
    from note_explainer.prompts import PageContext

    return PageContext("Derivate", "Analisi", "", [], page_no, 3, "testo", True, "frase precedente", "Giulia")


def test_default_is_a_self_contained_story():
    from note_explainer.prompts import page_prompt, system_prompt

    system = system_prompt("it", "amico", "Giulia")
    assert "SENZA avere il documento" in system
    assert "non dire mai" in system and "indica quello che sta guardando" not in system
    assert "descrivere a parole" in page_prompt("it", _ctx(), "amico", True)
    assert "girando pagina" not in page_prompt("it", _ctx(), "amico", True)


def test_follow_along_points_at_the_page():
    from note_explainer.prompts import page_prompt, system_prompt

    system = system_prompt("it", "fedele", "Marco", follow_along=True)
    assert "li segue con gli occhi" in system and "qui in alto" in system
    assert "girando pagina" in page_prompt("it", _ctx(), "fedele", True, follow_along=True)
    assert "look at what" not in system_prompt("en", "amico", "Emma") and "WITHOUT the document" in system_prompt("en", "amico", "Emma")


def test_listener_instructions_are_appended_and_capped():
    from note_explainer.prompts import MAX_INSTRUCTIONS, system_prompt

    assert "RICHIESTE" not in system_prompt("it", "amico", "Giulia")
    system = system_prompt("it", "amico", "Giulia", instructions="  Salta gli esercizi.\n\nVai piano. ")
    assert system.endswith("Salta gli esercizi. Vai piano.")
    long = system_prompt("en", "amico", "Emma", instructions="x" * 5000)
    assert "REQUESTS FROM THE LISTENER" in long and long.endswith("x" * MAX_INSTRUCTIONS)


def test_stray_cjk_is_removed():
    assert clean_for_speech("Se ci spostiamo di un piccolo量, che chiamiamo h") == "Se ci spostiamo di un piccolo, che chiamiamo acca"
