"""Cross-language incremental code quality & architecture guardrail CLI."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

from . import __version__, turn
from .analyzer_tree import MissingGrammar
from .doctor import diagnose, manage_hook


def build_parser() -> argparse.ArgumentParser:
    """Construct top-level CLI parser with check, audit, and init subcommands."""
    parser = argparse.ArgumentParser(
        prog="code-guard",
        description="Incremental code quality & architecture guardrail (Python / TypeScript / Java / Rust / Swift / JavaScript).",
    )
    parser.add_argument("--version", action="version", version="Code Guard " + __version__)
    sub = parser.add_subparsers(dest="command", required=True)

    event = sub.add_parser("turn", help="Process a host event from stdin (JSON)")
    event.add_argument("--host", required=True, choices=turn.HOSTS)
    event.add_argument("--native", action="store_true", help="Use native Codex or Claude Code hook JSON")

    p_check = sub.add_parser("check", help="Run incremental check on git diff or specific files.")
    p_check.add_argument("--repo", default=".", help="Repository root path (default: .)")
    p_check.add_argument("--explain", metavar="RULE", help="Explain one rule without scanning files")
    p_check.add_argument("--mode", choices=("fast", "standard", "full"), default="standard")
    p_check.add_argument("--base", default=None, help="Git base ref for diff & ratchet")
    p_check.add_argument("--staged", action="store_true", help="Check only staged git changes")
    p_check.add_argument("--files", nargs="*", default=None, help="Explicit file paths to check")
    p_check.add_argument("--config", default=None, help="Explicit path to .code-guard.yml")
    p_check.add_argument("--format", choices=("text", "json"), default="text")

    p_audit = sub.add_parser("audit", help="Generate refactoring baseline heatmap for a directory.")
    p_audit.add_argument("target", help="Relative directory or file path to audit")
    p_audit.add_argument("--repo", default=".", help="Repository root path (default: .)")
    p_audit.add_argument("--config", default=None, help="Explicit path to .code-guard.yml")
    p_audit.add_argument("--top", type=int, default=15, help="Top N files/functions to display")
    p_audit.add_argument("--format", choices=("text", "json"), default="text")

    baseline = sub.add_parser("baseline", help="Capture complete refactoring metrics")
    baseline.add_argument("target", nargs="?", default=".")
    baseline.add_argument("--output", help="New JSON path, defaults to a private temporary file")
    compare = sub.add_parser("compare", help="Compare the current tree to a saved baseline or Git commit")
    origin = compare.add_mutually_exclusive_group(required=True)
    origin.add_argument("snapshot", nargs="?")
    origin.add_argument("--base", help="Git commit, branch or tag")
    compare.add_argument("--target", help="Repository-relative scope for --base")
    for command in (baseline, compare):
        command.add_argument("--repo", default=".")
        command.add_argument("--config")
        command.add_argument("--format", choices=("text", "json"), default="text")

    p_init = sub.add_parser("init", help="Bootstrap .code-guard.yml in a repository.")
    p_init.add_argument("--repo", default=".", help="Repository root path (default: .)")
    p_init.add_argument("--force", action="store_true", help="Overwrite existing .code-guard.yml")
    doctor = sub.add_parser("doctor", help="Diagnose parsers, project config and hooks")
    doctor.add_argument("--host", choices=turn.HOSTS, help="Show host turn storage and delivery limits")
    doctor.add_argument("--repo", default=".")
    doctor.add_argument("--format", choices=("text", "json"), default="text")
    for action, help_text in (
        ("install-hook", "Install pre-commit without overwriting an existing hook"),
        ("update-hook", "Refresh a managed pre-commit with this runtime"),
        ("uninstall-hook", "Remove only a managed pre-commit"),
    ):
        hook = sub.add_parser(action, help=help_text)
        hook.add_argument("--repo", default=".")
        hook.set_defaults(hook_action=action)
    return parser


def _cmd_check(args: argparse.Namespace) -> int:
    from .config import load_config
    from .policy import explain
    from .reporter import format_check_report
    from .runner import run_check

    repo_root = Path(args.repo).resolve()
    config_path = Path(args.config).resolve() if args.config else None
    if args.explain:
        if args.staged or args.files or args.base:
            raise ValueError("--explain 不与差异检查选项混用")
        info = explain(load_config(repo_root, config_path), args.explain)
        print(json.dumps(info, ensure_ascii=False, indent=2))
        return 0
    report = run_check(
        repo_root,
        base_ref=args.base,
        staged=args.staged,
        mode=args.mode,
        explicit_files=args.files,
        config_path=config_path,
    )
    print(format_check_report(report, fmt=args.format))
    return 0 if report.passed else 1


def _cmd_audit(args: argparse.Namespace) -> int:
    from .reporter import format_audit_report
    from .runner import run_audit

    repo_root = Path(args.repo).resolve()
    config_path = Path(args.config).resolve() if args.config else None
    analyses, cycles, config = run_audit(repo_root, args.target, config_path=config_path)
    print(
        format_audit_report(
            args.target,
            analyses,
            cycles,
            config,
            top_n=args.top,
            fmt=args.format,
        )
    )
    return 0


def _cmd_init(args: argparse.Namespace) -> int:
    from .runner import detect_repo_languages

    repo_root = Path(args.repo).resolve()
    target = repo_root / ".code-guard.yml"
    template = Path(__file__).resolve().parent / "templates" / "code-guard.yml"
    if target.exists() and not args.force:
        print(f"配置已存在，未覆盖：{target}（如需覆盖请加 --force）")
        return 0
    shutil.copyfile(template, target)
    langs = detect_repo_languages(repo_root)
    lang_text = ", ".join(langs) if langs else "未检测到受支持源码"
    print(f"✅ 已生成默认配置：{target}")
    print(f"检测到仓库语言：{lang_text}")
    print("提示：可按需编辑 .code-guard.yml 中的 deny_imports 分层规则与 exclude_globs。")
    return 0


def _run(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "turn":
        if args.native:
            if args.host not in {"claude-code", "codex"}:
                raise ValueError("Native input requires claude-code or codex")
            turn.run_hook(args.host)
        else:
            print(json.dumps(turn.handle(args.host, json.load(sys.stdin.buffer))))
        return 0
    if args.command in {"baseline", "compare"}:
        from . import refactor
        return refactor.run(args)
    if args.command == "doctor":
        return diagnose(Path(args.repo).resolve(), args.format, turn.host_info(args.host))
    if hasattr(args, "hook_action"):
        manage_hook(Path(args.repo).resolve(), args.hook_action)
        return 0
    if args.command == "check":
        return _cmd_check(args)
    if args.command == "audit":
        return _cmd_audit(args)
    if args.command == "init":
        return _cmd_init(args)
    return 2


def main(argv: list[str] | None = None) -> int:
    try:
        return _run(argv)
    except (MissingGrammar, OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(exc, file=sys.stderr)
        return 2
