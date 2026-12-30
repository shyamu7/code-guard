#!/bin/bash
set -euo pipefail
# Manual integration requires stable absolute paths. install-hook supplies both.
if [[ ! -f "${CODE_GUARD_SCRIPT:-}" || ! -x "${CODE_GUARD_PYTHON:-}" ]]; then
  echo '[code-guard] 脚本或解释器不可用，检查未执行，请核对安装路径。' >&2
  exit 2
fi
repo="$(git rev-parse --show-toplevel)"
exec "$CODE_GUARD_PYTHON" -IB "$CODE_GUARD_SCRIPT" check --repo "$repo" --staged --mode standard
