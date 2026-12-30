#!/bin/bash
set -eu
runtime="${CODE_GUARD_PYTHON:-$HOME/.local/share/code-guard/venv/bin/python}"
if [[ -z "${CODE_GUARD_PYTHON:-}" && ! -x "$runtime" ]]; then
  runtime=python3
fi
exec "$runtime" -IB "$(dirname "$0")/stop.py"
