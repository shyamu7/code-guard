"""Data models shared across analyzers, ratchet comparator, and reporters."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class FunctionMetric:
    """Measured structural metrics for a single function or method."""

    name: str
    qualname: str
    start_line: int
    end_line: int
    ncss: int
    cyclomatic: int
    cognitive: int
    max_nesting: int
    params: int
    max_bool_ops: int


@dataclass(frozen=True)
class ImportRecord:
    """An import statement extracted from a source file."""

    target: str
    line: int
    is_wildcard: bool = False


@dataclass(frozen=True)
class Violation:
    """Single actionable finding with human and AI-friendly fix guidance."""

    rule: str
    severity: str  # "error" | "warning"
    file: str
    line: int
    message: str
    suggestion: str
    symbol: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Serialize violation to a plain dictionary."""
        return {
            "rule": self.rule,
            "severity": self.severity,
            "file": self.file,
            "line": self.line,
            "symbol": self.symbol,
            "message": self.message,
            "suggestion": self.suggestion,
        }


@dataclass
class FileAnalysis:
    """Full static analysis result for a single source file."""

    path: str
    language: str
    total_lines: int
    ncss_lines: int
    functions: list[FunctionMetric] = field(default_factory=list)
    imports: list[ImportRecord] = field(default_factory=list)
    violations: list[Violation] = field(default_factory=list)
    package_name: str = ""
    parse_error: str = ""
    partial_parse: bool = False


@dataclass
class GuardReport:
    """Aggregated result of a code-guard check run."""

    mode: str
    base_ref: str
    checked_files: list[str] = field(default_factory=list)
    violations: list[Violation] = field(default_factory=list)
    stats: dict[str, Any] = field(default_factory=dict)

    @property
    def errors(self) -> list[Violation]:
        """Return blocking redline violations."""
        return [item for item in self.violations if item.severity == "error"]

    @property
    def warnings(self) -> list[Violation]:
        """Return advisory yellow-line violations."""
        return [item for item in self.violations if item.severity == "warning"]

    @property
    def passed(self) -> bool:
        """Return True when no blocking redline violation exists."""
        return len(self.errors) == 0
