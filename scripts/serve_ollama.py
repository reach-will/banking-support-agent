"""Start an Ollama server for this project, tuned for small GPUs.

Settings: flash attention on and an 8-bit KV cache, which roughly halves the
memory a long context needs, so more of the model stays on the GPU. Runs on
port 11435, leaving any machine-wide Ollama on 11434 untouched; models are
shared with the installed Ollama.

Usage:  python scripts/serve_ollama.py          # foreground; Ctrl+C stops it
Then point the model backend at OLLAMA_URL=http://127.0.0.1:11435.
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
