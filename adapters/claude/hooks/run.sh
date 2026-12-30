#!/bin/bash
set -eu
if [[ "${CODE_GUARD_BIN:-}" != /* || ! -x "$CODE_GUARD_BIN" ]]; then
  echo '{"systemMessage":"Code Guard did not run. Set CODE_GUARD_BIN to the absolute path of the installed code-guard CLI."}'
  exit 0
fi
if ! "$CODE_GUARD_BIN" turn --host claude-code --native; then
  echo '{"systemMessage":"Code Guard could not process this event. Check the installed CLI version."}'
fi
