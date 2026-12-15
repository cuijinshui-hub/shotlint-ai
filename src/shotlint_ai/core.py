"""Core linting engine for AI video-generation prompts / storyboards.

ShotLint-AI checks a prompt *before* it is sent to a video model.  Video
generation is expensive and slow to iterate on, and most failed generations
trace back to defects that are visible in the text itself: segment timings
that do not add up, contradictory camera instructions, vague adjectives with
no measurable anchor, missing continuity locks between segments, or an
action sequence that cannot physically happen in the stated order.

The engine is deliberately dependency-free and deterministic: the same input
always produces the same report, so it can run in CI next to a prompt library.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Iterable, Optional

SEVERITIES = ("error", "warning", "info")
_PENALTY = {"error": 15, "warning": 6, "info": 2}


@dataclass
class Segment:
    index: int
    start: Optional[float]
    end: Optional[float]
    text: str

    @property
    def duration(self) -> Optional[float]:
        if self.start is None or self.end is None:
            return None
        return round(self.end - self.start, 3)


@dataclass
class Issue:
    code: str
    severity: str
    message_zh: str
    message_en: str
    suggestion_zh: str = ""
    suggestion_en: str = ""
    segment: Optional[int] = None

    def message(self, lang: str) -> str:
        return self.message_zh if lang == "zh" else self.message_en

    def suggestion(self, lang: str) -> str:
        return self.suggestion_zh if lang == "zh" else self.suggestion_en


@dataclass
class Report:
    score: int
    grade: str
    declared_duration: Optional[float]
    segments: list[Segment]
    issues: list[Issue] = field(default_factory=list)

    @property
    def counts(self) -> dict[str, int]:
        out = {s: 0 for s in SEVERITIES}
        for issue in self.issues:
            out[issue.severity] += 1
        return out

    def to_dict(self, lang: str = "zh") -> dict[str, Any]:
        return {
            "score": self.score,
            "grade": self.grade,
            "declared_duration": self.declared_duration,
            "counts": self.counts,
            "segments": [asdict(s) | {"duration": s.duration} for s in self.segments],
            "issues": [
                {
                    "code": i.code,
                    "severity": i.severity,
                    "segment": i.segment,
                    "message": i.message(lang),
                    "suggestion": i.suggestion(lang),
                }
                for i in self.issues
            ],
        }


# --------------------------------------------------------------------------
# Parsing
# --------------------------------------------------------------------------

_TIME_RANGE = re.compile(
    r"(?P<s1>\d+(?:\.\d+)?)\s*(?:s|秒|sec)?\s*[-–—~～至到]\s*"
    r"(?P<s2>\d+(?:\.\d+)?)\s*(?:s|秒|sec)",
    re.IGNORECASE,
)
_CLOCK_RANGE = re.compile(
    r"(?P<m1>\d+):(?P<ss1>\d{1,2}(?:\.\d+)?)\s*[-–—~～至到]\s*"
    r"(?P<m2>\d+):(?P<ss2>\d{1,2}(?:\.\d+)?)"
)
_DECLARED = re.compile(
    r"(?:总时长|总长|时长|duration|length|runtime)\D{0,8}?"
    r"(?P<v>\d+(?:\.\d+)?)\s*(?:s|秒|sec)",
    re.IGNORECASE,
)
_SEGMENT_LEN = re.compile(r"[（(]\s*(?P<v>\d+(?:\.\d+)?)\s*(?:s|秒|sec)\s*[)）]")


def _clock(minutes: str, seconds: str) -> float:
    return int(minutes) * 60 + float(seconds)


def parse_text(text: str) -> tuple[Optional[float], list[Segment]]:
    """Extract declared duration and timed segments from free text / Markdown."""
    declared: Optional[float] = None
    m = _DECLARED.search(text)
    if m:
        declared = float(m.group("v"))

    segments: list[Segment] = []
    cursor = 0.0
    for raw_line in text.splitlines():
        line = raw_line.strip().lstrip("-*#> ").strip()
        if not line:
            continue
        clock = _CLOCK_RANGE.search(line)
        plain = _TIME_RANGE.search(line)
        if clock:
            start = _clock(clock.group("m1"), clock.group("ss1"))
            end = _clock(clock.group("m2"), clock.group("ss2"))
            body = (line[: clock.start()] + line[clock.end():]).strip(" ：:，,")
            segments.append(Segment(len(segments) + 1, start, end, body or line))
            cursor = end
        elif plain:
            start, end = float(plain.group("s1")), float(plain.group("s2"))
            body = (line[: plain.start()] + line[plain.end():]).strip(" ：:，,")
            segments.append(Segment(len(segments) + 1, start, end, body or line))
            cursor = end
        else:
            length = _SEGMENT_LEN.search(line)
            # A parenthesised length only counts on a line that looks like a
            # segment heading, otherwise "(10s)" in prose becomes a segment.
            if length and re.match(r"(第?\s*\d+\s*[段幕镜]|segment|shot|scene)", line, re.I):
                dur = float(length.group("v"))
                segments.append(
                    Segment(len(segments) + 1, cursor, cursor + dur, line)
                )
                cursor += dur
    return declared, segments


def parse_json(text: str) -> tuple[Optional[float], list[Segment], str]:
    """Parse a JSON storyboard: {duration, prompt?, segments:[{start,end,text}]}."""
    data = json.loads(text)
    if isinstance(data, list):
        data = {"segments": data}
    declared = data.get("duration", data.get("declared_duration"))
    segments: list[Segment] = []
    cursor = 0.0
    for i, item in enumerate(data.get("segments", []), start=1):
        if isinstance(item, str):
            item = {"text": item}
        start = item.get("start", cursor)
        end = item.get("end")
        if end is None and item.get("duration") is not None:
            end = float(start) + float(item["duration"])
        body = " ".join(
            str(item.get(k, "")) for k in ("text", "action", "camera", "audio")
        ).strip()
        segments.append(
            Segment(
                i,
                float(start) if start is not None else None,
                float(end) if end is not None else None,
                body,
            )
        )
        if end is not None:
            cursor = float(end)
    extra = str(data.get("prompt", ""))
    return (float(declared) if declared is not None else None), segments, extra


# --------------------------------------------------------------------------
# Vocabulary used by the rules (Chinese + English, creators write both)
# --------------------------------------------------------------------------

SUBJECT_WORDS = (
    "主体", "人物", "角色", "女孩", "女人", "男人", "主角", "参考图",
    "subject", "character", "woman", "man", "girl", "protagonist", "reference image",
)
CAMERA_WORDS = (
    "镜头", "特写", "中景", "近景", "远景", "全景", "推近", "拉远", "跟拍",
    "手持", "固定机位", "俯拍", "仰拍", "平视",
    "camera", "close-up", "close up", "medium shot", "wide shot", "dolly",
    "tracking", "handheld", "static shot", "angle", "framing", "pov",
)
SPEC_WORDS = (
    "竖屏", "横屏", "9:16", "16:9", "1:1", "4:3", "3:4", "720p", "1080p",
    "720×1280", "720x1280", "1280×720", "1280x720", "24fps", "30fps", "60fps",
    "aspect ratio", "resolution", "vertical", "horizontal",
)
AUDIO_WORDS = (
    "音乐", "音效", "配音", "台词", "无声", "静音", "背景音", "原声", "口型",
    "music", "audio", "sound", "voiceover", "dialogue", "silent", "lip-sync",
    "lip sync", "soundtrack",
)
NEGATIVE_WORDS = (
    "不要", "禁止", "无水印", "没有水印", "避免", "不得", "no watermark",
    "without", "avoid", "negative prompt", "do not", "never",
)
CONTINUITY_WORDS = (
    "同一", "保持一致", "一致性", "不变", "延续", "上一段", "尾帧", "首帧",
    "same character", "same outfit", "consistent", "continuity", "unchanged",
    "last frame", "first frame",
)
VAGUE_WORDS = (
    "漂亮", "美丽", "高级感", "氛围感", "电影感", "唯美", "惊艳", "完美",
    "自然一点", "真实一点", "好看", "有质感", "灵动",
    "beautiful", "cinematic", "stunning", "perfect", "gorgeous", "amazing",
    "high quality", "ultra realistic", "masterpiece",
)
ACTION_VERBS = (
    "走", "跑", "转身", "回头", "抬手", "放下", "拿起", "拨", "笑", "哭",
    "跳", "坐", "站", "弯腰", "伸手", "挥手", "点头", "摇头", "眨眼", "看向",
    "walk", "run", "turn", "raise", "lower", "pick", "smile", "laugh", "jump",
    "sit", "stand", "wave", "nod", "blink", "look", "reach", "spin", "dance",
)
# (pattern A, pattern B, zh label, en label)
CONTRADICTIONS = (
    (r"固定机位|镜头固定|static (camera|shot)|locked[- ]off",
     r"手持晃动|镜头晃动|handheld shake|camera shake",
     "固定机位 vs 手持晃动", "static camera vs handheld shake"),
    (r"一镜到底|one[- ]take|single continuous shot",
     r"硬切|跳切|hard cut|jump cut",
     "一镜到底 vs 硬切/跳切", "one-take vs hard/jump cut"),
    (r"服装(保持)?不变|锁定服装|same outfit|outfit unchanged",
     r"换装|换衣服|outfit change|changes? (her|his|the) outfit",
     "锁定服装 vs 中途换装", "locked outfit vs outfit change"),
    (r"无台词|没有台词|no dialogue|no speech",
     r"口型(对|同步)|对口型|lip[- ]sync",
     "无台词 vs 要求对口型", "no dialogue vs lip-sync requirement"),
    (r"表情平静|不要(一直)?笑|calm expression|do not smile",
     r"(?<!不要)(?<!别)(全程(微笑|笑)|一直笑)|always smiling|smiling throughout",
     "表情平静/不要笑 vs 全程笑", "calm/no-smile vs smiling throughout"),
    (r"慢动作|slow[- ]motion",
     r"快速(移动|奔跑|剪辑)|fast[- ]paced|rapid cuts",
     "慢动作 vs 快速节奏", "slow motion vs fast pacing"),
)
REFERENCE_RISKS = (
    ("截图", "screenshot"), ("水印", "watermark"),
    ("第二个人", "second person"), ("手机界面", "phone ui"),
    ("拼图", "collage"),
)
DISPOSAL_WORDS = ("扔掉", "丢弃", "倒掉", "throw away", "discard", "dispose")
# With a reference / first frame attached, the image owns the face. Re-describing
# appearance in text makes text and image fight, which is a known face-swap cause:
# one anchor line, then action / camera / light only. Without a reference, the
# full character description is still needed, so SL018 stays silent then.
REFERENCE_ANCHORS = ("参考图", "首帧", "reference image", "first frame", "reference photo")
APPEARANCE_CATEGORIES = (
    ("五官", "脸型", "眼睛", "鼻子", "嘴唇", "眉毛", "facial features", "face shape", "eyes", "lips"),
    ("妆容", "口红", "眼影", "腮红", "makeup", "lipstick", "eyeshadow"),
    ("发型", "长发", "短发", "刘海", "发色", "hairstyle", "long hair", "bangs"),
    ("服装", "裙子", "上衣", "外套", "穿着", "outfit", "dress", "wearing"),
    ("耳环", "项链", "饰品", "earrings", "necklace", "jewellery", "jewelry"),
)
INTRO_WORDS = ("拿起", "放入", "装入", "铺上", "套上", "pick up", "put in", "place")


def _contains(text: str, words: Iterable[str]) -> bool:
    low = text.lower()
    return any(w.lower() in low for w in words)


# --------------------------------------------------------------------------
# Rules
# --------------------------------------------------------------------------

RULES: dict[str, tuple[str, str]] = {
    "SL001": ("分段时间总和与声明总时长不一致", "Segment timings do not add up to the declared duration"),
    "SL002": ("分段时间存在空缺或重叠", "Segment timings have a gap or overlap"),
    "SL003": ("单段超过模型单次生成上限", "A segment exceeds the single-generation limit"),
    "SL004": ("缺少主体/角色锚点", "Missing subject / character anchor"),
    "SL005": ("缺少镜头语言", "Missing camera language"),
    "SL006": ("形容词没有可测量的锚点", "Adjectives without measurable anchors"),
    "SL007": ("指令自相矛盾", "Contradictory instructions"),
    "SL008": ("缺少禁止项", "Missing negative constraints"),
    "SL009": ("缺少画幅/分辨率/帧率规格", "Missing aspect / resolution / fps spec"),
    "SL010": ("缺少声音方案", "Missing audio plan"),
    "SL011": ("单段动作密度过高", "Action density too high for the segment length"),
    "SL012": ("多段之间缺少连续性锁定", "No continuity lock between segments"),
    "SL013": ("参考图存在污染风险", "Reference image contamination risk"),
    "SL014": ("表情全程单一", "Expression stays monotonous throughout"),
    "SL015": ("道具先扔后用，动作逻辑不成立", "Prop is discarded before it is introduced"),
    "SL016": ("没有可解析的分段", "No parseable segments"),
    "SL017": ("分段结束时间早于开始时间", "Segment ends before it starts"),
    "SL018": ("有参考图却在文字里重描五官/妆容/服装", "Reference attached but appearance re-described in text"),
}


@dataclass
class Config:
    max_segment_seconds: float = 10.0
    duration_tolerance: float = 0.5
    max_actions_per_second: float = 1.5
    disabled: tuple[str, ...] = ()

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Config":
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in data.items() if k in known})


def lint(text: str, config: Optional[Config] = None) -> Report:
    """Lint one prompt / storyboard (plain text, Markdown, or JSON)."""
    cfg = config or Config()
    stripped = text.strip()
    extra = ""
    if stripped.startswith(("{", "[")):
        try:
            declared, segments, extra = parse_json(stripped)
        except (json.JSONDecodeError, TypeError, ValueError):
            declared, segments = parse_text(text)
    else:
        declared, segments = parse_text(text)

    full = (extra + "\n" + text).strip()
    issues: list[Issue] = []

    def add(code, severity, zh, en, szh="", sen="", segment=None):
        if code not in cfg.disabled:
            issues.append(Issue(code, severity, zh, en, szh, sen, segment))

    timed = [s for s in segments if s.start is not None and s.end is not None]

    if not segments:
        add("SL016", "warning",
            "没有解析到带时间的分段，模型只能自己猜节奏",
            "No timed segments found; the model has to guess the pacing",
            "按“0-3s：… / 3-7s：…”写清每段起止秒数",
            "Write each segment as '0-3s: ... / 3-7s: ...'")

    for seg in timed:
        if seg.end <= seg.start:  # type: ignore[operator]
            add("SL017", "error",
                f"第 {seg.index} 段结束时间（{seg.end:g}s）不晚于开始时间（{seg.start:g}s）",
                f"Segment {seg.index} ends ({seg.end:g}s) at or before it starts ({seg.start:g}s)",
                segment=seg.index)

    if timed:
        ordered = sorted(timed, key=lambda s: s.start)  # type: ignore[arg-type]
        for prev, nxt in zip(ordered, ordered[1:]):
            gap = round(nxt.start - prev.end, 3)  # type: ignore[operator]
            if abs(gap) > 0.05:
                kind_zh = "空缺" if gap > 0 else "重叠"
                kind_en = "gap" if gap > 0 else "overlap"
                add("SL002", "error",
                    f"第 {prev.index} 段与第 {nxt.index} 段之间有 {abs(gap):g}s {kind_zh}",
                    f"{abs(gap):g}s {kind_en} between segment {prev.index} and {nxt.index}",
                    "让每段的开始秒数等于上一段的结束秒数",
                    "Make each segment start exactly where the previous one ends",
                    segment=nxt.index)
        total = max(s.end for s in timed) - min(s.start for s in timed)  # type: ignore[arg-type]
        if declared is not None and abs(total - declared) > cfg.duration_tolerance:
            add("SL001", "error",
                f"分段总长 {total:g}s，与声明总时长 {declared:g}s 不一致",
                f"Segments span {total:g}s but declared duration is {declared:g}s",
                "改声明时长或改分段秒数，两者必须对齐",
                "Align the declared duration with the segment timings")
        for seg in timed:
            dur = seg.duration or 0
            if dur > cfg.max_segment_seconds:
                add("SL003", "warning",
                    f"第 {seg.index} 段 {dur:g}s，超过单次生成上限 {cfg.max_segment_seconds:g}s",
                    f"Segment {seg.index} is {dur:g}s, over the {cfg.max_segment_seconds:g}s single-generation limit",
                    "拆成两段，第二段用第一段尾帧做图生视频起点",
                    "Split it; start part two from part one's last frame",
                    segment=seg.index)
            if dur > 0:
                actions = sum(seg.text.lower().count(v.lower()) for v in ACTION_VERBS)
                if actions / dur > cfg.max_actions_per_second and actions >= 4:
                    add("SL011", "warning",
                        f"第 {seg.index} 段 {dur:g}s 内塞了约 {actions} 个动作，模型大概率糊掉或漏做",
                        f"Segment {seg.index} packs ~{actions} actions into {dur:g}s; the model will blur or drop some",
                        "一段只保留一个大动作，其余拆到下一段",
                        "Keep one major action per segment; move the rest onward",
                        segment=seg.index)

    if not _contains(full, SUBJECT_WORDS):
        add("SL004", "warning",
            "没有主体/角色锚点，模型不知道锁定谁的五官与服装",
            "No subject/character anchor; the model does not know whose face and outfit to lock",
            "写一行锚点即可（如“主体：参考图女孩”），脸交给图，文字只管动作/镜头/光线",
            "One anchor line is enough ('subject: the girl in the reference'); "
            "the image owns the face, text handles action/camera/light")
    if not _contains(full, CAMERA_WORDS):
        add("SL005", "warning",
            "没有镜头语言（景别/机位/运动），构图全靠模型抽奖",
            "No camera language (framing/angle/movement); composition is left to chance",
            "每段至少写一个景别和一种镜头运动",
            "Give each segment at least a framing and a camera movement")
    vague_hits = [w for w in VAGUE_WORDS if w.lower() in full.lower()]
    if len(vague_hits) >= 2:
        add("SL006", "info",
            f"用了 {len(vague_hits)} 个模糊形容词（{'、'.join(vague_hits[:5])}），没有坐标/秒数/百分比锚点",
            f"{len(vague_hits)} vague adjectives ({', '.join(vague_hits[:5])}) with no measurable anchors",
            "把形容词换成数字：位置百分比、秒数、角度、距离",
            "Replace adjectives with numbers: position %, seconds, angles, distance")
    for pat_a, pat_b, label_zh, label_en in CONTRADICTIONS:
        if re.search(pat_a, full, re.I) and re.search(pat_b, full, re.I):
            add("SL007", "error",
                f"指令矛盾：{label_zh}，模型只会随机听一个",
                f"Contradiction: {label_en}; the model will randomly obey one",
                "删掉其中一条，锁定唯一版本",
                "Delete one side and lock a single version")
    if not _contains(full, NEGATIVE_WORDS):
        add("SL008", "info",
            "没有禁止项，水印/多余人物/文字很容易被生成出来",
            "No negative constraints; watermarks, extra people or text slip in easily",
            "至少写明：无水印、无多余人物、无画面文字",
            "At minimum: no watermark, no extra people, no on-screen text")
    if not _contains(full, SPEC_WORDS):
        add("SL009", "warning",
            "没有画幅/分辨率/帧率规格，交付时容易对不上要求",
            "No aspect/resolution/fps spec; delivery will not match the brief",
            "写明如“竖屏 9:16、720×1280、24fps”",
            "State e.g. 'vertical 9:16, 720x1280, 24fps'")
    if not _contains(full, AUDIO_WORDS):
        add("SL010", "info",
            "没有声音方案，后期才发现没音乐/口型对不上",
            "No audio plan; missing music or lip-sync is discovered too late",
            "写明音乐/音效/台词，或明确无声、后期贴原音",
            "State music/sfx/dialogue, or explicitly silent / original audio later")
    if len(segments) >= 2 and not _contains(full, CONTINUITY_WORDS):
        add("SL012", "warning",
            "多段生成但没有连续性锁定，人物/服装/光线容易漂移",
            "Multiple segments with no continuity lock; face/outfit/light will drift",
            "写明同一人物同一服装，并用上一段尾帧做下一段起点",
            "Lock same character/outfit; start each segment from the previous last frame")
    for zh_word, en_word in REFERENCE_RISKS:
        for word in (zh_word, en_word):
            for m in re.finditer(re.escape(word), full, re.I):
                prefix = full[max(0, m.start() - 4): m.start()].lower()
                if not any(n in prefix for n in ("无", "没有", "no ", "without", "去掉", "裁掉")):
                    add("SL013", "warning",
                        f"参考图提到“{zh_word}”，不处理会把界面/第二个人一起生成进去",
                        f"Reference mentions '{en_word}'; unhandled, it gets generated into the video",
                        "先裁成干净单人图再生成",
                        "Crop to a clean single-person image before generating")
                    break
            else:
                continue
            break
    if re.search(r"(?<!不要)(?<!别)(全程(微笑|笑)|一直笑)|always smiling|smiling throughout", full, re.I):
        add("SL014", "info",
            "要求全程笑，表情会僵、显假",
            "Smiling throughout reads stiff and fake",
            "默认平静，眼神移动+眨眼，偶尔短暂笑一下",
            "Default calm, moving gaze and blinks, brief smile only occasionally")

    if _contains(full, REFERENCE_ANCHORS):
        described = [cat for cat in APPEARANCE_CATEGORIES if _contains(full, cat)]
        if len(described) >= 3:
            add("SL018", "warning",
                f"已附参考图/首帧，文字里又重描了 {len(described)} 类外貌（五官/妆容/发型/服装/饰品），"
                "文字和图片打架是换脸的常见原因",
                f"A reference/first frame is attached, yet the text re-describes "
                f"{len(described)} appearance categories (face/makeup/hair/outfit/accessories); "
                "text-image conflict is a known face-swap cause",
                "删到只剩一行锚点，文字只写动作、镜头、光线和逐秒时间线",
                "Cut it to one anchor line; write only action, camera, light and the per-second timeline")

    introduced = False
    for seg in segments:
        if _contains(seg.text, INTRO_WORDS):
            introduced = True
        if _contains(seg.text, DISPOSAL_WORDS) and not introduced:
            add("SL015", "error",
                f"第 {seg.index} 段出现“扔掉/丢弃”，但前面没有任何一段把道具拿起/放入，动作逻辑不成立",
                f"Segment {seg.index} discards a prop that no earlier segment introduced",
                "按真实使用顺序写：先放入/拿起，再使用，最后才扔掉",
                "Write the real order: introduce, use, then discard",
                segment=seg.index)
            introduced = True  # report once per storyboard

    score = max(0, 100 - sum(_PENALTY[i.severity] for i in issues))
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return Report(score=score, grade=grade, declared_duration=declared,
                  segments=segments, issues=issues)
