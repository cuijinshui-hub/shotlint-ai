# Changelog

## 0.1.0 — 2026-12-15

First public release.

- 17 deterministic rules (SL001–SL017) covering timing math, contradictory
  instructions, missing subject/camera/spec/audio anchors, continuity locks,
  prop action logic, reference-image contamination, action density, and
  vague adjectives — for Chinese and English prompts.
- Parses plain text, Markdown, and JSON storyboards
  (`0-3s:`, `0:00-0:03`, `第1段（4秒）` segment styles).
- CLI: `shotlint check` (text/JSON/Markdown output, `--strict`,
  `--min-score` CI gates, stdin) and `shotlint rules`.
- `shotlint.json` configuration: segment limit, duration tolerance,
  action-density threshold, disabled rules.
- Zero runtime dependencies, Python ≥ 3.10, 24 unit tests.
