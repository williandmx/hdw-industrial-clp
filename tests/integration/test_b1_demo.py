"""Preserve the previous B1 database until the next batch passes OEE checks."""

from contextlib import closing
from pathlib import Path
from time import time

import pytest

from scripts import b1_demo
from src.config.b1 import BENCH, registry
from src.repositories.b1_store import Store
from src.services.b1_demo import trace


def _record(path: Path, count: int = 25) -> None:
    devices = registry(BENCH)[:count]
    now = int(time())
    with closing(Store(path, devices)) as store:
        for device in devices:
            for item in trace(device, now):
                store.save(device, item, now)


def test_complete_batch_replaces_only_the_link(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    latest = tmp_path / "b1-demo.sqlite"
    monkeypatch.setattr(b1_demo, "demo", _record)
    b1_demo.run(tmp_path)
    original = latest.resolve(strict=True)
    assert latest.is_symlink() and original.parent == tmp_path
    contents = original.read_bytes()
    b1_demo.run(tmp_path)
    second = latest.resolve(strict=True)
    assert original != second and original.read_bytes() == contents
    monkeypatch.setattr(b1_demo, "demo", lambda path: _record(path, 1))
    with pytest.raises(RuntimeError, match="Unexpected OEE"):
        b1_demo.run(tmp_path)
    assert latest.resolve(strict=True) == second


@pytest.mark.parametrize("link", [True, False])
def test_existing_file_or_unrelated_link_is_untouched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, link: bool
) -> None:
    monkeypatch.setattr(b1_demo, "demo", lambda _: pytest.fail("demo started"))
    latest = tmp_path / "b1-demo.sqlite"
    if link:
        latest.symlink_to("private.sqlite")
    else:
        latest.write_bytes(b"previous run")
    with pytest.raises(SystemExit, match="Preserving"):
        b1_demo.run(tmp_path)
    if link:
        assert latest.readlink() == Path("private.sqlite")
    else:
        assert latest.read_bytes() == b"previous run"
