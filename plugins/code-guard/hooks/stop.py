"""Codex entry point. Keep empty stdout when no feedback is needed."""
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from guard_core.turn import run_hook

    run_hook("codex")
