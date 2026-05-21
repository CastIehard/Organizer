from __future__ import annotations

from pathlib import Path
import os
import subprocess
import sys


def open_with_system_viewer(path: Path) -> None:
    if sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
        return

    if sys.platform.startswith("win"):
        os.startfile(str(path))  # type: ignore[attr-defined]
        return

    subprocess.Popen(["xdg-open", str(path)])
