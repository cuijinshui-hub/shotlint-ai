"""ShotLint-AI: lint AI video-generation prompts before you generate."""

from .core import RULES, Config, Issue, Report, Segment, lint, parse_json, parse_text

__version__ = "0.1.0"
__all__ = [
    "RULES", "Config", "Issue", "Report", "Segment",
    "lint", "parse_json", "parse_text", "__version__",
]
