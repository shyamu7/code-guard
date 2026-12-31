"""High-level orchestration for check, audit, and init subcommands."""

from __future__ import annotations

import fnmatch
import os
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from .analyzer_tree import FUNCTIONS, TreePolicy, analyze_tree
from .common_checks import (
    check_diff_size,
    check_escape_hatches,
    check_incremental_duplicates,
    check_layer_boundaries,
    check_secrets,
    find_import_cycles,
)
from .config import GuardConfig, load_config
from .git_diff import DiffScope, collect_diff_scope, read_base_file
from .index_view import populate
from .models import FileAnalysis, GuardReport, Violation
from .policy import effective
from .waivers import apply_policy
from .ratchet import evaluate_file_change

EXT_TO_LANG: dict[str, str] = {
    ".py": "python",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".java": "java",
    ".rs": "rust",
    ".swift": "swift",
    **{ext: "javascript" for ext in (".js", ".jsx", ".mjs", ".cjs")},
}


@dataclass(frozen=True)
class _CheckContext:
    repo_root: Path
    candidate_files: list[str]
    current_sources: dict[str, str]
    current_analyses: dict[str, FileAnalysis]
    base_analyses: dict[str, FileAnalysis | None]
    scope: DiffScope
    config: GuardConfig


def detect_language(rel_path: str) -> str | None:
    """Return supported language identifier for a file path, or None."""
    return EXT_TO_LANG.get(Path(rel_path).suffix.lower())


def is_excluded(rel_path: str, config: GuardConfig) -> bool:
    """Return True if rel_path matches excluded or skipped test globs."""
    if _matches_any(rel_path, config.exclude_globs):
        return True
    if not config.check_tests and _matches_any(rel_path, config.test_globs):
        return True
    return False


def _matches_any(rel_path: str, patterns: tuple[str, ...]) -> bool:
    for pattern in patterns:
        if fnmatch.fnmatch(rel_path, pattern):
            return True
        if pattern.startswith("**/") and fnmatch.fnmatch(rel_path, pattern[3:]):
            return True
    return False


def analyze_source(
    rel_path: str, source: str, config: GuardConfig, *, observe=None
) -> FileAnalysis | None:
    """Dispatch static analysis to the appropriate language analyzer."""
    language = detect_language(rel_path)
    if language is None:
        return None
    config = effective(config, language)
    test_file = _matches_any(rel_path, config.test_globs)
    allow_debug = test_file or _matches_any(rel_path, config.allow_debug_globs)
    if language in FUNCTIONS:
        policy = TreePolicy(allow_debug, test_file, config.rules)
        return analyze_tree(rel_path, source, language, policy, observe=observe)
    allow_debug = allow_debug and "debug-residue" not in config.rules
    if language == "python":
        from .analyzer_python import analyze_python
        return analyze_python(rel_path, source, config, allow_debug=allow_debug, observe=observe)
    from .analyzer_brace import analyze_brace_language
    return analyze_brace_language(
        rel_path, source, language, config, allow_debug=allow_debug, observe=observe
    )


def run_check(
    repo_root: Path,
    *,
    base_ref: str | None = None,
    staged: bool = False,
    explicit_files: list[str] | None = None,
    mode: str = "standard",
    config_path: Path | None = None,
) -> GuardReport:
    """Run incremental or file-targeted code-guard verification."""
    if staged and (explicit_files or base_ref or config_path):
        raise ValueError("--staged 不能与 --files、--base 或 --config 混用")
    scope = _resolve_check_scope(repo_root, base_ref, staged, explicit_files)
    if not staged:
        return _check_view(repo_root, repo_root, scope, load_config(repo_root, config_path),
                           "files" if explicit_files else "diff", mode)
    with TemporaryDirectory(prefix="code-guard-") as directory:
        view = Path(directory)
        populate(repo_root, view, _index_selector(scope.changed_files, mode))
        return _check_view(repo_root, view, scope, load_config(view), "staged", mode)


def _index_selector(changed, mode):
    roots = {_infer_package_root(path) for path in changed if detect_language(path)}
    changed_set = set(changed)

    def include(path):
        if not roots or not detect_language(path):
            return False
        if mode == "fast":
            return path in changed_set
        return mode == "full" or any(not root or path.startswith(root + "/") for root in roots)

    return include


def _check_view(git_root, repo_root, scope, config, source, mode):
    report, _ = check_with_context(git_root, repo_root, scope, config, source, mode)
    return report


def check_with_context(git_root, repo_root, scope, config, source, mode):
    candidate_files = _filter_supported_files(repo_root, scope.changed_files, config)
    report = GuardReport(
        mode=source, stats={"profile": mode},
        base_ref=scope.base_ref,
        checked_files=candidate_files,
    )
    if not candidate_files:
        return report, None

    current_sources, current_analyses, base_analyses = _analyze_changed_files(
        repo_root, candidate_files, scope.base_ref, config, git_root
    )
    for name in scope.untracked.intersection(current_sources):
        scope.added_lines[name] = set(range(1, len(current_sources[name].splitlines()) + 1))
    ctx = _CheckContext(
        repo_root=repo_root,
        candidate_files=candidate_files,
        current_sources=current_sources,
        current_analyses=current_analyses,
        base_analyses=base_analyses,
        scope=scope,
        config=config,
    )
    _run_per_file_checks(ctx, report.violations)
    _run_cross_file_checks(ctx, report.violations, mode)
    apply_policy(ctx, report)
    report.violations.sort(key=lambda v: (0 if v.severity == "error" else 1, v.file, v.line))
    return report, ctx


def _resolve_check_scope(
    repo_root: Path,
    base_ref: str | None,
    staged: bool,
    explicit_files: list[str] | None,
) -> DiffScope:
    if not explicit_files:
        return collect_diff_scope(repo_root, base_ref=base_ref, staged=staged)
    resolved: list[str] = []
    for raw in explicit_files:
        path = Path(raw)
        rel = path.resolve().relative_to(repo_root.resolve()).as_posix() if path.is_absolute() else path.as_posix()
        resolved.append(rel)
    return DiffScope(base_ref=base_ref or "HEAD", changed_files=resolved, added_lines={})


def _filter_supported_files(
    repo_root: Path, files: list[str], config: GuardConfig
) -> list[str]:
    result: list[str] = []
    for rel_path in files:
        if detect_language(rel_path) is None:
            continue
        if is_excluded(rel_path, config):
            continue
        if (repo_root / rel_path).is_file() and not (repo_root / rel_path).is_symlink():
            result.append(rel_path)
    return result


def _analyze_changed_files(
    repo_root: Path,
    candidate_files: list[str],
    base_ref: str,
    config: GuardConfig,
    git_root: Path,
) -> tuple[dict[str, str], dict[str, FileAnalysis], dict[str, FileAnalysis | None]]:
    current_sources: dict[str, str] = {}
    current_analyses: dict[str, FileAnalysis] = {}
    base_analyses: dict[str, FileAnalysis | None] = {}
    for rel_path in candidate_files:
        source = (repo_root / rel_path).read_text(encoding="utf-8", errors="ignore")
        current_sources[rel_path] = source
        curr = analyze_source(rel_path, source, config)
        if curr is None:
            continue
        current_analyses[rel_path] = curr
        base_src = read_base_file(git_root, base_ref, rel_path)
        base_analyses[rel_path] = (
            analyze_source(rel_path, base_src, config) if base_src is not None else None
        )
    return current_sources, current_analyses, base_analyses


def _run_per_file_checks(ctx: _CheckContext, out: list[Violation]) -> None:
    for rel_path, curr in ctx.current_analyses.items():
        added = ctx.scope.added_lines.get(rel_path) if ctx.scope.added_lines else None
        policy = effective(ctx.config, curr.language)
        out.extend(evaluate_file_change(curr, ctx.base_analyses.get(rel_path), added, policy))
        source = ctx.current_sources[rel_path]
        out.extend(check_escape_hatches(rel_path, curr.language, source, added))
        out.extend(check_secrets(rel_path, source, added))


def _run_cross_file_checks(ctx: _CheckContext, out: list[Violation], mode: str) -> None:
    if ctx.scope.added_lines:
        out.extend(
            check_incremental_duplicates(ctx.current_sources, ctx.scope.added_lines, ctx.config)
        )
        out.extend(check_diff_size(ctx.scope.added_lines, ctx.candidate_files, ctx.config))

    if mode == "fast":
        return
    if mode == "full":
        neighborhood = set(_walk_supported_files(ctx.repo_root, ctx.repo_root, ctx.config))
    else:
        neighborhood = _collect_neighborhood_files(ctx.repo_root, ctx.candidate_files, ctx.config)
    all_analyses = _load_neighborhood_analyses(
        ctx.repo_root, neighborhood, ctx.current_analyses, ctx.config
    )
    out.extend(check_layer_boundaries(ctx.current_analyses, neighborhood, ctx.config))
    out.extend(
        _check_new_cycles(
            candidate_files=set(ctx.candidate_files),
            current_graph_analyses=all_analyses,
            base_analyses=ctx.base_analyses,
            neighborhood=neighborhood,
            config=ctx.config,
        )
    )


def _collect_neighborhood_files(
    repo_root: Path, candidate_files: list[str], config: GuardConfig
) -> set[str]:
    roots = {_infer_package_root(path) for path in candidate_files}
    languages = {detect_language(path) for path in candidate_files}
    if languages.intersection({"typescript", "javascript"}):
        languages.update({"typescript", "javascript"})
    collected: set[str] = set(candidate_files)
    for rel_root in roots:
        abs_root = repo_root / rel_root if rel_root else repo_root
        if not abs_root.is_dir():
            continue
        for rel_file in _walk_supported_files(repo_root, abs_root, config):
            if detect_language(rel_file) in languages:
                collected.add(rel_file)
    return collected


def _infer_package_root(rel_path: str) -> str:
    parts = Path(rel_path).parts
    if len(parts) <= 1:
        return ""
    if parts[0] == "assets" and len(parts) >= 4:
        return "/".join(parts[:4])
    if parts[0] == "frontend" and len(parts) >= 2:
        return "/".join(parts[:2])
    return parts[0]


def _walk_supported_files(
    repo_root: Path, start_dir: Path, config: GuardConfig
) -> list[str]:
    found: list[str] = []
    skip_dirs = {".git", "target", ".build", "DerivedData", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", "vendor"}
    for root, dirs, files in os.walk(start_dir):
        dirs[:] = [d for d in dirs if d not in skip_dirs]
        for fname in files:
            full = Path(root) / fname
            rel = full.relative_to(repo_root).as_posix()
            if full.is_symlink() or detect_language(rel) is None or is_excluded(rel, config):
                continue
            found.append(rel)
    return found


def _load_neighborhood_analyses(
    repo_root: Path,
    neighborhood: set[str],
    already_analyzed: dict[str, FileAnalysis],
    config: GuardConfig,
) -> dict[str, FileAnalysis]:
    merged = dict(already_analyzed)
    for rel_path in neighborhood:
        if rel_path in merged:
            continue
        full = repo_root / rel_path
        if not full.is_file():
            continue
        source = full.read_text(encoding="utf-8", errors="ignore")
        analysis = analyze_source(rel_path, source, config)
        if analysis is not None:
            merged[rel_path] = analysis
    return merged


def _check_new_cycles(
    *,
    candidate_files: set[str],
    current_graph_analyses: dict[str, FileAnalysis],
    base_analyses: dict[str, FileAnalysis | None],
    neighborhood: set[str],
    config: GuardConfig,
) -> list[Violation]:
    current_cycles = {
        cyc
        for cyc in find_import_cycles(current_graph_analyses, neighborhood, config)
        if any(member in candidate_files for member in cyc)
    }
    if not current_cycles:
        return []

    base_graph = dict(current_graph_analyses)
    for rel_path, base_fa in base_analyses.items():
        if base_fa is None:
            base_graph.pop(rel_path, None)
        else:
            base_graph[rel_path] = base_fa

    base_cycles = find_import_cycles(base_graph, set(base_graph.keys()), config)
    new_cycles = _filter_new_cycles(current_cycles, base_cycles, config.ratchet)
    return [_build_cycle_violation(cycle, candidate_files) for cycle in sorted(new_cycles)]


def _filter_new_cycles(
    current_cycles: set[tuple[str, ...]],
    base_cycles: set[tuple[str, ...]],
    ratchet: bool,
) -> set[tuple[str, ...]]:
    if not ratchet:
        return current_cycles
    return {
        cyc
        for cyc in current_cycles
        if not any(set(cyc) <= set(base_cyc) for base_cyc in base_cycles)
    }


def _build_cycle_violation(cycle: tuple[str, ...], candidate_files: set[str]) -> Violation:
    culprit = next((f for f in cycle if f in candidate_files), cycle[0])
    chain = " <-> ".join(cycle)
    return Violation(
        rule="circular-import",
        severity="error",
        file=culprit,
        line=1,
        message=f"本次改动引入了新的循环依赖：{chain}",
        suggestion="将公共类型或共享逻辑提取到独立的底层模块，打破环状导入。",
    )


def run_audit(
    repo_root: Path,
    target_path: str,
    config_path: Path | None = None,
    *, observe=None,
) -> tuple[list[FileAnalysis], set[tuple[str, ...]], GuardConfig]:
    """Scan a directory or file to produce a refactoring baseline heatmap."""
    config = load_config(repo_root, config_path)
    abs_target = (repo_root / target_path).resolve()
    if not abs_target.is_relative_to(repo_root.resolve()):
        raise ValueError(f"Audit target is outside the repository: {target_path}")
    if not abs_target.exists():
        raise ValueError(f"Audit target does not exist: {target_path}")
    if abs_target.is_file():
        rel = abs_target.relative_to(repo_root.resolve()).as_posix()
        files = [rel] if detect_language(rel) and not is_excluded(rel, config) else []
    elif abs_target.is_dir():
        files = _walk_supported_files(repo_root.resolve(), abs_target, config)
    else:
        raise ValueError(f"Unsupported audit target: {target_path}")
    if not files:
        raise ValueError(f"No supported files in scope: {target_path}. Check file types and exclusions.")

    analyses_map: dict[str, FileAnalysis] = {}
    for rel_path in sorted(files):
        source = (repo_root / rel_path).read_text(encoding="utf-8", errors="ignore")
        analysis = analyze_source(rel_path, source, config, observe=observe)
        if analysis is not None:
            analyses_map[rel_path] = analysis

    cycles = find_import_cycles(analyses_map, set(analyses_map.keys()), config)
    return list(analyses_map.values()), cycles, config


def detect_repo_languages(repo_root: Path) -> list[str]:
    """Detect which supported languages exist in repo_root."""
    found: set[str] = set()
    skip_dirs = {".git", "target", ".build", "DerivedData", "node_modules", "__pycache__", ".venv", "venv", "dist", "build"}
    for root, dirs, files in os.walk(repo_root):
        dirs[:] = [d for d in dirs if d not in skip_dirs]
        for fname in files:
            lang = EXT_TO_LANG.get(Path(fname).suffix.lower())
            if lang:
                found.add(lang)
            if len(found) == len(set(EXT_TO_LANG.values())):
                return sorted(found)
    return sorted(found)
