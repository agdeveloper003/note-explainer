"""Stopping, closing and resuming work: nothing is lost, nothing keeps running."""

import threading
import time

import numpy as np
import pytest

from note_explainer import worker as worker_module
from note_explainer.store import Store
from note_explainer.worker import Cancelled, Job, Worker


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("NOTE_EXPLAINER_HOME", str(tmp_path))
    monkeypatch.setattr(worker_module.Ollama, "unload_all", lambda self: None)
    return Store()


def _project(store: Store, status: str) -> str:
    return store.create(b"%PDF-1.4", "a.pdf", "Appunti", 2, {}, status=status)["id"]


def test_work_cut_short_is_paused_not_restarted(store):
    busy = _project(store, "speaking")
    done = _project(store, "ready")
    w = Worker(store)
    w.start()
    try:
        assert store.load(busy)["status"] == "cancelled"
        assert store.load(busy)["paused"] == "closed"
        assert store.load(done)["status"] == "ready"
        assert w.state() == {"active": None, "queued": []}  # nothing grabs the GPU at launch
    finally:
        w.shutdown(timeout=2)


def _blocking_worker(store: Store) -> tuple[Worker, threading.Event]:
    """A worker whose jobs just wait to be stopped, like a long voice job."""
    w = Worker(store)
    started = threading.Event()

    def run(job: Job) -> None:
        started.set()
        while True:
            w._check_cancel(job.pid)
            time.sleep(0.01)

    w._run = run
    return w, started


def test_cancel_stops_the_running_job_quickly(store):
    w, started = _blocking_worker(store)
    w.start()
    pid = _project(store, "queued")
    try:
        w.submit(Job(pid, "full"))
        assert started.wait(2)
        w.cancel(pid)
        assert w.state()["active"]["stopping"] is True  # the UI shows "stopping" at once
        deadline = time.time() + 2
        while store.load(pid)["status"] != "cancelled" and time.time() < deadline:
            time.sleep(0.02)
        assert store.load(pid)["status"] == "cancelled"
        assert "paused" not in store.load(pid)
        assert w.state()["active"] is None
    finally:
        w.shutdown(timeout=2)


def test_closing_the_app_pauses_running_and_queued_work(store):
    w, started = _blocking_worker(store)
    w.start()
    running = _project(store, "queued")
    waiting = _project(store, "queued")
    w.submit(Job(running, "full"))
    assert started.wait(2)
    w.submit(Job(waiting, "full"))
    t0 = time.time()
    w.shutdown(timeout=5)
    assert time.time() - t0 < 2
    assert not w._thread.is_alive()
    for pid in (running, waiting):
        assert store.load(pid)["status"] == "cancelled"
        assert store.load(pid)["paused"] == "closed"


def test_voiced_sentences_survive_an_interruption(store):
    pid = _project(store, "speaking")
    w = Worker(store)
    texts = ["Prima frase.", "Seconda frase.", "Terza frase."]
    assert w._load_partial(pid, 0, "giulia", texts) == []
    w._save_partial(pid, 0, 0, [np.ones(10, np.float32), np.full(5, 2, np.float32)])

    again = w._load_partial(pid, 0, "giulia", texts)  # after a restart: the first two are reused
    assert [c.size for c in again] == [10, 5]

    edited = ["Prima frase.", "Seconda frase cambiata.", "Terza frase."]
    assert [c.size for c in w._load_partial(pid, 0, "giulia", edited)] == [10]  # only the unchanged prefix

    assert w._load_partial(pid, 0, "marco", texts) == []  # another voice: start over


def test_stopped_stream_is_not_saved_as_a_page(store):
    """A cancelled LLM stream returns half a page: the worker must raise instead of keeping it."""
    pid = _project(store, "writing")
    w = Worker(store)
    w.active = {"pid": pid}
    w._cancel.add(pid)
    with pytest.raises(Cancelled):
        w._check_cancel()
