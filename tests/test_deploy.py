"""Tests for deploy.sh: what a deploy may and may not touch on the device."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

DEPLOY = Path(__file__).parent.parent / "deploy.sh"

BASH = shutil.which("bash")

# Stands in for ssh, on this machine: like ssh, it starts a shell in the home
# directory. rsync calls it with a command, which it runs. deploy.sh calls it with a
# script on stdin, which it runs with nothing but the stand-ins on PATH, so no real
# sudo is reached.
FAKE_SSH = f"""#!/bin/sh
cd "$HOME" || exit 1
while [ $# -gt 0 ] && [ "$1" != rsync ]; do shift; done
[ $# -gt 0 ] && exec sh -c "$*"
PATH="$STAND_INS" exec {BASH} --norc
"""

# Stands in for uv and sudo: notes the directory and the command, and does nothing.
FAKE_COMMAND = """#!/bin/sh
echo "$PWD: ${0##*/} $*" >> "$COMMANDS"
"""


def write_all(directory: Path, files: dict[str, str]) -> None:
    directory.mkdir()
    for name, text in files.items():
        (directory / name).write_text(text)


def read_all(directory: Path) -> dict[str, str]:
    return {p.name: p.read_text() for p in directory.iterdir()}


def run_deploy(tmp_path: Path, pi_dir: str) -> subprocess.CompletedProcess:
    """Run deploy.sh from tmp_path/code to pi_dir; the stand-ins note their commands."""
    write_all(tmp_path / "bin", {"ssh": FAKE_SSH, "uv": FAKE_COMMAND, "sudo": FAKE_COMMAND})
    for command in (tmp_path / "bin").iterdir():
        command.chmod(0o755)
    (tmp_path / "home" / "scalibur").mkdir(parents=True)
    return subprocess.run(
        [DEPLOY, "device.example"],
        cwd=tmp_path / "code",
        env={
            **os.environ,
            "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}",
            "PI_DIR": pi_dir,
            "HOME": str(tmp_path / "home"),
            "STAND_INS": str(tmp_path / "bin"),
            "COMMANDS": str(tmp_path / "commands"),
        },
        capture_output=True,
        text=True,
    )


def deploy(tmp_path: Path) -> list[str]:
    """Deploy to tmp_path/device, which must succeed; the commands it ran there."""
    run_deploy(tmp_path, str(tmp_path / "device")).check_returncode()
    return (tmp_path / "commands").read_text().splitlines()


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

    deploy(tmp_path)

    assert read_all(tmp_path / "device") == {**live, "scanner.py": "new code"}


@pytest.mark.skipif(shutil.which("rsync") is None, reason="rsync is not installed")
def test_deploy_installs_in_the_directory_it_copied_to(tmp_path):
    """With PI_DIR set, everything after the copy happens there, not in ~/scalibur."""
    write_all(tmp_path / "code", {"scanner.py": "new code"})
    write_all(tmp_path / "device", {})

    commands = deploy(tmp_path)

    assert f"{tmp_path / 'device'}: uv sync --no-dev" in commands
    assert {c.split(": ")[0] for c in commands} == {str(tmp_path / "device")}


@pytest.mark.skipif(shutil.which("rsync") is None, reason="rsync is not installed")
def test_deploy_refuses_a_directory_that_starts_with_a_tilde(tmp_path):
    """The copy would go there but the commands after it could not: stop before the copy."""
    write_all(tmp_path / "code", {"scanner.py": "new code"})

    result = run_deploy(tmp_path, "~/scalibur")

    assert result.returncode != 0
    assert list(tmp_path.rglob("scanner.py")) == [tmp_path / "code" / "scanner.py"]
    assert "full path" in result.stderr
