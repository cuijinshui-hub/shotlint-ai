# ShotLint-AI

**Lint your AI video-generation prompt before you spend a generation.**
**生成之前，先核验脚本。**

AI video generation is slow and metered. Most failed generations are not the
model's fault — the defect was already in the text: segment timings that do
not add up, a "static camera" that also "shakes handheld", a prop that gets
thrown away before anyone picked it up, three segments with no continuity
lock so the face drifts. ShotLint-AI reads the prompt / storyboard first and
reports those defects with a score, in Chinese or English.

AI 视频生成又慢又按次计费。多数翻车不是模型的错，毛病在生成前就写在脚本里了：
分段秒数加不起来、「固定机位」又「手持晃动」、道具还没拿起就被扔掉、
三段之间没锁连续性导致脸漂移。ShotLint-AI 先读脚本，把这些问题查出来并打分。

## What it checks / 查什么

18 deterministic rules (`shotlint rules` for the full list), including:

- **Timing math** — declared duration vs segment sum, gaps, overlaps,
  segments longer than a model's single-generation limit (default 10s)
- **Contradictions** — one-take vs hard cut, locked outfit vs outfit change,
  no dialogue vs lip-sync, calm expression vs smiling throughout, …
- **Missing anchors** — subject/character lock, camera language,
  aspect/resolution/fps spec, audio plan, negative constraints
- **Continuity** — multi-segment prompts with no same-character/outfit lock
- **Action logic** — a prop discarded before it is introduced; too many
  actions packed into too few seconds
- **Reference-image risks** — screenshots, watermarks, a second person or a
  collage mentioned as the reference (negations like 无水印 are understood);
  and, with a reference attached, re-describing face/makeup/outfit in text,
  which makes text and image fight and swaps the face (SL018)
- **Vague adjectives** — 漂亮 / 电影感 / "cinematic" / "stunning" with no
  measurable anchor (seconds, percentages, angles)

Input can be plain text, Markdown, or a JSON storyboard. Output is text,
JSON, or Markdown, with CI-friendly exit codes.

## Install / 安装

```bash
pip install shotlint-ai        # once published to PyPI
# or from source:
git clone https://github.com/cuijinshui-hub/shotlint-ai.git
cd shotlint-ai && pip install -e .
```

Zero runtime dependencies. Python ≥ 3.10.

## Usage / 用法

```bash
shotlint check storyboard.md                 # 中文报告
shotlint check storyboard.md --lang en       # English report
shotlint check storyboard.json --format json
shotlint check storyboard.md --format markdown --strict --min-score 80
cat prompt.txt | shotlint check -
shotlint rules                               # list all 18 rules
```

A storyboard is just timed lines:

```text
总时长 10 秒，竖屏 9:16，720×1280，24fps。
主体：参考图女孩（脸交给图），同一人物全程不变。
声音：背景音乐后期贴回，无台词。禁止项：无水印、无多余人物。

0-3s：中景平视，镜头缓慢推近，她垂眼拨开额前碎发。
3-7s：近景固定机位，她抬眼看向左侧，眨眼一次后恢复平静。
7-10s：中近景拉远，她转身走出画面，延续上一段光线。
```

See [`examples/good-storyboard.md`](examples/good-storyboard.md) (scores
100/100) and [`examples/bad-storyboard.md`](examples/bad-storyboard.md)
(scores 0/100 — every defect above in two lines).

## Configuration / 配置

Drop a `shotlint.json` next to your prompts, or pass `--config`:

```json
{
  "max_segment_seconds": 10,
  "duration_tolerance": 0.5,
  "max_actions_per_second": 1.5,
  "disabled": ["SL006"]
}
```

## Use as a library / 作为库使用

```python
from shotlint_ai import lint

report = lint(open("storyboard.md", encoding="utf-8").read())
print(report.score, report.grade)
for issue in report.issues:
    print(issue.code, issue.severity, issue.message("zh"))
```

## Roadmap / 路线图

- [ ] Web playground (paste a prompt, get the report in the browser)
- [ ] More contradiction pairs and prop-lifecycle verbs, from real failures
- [ ] Per-model profiles (segment limits differ between generators)
- [ ] VS Code extension with inline diagnostics
- [ ] PyPI release

## Contributing / 参与

Bug reports with a real failing prompt are the most valuable contribution —
see [CONTRIBUTING.md](CONTRIBUTING.md). Every rule in this project came from
a generation that actually failed; new rules should too.

## License

[MIT](LICENSE)
