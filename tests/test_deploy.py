"""Tests for deploy.sh: what a deploy may and may not touch on the device."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

DEPLOY = Path(__file__).parent.parent / "deploy.sh"

# Stands in for ssh. rsync calls it with a command, which it runs on this
# machine; deploy.sh calls it with a script on stdin, which it throws away.
FAKE_SSH = """#!/bin/sh
while [ $# -gt 0 ] && [ "$1" != rsync ]; do shift; done
[ $# -gt 0 ] && exec "$@"
cat > /dev/null
"""


def write_all(directory: Path, files: dict[str, str]) -> None:
    directory.mkdir()
    for name, text in files.items():
        (directory / name).write_text(text)


def read_all(directory: Path) -> dict[str, str]:
    return {p.name: p.read_text() for p in directory.iterdir()}


@pytest.mark.skipif(shutil.which("rsync") is None, reason="rsync is not installed")
def test_deploy_leaves_the_database_on_the_device_alone(tmp_path):
    """The database and its -wal and -shm files stay; other files are synced."""
    live = {
        "measurements.db": "live",
        "measurements.db-wal": "newest rows",
        "measurements.db-shm": "index",
    }
    write_all(tmp_path / "code", {
        "scanner.py": "new code",
        "measurements.db": "from my laptop",
        "measurements.db-wal": "from my laptop",
    })
    write_all(tmp_path / "device", {**live, "scanner.py": "old", "gone.py": "old"})
    write_all(tmp_path / "bin", {"ssh": FAKE_SSH})
    (tmp_path / "bin" / "ssh").chmod(0o755)

    subprocess.run(
        [DEPLOY, "device.example"],
        cwd=tmp_path / "code",
        env={
            **os.environ,
            "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}",
            "PI_DIR": str(tmp_path / "device"),
        },
        check=True,
        capture_output=True,
    )

    assert read_all(tmp_path / "device") == {**live, "scanner.py": "new code"}
