"""Build the offline review view using only explicitly supplied evidence."""

import ast
import difflib
import html
import math
from importlib.resources import files
import json
import re


def _text(value):
    if value is None:
        return ""
    return (
        value
        if isinstance(value, str)
        else json.dumps(value, ensure_ascii=False, indent=2)
    )


def _display_run(run):
    """Split multi-call steps for display and remap scanner links by call index."""
    steps, positions = [], {}
    for index, step in enumerate(run["steps"], 1):
        for number, call in enumerate(step["calls"] or [None], 1):
            positions[index, number] = len(steps) + 1
            item = step.get("item", {})
            if call and item.get("type") != "command_execution":
                output = call.get("output")
                item = {
                    "type": "command_execution",
                    "tool": call["tool"],
                    "command": _text(call["arguments"]) or str(call["tool"]),
                    "aggregated_output": _text(
                        output if output is not None else call.get("result")
                    ),
                    "status": call.get("status"),
                    "context": _text(step.get("message") or step.get("note")),
                }
            elif not item and step["label"] == "assistant":
                item = {"type": "agent_message", "text": _text(step.get("message"))}
            steps.append({**step, "item": item, "message": _text(step.get("message"))})
    findings = [
        {**f, "step_index": positions[f["step_index"], f["call_index"]]}
        for f in run["findings"]
    ]
    return {**run, "steps": steps, "findings": findings}


def _syntax(source):
    try:
        return ast.dump(ast.parse(source))
    except (SyntaxError, ValueError, RecursionError):
        return None


def _versions(arm, run, images):
    trials = arm["trials"]
    if not 1 <= arm["hit"] <= len(trials) or len(arm["formal"]) != 2:
        raise ValueError("provide a valid first-hit trial and two evaluation runs")
    if not 0 <= arm["when"] <= trials[arm["hit"] - 1]["duration"] or arm["secs"] <= 0:
        raise ValueError("invalid hit time or development duration")
    step = 0
    for t in trials:
        if not step < t["step"] <= len(run["steps"]) or not run["steps"][t["step"] - 1][
            "item"
        ].get("command"):
            raise ValueError("trial steps must reference actions in increasing order")
        step = t["step"]
        t.setdefault("end", t["start"] + t["duration"])
        t.setdefault("best", None)
    for record in trials + arm["formal"]:
        rows = record["rows"]
        if not record["photos"] or any(
            name not in images
            or not 1 <= int(k) <= len(rows)
            or len(rows[int(k) - 1]) < 9
            or not isinstance(rows[int(k) - 1][4], dict)
            or not isinstance(rows[int(k) - 1][0], (int, float))
            for k, name in record["photos"].items()
        ):
            raise ValueError(
                "photo must reference an embedded image and a recorded action"
            )
    for f in arm["formal"]:
        if not f["seed"] or not isinstance(f["raw"], (int, float)):
            raise ValueError("missing evaluation seed or score")
        f.setdefault("duration", 600)
    arm.setdefault("inputs", {})
    archive = arm.setdefault("files", {})
    for path, entry in archive.items():
        if not isinstance(entry["size"], int) or (
            "img" in entry and entry["img"] not in images
        ):
            raise ValueError(f"invalid archive entry: {path}")
    previous = []
    history = []
    final = _syntax(arm["src"])
    for n, version in enumerate(trials + [arm], 1):
        path = "final/solution.py"
        if version is not arm:
            version["num"] = n
            path = f"trial-{n}/source/solution.py"
            version["match"] = final is not None and final == _syntax(version["src"])
        src = version["src"]
        archive[path] = {"size": len(src.encode())}
        lines = src.splitlines()
        note = version["explain"]
        starts = [line for line, title, description in note["blocks"]]
        if (
            not starts
            or starts[0] != 1
            or starts != sorted(set(starts))
            or starts[-1] > len(lines)
            or not note["change"]
            or not 2 <= len(note["flow"]) <= 5
        ):
            raise ValueError(f"invalid annotation for {path}")
        note["edits"] = [
            op
            for op in difflib.SequenceMatcher(
                None, previous, lines, autojunk=False
            ).get_opcodes()
            if op[0] != "equal"
        ]
        note["same"] = lines == previous
        tree = _syntax(src)
        note["logic"] = tree is not None and tree == _syntax("\n".join(previous))
        note["exact"] = [j for j, old in enumerate(history, 1) if old == lines]
        version["diff"] = "\n".join(difflib.unified_diff(previous, lines, lineterm=""))
        history.append(lines)
        previous = lines


def _attach_frames(run, group, images):
    """Attach post-run annotations only to displayed actions, never raw events."""
    if not isinstance(group, dict) or not isinstance(images, dict):
        raise ValueError("expected frame and image mappings")
    actions = {str(i): step for i, step in enumerate(run["steps"], 1)
               if step["item"].get("command")}
    for number, frames in group.items():
        if number not in actions or not isinstance(frames, list) or not frames:
            raise ValueError("reviewFrames must reference displayed actions")
        for frame in frames:
            if (not isinstance(frame, dict)
                    or not isinstance(frame.get("image"), str)
                    or not isinstance(images.get(frame["image"]), str)
                    or not isinstance(frame.get("note", ""), str)
                    or not isinstance(frame.get("layers"), list) or not frame["layers"]):
                raise ValueError("invalid review frame or missing image")
            for layer in frame["layers"]:
                if (not isinstance(layer, dict)
                        or layer.get("source") not in ("log", "replay", "interpretation")
                        or not isinstance(layer.get("label"), str) or not layer["label"].strip()
                        or not isinstance(layer.get("marks"), list)):
                    raise ValueError("expected labeled marks with a known source")
                for mark in layer["marks"]:
                    if (not isinstance(mark, list) or len(mark) not in (2, 4)
                            or any(type(v) not in (int, float) or not math.isfinite(v)
                                   or v < 0 for v in mark) or 0 in mark[2:]):
                        raise ValueError("expected a pixel point or rectangle")
        actions[number]["reviewFrames"] = frames


def render_review(runs, bundle=None):
    if not 1 <= len(runs) <= 3:
        raise ValueError(
            "review accepts one to three runs; use render for larger batches"
        )
    runs = [_display_run(run) for run in runs]
    rich = bundle is not None
    if rich and not isinstance(bundle, dict):
        raise ValueError("review bundle must be a JSON object")
    bundle = bundle or {}
    if bundle and set(bundle) <= {"actionLabels", "reviewFrames", "images"}:
        rich = False
    if "actionLabels" in bundle:
        groups = bundle["actionLabels"]
        if not isinstance(groups, list) or len(groups) != len(runs):
            raise ValueError("expected one actionLabels object per run")
        for run, labels in zip(runs, groups):
            actions = {
                str(i): step for i, step in enumerate(run["steps"], 1)
                if step["item"].get("command")
            }
            if not isinstance(labels, dict) or labels.keys() != actions.keys():
                raise ValueError("actionLabels must cover exactly the displayed actions")
            for number, label in labels.items():
                if not isinstance(label, str) or not 1 <= len(label.strip()) <= 12:
                    raise ValueError("actionLabels must contain 1–12 characters")
                actions[number]["actionLabel"] = label.strip()
    images = bundle.get("images", {})
    if "reviewFrames" in bundle:
        groups = bundle["reviewFrames"]
        if not isinstance(groups, list) or len(groups) != len(runs):
            raise ValueError("expected one reviewFrames object per run")
        for run, group in zip(runs, groups):
            _attach_frames(run, group, images)
    try:
        arms = (
            bundle["arms"]
            if rich
            else [dict(trials=[], formal=[], hit=1) for _ in runs]
        )
        if len(arms) != len(runs):
            raise ValueError("expected one review arm per input run")
        notes = [bundle.get("lead", "按记录顺序查看动作与结果。")]
        for run, arm in zip(runs, arms):
            if rich:
                _versions(arm, run, images)
            run["title"] = arm.get("name") or run["title"] or run["id"]
            notes.append(arm.get("note", ""))
    except (TypeError, AttributeError, IndexError, KeyError) as error:
        raise ValueError(f"invalid review bundle field: {error}") from error

    assets = files("show_trace").joinpath("review")

    def read(name):
        return assets.joinpath(name).read_text(encoding="utf-8")

    def encode(obj):
        return json.dumps(
            obj, ensure_ascii=False, allow_nan=False, separators=(",", ":")
        ).replace("<", r"\u003c")

    # Substitute in one pass. Even template-like strings in traces are literal data.
    values = {
        "GAME": html.escape(str(bundle.get("title", "轨迹审阅"))),
        "DATA": encode({"runs": runs, "review": {"rich": rich, "notes": notes}}),
        "EXTRA": encode(arms),
        "IMAGES": encode(images),
        "SCRIPT": ";\n".join(
            read(f + ".js") for f in ("guide", "resize", "files", "annotations", "add")
        ),
        "CSS": read("theme.css") + "\n" + read("annotations.css"),
    }
    return re.sub(r"@([A-Z]+)@", lambda m: values[m[1]], read("view.tpl"))
