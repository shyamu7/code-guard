"""Core package for the cross-language incremental code-guard engine."""

from .models import FileAnalysis, FunctionMetric, GuardReport, Violation

__version__ = "0.9.1"

__all__ = ["FileAnalysis", "FunctionMetric", "GuardReport", "Violation"]
