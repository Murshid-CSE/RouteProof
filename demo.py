"""Cross-platform local demo without Docker. Uses an isolated venv and SQLite."""

import os
import shutil
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def run(*args):
    subprocess.run(args, cwd=ROOT, check=True)


if __name__ == "__main__":
    if sys.version_info < (3, 11):  # noqa: UP036 - bootstrap may run outside the venv
        raise SystemExit("Use Python 3.11 or later.")
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm:
        raise SystemExit("Install Node 24 with npm first.")
    python = (
        ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    )
    if not python.exists():
        venv.create(ROOT / ".venv", with_pip=True)
    run(
        python,
        "-m",
        "pip",
        "install",
        "-r",
        "requirements-dev.txt",
        "-c",
        "requirements.lock",
    )
    run(npm, "ci", "--prefix", "web", "--no-audit", "--no-fund")
    run(npm, "run", "build", "--prefix", "web")
    os.environ["DATABASE_URL"] = "sqlite:///./routeproof.db"
    run(python, "-m", "alembic", "upgrade", "head")
    run(
        python,
        "-m",
        "uvicorn",
        "routeproof.api:app",
        "--host",
        "127.0.0.1",
        "--port",
        "8000",
    )
