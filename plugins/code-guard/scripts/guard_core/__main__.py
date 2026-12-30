"""Run as a module or via the absolute path pinned by the Git hook."""
from pathlib import Path
import sys

if __name__ == "__main__":
    if not __package__:
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from guard_core.cli import main

    raise SystemExit(main())
