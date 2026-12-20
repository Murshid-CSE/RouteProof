"""Serve the production bundle with a throwaway database."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn
from alembic.config import Config

from alembic import command

if __name__ == "__main__":
    if not Path("web/dist/index.html").exists():
        raise SystemExit("Build the dashboard first with npm --prefix web run build")
    with TemporaryDirectory() as directory:
        os.environ["DATABASE_URL"] = f"sqlite:///{Path(directory).as_posix()}/test.db"
        command.upgrade(Config("alembic.ini"), "head")
        uvicorn.run("routeproof.api:app", host="127.0.0.1", port=18766)
