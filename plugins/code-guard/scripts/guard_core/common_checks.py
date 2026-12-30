"""Cross-language checks: escape hatches, secrets, duplicates, cycles, layers, diff size."""

from __future__ import annotations

import fnmatch
import io
import re
import tokenize
from dataclasses import dataclass
from pathlib import Path

from .brace_lexer import extract_comment_lines, tokenize_brace
from .config import GuardConfig, LayerRule
from .models import FileAnalysis, Violation


@dataclass(frozen=True)
class _DupContext:
    corpus_index: dict[tuple[str, ...], list[tuple[str, int, int]]]
    warn_len: int
    err_len: int
    seen_hits: set[tuple[str, int]]

ESCAPE_COMMENT_PATTERNS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    (
        "python",
        re.compile(r"#\s*noqa\b(?![\s:]+[A-Z][0-9A-Z,\s-]*#\s*\S)"),
        "裸 noqa 必须同时标明具体规则号和原因注释（如 noqa: C901 后附理由）",
    ),
    (
        "python",
        re.compile(r"#\s*type:\s*ignore\b(?!\[[\w-]+(?:\s*,\s*[\w-]+)*\]\s*#\s*\S)"),
        "裸 type: ignore 必须标明错误码和原因注释（如 type: ignore[arg-type] 后附理由）",
    ),
    (
        "typescript",
        re.compile(r"//\s*@(?:ts-ignore|ts-nocheck)\b(?![^\n]*:\s*\S)"),
        "禁止无理由的 @ts-ignore / @ts-nocheck（请修复类型，或用 @ts-expect-error: 原因）",
    ),
    (
        "typescript",
        re.compile(r"//\s*@ts-expect-error\s*$"),
        "@ts-expect-error 必须附带具体原因说明",
    ),
    (
        "typescript",
        re.compile(r"(?:(?://|/\*)|^\s*\*?)\s*eslint-disable(?:-next-line)?\s*(?:\*/)?$"),
        "禁止全局或无规则名的 eslint-disable，必须指定规则名并说明原因",
    ),
    (
        "java",
        re.compile(r"//\s*CHECKSTYLE:OFF\s*$"),
        "CHECKSTYLE:OFF 必须写明关闭原因，且用 CSOFF: 规则名 限定范围",
    ),
)

SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("AWS Access Key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("API Secret Key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("Private Key Header", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    (
        "Hardcoded Credential",
        re.compile(
            r"""(?i)\b(?:api_key|apikey|secret_key|access_token|auth_token|password|passwd)\b\s*[:=]\s*['"]([^'"]{12,})['"]"""
        ),
    ),
)

PLACEHOLDER_WORDS = frozenset(
    {"example", "dummy", "sample", "test", "placeholder", "changeme", "your_", "xxxx", "fake"}
)

DUPLICATE_IGNORE_LINE_RE = re.compile(r"^(?:import\b|from\b|package\b|export\b|[\{\}\[\]\(\),;]+)$")


def check_escape_hatches(
    rel_path: str,
    language: str,
    source: str,
    target_lines: set[int] | None = None,
) -> list[Violation]:
    """Flag unjustified lint/type suppression directives in actual comments/annotations."""
    violations: list[Violation] = []
    if language in {"rust", "swift", "javascript"}:
        return []
    comments_by_line = _extract_comments_by_line(rel_path, language, source)
    lang_patterns = [(pat, msg) for lang, pat, msg in ESCAPE_COMMENT_PATTERNS if lang == language]
    for line_no, comment_text in sorted(comments_by_line):
        if target_lines is not None and line_no not in target_lines:
            continue
        _match_escape_patterns(rel_path, line_no, comment_text, lang_patterns, violations)

    if language == "java":
        _check_java_suppress_all(rel_path, source, target_lines, violations)
    return violations


def _match_escape_patterns(
    rel_path: str,
    line_no: int,
    comment_text: str,
    patterns: list[tuple[re.Pattern[str], str]],
    out: list[Violation],
) -> None:
    for pattern, msg in patterns:
        if pattern.search(comment_text):
            out.append(
                Violation(
                    rule="unjustified-escape-hatch",
                    severity="error",
                    file=rel_path,
                    line=line_no,
                    message=msg,
                    suggestion="优先修复根因；确实需要豁免时，补齐具体规则编号和一句话理由。",
                )
            )


def _check_java_suppress_all(
    rel_path: str,
    source: str,
    target_lines: set[int] | None,
    out: list[Violation],
) -> None:
    tokens = [tok for tok in tokenize_brace(source, "java") if tok.kind != "COMMENT"]
    for idx, tok in enumerate(tokens):
        if not _is_suppress_warnings_at(tokens, idx):
            continue
        if target_lines is not None and tok.line not in target_lines:
            continue
        if _suppress_annotation_has_all(tokens, idx + 2, len(tokens)):
            out.append(
                Violation(
                    rule="unjustified-escape-hatch",
                    severity="error",
                    file=rel_path,
                    line=tok.line,
                    message='禁止使用 `@SuppressWarnings("all")` 一刀切屏蔽告警',
                    suggestion="仅抑制明确需要的具体告警项并写明理由。",
                )
            )


def _is_suppress_warnings_at(tokens: list[object], idx: int) -> bool:
    if idx + 2 >= len(tokens):
        return False
    t0, t1, t2 = tokens[idx], tokens[idx + 1], tokens[idx + 2]
    return (
        getattr(t0, "kind", "") == "OP"
        and getattr(t0, "text", "") == "@"
        and getattr(t1, "kind", "") == "IDENT"
        and getattr(t1, "text", "") == "SuppressWarnings"
        and getattr(t2, "kind", "") == "OP"
        and getattr(t2, "text", "") == "("
    )


def _suppress_annotation_has_all(tokens: list[object], open_paren: int, n: int) -> bool:
    depth = 0
    for cur in range(open_paren, n):
        tok = tokens[cur]
        kind = getattr(tok, "kind", "")
        text = getattr(tok, "text", "")
        if kind == "OP" and text == "(":
            depth += 1
        elif kind == "OP" and text == ")":
            depth -= 1
            if depth == 0:
                return False
        elif kind == "STRING" and text.strip('"\'').lower() == "all":
            return True
    return False


def _extract_comments_by_line(
    rel_path: str, language: str, source: str
) -> list[tuple[int, str]]:
    if language == "python":
        return list(_extract_python_comments(source).items())
    is_tsx = Path(rel_path).suffix.lower() in (".tsx", ".jsx")
    return extract_comment_lines(tokenize_brace(source, language, is_tsx=is_tsx))


def _extract_python_comments(source: str) -> dict[int, str]:
    comments: dict[int, str] = {}
    try:
        tokens = tokenize.generate_tokens(io.StringIO(source).readline)
        for tok in tokens:
            if tok.type == tokenize.COMMENT:
                comments[tok.start[0]] = tok.string
    except (tokenize.TokenError, IndentationError):
        return comments
    return comments


def check_secrets(
    rel_path: str,
    source: str,
    target_lines: set[int] | None = None,
) -> list[Violation]:
    """Scan added/modified lines for hardcoded secrets or private keys."""
    violations: list[Violation] = []
    for line_no, line in enumerate(source.splitlines(), start=1):
        if target_lines is not None and line_no not in target_lines:
            continue
        hit = _find_secret_in_line(rel_path, line_no, line)
        if hit is not None:
            violations.append(hit)
    return violations


def _find_secret_in_line(rel_path: str, line_no: int, line: str) -> Violation | None:
    for label, pattern in SECRET_PATTERNS:
        match = pattern.search(line)
        if match and not _looks_like_placeholder(match.group(0)):
            return Violation(
                rule="hardcoded-secret",
                severity="error",
                file=rel_path,
                line=line_no,
                message=f"疑似硬编码敏感信息（{label}）",
                suggestion="改由环境变量或密钥管理服务注入，切勿明文提交到代码库。",
            )
    return None


def _looks_like_placeholder(matched_text: str) -> bool:
    lowered = matched_text.lower()
    return any(word in lowered for word in PLACEHOLDER_WORDS)


def check_incremental_duplicates(
    file_sources: dict[str, str],
    added_lines_map: dict[str, set[int]],
    config: GuardConfig,
) -> list[Violation]:
    """Detect duplicated normalized blocks (warn/error) introduced by new lines."""
    warn_len = config.thresholds.duplicate_warn_lines
    err_len = config.thresholds.duplicate_error_lines
    if warn_len <= 0:
        return []

    ctx = _DupContext(
        corpus_index=_index_corpus_windows(file_sources, warn_len),
        warn_len=warn_len,
        err_len=err_len,
        seen_hits=set(),
    )
    violations: list[Violation] = []
    for rel_path, source in file_sources.items():
        added = added_lines_map.get(rel_path)
        if not added:
            continue
        _find_file_duplicates(rel_path, _normalize_lines(source), added, ctx, violations)
    return violations


def _normalize_lines(source: str) -> list[tuple[int, str]]:
    result: list[tuple[int, str]] = []
    for line_no, raw in enumerate(source.splitlines(), start=1):
        stripped = re.sub(r"\s+", " ", raw.strip())
        if not stripped or stripped.startswith(("#", "//", "/*", "*")):
            continue
        if DUPLICATE_IGNORE_LINE_RE.match(stripped):
            continue
        result.append((line_no, stripped))
    return result


def _index_corpus_windows(
    file_sources: dict[str, str], window: int
) -> dict[tuple[str, ...], list[tuple[str, int, int]]]:
    index: dict[tuple[str, ...], list[tuple[str, int, int]]] = {}
    for rel_path, source in file_sources.items():
        norm = _normalize_lines(source)
        for pos in range(0, max(0, len(norm) - window + 1)):
            sig = tuple(item[1] for item in norm[pos : pos + window])
            index.setdefault(sig, []).append((rel_path, pos, norm[pos][0]))
    return index


def _find_file_duplicates(
    rel_path: str,
    norm_lines: list[tuple[int, str]],
    added_lines: set[int],
    ctx: _DupContext,
    out: list[Violation],
) -> None:
    pos = 0
    while pos <= len(norm_lines) - ctx.warn_len:
        match = _find_window_match(rel_path, norm_lines, pos, added_lines, ctx)
        if match is None:
            pos += 1
            continue
        line_start = norm_lines[pos][0]
        if (rel_path, line_start) in ctx.seen_hits:
            pos += ctx.warn_len
            continue
        ctx.seen_hits.add((rel_path, line_start))
        dup_len = _extend_duplicate_length(
            norm_lines, pos, match, ctx.corpus_index, ctx.warn_len
        )
        out.append(_build_duplicate_violation(rel_path, line_start, dup_len, match, ctx))
        pos += dup_len


def _find_window_match(
    rel_path: str,
    norm_lines: list[tuple[int, str]],
    pos: int,
    added_lines: set[int],
    ctx: _DupContext,
) -> tuple[str, int, int] | None:
    window_slice = norm_lines[pos : pos + ctx.warn_len]
    if not any(line_no in added_lines for line_no, _ in window_slice):
        return None
    sig = tuple(text for _, text in window_slice)
    for entry in ctx.corpus_index.get(sig, []):
        if not (entry[0] == rel_path and abs(entry[1] - pos) < ctx.warn_len):
            return entry
    return None


def _build_duplicate_violation(
    rel_path: str,
    line_start: int,
    dup_len: int,
    peer: tuple[str, int, int],
    ctx: _DupContext,
) -> Violation:
    severity = "error" if dup_len >= ctx.err_len else "warning"
    peer_file, _, peer_line = peer
    return Violation(
        rule="duplicate-block",
        severity=severity,
        file=rel_path,
        line=line_start,
        message=(
            f"检测到约 {dup_len} 行高度重复代码（与 `{peer_file}:{peer_line}` 重复，"
            f"阈值：警告 {ctx.warn_len} 行 / 红线 {ctx.err_len} 行）"
        ),
        suggestion="将重复片段抽取为公共函数或配置表，避免复制粘贴式修改。",
    )


def _extend_duplicate_length(
    norm_lines: list[tuple[int, str]],
    start_pos: int,
    peer_entry: tuple[str, int, int],
    corpus_index: dict[tuple[str, ...], list[tuple[str, int, int]]],
    base_len: int,
) -> int:
    """Estimate extended match length using consecutive indexed windows."""
    peer_file, peer_pos, _ = peer_entry
    extra = 0
    while start_pos + base_len + extra < len(norm_lines):
        next_pos = start_pos + extra + 1
        sig = tuple(text for _, text in norm_lines[next_pos : next_pos + base_len])
        candidates = corpus_index.get(sig, [])
        if any(f == peer_file and p == peer_pos + extra + 1 for f, p, _ in candidates):
            extra += 1
        else:
            break
    return base_len + extra


def check_layer_boundaries(
    analyses: dict[str, FileAnalysis],
    all_repo_files: set[str],
    config: GuardConfig,
) -> list[Violation]:
    """Verify configured unidirectional layer import boundaries."""
    if not config.deny_imports:
        return []
    violations: list[Violation] = []
    for rel_path, analysis in analyses.items():
        matching_rules = [
            rule for rule in config.deny_imports if _matches_glob(rel_path, rule.from_glob)
        ]
        if not matching_rules:
            continue
        for imp in analysis.imports:
            resolved = resolve_import_to_file(
                rel_path, imp.target, analysis.language, all_repo_files, config
            )
            if not resolved:
                continue
            _apply_layer_rules(rel_path, resolved, imp.line, matching_rules, violations)
    return violations


def _apply_layer_rules(
    src_path: str,
    target_path: str,
    line: int,
    rules: list[LayerRule],
    out: list[Violation],
) -> None:
    for rule in rules:
        if _matches_glob(target_path, rule.to_glob):
            out.append(
                Violation(
                    rule=f"layer-boundary:{rule.name}",
                    severity="error",
                    file=src_path,
                    line=line,
                    message=f"违反分层依赖规则 `{rule.name}`：`{src_path}` 禁止导入 `{target_path}`（{rule.reason}）",
                    suggestion="通过接口/回调或提升公共类型到共享模块解耦，不要反向或跨层直接导入。",
                )
            )


def find_import_cycles(
    analyses: dict[str, FileAnalysis],
    all_repo_files: set[str],
    config: GuardConfig,
) -> set[tuple[str, ...]]:
    """Find canonical elementary import cycles across analyzed files."""
    graph: dict[str, set[str]] = {}
    for rel_path, analysis in analyses.items():
        neighbors: set[str] = set()
        for imp in analysis.imports:
            resolved = resolve_import_to_file(
                rel_path, imp.target, analysis.language, all_repo_files, config
            )
            if resolved and resolved != rel_path and resolved in analyses:
                neighbors.add(resolved)
        graph[rel_path] = neighbors
    return _tarjan_cycles(graph)


def _tarjan_cycles(graph: dict[str, set[str]]) -> set[tuple[str, ...]]:
    """Find strongly connected components with >= 2 nodes and canonicalize them."""
    index_counter = 0
    indices: dict[str, int] = {}
    lowlink: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    cycles: set[tuple[str, ...]] = set()

    def strongconnect(node: str) -> None:
        nonlocal index_counter
        indices[node] = index_counter
        lowlink[node] = index_counter
        index_counter += 1
        stack.append(node)
        on_stack.add(node)

        for nxt in sorted(graph.get(node, ())):
            if nxt not in indices:
                strongconnect(nxt)
                lowlink[node] = min(lowlink[node], lowlink[nxt])
            elif nxt in on_stack:
                lowlink[node] = min(lowlink[node], indices[nxt])

        if lowlink[node] == indices[node]:
            component: list[str] = []
            while True:
                member = stack.pop()
                on_stack.remove(member)
                component.append(member)
                if member == node:
                    break
            if len(component) >= 2:
                cycles.add(tuple(sorted(component)))

    for node in sorted(graph):
        if node not in indices:
            strongconnect(node)
    return cycles


def resolve_import_to_file(
    src_path: str,
    target: str,
    language: str,
    all_repo_files: set[str],
    config: GuardConfig,
) -> str | None:
    """Resolve an import target to a repository-relative file path when internal."""
    if language == "python":
        return _resolve_python_import(src_path, target, all_repo_files)
    if language == "rust":
        return _resolve_rust_import(src_path, target, all_repo_files)
    if language in {"typescript", "javascript"}:
        return _resolve_ts_import(src_path, target, all_repo_files, config.ts_aliases, language)
    if language == "java":
        return _resolve_java_import(target, all_repo_files)
    return None


def _resolve_rust_import(src_path, target, files):
    parts = target.split("::")
    src = Path(src_path)
    folder = src.parent
    if parts[0] == "crate":
        folder = next((p for p in src.parents if p.name == "src"), folder)
        parts.pop(0)
    elif parts[0] in {"self", "super"}:
        if src.stem not in {"lib", "main", "mod"}:
            folder /= src.stem
        if parts[0] == "self":
            parts.pop(0)
        while parts and parts[0] == "super":
            parts.pop(0)
            folder = folder.parent
    else:
        return None
    return _rust_module_file(folder, parts, files)


def _rust_module_file(folder, parts, files):
    while parts:
        stem = folder.joinpath(*parts).as_posix()
        for candidate in (stem + ".rs", stem + "/mod.rs"):
            if candidate in files:
                return candidate
        parts.pop()
    return None


def _resolve_python_import(
    src_path: str, target: str, all_repo_files: set[str]
) -> str | None:
    if not target:
        return None
    if target.startswith("."):
        dots = len(target) - len(target.lstrip("."))
        remainder = target[dots:]
        base_parts = Path(src_path).parts[:-dots]
        rel_parts = [*base_parts, *(remainder.split(".") if remainder else [])]
        allow_parent = "." in remainder
        return _match_python_with_parent("/".join(rel_parts), all_repo_files, allow_parent)

    dotted_path = target.replace(".", "/")
    allow_parent = "." in target
    direct = _match_python_with_parent(dotted_path, all_repo_files, allow_parent)
    if direct:
        return direct
    src_parents = Path(src_path).parts[:-1]
    for depth in range(len(src_parents), 0, -1):
        prefix = "/".join(src_parents[:depth])
        candidate = _match_python_with_parent(
            f"{prefix}/{dotted_path}", all_repo_files, allow_parent
        )
        if candidate:
            return candidate
    return None


def _match_python_with_parent(
    stem: str, all_repo_files: set[str], allow_parent: bool
) -> str | None:
    direct = _match_python_candidates(stem, all_repo_files)
    if direct:
        return direct
    if allow_parent and "/" in stem:
        return _match_python_candidates(stem.rsplit("/", 1)[0], all_repo_files)
    return None


def _match_python_candidates(stem: str, all_repo_files: set[str]) -> str | None:
    if not stem:
        return None
    for candidate in (f"{stem}.py", f"{stem}/__init__.py"):
        if candidate in all_repo_files:
            return candidate
    return None


def _resolve_ts_import(
    src_path: str,
    target: str,
    all_repo_files: set[str],
    aliases: dict[str, str],
    language: str = "typescript",
) -> str | None:
    resolved_stem: str | None = None
    if target.startswith("."):
        joined = (Path(src_path).parent / target).as_posix()
        resolved_stem = _normalize_posix(joined)
    else:
        for prefix, replacement in aliases.items():
            if target.startswith(prefix):
                resolved_stem = _normalize_posix(replacement + target[len(prefix) :])
                break
    if not resolved_stem:
        return None
    js = (".js", ".jsx", ".mjs", ".cjs")
    ts = (".ts", ".tsx")
    extensions = js + ts if language == "javascript" else ts + js
    suffixes = ("", *extensions, *("/index" + ext for ext in extensions))
    for suffix in suffixes:
        candidate = resolved_stem + suffix
        if candidate in all_repo_files:
            return candidate
    return None


def _resolve_java_import(target: str, all_repo_files: set[str]) -> str | None:
    if target.endswith(".*"):
        return None
    parts = target.split(".")
    for cut in range(len(parts), 1, -1):
        suffix = "/" + "/".join(parts[:cut]) + ".java"
        bare = suffix.lstrip("/")
        for path in all_repo_files:
            if path.endswith(suffix) or path == bare:
                return path
    return None


def _normalize_posix(path_str: str) -> str:
    parts: list[str] = []
    for part in path_str.split("/"):
        if not part or part == ".":
            continue
        if part == ".." and parts:
            parts.pop()
        else:
            parts.append(part)
    return "/".join(parts)


def check_diff_size(
    added_lines_map: dict[str, set[int]],
    checked_files: list[str],
    config: GuardConfig,
) -> list[Violation]:
    """Emit a yellow warning when a single change touches too many lines."""
    total_added = sum(len(added_lines_map.get(f, ())) for f in checked_files)
    limit = config.thresholds.diff_lines_warn
    if total_added <= limit:
        return []
    return [
        Violation(
            rule="diff-too-large",
            severity="warning",
            file="<diff>",
            line=1,
            message=f"本次改动有效新增/修改约 {total_added} 行（建议上限 {limit} 行）",
            suggestion="单次改动过大易导致 Review 走马观花和回归定位困难，建议按子任务拆分为多个小提交。",
        )
    ]


def _matches_glob(rel_path: str, pattern: str) -> bool:
    if fnmatch.fnmatch(rel_path, pattern):
        return True
    if pattern.startswith("**/") and fnmatch.fnmatch(rel_path, pattern[3:]):
        return True
    return False
