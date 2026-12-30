"""Write src/caneta/data/tested-versions.txt from uv.lock:

    uv run python scripts/tested_versions.py

The tests run with the versions in uv.lock, and the installers and the optional features (OCR, meaning-based
search) use this file to install the same ones. Run it after every change in uv.lock; tests/test_release.py
fails when the two differ."""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILE = ROOT / "src" / "caneta" / "data" / "tested-versions.txt"
HEADER = "# Versions CANETA was tested with. Written by scripts/tested_versions.py from uv.lock; do not edit.\n"


def main() -> None:
    out = subprocess.run(["uv", "export", "--frozen", "--all-extras", "--no-dev", "--no-emit-workspace", "--no-hashes",
                          "--no-annotate", "--no-header", "--format", "requirements-txt"],
                         cwd=ROOT, check=True, capture_output=True, encoding="utf-8").stdout
    FILE.write_text(HEADER + out, encoding="utf-8", newline="\n")
    print(FILE, len(out.splitlines()), "packages")


if __name__ == "__main__":
    main()
