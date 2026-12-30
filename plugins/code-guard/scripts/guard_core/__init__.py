"""Core package for the cross-language incremental code-guard engine."""

from .models import FileAnalysis, FunctionMetric, GuardReport, Violation

__version__ = "0.5.0"

__all__ = ["FileAnalysis", "FunctionMetric", "GuardReport", "Violation"]
