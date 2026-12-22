"""Write backend/requirements*.txt from backend/uv.lock: pinned versions with hashes, for pip.

uv.lock stays the source of truth; these files are generated, never edited by hand.

Usage (from the repo root or anywhere):
    python scripts/export_requirements.py           # rewrite the files
    python scripts/export_requirements.py --check   # exit 1 if a file is not what uv.lock gives
"""

import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
# File name -> extra dependency groups it includes
TARGETS: dict[str, tuple[str, ...]] = {
    "requirements.txt": (),
    "requirements-rag.txt": ("rag",),
}

Runner = Callable[[list[str]], None]


def export_command(extras: tuple[str, ...], output: Path) -> list[str]:
    """``--locked`` fails instead of silently updating a stale lock; ``--no-header`` keeps the
    output the same whatever directory the command was started from."""
    command = ["uv", "export", "--locked", "--no-dev", "--no-emit-project", "--no-header"]
    for extra in extras:
        command += ["--extra", extra]
    return [*command, "--format", "requirements-txt", "--quiet", "--output-file", str(output)]


def _run(command: list[str]) -> None:
    subprocess.run(command, cwd=BACKEND, check=True)  # noqa: S603 - fixed uv arguments


def write(directory: Path, run: Runner = _run) -> None:
    for name, extras in TARGETS.items():
        run(export_command(extras, directory / name))


def stale_files(backend: Path, run: Runner = _run) -> list[str]:
    """Names of the files in ``backend`` that differ from a fresh export (missing counts)."""
    with tempfile.TemporaryDirectory() as scratch:
        fresh = Path(scratch)
        write(fresh, run)
        return [
            name
            for name in TARGETS
            if not (backend / name).is_file() or _lines(backend / name) != _lines(fresh / name)
        ]


def _lines(path: Path) -> list[str]:
    # Line endings depend on the checkout (core.autocrlf), not on the content
    return path.read_text(encoding="utf-8").splitlines()


def main(argv: list[str], run: Runner = _run) -> int:
    if argv == ["--check"]:
        stale = stale_files(BACKEND, run)
        if stale:
            print(
                "out of date with uv.lock: " + ", ".join(stale) + " (run: make requirements)",
                file=sys.stderr,
            )
            return 1
        print("requirements files match uv.lock")
        return 0
    if argv:
        print(__doc__, file=sys.stderr)
        return 2
    write(BACKEND, run)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
