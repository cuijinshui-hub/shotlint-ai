# Contributing

Thanks for helping make AI video prompts fail on paper instead of in the
generator.

## The one rule for new rules

Every lint rule must come from a **real failed generation**. When you propose
a rule, include:

1. The prompt/storyboard text that failed (redact anything private).
2. What the model produced and why it was wrong.
3. The smallest text pattern that would have caught it beforehand.

Rules invented in the abstract tend to false-positive on real prompts;
rules mined from failures do not.

## Development

```bash
git clone https://github.com/cuijinshui-hub/shotlint-ai.git
cd shotlint-ai
python -m unittest discover -s tests -v   # no dependencies to install
PYTHONPATH=src python -m shotlint_ai check examples/bad-storyboard.md
```

- Zero runtime dependencies is a feature. Please keep it that way.
- Chinese and English prompts are both first-class; new vocabulary should
  cover both where practical.
- Every rule change needs a test, including a negation case where relevant
  (e.g. 无水印 must not trigger the watermark rule).

## Pull requests

- One rule or fix per PR, with tests.
- Update `docs/rules.md` and `CHANGELOG.md` in the same PR.
