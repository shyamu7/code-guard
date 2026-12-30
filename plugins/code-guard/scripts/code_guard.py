#!/usr/bin/env python3
"""Run the bundled engine without installing a Python distribution."""
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from guard_core.cli import main

    raise SystemExit(main())
