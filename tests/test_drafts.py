"""Drafts, page skipping and the detection of non-content pages."""

import pymupdf
import pytest
from fastapi.testclient import TestClient

from note_explainer.pdf import PageText, suggest_skips


def _pages(*texts: str) -> list[PageText]:
    return [PageText(i, t, False) for i, t in enumerate(texts)]


BODY = "La derivata misura quanto cambia una funzione. " * 30


def test_front_and_back_matter_are_skipped():
    toc = "Contents\n" + "\n".join(f"{n} Chapter {n} . . . . . . . . . {n * 7}" for n in range(1, 12))
    pages = _pages(
        "Analisi 1\nAppunti del corso", toc, "How to read these notes\n" + BODY, *[BODY] * 20,
        "Bibliography\n[1] Rudin, Principles", "[2] Apostol, Calculus",
    )
    skips = suggest_skips(pages)
    assert skips == {0: "copertina", 1: "indice", 2: "premessa", 23: "bibliografia", 24: "bibliografia"}


def test_content_is_never_skipped():
    numbers = "\n".join(f"0{n} 1{n} 0{n} {n}" for n in range(12))  # a table that ends lines with numbers
    pages = _pages("Lezione 1: le derivate\n" + BODY, BODY, numbers, BODY)
    assert suggest_skips(pages) == {}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("NOTE_EXPLAINER_HOME", str(tmp_path))
    from note_explainer import app as app_module

    jobs = []
    monkeypatch.setattr(app_module.worker, "submit", jobs.append)
    c = TestClient(app_module.app)
    c.jobs = jobs
    return c


def _pdf() -> bytes:
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Appunti di Analisi")
    for n in range(4):
        doc.new_page().insert_text((72, 72), f"Pagina {n}: la derivata misura quanto cambia una funzione " * 3)
    return doc.tobytes()


def test_upload_opens_a_draft_and_starts_on_request(client):
    r = client.post("/api/projects", files={"file": ("analisi.pdf", _pdf(), "application/pdf")})
    assert r.status_code == 200
    draft = r.json()
    assert draft["status"] == "draft" and client.jobs == []
    pid = draft["id"]
    project = client.get(f"/api/projects/{pid}").json()
    assert project["pages"][0]["skip"] and project["pages"][0]["skip_reason"] == "copertina"
    assert draft["included_pages"] == 4

    assert client.post(f"/api/projects/{pid}/start", json={"skip": [0, 1, 2, 3, 4]}).status_code == 400
    r = client.post(f"/api/projects/{pid}/start", json={"skip": [0, 4], "instructions": "Vai piano", "voice": "marco"})
    assert r.json()["status"] == "queued" and len(client.jobs) == 1
    project = client.get(f"/api/projects/{pid}").json()
    assert [p["skip"] for p in project["pages"]] == [True, False, False, False, True]
    assert project["pages"][4]["skip_reason"] == "scelta tua" and project["options"]["instructions"] == "Vai piano"
    assert client.post(f"/api/projects/{pid}/start", json={}).status_code == 409


def test_include_and_exclude_after_start(client):
    pid = client.post("/api/projects", files={"file": ("a.pdf", _pdf(), "application/pdf")}).json()["id"]
    client.post(f"/api/projects/{pid}/start", json={})
    from note_explainer import app as app_module

    app_module.store.update(pid, lambda p: p.update(status="ready"))
    r = client.post(f"/api/projects/{pid}/pages/2/exclude")
    assert r.status_code == 200 and r.json()["included_pages"] == 3
    r = client.post(f"/api/projects/{pid}/pages/0/include")
    assert r.json()["included_pages"] == 4
    assert client.jobs[-1].kind == "rewrite_page" and client.jobs[-1].page == 0


def test_exports_are_downloads_in_a_browser(client):
    import io
    import zipfile

    pid = client.post("/api/projects", files={"file": ("a.pdf", _pdf(), "application/pdf")}).json()["id"]
    assert client.get("/api/status").json()["desktop"] is False
    assert client.post(f"/api/projects/{pid}/save/zip").status_code == 400  # no Save dialog outside the app window
    assert client.get(f"/api/projects/{pid}/download/mp3").status_code == 400  # no audio yet
    r = client.get(f"/api/projects/{pid}/download/zip")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    assert "source.pdf" in zipfile.ZipFile(io.BytesIO(r.content)).namelist()


def test_save_dialog_writes_where_the_user_chose(client, tmp_path, monkeypatch):
    from note_explainer import app as app_module

    pid = client.post("/api/projects", files={"file": ("a.pdf", _pdf(), "application/pdf")}).json()["id"]
    target = tmp_path / "scelto.zip"
    monkeypatch.setattr(app_module, "save_dialog", lambda name, kind: str(target))
    assert client.post(f"/api/projects/{pid}/save/zip").json() == {"saved": True, "name": "scelto.zip"}
    assert target.stat().st_size > 0
    monkeypatch.setattr(app_module, "save_dialog", lambda name, kind: None)  # cancelled
    assert client.post(f"/api/projects/{pid}/save/zip").json() == {"saved": False}
