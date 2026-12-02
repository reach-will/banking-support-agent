"""Start the project's own Ollama server with the settings chosen in step 0.

Settings (docs/measurements/step0-machine.md): flash attention on, 8-bit KV cache.
Runs on port 11435 so it never clashes with, or changes, a machine-wide Ollama on 11434.
Models are shared with the installed Ollama (same models folder), so nothing is downloaded twice.

Usage:  python scripts/serve_ollama.py          # runs in the foreground; Ctrl+C stops it
Then point code at OLLAMA_URL=http://127.0.0.1:11435 (the project default).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

HOST = "127.0.0.1:11435"
SETTINGS = {
    "OLLAMA_HOST": HOST,
    "OLLAMA_FLASH_ATTENTION": "1",
    "OLLAMA_KV_CACHE_TYPE": "q8_0",
}


def find_ollama() -> str:
    found = shutil.which("ollama")
    if found:
        return found
    windows_default = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"
    if windows_default.exists():
        return str(windows_default)
    sys.exit("ollama not found: install it (https://ollama.com) or add it to PATH")


def main() -> None:
    env = {**os.environ, **SETTINGS}
    print(f"Ollama on http://{HOST} with " + ", ".join(f"{k}={v}" for k, v in SETTINGS.items() if k != "OLLAMA_HOST"),
          flush=True)
    try:
        subprocess.run([find_ollama(), "serve"], env=env, check=False)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
