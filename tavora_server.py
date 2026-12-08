"""TAVORA restaurant server: what the desktop shortcut runs.

    python tavora_server.py

Serves the app with waitress (one process, many threads) on 127.0.0.1 only.
Other devices -- staff phones, the POS tablet, the kitchen screen -- reach it
through the Cloudflare Tunnel's HTTPS address, never over plain HTTP on the
Wi-Fi. Starts the HQ heartbeat when HQ_URL and HQ_TOKEN are set, and opens
the browser on this PC.
"""

from __future__ import annotations

import os
import threading
import webbrowser

# Before create_app: lets ProductionConfig run without Redis, which is only
# safe because this is a single process (see config.py).
os.environ["TAVORA_SINGLE_PROCESS"] = "1"

from waitress import serve  # noqa: E402

from app import create_app  # noqa: E402
from app.services.hq_heartbeat import start_heartbeat  # noqa: E402

PORT = int(os.environ.get("FLASK_RUN_PORT", "5000"))


def main() -> None:
    app = create_app()
    if start_heartbeat(app):
        app.logger.info("HQ heartbeat started")
    url = f"http://localhost:{PORT}"
    print(f"TAVORA is running at {url} -- keep this window open.")
    if os.environ.get("TAVORA_NO_BROWSER") != "1":
        threading.Timer(2, webbrowser.open, args=(url,)).start()
    serve(app, host="127.0.0.1", port=PORT, threads=16)


if __name__ == "__main__":
    main()
