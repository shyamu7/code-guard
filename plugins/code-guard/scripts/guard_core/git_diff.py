"""Git diff utilities for incremental change discovery and base-ref retrieval."""

from __future__ import annotations

import ast
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

HUNK_HEADER_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


@dataclass
class DiffScope:
    """Files and line numbers touched by the current change set."""

    base_ref: str
    changed_files: list[str] = field(default_factory=list)
    added_lines: dict[str, set[int]] = field(default_factory=dict)
    untracked: set[str] = field(default_factory=set)


def collect_diff_scope(
    repo_root: Path, base_ref: str | None = None, staged: bool = False
) -> DiffScope:
    """Collect changed files and added/modified line numbers from git diff."""
    resolved_base = base_ref or ("HEAD" if staged else _default_base_ref(repo_root))
    diff_args = _build_diff_args(resolved_base, staged)
    raw_diff = _run_git(repo_root, ["-c", "core.quotePath=false", *diff_args,
                                    "--no-ext-diff", "--no-textconv", "--dst-prefix=b/", "--"])
    scope = _parse_unified_diff(raw_diff, resolved_base)
    if not staged:
        _append_untracked_files(repo_root, scope)
    return scope


def read_base_file(repo_root: Path, base_ref: str, rel_path: str) -> str | None:
    """Read a file's content at base_ref, or return None if newly created."""
    proc = subprocess.run(
        ["git", "show", f"{base_ref}:{rel_path}"],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return None
    return proc.stdout


def _default_base_ref(repo_root: Path) -> str:
    """Prefer HEAD when working tree has uncommitted changes, else merge-base."""
    status = _run_git(repo_root, ["status", "--porcelain"])
    if status.strip():
        return "HEAD"
    for candidate in ("origin/master", "origin/main", "master", "main"):
        proc = subprocess.run(
            ["git", "merge-base", candidate, "HEAD"],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
    parent = subprocess.run(["git", "rev-parse", "--quiet", "--verify", "HEAD~1"],
                            cwd=repo_root, capture_output=True)
    return "HEAD~1" if parent.returncode == 0 else "HEAD"


def _build_diff_args(base_ref: str, staged: bool) -> list[str]:
    if staged:
        return ["diff", "--cached", "--no-renames", "--unified=0", "--no-color"]
    return ["diff", base_ref, "--unified=0", "--no-color"]


def _run_git(repo_root: Path, args: list[str]) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode:
        raise ValueError("Git 检查失败，请核实仓库和比较基线")
    return proc.stdout


def _parse_unified_diff(diff_text: str, base_ref: str) -> DiffScope:
    scope = DiffScope(base_ref=base_ref)
    current_file: str | None = None
    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            current_file = None
        elif line.startswith("+++ ") and current_file is None:
            current_file = _register_diff_file(line, scope)
        elif current_file is not None and line.startswith("@@ "):
            _record_hunk_lines(line, scope.added_lines[current_file])
    return scope


def _register_diff_file(header_line: str, scope: DiffScope) -> str | None:
    path = _extract_target_path(header_line)
    if path and path not in scope.added_lines:
        scope.added_lines[path] = set()
        scope.changed_files.append(path)
    return path


def _extract_target_path(header_line: str) -> str | None:
    path = header_line[4:].removesuffix("\t")
    if path.startswith('"'):
        path = ast.literal_eval(path)
    if path == "/dev/null":
        return None
    if path.startswith("b/"):
        return path[2:]
    return path


def _record_hunk_lines(hunk_line: str, target_lines: set[int]) -> None:
    match = HUNK_HEADER_RE.match(hunk_line)
    if not match:
        return
    start = int(match.group(1))
    count = int(match.group(2)) if match.group(2) is not None else 1
    if count <= 0:
        target_lines.add(max(1, start))
        return
    for line_no in range(start, start + count):
        target_lines.add(line_no)


def _append_untracked_files(repo_root: Path, scope: DiffScope) -> None:
    raw = _run_git(repo_root, ["ls-files", "-z", "--others", "--exclude-standard"])
    for rel_path in raw.split("\0"):
        if not rel_path or rel_path in scope.added_lines:
            continue
        full_path = repo_root / rel_path
        if full_path.is_symlink() or not full_path.is_file():
            continue
        scope.untracked.add(rel_path)
        scope.changed_files.append(rel_path)

