"""Run the live VayuFit Web Dashboard locally backed by your real `.env` Postgres DB.

Usage:
    python scripts/run_dashboard.py --port 8000
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIServer, make_server

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.index import create_app  # noqa: E402


class _ThreadedWSGIServer(ThreadingMixIn, WSGIServer):
    daemon_threads = True


def main() -> None:
    parser = argparse.ArgumentParser(description="Run VayuFit live web dashboard.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    wsgi_app = create_app()
    with make_server(args.host, args.port, wsgi_app, server_class=_ThreadedWSGIServer) as httpd:
        print(f"VayuFit Web Dashboard is LIVE at http://{args.host}:{args.port}", flush=True)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nStopping VayuFit Web Dashboard.")


if __name__ == "__main__":
    main()
