"""TAVORA restaurant server: what the Windows service (and the desktop
shortcut, for a manual start) runs.

    python tavora_server.py

* waitress on 127.0.0.1:FLASK_RUN_PORT (default 5000): this PC's own
  browser, and the optional Cloudflare Tunnel for remote access.
* LAN listeners (``tavora_lan.py``, on unless TAVORA_LAN=0): HTTPS on
  TAVORA_HTTPS_PORT (443) for POS terminals, phones and the kitchen screen,
  plus a plain-HTTP device-setup page on TAVORA_LAN_HTTP_PORT (80). These
  need no internet: the restaurant keeps trading when it is down.

Starts the HQ heartbeat when HQ_URL and HQ_TOKEN are set (outbound only;
HQ being unreachable changes nothing locally). Opens the browser unless
TAVORA_NO_BROWSER=1, which the service sets.
"""

from __future__ import annotations

import os
import threading
import webbrowser
from pathlib import Path

# Before create_app: lets ProductionConfig run without Redis, which is only
# safe because this is a single process (see config.py).
os.environ["TAVORA_SINGLE_PROCESS"] = "1"

from waitress import serve  # noqa: E402

from app import create_app  # noqa: E402
from app.services.hq_heartbeat import start_heartbeat  # noqa: E402

PORT = int(os.environ.get("FLASK_RUN_PORT", "5000"))


def start_lan(app):
    """Start the LAN listeners, or log why not. A LAN failure (a port in
    use) must not stop this PC from trading, so it is logged, not raised."""
    if os.environ.get("TAVORA_LAN", "1") == "0":
        return None
    import tavora_lan

    https_port = int(os.environ.get("TAVORA_HTTPS_PORT", "443"))
    http_port = int(os.environ.get("TAVORA_LAN_HTTP_PORT", "80"))
    try:
        servers = tavora_lan.start_lan_servers(app, Path(app.instance_path) / "tls",
                                               https_port=https_port, http_port=http_port or None)
    except OSError:
        app.logger.exception("LAN access could not start (is port %s or %s in use?)", https_port, http_port)
        return None
    for address in tavora_lan.lan_addresses():
        print(f"Other devices: https://{address}" + ("" if https_port == 443 else f":{https_port}"))
    return servers


def main() -> None:
    app = create_app()
    if start_heartbeat(app):
        app.logger.info("HQ heartbeat started")
    lan = start_lan(app)
    url = f"http://localhost:{PORT}"
    print(f"TAVORA is running at {url}")
    if os.environ.get("TAVORA_NO_BROWSER") != "1":
        threading.Timer(2, webbrowser.open, args=(url,)).start()
    try:
        serve(app, host="127.0.0.1", port=PORT, threads=16)
    finally:
        # Ctrl+C, or the service manager's stop signal: close the LAN listeners too.
        if lan is not None:
            lan.stop()
        app.logger.info("TAVORA stopped")


if __name__ == "__main__":
    main()
