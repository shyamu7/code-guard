"""Configuration schema and zero-dependency loader for .code-guard.yml."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .policy import validate

DEFAULT_EXCLUDE_GLOBS: tuple[str, ...] = (
    "**/node_modules/**",
    "**/dist/**",
    "**/build/**",
    "**/__pycache__/**",
    "**/.venv/**",
    "**/venv/**",
    "**/vendor/**",
    "**/generated/**",
    "**/*.min.js",
    "**/*.generated.*",
    "**/*.g.swift",
    "**/Generated/**",
    "**/target/**",
    "**/.build/**",
    "**/DerivedData/**",
    "**/*.d.ts",
    "**/package-lock.json",
    "**/yarn.lock",
    "**/pnpm-lock.yaml",
)

DEFAULT_TEST_GLOBS: tuple[str, ...] = (
    "tests/**",
    "**/tests/**",
    "**/test/**",
    "**/__tests__/**",
    "**/*_test.py",
    "**/test_*.py",
    "**/*.test.ts",
    "**/*.test.tsx",
    "**/*.spec.ts",
    "**/*.spec.tsx",
    "**/*Test.java",
    "**/*Tests/**",
    "**/*Tests.swift",
    "**/*.test.js",
    "**/*.test.mjs",
    "**/*.spec.mjs",
    "**/*_test.rs",
    "**/*.spec.js",
    "**/*.test.jsx",
    "**/*.spec.jsx",
)

DEFAULT_JAVA_ILLEGAL_IMPORTS: tuple[str, ...] = (
    "com.alibaba.fastjson",
    "sun.misc.BASE64Encoder",
    "sun.misc.BASE64Decoder",
    "com.mysql.jdbc.StringUtils",
    "org.codehaus.jackson",
    "org.apache.commons.lang.",
)


@dataclass(frozen=True)
class Thresholds:
    """Numeric redline and yellow-line thresholds."""

    cyclomatic_max: int = 15
    cognitive_warn: int = 15
    cognitive_max: int = 25
    nesting_max: int = 4
    func_ncss_max: int = 80
    params_max: int = 6
    bool_ops_max: int = 4
    file_lines_warn: int = 800
    file_lines_max: int = 1500
    duplicate_warn_lines: int = 20
    duplicate_error_lines: int = 30
    diff_lines_warn: int = 500


@dataclass(frozen=True)
class LayerRule:
    """Directional import restriction between architectural layers."""

    name: str
    from_glob: str
    to_glob: str
    reason: str


@dataclass(frozen=True)
class GuardConfig:
    """Complete resolved configuration for a repository."""

    thresholds: Thresholds = field(default_factory=Thresholds)
    preset: str = "default"
    rules: dict[str, str] = field(default_factory=dict)
    languages: dict[str, dict] = field(default_factory=dict)
    ratchet: bool = True
    check_tests: bool = False
    exclude_globs: tuple[str, ...] = DEFAULT_EXCLUDE_GLOBS
    test_globs: tuple[str, ...] = DEFAULT_TEST_GLOBS
    allow_debug_globs: tuple[str, ...] = ("**/cli/**", "**/scripts/**")
    java_illegal_imports: tuple[str, ...] = DEFAULT_JAVA_ILLEGAL_IMPORTS
    deny_imports: tuple[LayerRule, ...] = ()
    ts_aliases: dict[str, str] = field(default_factory=dict)


def load_config(repo_root: Path, explicit_path: Path | None = None) -> GuardConfig:
    """Load .code-guard.yml/.yaml/.json from repo_root or return defaults."""
    config_file = _resolve_config_file(repo_root, explicit_path)
    if config_file is None:
        return GuardConfig()
    raw = _parse_config_file(config_file)
    return _build_config(raw)


def _resolve_config_file(repo_root: Path, explicit_path: Path | None) -> Path | None:
    if explicit_path is not None:
        if not explicit_path.is_file():
            raise ValueError(f"配置不存在 {explicit_path}")
        return explicit_path
    files = [repo_root / name for name in (".code-guard.yml", ".code-guard.yaml", ".code-guard.json")
             if (repo_root / name).exists()]
    if len(files) > 1:
        raise ValueError("检测到多个 Code Guard 配置文件，请明确指定一个")
    return files[0] if files else None


def _unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"重复配置项 {key}")
        result[key] = value
    return result


def _parse_config_file(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json" or text.lstrip().startswith("{"):
        return json.loads(text, object_pairs_hook=_unique)
    return _parse_simple_yaml(text)


def _build_config(raw: dict[str, Any]) -> GuardConfig:
    thresholds = validate(raw, GuardConfig())
    preset = raw.get("preset", "default")
    extra_excludes = _as_str_tuple(raw.get("exclude_globs"))
    merged_excludes = tuple(dict.fromkeys(DEFAULT_EXCLUDE_GLOBS + extra_excludes))
    test_globs = _as_str_tuple(raw.get("test_globs")) or DEFAULT_TEST_GLOBS
    allow_debug = _as_str_tuple(raw.get("allow_debug_globs")) or ("**/cli/**", "**/scripts/**")
    java_illegal = _as_str_tuple(raw.get("java_illegal_imports")) or DEFAULT_JAVA_ILLEGAL_IMPORTS
    deny_imports = _parse_layer_rules(raw.get("deny_imports"))
    aliases_raw = raw.get("ts_aliases", {})
    ts_aliases = (
        {str(k): str(v) for k, v in aliases_raw.items()}
        if isinstance(aliases_raw, dict)
        else {}
    )
    return GuardConfig(
        thresholds=thresholds,
        preset=preset,
        rules=raw.get("rules", {}),
        languages=raw.get("languages", {}),
        ratchet=raw.get("ratchet", True),
        check_tests=raw.get("check_tests", False),
        exclude_globs=merged_excludes,
        test_globs=test_globs,
        allow_debug_globs=allow_debug,
        java_illegal_imports=java_illegal,
        deny_imports=deny_imports,
        ts_aliases=ts_aliases,
    )


def _parse_layer_rules(value: Any) -> tuple[LayerRule, ...]:
    if not isinstance(value, list):
        return ()
    rules: list[LayerRule] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        from_glob = str(item.get("from", "")).strip()
        to_glob = str(item.get("to", "")).strip()
        if not from_glob or not to_glob:
            continue
        rules.append(
            LayerRule(
                name=str(item.get("name", f"{from_glob}->{to_glob}")),
                from_glob=from_glob,
                to_glob=to_glob,
                reason=str(item.get("reason", "违反架构分层单向依赖约束")),
            )
        )
    return tuple(rules)


def _as_str_tuple(value: Any) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    return tuple(str(item).strip() for item in value if str(item).strip())


def _parse_simple_yaml(text: str) -> dict[str, Any]:
    """Minimal indentation-based YAML subset parser used when PyYAML is absent."""
    tokens = _tokenize_yaml_lines(text)
    parsed, end = _parse_yaml_block(tokens, 0, 0)
    if end != len(tokens) or not isinstance(parsed, dict):
        raise ValueError("配置必须是正确缩进的映射")
    return parsed


def _tokenize_yaml_lines(text: str) -> list[tuple[int, str]]:
    result: list[tuple[int, str]] = []
    for raw_line in text.splitlines():
        if "\t" in raw_line[:len(raw_line) - len(raw_line.lstrip())]:
            raise ValueError("YAML 缩进请使用空格")
        cleaned = _strip_yaml_comment(raw_line)
        if not cleaned.strip():
            continue
        indent = len(cleaned) - len(cleaned.lstrip(" "))
        result.append((indent, cleaned.strip()))
    return result


def _strip_yaml_comment(line: str) -> str:
    in_quote: str | None = None
    for idx, ch in enumerate(line):
        if ch in ("'", '"') and (idx == 0 or line[idx - 1] != "\\"):
            in_quote = None if in_quote == ch else (in_quote or ch)
        elif ch == "#" and in_quote is None:
            return line[:idx]
    if in_quote:
        raise ValueError("YAML 配置引号未闭合")
    return line


def _parse_yaml_block(
    tokens: list[tuple[int, str]], index: int, min_indent: int
) -> tuple[Any, int]:
    if index >= len(tokens):
        return {}, index
    if tokens[index][1].startswith("- "):
        return _parse_yaml_list(tokens, index, tokens[index][0])
    return _parse_yaml_dict(tokens, index, max(min_indent, tokens[index][0]))


def _mapping_pair(content, indent, base_indent, mapping):
    key, sep, rest = content.partition(":")
    if not sep or not key.strip() or indent != base_indent:
        raise ValueError("配置键或缩进不正确")
    key = key.strip()
    if _is_quoted(key):
        key = key[1:-1]
    if key in mapping:
        raise ValueError(f"重复配置项 {key}")
    return key, rest.strip()


def _parse_yaml_dict(
    tokens: list[tuple[int, str]], index: int, base_indent: int
) -> tuple[dict[str, Any], int]:
    mapping: dict[str, Any] = {}
    while index < len(tokens):
        indent, content = tokens[index]
        if indent < base_indent or content.startswith("- "):
            break
        key, rest = _mapping_pair(content, indent, base_indent, mapping)
        index += 1
        if rest:
            mapping[key] = _parse_yaml_scalar(rest)
        elif index < len(tokens) and tokens[index][0] > indent:
            nested, index = _parse_yaml_block(tokens, index, tokens[index][0])
            mapping[key] = nested
        else:
            mapping[key] = None
    return mapping, index


def _parse_yaml_list(
    tokens: list[tuple[int, str]], index: int, base_indent: int
) -> tuple[list[Any], int]:
    items: list[Any] = []
    while index < len(tokens):
        indent, content = tokens[index]
        if indent < base_indent or not content.startswith("- "):
            break
        if indent != base_indent:
            raise ValueError("列表缩进不正确")
        item_text = content[2:].strip()
        index += 1
        if ":" in item_text and not _is_quoted(item_text):
            item_dict, index = _parse_inline_list_dict(tokens, index, indent, item_text)
            items.append(item_dict)
        else:
            items.append(_parse_yaml_scalar(item_text))
    return items, index


def _parse_inline_list_dict(
    tokens: list[tuple[int, str]], index: int, list_indent: int, first_pair: str
) -> tuple[dict[str, Any], int]:
    entry: dict[str, Any] = {}
    key, _, val = first_pair.partition(":")
    entry[key.strip()] = _parse_yaml_scalar(val.strip())
    if index < len(tokens) and tokens[index][0] > list_indent:
        extra, index = _parse_yaml_dict(tokens, index, tokens[index][0])
        entry = _unique([*entry.items(), *extra.items()])
    return entry, index


def _is_quoted(text: str) -> bool:
    return len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"')


def _parse_yaml_scalar(raw: str) -> Any:
    if _is_quoted(raw):
        return raw[1:-1]
    lowered = raw.lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    if lowered in ("null", "~"):
        return None
    if raw.startswith(("[", "{")):
        return json.loads(raw, object_pairs_hook=_unique)
    try:
        return int(raw)
    except ValueError:
        return raw
