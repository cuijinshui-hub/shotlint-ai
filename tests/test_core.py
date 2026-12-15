import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from shotlint_ai import Config, lint, parse_text  # noqa: E402
from shotlint_ai.cli import main, render_markdown, render_text  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def codes(report):
    return {i.code for i in report.issues}


class ParseTest(unittest.TestCase):
    def test_plain_ranges(self):
        declared, segments = parse_text("总时长 10 秒\n0-3s：走近\n3-10s：停下")
        self.assertEqual(declared, 10)
        self.assertEqual([(s.start, s.end) for s in segments], [(0, 3), (3, 10)])

    def test_clock_ranges(self):
        _, segments = parse_text("0:00-0:03 intro\n0:03-0:10 outro")
        self.assertEqual([(s.start, s.end) for s in segments], [(0, 3), (3, 10)])

    def test_parenthesised_segment_lengths(self):
        _, segments = parse_text("第1段（4秒）：走近\n第2段（6秒）：停下")
        self.assertEqual([(s.start, s.end) for s in segments], [(0, 4), (4, 10)])

    def test_prose_seconds_not_a_segment(self):
        _, segments = parse_text("这个视频（10秒）很好看")
        self.assertEqual(segments, [])


class RuleTest(unittest.TestCase):
    def test_good_example_passes_clean(self):
        report = lint((ROOT / "examples/good-storyboard.md").read_text(encoding="utf-8"))
        self.assertEqual(report.issues, [])
        self.assertEqual(report.score, 100)

    def test_bad_example_flags_many_rules(self):
        report = lint((ROOT / "examples/bad-storyboard.md").read_text(encoding="utf-8"))
        self.assertTrue(
            {"SL001", "SL002", "SL003", "SL006", "SL007", "SL013", "SL014", "SL015"}
            <= codes(report)
        )
        self.assertLess(report.score, 40)

    def test_json_storyboard(self):
        report = lint((ROOT / "examples/storyboard.json").read_text(encoding="utf-8"))
        self.assertEqual(report.counts["error"], 0)
        self.assertEqual(len(report.segments), 2)

    def test_duration_mismatch(self):
        report = lint("总时长 15 秒，竖屏 9:16，主体女孩，中景镜头，音乐，无水印\n0-10s：她站着")
        self.assertIn("SL001", codes(report))

    def test_gap_and_overlap(self):
        self.assertIn("SL002", codes(lint("0-3s：a\n5-8s：b")))
        self.assertIn("SL002", codes(lint("0-5s：a\n3-8s：b")))

    def test_segment_too_long_and_configurable(self):
        text = "0-15s：她慢慢走"
        self.assertIn("SL003", codes(lint(text)))
        self.assertNotIn("SL003", codes(lint(text, Config(max_segment_seconds=20))))

    def test_disabled_rule(self):
        report = lint("0-15s：她慢慢走", Config(disabled=("SL003",)))
        self.assertNotIn("SL003", codes(report))

    def test_contradictions(self):
        self.assertIn("SL007", codes(lint("固定机位，手持晃动")))
        self.assertIn("SL007", codes(lint("无台词，但要对口型")))
        self.assertIn("SL007", codes(lint("one-take with a hard cut")))

    def test_missing_anchors(self):
        report = lint("随便生成一个视频")
        self.assertTrue({"SL004", "SL005", "SL009", "SL016"} <= codes(report))

    def test_reference_risk_negation(self):
        self.assertIn("SL013", codes(lint("参考图是截图")))
        self.assertNotIn("SL013", codes(lint("无水印，裁掉截图界面")))

    def test_prop_logic(self):
        self.assertIn("SL015", codes(lint("0-3s：把过滤网扔掉")))
        ok = lint("0-3s：把过滤网铺上水槽\n3-6s：冲洗后拿起过滤网扔掉")
        self.assertNotIn("SL015", codes(ok))

    def test_continuity_lock(self):
        self.assertIn("SL012", codes(lint("0-3s：a\n3-6s：b")))
        self.assertNotIn("SL012", codes(lint("同一人物\n0-3s：a\n3-6s：b")))

    def test_end_before_start(self):
        self.assertIn("SL017", codes(lint("5-3s：倒着写")))

    def test_action_density(self):
        report = lint("0-2s：走跑转身回头抬手挥手点头跳舞")
        self.assertIn("SL011", codes(report))

    def test_reference_appearance_redescription(self):
        detailed = "主体：参考图女孩，五官精致，妆容清透，长发披肩，穿着碎花裙子，戴珍珠耳环\n0-3s：中景，她垂眼"
        self.assertIn("SL018", codes(lint(detailed)))
        anchor_only = "主体：参考图女孩，同一人物全程不变\n0-3s：中景，她垂眼拨发"
        self.assertNotIn("SL018", codes(lint(anchor_only)))
        # No reference attached: the full character description is still needed.
        no_reference = "主体：女孩，五官精致，妆容清透，长发披肩，穿着碎花裙子\n0-3s：中景，她垂眼"
        self.assertNotIn("SL018", codes(lint(no_reference)))

    def test_report_dict_is_json_serialisable(self):
        payload = json.dumps(lint("0-3s：a").to_dict("en"), ensure_ascii=False)
        self.assertIn('"score"', payload)


class CliTest(unittest.TestCase):
    def test_check_good_file_exit_zero(self):
        self.assertEqual(main(["check", str(ROOT / "examples/good-storyboard.md")]), 0)

    def test_check_bad_file_exit_one(self):
        self.assertEqual(main(["check", str(ROOT / "examples/bad-storyboard.md")]), 1)

    def test_min_score_gate(self):
        path = str(ROOT / "examples/good-storyboard.md")
        self.assertEqual(main(["check", path, "--min-score", "101"]), 1)

    def test_renderers(self):
        report = lint("随便生成")
        self.assertIn("ShotLint-AI", render_text(report, "zh"))
        self.assertIn("ShotLint-AI", render_markdown(report, "en"))

    def test_rules_command(self):
        self.assertEqual(main(["rules", "--lang", "en"]), 0)


if __name__ == "__main__":
    unittest.main()
