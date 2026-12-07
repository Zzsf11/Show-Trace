"""Convert saved trajectories to a common view while retaining source records."""

from collections import defaultdict, deque
import json
from pathlib import Path

TRACE_SUFFIXES = {".json", ".jsonl", ".ndjson"}
EVENT_TYPES = {"tool_call", "tool_result", "thinking", "run_started", "run_complete"}
POST_FIELDS = {
    "export_run": "导出元数据",
    "export_events": "导出事件",
    "audio_repair": "配音修复",
    "repair_log": "修复日志",
    "final_media": "最终媒体",
    "slurm_accounting": "作业记录",
}
AUDIT_FIELDS = {
    "quality_files": "质检记录",
    "final_state": "最终状态",
    "original_state": "修复前状态",
    "provenance": "来源",
    "capture_limitations": "采集范围",
}


def obj(value):
    return value if isinstance(value, dict) else {}


def records(value):
    return [row for row in value if isinstance(row, dict)] if isinstance(value, list) else []


def reject_constant(value):
    raise ValueError(f"invalid JSON number {value}")


def read_json(path):
    content = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() in {".jsonl", ".ndjson"}:
        rows = []
        for number, line in enumerate(content.splitlines(), 1):
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line, parse_constant=reject_constant))
            except ValueError as error:
                raise ValueError(f"{path}:{number}: {error}") from error
        return rows
    try:
        return json.loads(content, parse_constant=reject_constant)
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from error


def tool_call(name, arguments, *, result=None, output=None, status=None, timestamp=None):
    return {
        "tool": name,
        "arguments": arguments,
        "result": result,
        "output": output,
        "status": status or obj(output).get("status"),
        "timestamp": timestamp,
    }


def weviscut_steps(rows):
    return [
        {
            "step": row.get("step", index),
            "label": row.get("label"),
            "note": row.get("note"),
            "policy": row.get("policy"),
            "timestamp": row.get("timestamp"),
            "console": row.get("console"),
            "calls": [tool_call(
                row.get("tool") or row.get("tool_name"), row.get("arguments"),
                result=row.get("observation"), output=row.get("output"), status=row.get("status"),
                timestamp=row.get("timestamp"),
            )] if row.get("tool") or row.get("tool_name") else [],
            "raw": row,
        }
        for index, row in enumerate(rows, 1)
    ]


def event_steps(events, agent_records):
    steps = []
    calls = defaultdict(deque)
    policies = {}
    tools = {
        (str(row["step"]), row.get("tool_name") or row.get("tool")): row
        for row in agent_records if "step" in row
    }
    for index, event in enumerate(events, 1):
        kind = event.get("type")
        name = event.get("tool_name") or event.get("tool")
        step = event.get("step")
        # WeVisCut records a step and tool name. Prefer an explicit call ID when present.
        identifier = event.get("tool_call_id") or event.get("call_id")
        key = ("call", str(identifier)) if identifier is not None else ("step", str(step), name)
        if kind == "thinking" and step is not None:
            policies[str(step)] = event
        if kind == "tool_call":
            enriched = tools.get((str(step), name), {})
            call = tool_call(
                name, event.get("arguments"), output=enriched.get("output"),
                timestamp=event.get("timestamp"),
            )
            entry = {
                "step": step if step is not None else index,
                "timestamp": event.get("timestamp"),
                "policy": policies.get(str(step)),
                "calls": [call],
                "raw": event,
            }
            steps.append(entry)
            if identifier is not None or step is not None:
                calls[key].append(call)
        if kind == "tool_result":
            output = event.get("output", event.get("observation"))
            if calls[key]:
                call = calls[key].popleft()
                call["result"] = event
                call["status"] = event.get("status") or call.get("status") or obj(output).get("status")
                if call["output"] is None:
                    call["output"] = output
            else:
                unmatched = tool_call(name, None, result=event, output=output, status=event.get("status"))
                unmatched["unmatched_result"] = True
                steps.append({
                    "step": step if step is not None else index,
                    "label": "未匹配到调用的工具返回",
                    "calls": [unmatched],
                    "raw": event,
                })
    return steps


def atif_content(content):
    if isinstance(content, str):
        try:
            return json.loads(content, parse_constant=reject_constant)
        except ValueError:
            return content
    return content


def atif_steps(rows):
    steps = []
    for index, row in enumerate(rows, 1):
        extra = obj(row.get("extra"))
        observations = records(obj(row.get("observation")).get("results"))
        calls = []
        for call in records(row.get("tool_calls")):
            matches = [
                result for result in observations
                if call.get("tool_call_id") is not None
                and result.get("source_call_id") == call["tool_call_id"]
            ]
            result = matches[0] if matches else {}
            info = obj(result.get("extra"))
            status = "error" if any(obj(item.get("extra")).get("is_error") is True for item in matches) else (
                info.get("status") or extra.get("status")
            )
            calls.append(tool_call(
                call.get("function_name"), extra.get("original_arguments", call.get("arguments")),
                result=matches, output=atif_content(result.get("content")), status=status,
            ))
            calls[-1]["summary"] = info.get("summary")
        steps.append({
            "step": row.get("step_id", index),
            "label": extra.get("display_title") or row.get("source"),
            "note": extra.get("audit_note"),
            "message": row.get("message"),
            "policy": row.get("reasoning_content"),
            "metrics": row.get("metrics"),
            "timestamp": row.get("timestamp"),
            "calls": calls,
            "raw": row,
        })
    return steps


def findings(steps):
    """Return evidence pointers for observable conditions in tool output."""
    found = []
    for step_index, step in enumerate(steps, 1):
        for call_index, call in enumerate(step["calls"], 1):
            output = obj(call["output"])
            status = str(call.get("status") or "").lower()
            output_status = str(output.get("status", "")).lower()
            audio = obj(output.get("audio"))
            fallback_paths = [
                f"output.audio.{key}" for key, value in audio.items()
                if obj(value).get("status") == "fallback" or obj(value).get("backend") == "estimated"
            ]
            signals = []
            states = {"status": status, "output.status": output_status}
            errors = [field for field, state in states.items() if state in {"error", "failed", "failure"}]
            warnings = [field for field, state in states.items() if state == "completed_with_warnings"]
            if errors:
                signals.append(("tool_error", errors))
            if warnings:
                signals.append(("tool_warning", warnings))
            if (status == "success" or output_status == "success") and fallback_paths:
                signals.append(("masked_audio_fallback", fallback_paths))
            for rule, fields in signals:
                found.append({
                    "rule": rule, "step": step["step"], "step_index": step_index,
                    "call_index": call_index, "tool": call["tool"], "fields": fields,
                })
    return found


def trajectory(data, source, agent_records=None):
    raw = data
    if isinstance(data, list):
        if not all(isinstance(row, dict) for row in data):
            raise ValueError("expected a sequence of JSON objects")
        if any(row.get("type") in EVENT_TYPES for row in data):
            data = {"events": data}
        elif any("step" in row and ("tool" in row or "tool_name" in row) for row in data):
            data = {"steps": data}
    if not isinstance(data, dict):
        raise ValueError("expected an ATIF trajectory, a WeVisCut bundle, or WeVisCut event/tool records")
    meta = obj(data.get("run"))
    events = records(data.get("events"))
    agent = obj(data.get("agent"))
    raw_steps = data.get("steps")
    is_atif = str(data.get("schema_version", "")).startswith("ATIF-")
    children = []
    if is_atif and isinstance(raw_steps, list):
        steps = atif_steps(records(raw_steps))
        children = [
            child_run
            for index, child in enumerate(records(data.get("subagent_trajectories")), 1)
            for child_run in trajectory(child, f"{source} · 子轨迹 {index}")
        ]
        source_format = "ATIF"
    elif isinstance(raw_steps, list) and (
        "run" in data or any("tool" in row or "tool_name" in row for row in records(raw_steps))
    ):
        steps = weviscut_steps(records(raw_steps))
        source_format = "WeVisCut"
    elif isinstance(data.get("events"), list):
        steps = event_steps(events, records(agent_records or data.get("agent_trace")))
        source_format = "WeVisCut events"
    else:
        raise ValueError("unsupported trace schema")
    event_id = next((e.get("run_id") for e in events if e.get("run_id")), None)
    completion = next((e for e in reversed(events) if e.get("type") == "run_complete"), {})
    sections = [
        {"title": title, "data": data[key]} for key, title in POST_FIELDS.items() if key in data
    ]
    audit = [
        {"title": title, "data": data[key]} for key, title in AUDIT_FIELDS.items() if key in data
    ]
    run = {
        "id": meta.get("id") or data.get("trajectory_id") or data.get("session_id") or event_id or source,
        "title": meta.get("title") or data.get("trajectory_id") or data.get("session_id") or event_id or source,
        "task_id": meta.get("task_id") or obj(data.get("extra")).get("task_id"),
        "status": meta.get("status") or completion.get("status"),
        "model": agent.get("model_name") or meta.get("model_name"),
        "source": source,
        "format": source_format,
        "steps": steps,
        "events": events,
        "sections": sections,
        "audit": audit,
        "raw": raw,
        "agent_records": agent_records,
        "findings": findings(steps),
    }
    return [run, *children]


def load_runs(paths, agent_trace=None):
    runs = []
    if agent_trace is not None and (len(paths) != 1 or not paths[0].is_file()):
        raise ValueError("--agent-trace requires a single input file")
    for input_path in paths:
        if input_path.is_dir():
            files = sorted(
                path for path in input_path.rglob("*")
                if path.is_file() and path.suffix.lower() in TRACE_SUFFIXES
            )
            if not files:
                raise ValueError(f"{input_path}: no JSON or JSONL files found")
        else:
            files = [input_path]
        for path in files:
            directory = input_path if input_path.is_dir() else path.parent
            source = path.relative_to(directory).as_posix()
            data = read_json(path)
            extra = read_json(agent_trace) if agent_trace is not None else None
            # One trajectory per line is common in benchmark dumps.
            if isinstance(data, list) and data and all(
                isinstance(row, dict) and ("steps" in row or "events" in row) for row in data
            ):
                samples = [(row, f"{source} · #{index}") for index, row in enumerate(data, 1)]
            else:
                samples = [(data, source)]
            for sample, label in samples:
                try:
                    runs.extend(trajectory(sample, label, extra))
                except ValueError as error:
                    raise ValueError(f"{path} ({label}): {error}") from error
    return runs


def load_tool_guide(path: Path):
    guide = read_json(path)
    tools = obj(guide).get("tools")
    if not isinstance(tools, dict) or not all(isinstance(value, dict) for value in tools.values()):
        raise ValueError(f"{path}: expected a tool guide with a 'tools' object")
    return tools
