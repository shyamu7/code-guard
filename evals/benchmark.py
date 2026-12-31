"""Local POSIX regression benchmark. Run with the parser-enabled Python 3.12."""
import argparse
from collections import defaultdict
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
EDIT = "\nfn guard_demo(a:i32,b:i32,c:i32,d:i32,e:i32,f:i32,g:i32) -> i32 { a }\n"


def git(repo, env, *args):
    subprocess.run(["git", *args], cwd=repo, env=env, check=True, stdout=subprocess.DEVNULL)


def fixture(repo, env):
    git(repo, env, "init", "-q")
    for i in range(38):
        count = 50 if i == 0 else 27
        lines = (f"fn item_{j}(x:i32) -> i32 {{ if x < {j} {{ x + {i} }} else {{ x }} }}\n"
                 for j in range(count))
        (repo / f"module_{i}.rs").write_text("".join(lines))
    git(repo, env, "add", ".")
    git(repo, env, "-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-qm", "seed")


def timed(repo, env, cmd, event=None):
    payload = json.dumps(event).encode() if event else b""
    start = perf_counter()
    output = subprocess.check_output(cmd, input=payload, cwd=repo, env=env, timeout=12)
    return (perf_counter() - start) * 1000, json.loads(output or b"{}")


def turn(repo, env, plugin, mode, original):
    source = repo / "module_0.rs"
    source.write_text(original)
    git(repo, env, "config", "--local", "codeguard.stop", mode)
    cmd = ["/bin/bash", plugin / "hooks/run.sh"]
    event = dict(cwd=str(repo), session_id="benchmark", hook_event_name="UserPromptSubmit")
    start, first = timed(repo, env, cmd, event)
    source.write_text(original + EDIT)
    end, last = timed(repo, env, cmd, dict(event, hook_event_name="Stop"))
    if first or (last if mode == "off" else "param-count" not in last.get("systemMessage", "")):
        raise RuntimeError(f"Unexpected feedback in {mode} mode")
    return start + end


def sample(repo, env, plugin, results, original):
    for mode in ("off", "warn"):
        results[mode].append(turn(repo, env, plugin, mode, original))
    cmd = [sys.executable, "-IB", plugin / "scripts/code_guard.py", "compare", "--base", "HEAD",
           "--format", "json"]
    elapsed, report = timed(repo, env, cmd)
    if not report["complete"] or report["after"]["files"] != 38 or report["after"]["functions"] != 1050:
        raise RuntimeError("Incomplete comparison")
    if [row["name"] for row in report["added"]] != ["guard_demo"]:
        raise RuntimeError("Missing test edit")
    results["compare"].append(elapsed)
    return report


def benchmark(directory, builds):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", CODE_GUARD_PYTHON=sys.executable)
    repo = directory / "repo"
    repo.mkdir()
    fixture(repo, env)
    original = (repo / "module_0.rs").read_text()
    results = {name: defaultdict(list) for name in builds}
    for i in range(5):
        reports = []
        for name in list(builds)[::1 if i % 2 == 0 else -1]:
            state = directory / name / str(i)
            plugin = builds[name] / "plugins/code-guard"
            reports.append(sample(repo, dict(env, PLUGIN_DATA=str(state)), plugin, results[name], original))
        if reports[0] != reports[-1]:
            raise RuntimeError("Comparison outputs differ")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--against", type=Path, help="Trusted reference checkout")
    parser.add_argument("--off-budget-ms", type=float, help="Fail if median off time exceeds this budget")
    args = parser.parse_args()
    builds = {"candidate": ROOT}
    if args.against:
        builds["reference"] = args.against.resolve()
    with tempfile.TemporaryDirectory() as tmp:
        results = benchmark(Path(tmp).resolve(), builds)
    for name, modes in results.items():
        for mode, values in modes.items():
            print(f"{name} {mode}: median {median(values):.1f} ms ({min(values):.1f}–{max(values):.1f}), n=5")
    if args.off_budget_ms is not None and median(results["candidate"]["off"]) > args.off_budget_ms:
        raise SystemExit("Off-mode budget exceeded")


if __name__ == "__main__":
    main()
