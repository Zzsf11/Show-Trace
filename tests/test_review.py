import json
from pathlib import Path
import tempfile
import unittest

from examples.make_review import main as make_sample
from show_trace.__main__ import main
from show_trace.reviewer import render_review
from show_trace.traces import load_runs


def payload(page, name="trace-data"):
    return json.loads(
        page.split(f'id="{name}" type="application/json">', 1)[1].split("</script>", 1)[
            0
        ]
    )


class ReviewTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        make_sample(self.folder)
        self.paths = sorted(self.folder.glob("*.jsonl"))
        self.bundle = self.folder / "bundle.json"

    def test_full_report(self):
        report = self.folder / "report.html"
        self.assertEqual(
            main(
                [
                    "review",
                    *map(str, self.paths),
                    "--bundle",
                    str(self.bundle),
                    "-o",
                    str(report),
                ]
            ),
            0,
        )
        page = report.read_text(encoding="utf-8")
        arms = payload(page, "extra")
        self.assertEqual(len(arms), 3)
        self.assertTrue(arms[0]["explain"]["same"])
        self.assertIn("final/solution.py", arms[0]["files"])
        self.assertIn("trial-2/source/solution.py", arms[0]["files"])
        self.assertIn("@@", arms[0]["trials"][1]["diff"])
        self.assertTrue(payload(page)["review"]["rich"])
        self.assertIn("function wireThread", page)
        self.assertIn("function resizeColumns", page)

    def test_review_layers(self):
        runs = load_runs(self.paths)
        sample = json.loads(self.bundle.read_text())
        bundle = {k: sample[k] for k in ("reviewFrames", "images")}
        page = payload(render_review(runs, bundle))
        self.assertFalse(page["review"]["rich"])
        self.assertEqual(page["runs"][0]["steps"][2]["reviewFrames"],
                         bundle["reviewFrames"][0]["3"])
        self.assertNotIn("reviewFrames", runs[0]["steps"][2])
        frame = bundle["reviewFrames"][0]["3"][0]
        for key, value in (("image", "missing"), ("layers", [])):
            bundle["reviewFrames"][0]["3"] = [{**frame, key: value}]
            with self.assertRaises(ValueError):
                render_review(runs, bundle)
        bundle["reviewFrames"][0]["3"] = [frame]
        for key, value in (("source", "unknown"), ("marks", [[1, 2, -1, 5]])):
            with self.assertRaises(ValueError):
                render_review(runs, bundle | {"reviewFrames": [
                    {"3": [dict(frame, layers=[dict(frame["layers"][0], **{key: value})])]},
                    {}, {},
                ]})

    def test_action_labels(self):
        runs = load_runs(self.paths[:1])
        labels = json.loads(self.bundle.read_text())["actionLabels"][0]
        report = payload(render_review(runs, {"actionLabels": [labels]}))
        self.assertFalse(report["review"]["rich"])
        self.assertEqual(report["runs"][0]["steps"][1]["actionLabel"], "读取位置数据")
        self.assertNotIn("actionLabel", runs[0]["steps"][1])
        for bad in [{}, {**labels, "1": "说明"}, {**labels, "2": " "}, {**labels, "2": "x"*13}]:
            with self.assertRaisesRegex(ValueError, "actionLabels"):
                render_review(runs, {"actionLabels": [bad]})

    def test_bad_references(self):
        runs = load_runs(self.paths)
        for key, value in [("step", 1), ("photos", {"1": "missing"})]:
            data = json.loads(self.bundle.read_text(encoding="utf-8"))
            data["arms"][0]["trials"][0][key] = value
            with self.assertRaises(ValueError):
                render_review(runs, data)
        with self.assertRaises(ValueError):
            render_review(runs + runs)

    def test_literal_input(self):
        runs = load_runs(self.paths[:1])
        marker = "</script><script>alert(42)</script>@EXTRA@"
        runs[0]["title"] = marker
        page = render_review(runs)
        self.assertNotIn("</script><script>alert", page)
        self.assertEqual(payload(page)["runs"][0]["title"], marker)
        self.assertFalse(payload(page)["review"]["rich"])

    def test_multiple_calls_per_step(self):
        trace = self.folder / "calls.json"
        trace.write_text(
            json.dumps(
                {
                    "messages": [
                        {
                            "role": "assistant",
                            "tool_calls": [
                                {
                                    "id": key,
                                    "type": "function",
                                    "function": {"name": key, "arguments": "{}"},
                                }
                                for key in ["a", "b"]
                            ],
                        },
                        {
                            "role": "tool",
                            "tool_call_id": "b",
                            "content": '{"status":"error"}',
                        },
                        {
                            "role": "tool",
                            "tool_call_id": "a",
                            "content": '{"status":"success"}',
                        },
                    ]
                }
            )
        )
        run = payload(render_review(load_runs([trace])))["runs"][0]
        self.assertEqual(run["findings"][0]["step_index"], 2)
        self.assertEqual(run["steps"][1]["item"]["tool"], "b")
        self.assertEqual(len(run["raw"]["messages"]), 3)
