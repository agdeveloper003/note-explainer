"""Dev tool: build examples/derivate.pdf, a short set of Italian calculus notes used for demos and tests.

    uv run python scripts/make_example_pdf.py
"""

from __future__ import annotations

from pathlib import Path

import pymupdf as fitz

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "examples" / "derivate.pdf"

CSS = """
* { font-family: sans-serif; color: #1d1d1f; }
h1 { font-size: 22px; margin: 0 0 4px 0; }
h2 { font-size: 15px; margin: 14px 0 4px 0; color: #b4441f; }
p, li { font-size: 11.5px; line-height: 1.45; }
.box { border: 1px solid #b4441f; padding: 8px; margin: 8px 0; }
.f { font-family: serif; font-size: 13px; text-align: center; margin: 6px 0; }
.note { font-size: 10.5px; color: #555; }
table { border-collapse: collapse; margin-top: 6px; }
td, th { border: 1px solid #999; padding: 4px 10px; font-size: 11.5px; }
"""

PAGE1 = """
<h1>Analisi 1 – Lezione 7: le derivate</h1>
<p class="note">Appunti del 14 novembre · Prof. Bianchi</p>
<h2>Rapporto incrementale</h2>
<p>Data f: (a, b) → ℝ e x₀ ∈ (a, b), per h ≠ 0 il rapporto incrementale è</p>
<p class="f">[f(x₀ + h) − f(x₀)] / h</p>
<p>Geometricamente è la pendenza della retta secante che passa per (x₀, f(x₀)) e (x₀+h, f(x₀+h)).</p>
<div class="box">
<p><b>Def.</b> f è derivabile in x₀ se esiste finito il limite</p>
<p class="f">f'(x₀) = lim<sub>h→0</sub> [f(x₀ + h) − f(x₀)] / h</p>
<p>e il valore del limite si chiama derivata di f in x₀.</p>
</div>
<h2>Esempio</h2>
<p>f(x) = x²: [(x₀+h)² − x₀²]/h = (2x₀h + h²)/h = 2x₀ + h → 2x₀ per h→0. Quindi f'(x) = 2x.</p>
<p class="note">NB: il prof ha detto che all'esame chiede SEMPRE di calcolare una derivata con la definizione!</p>
"""

PAGE2 = """
<h1>Significato geometrico</h1>
<p>La derivata f'(x₀) è il coefficiente angolare della retta tangente al grafico in (x₀, f(x₀)):</p>
<p class="f">y = f(x₀) + f'(x₀)(x − x₀)</p>
<p>Se h → 0 la retta secante "ruota" fino a diventare la tangente (vedi disegno).</p>
<h2>Derivabilità e continuità</h2>
<ul>
<li>Teorema: f derivabile in x₀ ⇒ f continua in x₀</li>
<li>Il viceversa è FALSO: |x| è continua in 0 ma non derivabile (punto angoloso)</li>
<li>Derivata destra ≠ derivata sinistra ⇒ non derivabile</li>
</ul>
"""

PAGE3 = """
<h1>Derivate fondamentali</h1>
<table>
<tr><th>f(x)</th><th>f'(x)</th></tr>
<tr><td>c (costante)</td><td>0</td></tr>
<tr><td>xⁿ</td><td>n·xⁿ⁻¹</td></tr>
<tr><td>sin x</td><td>cos x</td></tr>
<tr><td>cos x</td><td>−sin x</td></tr>
<tr><td>eˣ</td><td>eˣ</td></tr>
<tr><td>ln x</td><td>1/x</td></tr>
</table>
<h2>Regole di derivazione</h2>
<p>(f + g)' = f' + g' &nbsp;&nbsp; (f·g)' = f'g + fg' &nbsp;&nbsp; (f/g)' = (f'g − fg')/g²</p>
<p>Derivata della funzione composta: (f(g(x)))' = f'(g(x))·g'(x)</p>
<p class="note">Esercizio per casa: derivare sin(x²) e e^(3x) · x²</p>
"""


def draw_tangent(page: fitz.Page, rect: fitz.Rect) -> None:
    shape = page.new_shape()
    ox, oy = rect.x0 + 30, rect.y1 - 25
    shape.draw_line((ox, oy), (rect.x1 - 10, oy))
    shape.draw_line((ox, oy), (ox, rect.y0 + 5))
    shape.finish(color=(0.3, 0.3, 0.3), width=0.8)
    pts = []
    for i in range(0, 101):
        x = i / 100 * 2.2
        pts.append(fitz.Point(ox + x * 95, oy - x * x * 30))
    shape.draw_polyline(pts)
    shape.finish(color=(0.11, 0.11, 0.12), width=1.6, closePath=False)
    x0 = 1.0
    px, py = ox + x0 * 95, oy - x0 * x0 * 30
    slope = 2 * x0 * 30 / 95
    shape.draw_line((px - 90, py + 90 * slope), (px + 120, py - 120 * slope))
    shape.finish(color=(0.71, 0.27, 0.12), width=1.4)
    x1 = 1.8
    qx, qy = ox + x1 * 95, oy - x1 * x1 * 30
    m = (qy - py) / (qx - px)
    shape.draw_line((px - 60, py - 60 * m), (qx + 30, qy + 30 * m))
    shape.finish(color=(0.45, 0.45, 0.5), width=1, dashes="[4] 0")
    shape.draw_circle((px, py), 3)
    shape.draw_circle((qx, qy), 3)
    shape.finish(color=(0.11, 0.11, 0.12), fill=(0.11, 0.11, 0.12))
    shape.commit()
    page.insert_text((px - 8, py + 16), "x0", fontsize=9)
    page.insert_text((rect.x1 - 110, rect.y0 + 20), "tangente", fontsize=9, color=(0.71, 0.27, 0.12))
    page.insert_text((rect.x1 - 110, rect.y0 + 34), "secante", fontsize=9, color=(0.45, 0.45, 0.5))


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc = fitz.open()
    for html in (PAGE1, PAGE2, PAGE3):
        page = doc.new_page(width=595, height=842)
        page.insert_htmlbox(fitz.Rect(50, 50, 545, 800), html, css=CSS)
        if html is PAGE2:
            draw_tangent(page, fitz.Rect(90, 330, 500, 560))
    doc.set_metadata({"title": "Analisi 1 – Le derivate", "author": "Note Explainer"})
    doc.save(OUT, garbage=4, deflate=True)
    print("saved", OUT)


if __name__ == "__main__":
    main()
