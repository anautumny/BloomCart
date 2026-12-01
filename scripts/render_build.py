"""Build public frontend assets; Firebase admin credentials are runtime-only."""
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from bloomcart.config.deployment import render_environment


if __name__ == "__main__":
    try:
        env = render_environment(os.environ)
    except ValueError as error:
        raise SystemExit(str(error)) from None
    subprocess.run([sys.executable, "-m", "reflex", "export", "--frontend-only", "--no-zip"],
        cwd=ROOT, env=env, check=True)
