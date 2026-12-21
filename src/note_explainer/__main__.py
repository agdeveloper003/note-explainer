"""Entry point: start the local server and open the app window."""

from __future__ import annotations

import argparse
import logging
import os
import socket
import sys
import threading
import time
import warnings

from .config import APP_NAME, data_dir


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _setup_logging() -> None:
    log_file = data_dir() / "note-explainer.log"
    handlers: list[logging.Handler] = [logging.FileHandler(log_file, encoding="utf-8")]
    if sys.stderr is not None:
        handlers.append(logging.StreamHandler())
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )
    for noisy in ("httpx", "uvicorn.access", "transformers", "huggingface_hub", "qwen_tts", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    warnings.filterwarnings("ignore")


def main() -> None:
    parser = argparse.ArgumentParser(prog="note-explainer", description=APP_NAME)
    parser.add_argument("--browser", action="store_true", help="open in the default browser instead of a window")
    parser.add_argument("--server", action="store_true", help="only run the API server (for frontend development)")
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args()

    if sys.stdout is None:  # pythonw / gui-script: no console
        sys.stdout = open(os.devnull, "w")  # noqa: SIM115
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")  # noqa: SIM115
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    _setup_logging()

    import uvicorn

    from .app import app

    port = args.port or (8765 if args.server else _free_port())
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", log_config=None)
    server = uvicorn.Server(config)
    url = f"http://127.0.0.1:{port}/"

    if args.server:
        print(f"{APP_NAME} API on {url}")
        server.run()
        return

    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 30
    while not server.started and time.time() < deadline:
        time.sleep(0.05)

    if args.browser:
        import webbrowser

        webbrowser.open(url)
        try:
            thread.join()
        except KeyboardInterrupt:
            pass
        _exit()

    import webview

    window = webview.create_window(
        APP_NAME,
        url,
        width=1320,
        height=860,
        min_size=(980, 660),
        background_color="#F4F2EE",
        text_select=True,
    )
    from . import app as app_module

    def save_dialog(filename: str, file_type: str) -> str | None:
        chosen = window.create_file_dialog(webview.FileDialog.SAVE, save_filename=filename, file_types=(file_type,))
        if isinstance(chosen, (list, tuple)):
            chosen = chosen[0] if chosen else None
        return chosen or None

    app_module.save_dialog = save_dialog
    webview.start(private_mode=False, storage_path=str(data_dir() / "webview"))
    # Window closed: stop the pipeline (progress is already on disk), take every model off the GPU,
    # then make sure the process really ends, so nothing keeps running in the background.
    _exit(server, thread)


def _exit(server=None, thread=None) -> None:
    from .app import worker

    try:
        worker.shutdown()
    except Exception:  # noqa: BLE001
        logging.getLogger(__name__).exception("shutdown failed")
    if server is not None:
        server.should_exit = True
        thread.join(5)
    logging.shutdown()
    os._exit(0)


if __name__ == "__main__":
    main()
