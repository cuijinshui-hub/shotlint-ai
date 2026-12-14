"""Command line interface: `shotlint check <file>` / `shotlint rules`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .core import RULES, Config, Report, lint

_ICON = {"error": "✗", "warning": "!", "info": "·"}


def render_text(report: Report, lang: str) -> str:
    lines = [
        f"ShotLint-AI  score={report.score}/100  grade={report.grade}  "
        f"errors={report.counts['error']} warnings={report.counts['warning']} "
        f"info={report.counts['info']}"
    ]
    if report.segments:
        lines.append(
            ("分段：" if lang == "zh" else "Segments: ")
            + ", ".join(
                f"#{s.index} {s.start:g}-{s.end:g}s"
                if s.start is not None and s.end is not None
                else f"#{s.index} ?"
                for s in report.segments
            )
        )
    if not report.issues:
        lines.append("✓ " + ("没有发现问题，可以生成。" if lang == "zh"
                              else "No issues found. Ready to generate."))
    for issue in report.issues:
        where = f" [#{issue.segment}]" if issue.segment else ""
        lines.append(f"{_ICON[issue.severity]} {issue.code}{where} {issue.message(lang)}")
        if issue.suggestion(lang):
            lines.append(f"    → {issue.suggestion(lang)}")
    return "\n".join(lines)


def render_markdown(report: Report, lang: str) -> str:
    title = "ShotLint-AI 核验报告" if lang == "zh" else "ShotLint-AI report"
    lines = [f"# {title}", "",
             f"**{report.score}/100 ({report.grade})** — "
             f"errors {report.counts['error']} · warnings {report.counts['warning']} "
             f"· info {report.counts['info']}", ""]
    if not report.issues:
        lines.append("✓ " + ("没有发现问题，可以生成。" if lang == "zh"
                              else "No issues found. Ready to generate."))
    for issue in report.issues:
        where = f" (#{issue.segment})" if issue.segment else ""
        lines.append(f"- **{issue.code}** `{issue.severity}`{where} {issue.message(lang)}")
        if issue.suggestion(lang):
            lines.append(f"  - → {issue.suggestion(lang)}")
    return "\n".join(lines) + "\n"


def _load_config(path: str | None) -> Config:
    if path:
        return Config.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
    default = Path("shotlint.json")
    if default.exists():
        return Config.from_dict(json.loads(default.read_text(encoding="utf-8")))
    return Config()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="shotlint",
        description="Lint AI video-generation prompts before you spend a generation.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("check", help="check a prompt / storyboard file (or - for stdin)")
    check.add_argument("file")
    check.add_argument("--format", choices=("text", "json", "markdown"), default="text")
    check.add_argument("--lang", choices=("zh", "en"), default="zh")
    check.add_argument("--config", help="path to shotlint.json config")
    check.add_argument("--strict", action="store_true",
                       help="exit 1 on warnings too, not only errors")
    check.add_argument("--min-score", type=int, default=None,
                       help="exit 1 if the score is below this value")

    rules = sub.add_parser("rules", help="list all rule codes")
    rules.add_argument("--lang", choices=("zh", "en"), default="zh")

    args = parser.parse_args(argv)

    if args.command == "rules":
        for code, (zh, en) in RULES.items():
            print(f"{code}  {zh if args.lang == 'zh' else en}")
        return 0

    text = sys.stdin.read() if args.file == "-" else Path(args.file).read_text(encoding="utf-8")
    report = lint(text, _load_config(args.config))
    if args.format == "json":
        print(json.dumps(report.to_dict(args.lang), ensure_ascii=False, indent=2))
    elif args.format == "markdown":
        print(render_markdown(report, args.lang), end="")
    else:
        print(render_text(report, args.lang))

    if report.counts["error"]:
        return 1
    if args.strict and report.counts["warning"]:
        return 1
    if args.min_score is not None and report.score < args.min_score:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
