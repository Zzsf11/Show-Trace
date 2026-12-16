"""Command-line entry points for local rendering and batch scans."""

import argparse
from importlib.resources import files
import json
from pathlib import Path
import sys

from .reviewer import render_review
from .traces import load_runs, load_tool_guide


def scan_summary(runs):
    return [
        {
            "id": run["id"],
            "source": run["source"],
            "format": run["format"],
            "task_id": run["task_id"],
            "status": run["status"],
            "model": run["model"],
            "steps": len(run["steps"]),
            "tool_calls": sum(
                not call.get("unmatched_result") for step in run["steps"] for call in step["calls"]
            ),
            "findings": run["findings"],
        }
        for run in runs
    ]


def write_output(path, value, protected):
    if path.resolve() in protected or (path.exists() and any(path.samefile(p) for p in protected)):
        raise ValueError(f"output would overwrite an input: {path}")
    path.write_text(value, encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="show-trace", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, help_text in (
        ("render", "Generate a self-contained HTML viewer"),
        ("review", "Generate a threaded, resizable review of one to three runs"),
        ("scan", "Emit rule findings and evidence references as JSON"),
    ):
        sub = commands.add_parser(name, help=help_text)
        sub.add_argument("inputs", nargs="+", type=Path, metavar="TRACE")
        sub.add_argument("--agent-trace", type=Path, help="WeVisCut tool output sidecar for an events file")
        sub.add_argument("--field-map", type=Path, help="JSON field mappings for a custom trace format")
        sub.add_argument("-o", "--output", type=Path, required=name != "scan")
        if name == "review":
            sub.add_argument("--bundle", type=Path, help="Optional trial, code and annotation JSON")
        if name == "render":
            sub.add_argument("--tool-guide", type=Path, help="JSON mapping tool names to implementation notes")
    args = parser.parse_args(argv)
    try:
        runs = load_runs(args.inputs, args.agent_trace, args.field_map)
        protected = {
            file.resolve()
            for path in args.inputs
            for file in (
                (item for item in path.rglob("*") if item.suffix.lower() in {".json", ".jsonl", ".ndjson"})
                if path.is_dir() else [path]
            )
            if file.is_file()
        }
        if args.agent_trace:
            protected.add(args.agent_trace.resolve())
        if args.field_map:
            protected.add(args.field_map.resolve())
        if args.command == "review":
            bundle = None
            if args.bundle:
                protected.add(args.bundle.resolve())
                bundle = json.loads(args.bundle.read_text(encoding="utf-8"))
                if not isinstance(bundle, dict):
                    raise ValueError("review bundle must be a JSON object")
            write_output(args.output, render_review(runs, bundle), protected)
        elif args.command == "render":
            tools = load_tool_guide(args.tool_guide) if args.tool_guide else {}
            if args.tool_guide:
                protected.add(args.tool_guide.resolve())
            payload = json.dumps({"runs": runs, "tools": tools}, ensure_ascii=True, allow_nan=False)
            # The JSON lives in a script element. Prevent input from closing it.
            payload = payload.replace("<", "\\u003c")
            template = files("show_trace").joinpath("viewer.html").read_text(encoding="utf-8")
            write_output(args.output, template.replace("__TRACE_PAYLOAD__", payload, 1), protected)
        else:
            result = json.dumps(scan_summary(runs), ensure_ascii=True, indent=2) + "\n"
            if args.output:
                write_output(args.output, result, protected)
            else:
                sys.stdout.write(result)
    except (OSError, ValueError) as error:
        parser.exit(2, f"show-trace: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
