"""Export a document to a .zip and import it back."""

import io
import json
import zipfile

import pymupdf
import pytest

from note_explainer.bundle import BundleError, export_bundle, import_bundle
from note_explainer.store import Store


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("NOTE_EXPLAINER_HOME", str(tmp_path))
    return Store()


def _pdf() -> bytes:
    doc = pymupdf.open()
    doc.new_page()
    doc.new_page()
    return doc.tobytes()


def _voiced_project(store: Store):
    p = store.create(_pdf(), "a.pdf", "Derivate", 2, {"style": "amico", "voice": "giulia"})

    def fill(p):
        p["pages"][0].update(script="Ciao.", audio="page_001.mp3", duration=1.5, status="voiced",
                             sentences=[{"text": "Ciao.", "start": 0.2, "end": 1.4, "p": True}])
        p["pages"][1].update(script="Fine.", status="written")
        p["status"] = "partial"

    p = store.update(p["id"], fill)
    (store.audio_dir(p["id"]) / "page_001.mp3").write_bytes(b"ID3fake-mp3")
    return p


def test_round_trip(store, tmp_path):
    original = _voiced_project(store)
    zip_path = export_bundle(store, original["id"], tmp_path / "out" / "Derivate.zip", lambda p: "copione")
    with zipfile.ZipFile(zip_path) as zf:
        assert {"note-explainer.json", "project.json", "source.pdf", "audio/page_001.mp3", "copione.txt"} <= set(zf.namelist())

    copy = import_bundle(store, zip_path.read_bytes())
    assert copy["id"] != original["id"] and copy["title"] == "Derivate"
    assert copy["status"] == "partial" and copy["duration"] == 1.5
    assert copy["pages"][0]["sentences"][0]["end"] == 1.4
    assert (store.audio_dir(copy["id"]) / "page_001.mp3").read_bytes() == b"ID3fake-mp3"
    assert len(store.list()) == 2


def test_rejects_other_zips(store):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("readme.txt", "ciao")
    with pytest.raises(BundleError):
        import_bundle(store, buf.getvalue())
    with pytest.raises(BundleError):
        import_bundle(store, b"not a zip")


def test_paths_from_the_archive_never_reach_the_disk(store, tmp_path):
    project = {"title": "X", "pages": [{"script": "a", "audio": "../../evil.mp3", "status": "voiced"}]}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("project.json", json.dumps(project))
        zf.writestr("source.pdf", _pdf())
        zf.writestr("audio/../../evil.mp3", b"x")
    copy = import_bundle(store, buf.getvalue())
    assert copy["pages"][0]["audio"] is None and copy["pages"][0]["status"] == "written"
    assert not any(p.name == "evil.mp3" for p in tmp_path.rglob("*"))
