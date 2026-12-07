"""Convert saved trajectories to a common view while retaining source records."""

from collections import defaultdict, deque
import json
from pathlib import Path

from .formats import (
    MESSAGE_ROLES, RESPONSE_TYPES, ROLLOUT_TYPES, codex_exec_steps, message_fields,
    message_role, message_run, otlp_steps, otlp_traces,
)
from .records import decoded, obj, records, reject_constant, result_status, step_from, tool_call

TRACE_SUFFIXES = {".json", ".jsonl", ".ndjson"}
EVENT_TYPES = {"tool_call", "tool_result", "thinking", "run_started", "run_complete"}
POST_FIELDS = {
    "export_run": "Export metadata",
    "export_events": "Export events",
    "audio_repair": "Narration repair",
    "repair_log": "Repair log",
    "final_media": "Final media",
    "slurm_accounting": "Job accounting",
}
AUDIT_FIELDS = {
    "quality_files": "Quality checks",
    "final_state": "Final state",
    "original_state": "State before repair",
    "provenance": "Provenance",
    "capture_limitations": "Capture limitations",
}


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


def generic_steps(rows):
    return [
        {
            "step": row.get("step_id", row.get("step", index)),
            "label": row.get("label") or row.get("role") or row.get("type"),
            "note": row.get("note"),
            "policy": row.get("policy", row.get("reasoning")),
            "message": row.get("message", row.get("content")),
            "metrics": row.get("metrics", row.get("usage")),
            "timestamp": row.get("timestamp"),
            "console": row.get("console"),
            "calls": [tool_call(
                row.get("tool") or row.get("tool_name"), row.get("arguments", row.get("input")),
                result=row.get("observation"), output=decoded(row.get("output", row.get("observation"))),
                status=result_status(row), timestamp=row.get("timestamp"),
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
        kind = str(event.get("type"))
        name = event.get("tool_name") or event.get("tool") or event.get("name")
        step = event.get("step")
        # WeVisCut records a step and tool name. Prefer an explicit call ID when present.
        identifier = event.get("tool_call_id") or event.get("call_id")
        key = ("call", str(identifier)) if identifier is not None else ("step", str(step), name)
        if kind == "thinking" and step is not None:
            policies[str(step)] = event
        if kind == "tool_call":
            enriched = tools.get((str(step), name), {})
            call = tool_call(
                name, event.get("arguments", event.get("input")), output=enriched.get("output"),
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
            output = decoded(event.get("output", event.get("observation", event.get("result", event.get("content")))))
            if calls[key]:
                call = calls[key].popleft()
                call["result"] = event
                call["status"] = result_status(event) or call.get("status") or obj(output).get("status")
                if call["output"] is None:
                    call["output"] = output
            else:
                unmatched = tool_call(name, None, result=event, output=output, status=result_status(event))
                unmatched["unmatched_result"] = True
                steps.append({
                    "step": step if step is not None else index,
                    "label": "Tool result with no matching call",
                    "calls": [unmatched],
                    "raw": event,
                })
        if kind not in {"tool_call", "tool_result", "thinking", "stage_update", "console_log", "preview_update"} and (
            "message" in event or "content" in event or kind in {"error", "exception"}
        ):
            steps.append(step_from(event, index, message=event.get("message", event.get("content"))))
    return steps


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
                result=matches, output=decoded(result.get("content")), status=status,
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
            warnings = [
                field for field, state in states.items()
                if state in {"warning", "warn", "completed_with_warnings"}
            ]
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


def make_run(data, source, source_format, steps, *, model=None, agent_records=None, events=None):
    meta = obj(data.get("run"))
    events = records(data.get("events")) if events is None else events
    agent = obj(data.get("agent"))
    event_id = None
    for event in events:
        event_id = event.get("run_id") or event.get("thread_id") or event.get("sessionId")
        if not event_id and event.get("type") == "session_meta":
            event_id = obj(event.get("payload")).get("id")
        if event_id:
            break
    completion = next((
        event for event in reversed(events)
        if str(event.get("type")) in {"run_complete", "turn.completed", "turn.failed"}
    ), {})
    completion_status = {"turn.completed": "completed", "turn.failed": "failed"}.get(completion.get("type"))
    run_id = meta.get("id") or data.get("trajectory_id") or data.get("session_id") or data.get("id") or event_id
    return {
        "id": run_id or data.get("uuid") or source,
        "title": meta.get("title") or data.get("title") or run_id or source,
        "task_id": meta.get("task_id") or data.get("task_id") or obj(data.get("extra")).get("task_id"),
        "status": meta.get("status") or data.get("status") or completion.get("status") or completion_status,
        "model": agent.get("model_name") or meta.get("model_name") or data.get("model") or model,
        "source": source,
        "format": source_format,
        "steps": steps,
        "events": events,
        "sections": [{"title": title, "data": data[key]} for key, title in POST_FIELDS.items() if key in data],
        "audit": [{"title": title, "data": data[key]} for key, title in AUDIT_FIELDS.items() if key in data],
        "raw": data,
        "agent_records": agent_records,
        "findings": findings(steps),
    }


def is_message(row):
    return str(row.get("type")) in RESPONSE_TYPES | ROLLOUT_TYPES or (
        message_role(row, message_fields(row)) in MESSAGE_ROLES
    )


def trajectory(raw, source, agent_records=None):
    data = obj(raw)
    if isinstance(raw, list):
        if not all(isinstance(row, dict) for row in raw):
            raise ValueError("expected a sequence of JSON objects")
        if any(str(row.get("type")) in EVENT_TYPES or is_message(row) or "item" in row for row in raw):
            data = {"events": raw}
        elif any("step" in row or "step_id" in row for row in raw):
            data = {"steps": raw}
        else:
            data = {"events": raw}
    if isinstance(data.get("resourceSpans"), list):
        traces = otlp_traces(data)
        if traces:
            return [
                make_run({"id": trace_id, "events": spans}, source, "OTLP JSON", otlp_steps(spans))
                for trace_id, spans in traces.items()
            ]

    raw_steps = data.get("steps")
    events = records(data.get("events"))
    messages = next(
        (data[key] for key in ("messages", "history", "output") if isinstance(data.get(key), list)
         and (key == "messages" or any(is_message(row) for row in records(data[key])))),
        None,
    )
    children = []
    model = None
    if isinstance(raw_steps, list) and str(data.get("schema_version", "")).upper().startswith("ATIF-"):
        steps = atif_steps(records(raw_steps))
        children = [
            child_run
            for index, child in enumerate(records(data.get("subagent_trajectories")), 1)
            for child_run in trajectory(child, f"{source} · Subagent trajectory {index}")
        ]
        source_format = "ATIF"
    elif isinstance(raw_steps, list):
        message_rows = records(raw_steps)
        if any(is_message(row) for row in message_rows):
            steps, model = message_run(message_rows)
        else:
            steps = generic_steps(message_rows)
        source_format = "Structured steps"
    elif messages is not None or any(is_message(event) for event in events):
        rows = records(messages) if messages is not None else events
        steps, model = message_run(rows)
        source_format = "Messages"
        if any(str(event.get("type")) in ROLLOUT_TYPES for event in rows):
            source_format = "Codex session"
        elif any(obj(event.get("message")) and event.get("sessionId") for event in rows):
            source_format = "Claude Code"
        elif any(str(event.get("type")) in RESPONSE_TYPES for event in rows):
            source_format = "Responses API"
    elif any(str(event.get("type")) in {"item.started", "item.updated", "item.completed"} for event in events):
        steps = codex_exec_steps(events)
        source_format = "Codex exec"
    elif any(str(event.get("type")) in EVENT_TYPES for event in events):
        steps = event_steps(events, records(agent_records or data.get("agent_trace")))
        source_format = "Tool events"
    elif isinstance(raw, (dict, list)):
        raw_rows = events or ([raw] if isinstance(raw, dict) else [])
        steps = [step_from(row, index, message=row) for index, row in enumerate(raw_rows, 1)]
        source_format = "Raw JSON"
    else:
        raise ValueError("expected a JSON object or a sequence of JSON objects")
    run = make_run(
        data, source, source_format, steps, model=model, agent_records=agent_records,
        events=records(messages) if messages is not None else None,
    )
    run["raw"] = raw
    return [run, *children]


def batch_samples(data, source, mapping=None):
    for key in ("runs", "trajectories"):
        if isinstance(obj(data).get(key), list):
            data = data[key]
            if not data:
                raise ValueError(f"{key!r} contains no trajectories")
            return [(row, f"{source} · #{index}") for index, row in enumerate(data, 1)]
    samples = obj(data).get("samples")
    if mapping is None and isinstance(samples, list) and samples and all(
        isinstance(obj(row).get("messages"), list) for row in samples
    ):
        return [(row, f"{source} · Sample {index}") for index, row in enumerate(samples, 1)]
    if mapping is None and isinstance(data, list) and data and all(
        isinstance(row, dict)
        and any(isinstance(row.get(key), list) for key in ("steps", "events", "messages", "history", "output", "resourceSpans"))
        for row in data
    ):
        return [(row, f"{source} · #{index}") for index, row in enumerate(data, 1)]
    return [(data, source)]


def mapped_trajectory(sample, label, mapping):
    def resolve(value, path):
        for part in path.split("."):
            value = obj(value).get(part)
        return value

    path = mapping.get("records")
    rows = resolve(sample, path) if path else sample
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError("the mapped records path must resolve to a list of objects")
    target = mapping.get("mode", "steps")
    fields = mapping["fields"]
    projected = [
        {**row, **{key: resolve(row, path) for key, path in fields.items()}}
        for row in rows
    ]
    data = {**obj(sample), target: projected}
    if target == "events":
        steps = event_steps(projected, [])
    elif target == "messages":
        steps, _ = message_run(projected)
    else:
        steps = generic_steps(projected)
    run = make_run(data, label, "Mapped JSON", steps)
    run["raw"] = sample
    return [run]


def load_runs(paths, agent_trace=None, field_map=None):
    runs = []
    mapping = None
    if field_map is not None:
        if agent_trace is not None:
            raise ValueError("--field-map and --agent-trace are mutually exclusive")
        mapping = obj(read_json(field_map))
        fields = mapping.get("fields")
        if (
            mapping.get("mode", "steps") not in {"steps", "events", "messages"}
            or not isinstance(mapping.get("records", ""), str)
            or not isinstance(fields, dict) or not fields
            or not all(isinstance(value, str) and value for value in fields.values())
        ):
            raise ValueError(f"{field_map}: invalid field map")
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
            for sample, label in batch_samples(data, source, mapping):
                try:
                    if mapping is None:
                        runs.extend(trajectory(sample, label, extra))
                    else:
                        runs.extend(mapped_trajectory(sample, label, mapping))
                except ValueError as error:
                    raise ValueError(f"{path} ({label}): {error}") from error
    return runs


def load_tool_guide(path: Path):
    guide = read_json(path)
    tools = obj(guide).get("tools")
    if not isinstance(tools, dict) or not all(isinstance(value, dict) for value in tools.values()):
        raise ValueError(f"{path}: expected a tool guide with a 'tools' object")
    return tools
