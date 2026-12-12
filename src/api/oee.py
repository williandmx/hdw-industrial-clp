"""Local, read-only B1 equipment effectiveness dashboard."""

import argparse
import csv
import io
import json
import logging
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from src.services.oee import dashboard

FILES = {
    "/": ("oee.html", "text/html"),
    "/oee.css": ("oee.css", "text/css"),
    "/oee.js": ("oee.js", "text/javascript"),
}


def _csv(snapshot: dict[str, Any]) -> bytes:
    fields = (
        "station",
        "link",
        "state",
        "age_s",
        "operator",
        "order",
        "epoch",
        "seq",
        "start",
        "as_of",
        "active",
        "planned_s",
        "ideal_cycle_s",
        "run_s",
        "idle_s",
        "total",
        "good",
        "rejects",
        "availability",
        "performance",
        "quality",
        "oee",
        "reason",
        "source",
        "now",
    )
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for row in snapshot["stations"]:
        writer.writerow(row | {"source": snapshot["source"], "now": snapshot["now"]})
    return stream.getvalue().encode()


def server(port: int, source: Path | None, plan: Path | None) -> ThreadingHTTPServer:
    """Bind to loopback only. Offer a fixed set of assets and read-only projections."""

    class Handler(BaseHTTPRequestHandler):
        server: ThreadingHTTPServer

        def do_GET(self) -> None:
            """Return static UI, current JSON or a CSV export from the selected store."""
            if self.headers.get("Host") not in {
                f"127.0.0.1:{self.server.server_port}",
                f"localhost:{self.server.server_port}",
            }:
                self.send_error(403)
                return
            path = urlsplit(self.path).path
            if path in FILES:
                filename, mime = FILES[path]
                data = Path(__file__).with_name(filename).read_bytes()
            elif path in {"/api/oee", "/export.csv"}:
                try:
                    result = dashboard(source, plan)
                except Exception:
                    logging.getLogger(__name__).exception("Could not load B1 data")
                    self.send_error(503, "B1 source or plan unavailable")
                    return
                if path == "/export.csv":
                    mime, data = "text/csv", _csv(result)
                else:
                    mime, data = (
                        "application/json",
                        json.dumps(result, allow_nan=False).encode(),
                    )
            else:
                self.send_error(404)
                return
            self.send_response(200)
            if path == "/export.csv":
                self.send_header(
                    "Content-Disposition", "attachment; filename=hdw-b1.csv"
                )
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; object-src 'none'",
            )
            self.end_headers()
            self.wfile.write(data)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main() -> None:
    """Launch a generated dataset or a local, read-only SQLite projection."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=18081)
    parser.add_argument("--source", type=Path, help="B1 telemetry store, read-only")
    parser.add_argument("--plan", type=Path, help="Station/order plan TOML")
    args = parser.parse_args()
    if args.plan and not args.source:
        parser.error("--plan requires --source")
    with server(args.port, args.source, args.plan) as http:
        logging.getLogger(__name__).info(
            "OEE dashboard listening on port %s", http.server_port
        )
        http.serve_forever()


if __name__ == "__main__":
    main()
