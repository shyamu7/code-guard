#!/bin/bash
set -eu
runtime="${CODE_GUARD_PYTHON:-$HOME/.local/share/code-guard/venv/bin/python}"
if [[ -z "${CODE_GUARD_PYTHON:-}" && ! -x "$runtime" ]]; then
  runtime=python3
fi
entry="${0%/*}/stop.py"
if [[ "$0" != */* ]]; then entry=./stop.py; fi
data="${PLUGIN_DATA:-${CODE_GUARD_DATA:-$HOME/.local/share/code-guard}}"

# Only bypass Python when there is no pending turn to invalidate. Use the event cwd,
# which can differ from the launcher's working directory. Never pass prompts in argv.
pending=("$data"/turns/*.pending.json)
if [[ -x /usr/bin/jq && "$data" = /* && ! -e "${pending[0]:-}" ]]; then
  unset guard_event
  if IFS= read -r -d '' guard_event; then
    # A literal NUL is invalid JSON. Let the normal diagnostic handle it.
    exec "$runtime" -IB "$entry" </dev/null
  fi
  if dir=$(printf '%s' "$guard_event" | /usr/bin/jq -ers '
    select(length == 1) | .[0] |
    select((.hook_event_name == "Stop" or .hook_event_name == "UserPromptSubmit")
           and (.stop_hook_active | not)
           and (.session_id | type == "string" and test("[^[:space:]]"))) |
    .cwd | select(type == "string" and startswith("/") and (test("[[:cntrl:]]") | not))
  ' 2>/dev/null); then
    if mode=$(git -C "$dir" config --local --get codeguard.stop 2>/dev/null); then
      if [[ "$mode" = off ]]; then exit 0; fi
    elif [[ $? = 1 ]]; then
      exit 0
    fi
  fi
  printf '%s' "$guard_event" | "$runtime" -IB "$entry"
else
  exec "$runtime" -IB "$entry"
fi
