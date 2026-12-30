#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
if [ -x "$PWD/.venv/bin/python3" ]; then
  export PATH="$PWD/.venv/bin:$PATH"
fi
plugin="$PWD/plugins/code-guard"
temp="$(mktemp -d)"
trap 'rm -rf "$temp"' EXIT
export CODEX_HOME="$temp/home"
mkdir "$CODEX_HOME" "$temp/sample"
codex plugin marketplace add "$PWD"
market=$(python3 -c 'import json; print(json.load(open(".agents/plugins/marketplace.json"))["name"])')
codex plugin add "code-guard@$market" --json > "$temp/install.json"
test "$market" = local-code-guard
installed=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["installedPath"])' "$temp/install.json")
python3 -IB "$installed/scripts/code_guard.py" --version
diff -qr "$plugin" "$installed"
for skill in check audit onboard doctor refactor; do
  grep -qx "name: $skill" "$installed/skills/$skill/SKILL.md"
done
python3 -m pytest -q -p no:cacheprovider "$installed/tests"
guard="$installed/scripts/code_guard.py"
cd "$temp/sample"
git init -q
python3 "$guard" init --repo .
test -s .code-guard.yml
echo 'def ok(): return 1' > sample.py
python3 "$guard" audit . --repo . --format json | python3 -m json.tool > "$temp/audit"
grep -q 'sample.py' "$temp/audit"
python3 "$guard" check --repo . --files sample.py
echo 'def bad(a,b,c,d,e,f,g): return a' > sample.py
status=0
python3 "$guard" check --repo . --files sample.py --format json > "$temp/report" || status=$?
test "$status" = 1
grep -q 'param-count' "$temp/report"
echo 'fn run(x: Option<i32>) { x.unwrap(); }' > lib.rs
echo 'func read(_ x: Int?) -> Int { return x! }' > App.swift
echo 'const f = x => eval(x);' > test.user.js
python3 "$guard" check --repo . --files lib.rs App.swift test.user.js --format json > "$temp/new"
for rule in rust-unwrap swift-force-unwrap js-eval; do
  grep -q "$rule" "$temp/new"
done
python3 -IB "$guard" baseline . --output "$temp/snapshot.json"
python3 -IB "$guard" compare "$temp/snapshot.json" --format json > "$temp/comparison.json"
python3 -c 'import json,sys; a=json.load(open(sys.argv[1])); assert a["complete"] and a["before"] == a["after"] and not a["changed"]' "$temp/comparison.json"
echo 'Code Guard verification passed'
