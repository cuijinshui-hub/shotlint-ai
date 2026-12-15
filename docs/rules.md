# Rule reference / 规则参考

Severity: `error` −15 points, `warning` −6, `info` −2. Score starts at 100.
Disable any rule via `"disabled": ["SL006"]` in `shotlint.json`.

| Code | Severity | 中文 | English |
|------|----------|------|---------|
| SL001 | error | 分段时间总和与声明总时长不一致 | Segment timings do not add up to the declared duration |
| SL002 | error | 分段时间存在空缺或重叠 | Segment timings have a gap or overlap |
| SL003 | warning | 单段超过模型单次生成上限（默认 10s，可配置） | Segment exceeds the single-generation limit (default 10s) |
| SL004 | warning | 缺少主体/角色锚点 | Missing subject / character anchor |
| SL005 | warning | 缺少镜头语言 | Missing camera language |
| SL006 | info | 形容词没有可测量的锚点 | Adjectives without measurable anchors |
| SL007 | error | 指令自相矛盾（6 组已知矛盾对） | Contradictory instructions (6 known pairs) |
| SL008 | info | 缺少禁止项 | Missing negative constraints |
| SL009 | warning | 缺少画幅/分辨率/帧率规格 | Missing aspect / resolution / fps spec |
| SL010 | info | 缺少声音方案 | Missing audio plan |
| SL011 | warning | 单段动作密度过高 | Action density too high for the segment |
| SL012 | warning | 多段之间缺少连续性锁定 | No continuity lock between segments |
| SL013 | warning | 参考图存在污染风险（截图/水印/第二个人/拼图） | Reference-image contamination risk |
| SL014 | info | 表情全程单一 | Expression monotonous throughout |
| SL015 | error | 道具先扔后用，动作逻辑不成立 | Prop discarded before it is introduced |
| SL016 | warning | 没有可解析的分段 | No parseable segments |
| SL017 | error | 分段结束时间早于开始时间 | Segment ends before it starts |
| SL018 | warning | 有参考图/首帧却在文字里重描五官/妆容/发型/服装/饰品（≥3 类），文字与图片打架易换脸 | Reference attached but ≥3 appearance categories re-described in text; text-image conflict swaps the face |

## Segment syntaxes understood / 支持的分段写法

```text
0-3s：中景，她走近镜头
0:03-0:07 近景，她抬眼
第1段（4秒）：走近
第2段（6秒）：停下
```

JSON storyboards: `{"duration": 10, "prompt": "...", "segments":
[{"start": 0, "end": 4, "text": "..."}]}` — see `examples/storyboard.json`.
