"""Build the dashboard and place its public assets on Vercel's CDN."""

import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main():
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm:
        raise SystemExit("Node and npm are required.")
    subprocess.run(
        [npm, "ci", "--prefix", "web", "--no-audit", "--no-fund"],
        cwd=ROOT,
        check=True,
    )
    subprocess.run([npm, "run", "build", "--prefix", "web"], cwd=ROOT, check=True)
    shutil.copytree(ROOT / "web/dist", ROOT / "public", dirs_exist_ok=True)


if __name__ == "__main__":
    main()
