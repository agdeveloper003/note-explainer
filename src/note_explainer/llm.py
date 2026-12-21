"""Minimal Ollama HTTP client."""

from __future__ import annotations

import base64
import json
from collections.abc import Callable, Iterator
from typing import Any

import httpx


class OllamaError(RuntimeError):
    pass


class Ollama:
    def __init__(self, base_url: str = "http://127.0.0.1:11434") -> None:
        self.base_url = base_url.rstrip("/")
        self._caps: dict[str, set[str]] = {}

    def _client(self, read_timeout: float = 30.0) -> httpx.Client:
        return httpx.Client(
            base_url=self.base_url,
            timeout=httpx.Timeout(connect=5.0, read=read_timeout, write=60.0, pool=5.0),
        )

    # -- status -------------------------------------------------------------
    def version(self) -> str | None:
        try:
            with self._client(5.0) as c:
                r = c.get("/api/version")
                r.raise_for_status()
                return r.json().get("version")
        except (httpx.HTTPError, ValueError):
            return None

    def list_models(self) -> list[dict[str, Any]]:
        with self._client(10.0) as c:
            r = c.get("/api/tags")
            r.raise_for_status()
            return r.json().get("models", [])

    def has_model(self, name: str) -> bool:
        wanted = name if ":" in name else f"{name}:latest"
        try:
            return any(m.get("name") == wanted or m.get("model") == wanted for m in self.list_models())
        except httpx.HTTPError:
            return False

    def capabilities(self, model: str) -> set[str]:
        if model not in self._caps:
            try:
                with self._client(20.0) as c:
                    r = c.post("/api/show", json={"model": model})
                    r.raise_for_status()
                    self._caps[model] = set(r.json().get("capabilities") or [])
            except httpx.HTTPError:
                return set()
        return self._caps[model]

    # -- generation ---------------------------------------------------------
    def chat(
        self,
        model: str,
        messages: list[dict[str, Any]],
        *,
        fmt: dict | str | None = None,
        options: dict[str, Any] | None = None,
        think: bool | None = None,
        on_token: Callable[[str], None] | None = None,
        keep_alive: str | int = "10m",
        should_stop: Callable[[], bool] | None = None,
    ) -> str:
        """Stream a reply. If should_stop() turns true the stream is closed (Ollama then stops generating)
        and the text so far is returned: the caller checks why."""
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "stream": True,
            "keep_alive": keep_alive,
            "options": options or {},
        }
        if fmt is not None:
            payload["format"] = fmt
        if think is not None and "thinking" in self.capabilities(model):
            payload["think"] = think
        parts: list[str] = []
        with self._client(900.0) as c:
            with c.stream("POST", "/api/chat", json=payload) as r:
                if r.status_code >= 400:
                    r.read()
                    raise OllamaError(_error_text(r))
                for chunk in _iter_json_lines(r.iter_lines()):
                    if should_stop and should_stop():
                        break
                    if "error" in chunk:
                        raise OllamaError(chunk["error"])
                    piece = (chunk.get("message") or {}).get("content") or ""
                    if piece:
                        parts.append(piece)
                        if on_token:
                            on_token(piece)
                    if chunk.get("done"):
                        break
        return "".join(parts)

    def loaded_models(self) -> list[str]:
        """Models Ollama currently holds in memory."""
        try:
            with self._client(5.0) as c:
                r = c.get("/api/ps")
                r.raise_for_status()
                return [m["name"] for m in r.json().get("models", [])]
        except (httpx.HTTPError, ValueError, KeyError):
            return []

    def unload_all(self) -> None:
        """Free the GPU of every model Ollama is keeping warm (only those: unloading loads nothing)."""
        for name in self.loaded_models():
            self.unload(name)

    def unload(self, model: str) -> None:
        try:
            with self._client(30.0) as c:
                c.post("/api/generate", json={"model": model, "keep_alive": 0})
        except httpx.HTTPError:
            pass

    def pull(self, model: str, on_progress: Callable[[str, float | None], None]) -> None:
        with self._client(3600.0) as c:
            with c.stream("POST", "/api/pull", json={"model": model, "stream": True}) as r:
                if r.status_code >= 400:
                    r.read()
                    raise OllamaError(_error_text(r))
                for chunk in _iter_json_lines(r.iter_lines()):
                    if "error" in chunk:
                        raise OllamaError(chunk["error"])
                    total, done = chunk.get("total"), chunk.get("completed")
                    frac = (done / total) if total and done is not None else None
                    on_progress(chunk.get("status", ""), frac)


def image_b64(png: bytes) -> str:
    return base64.b64encode(png).decode("ascii")


def _iter_json_lines(lines: Iterator[str]) -> Iterator[dict[str, Any]]:
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            yield json.loads(line)
        except json.JSONDecodeError:
            continue


def _error_text(r: httpx.Response) -> str:
    try:
        return r.json().get("error") or r.text
    except ValueError:
        return r.text or f"HTTP {r.status_code}"
