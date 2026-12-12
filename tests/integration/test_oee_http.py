"""Exercise the read-only API over loopback and the B1 ingestion boundary."""

import csv
import json
from collections.abc import Iterator
from contextlib import contextmanager
from http.client import HTTPConnection
from pathlib import Path
from threading import Thread

from src.api.oee import server
from src.config.b1 import DEMO_APP
from src.models.b1 import Device
from src.repositories.b1_store import Store
from src.services.b1_demo import trace
from src.services.oee import dashboard


@contextmanager
def running_server(source: Path | None = None) -> Iterator[HTTPConnection]:
    """Launch a short-lived loopback server on a free ephemeral port."""
    with server(0, source, None) as http:
        thread = Thread(target=http.serve_forever, kwargs={"poll_interval": 0.02})
        thread.start()
        client = HTTPConnection("127.0.0.1", http.server_port, timeout=3)
        try:
            yield client
        finally:
            client.close()
            http.shutdown()
            thread.join(timeout=3)


def test_demo_api_and_readonly_boundaries() -> None:
    with running_server() as client:
        for endpoint in ("/?lang=pt", "/oee.css", "/oee.js"):
            client.request("GET", endpoint)
            response = client.getresponse()
            assert response.status == 200 and response.read()
            assert "frame-ancestors 'none'" in response.getheader(
                "Content-Security-Policy", ""
            )
        client.request("GET", "/api/oee")
        payload = json.loads(client.getresponse().read())
        assert payload["source"] == "demo" and len(payload["stations"]) == 25
        assert payload["summary"]["eligible"] == 24
        client.request("GET", "/export.csv")
        rows = list(csv.DictReader(client.getresponse().read().decode().splitlines()))
        assert len(rows) == 25 and rows[0]["source"] == "demo"
        for method, path, headers, expected in [
            ("POST", "/api/oee", {}, 501),
            ("GET", "/../.env", {}, 404),
            ("GET", "/api/oee", {"Host": "untrusted.example"}, 403),
        ]:
            client.request(method, path, headers=headers)
            response = client.getresponse()
            assert response.status == expected
            response.read()


def test_unavailable_source_is_never_sample_data(tmp_path: Path) -> None:
    with running_server(tmp_path / "missing.sqlite") as client:
        client.request("GET", "/api/oee")
        response = client.getresponse()
        assert response.status == 503
        response.read()


def test_real_sqlite_demo_stream(tmp_path: Path) -> None:
    path = tmp_path / "telemetry.sqlite"
    device = Device(DEMO_APP, "02ff000000000001", 1, 1)
    store = Store(path, [device])
    try:
        readings = trace(device, 1_600_000_000)
        for reading in readings:
            store.save(device, reading, 1_600_000_000)
    finally:
        store.close()
    data = dashboard(path, None)
    assert data["source"] == "synthetic" and data["summary"]["eligible"] == 1
    first = data["stations"][0]
    assert first["run_s"] == 2400 and first["idle_s"] == 300 and first["order"] == 901
    assert first["state"] == "unknown" and first["link"] == "offline"
