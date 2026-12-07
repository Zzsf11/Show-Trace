"""Shared helpers for trace adapters."""

import json


def obj(value):
    return value if isinstance(value, dict) else {}


def records(value):
    return [row for row in value if isinstance(row, dict)] if isinstance(value, list) else []


def reject_constant(value):
    raise ValueError(f"invalid JSON number {value}")


def decoded(value):
    """Decode JSON-shaped tool outputs for scanning. Keep the original in the raw record."""
    if isinstance(value, str) and value.lstrip().startswith(("{", "[")):
        try:
            return json.loads(value, parse_constant=reject_constant)
        except ValueError:
            pass
    return value


def tool_call(name, arguments, *, result=None, output=None, status=None, timestamp=None):
    return {
        "tool": name,
        "arguments": arguments,
        "result": result,
        "output": output,
        "status": status or obj(output).get("status"),
        "timestamp": timestamp,
    }


def result_status(record):
    if record.get("is_error") is True or record.get("success") is False or record.get("error"):
        return "error"
    exit_code = record.get("exit_code", record.get("returncode"))
    if isinstance(exit_code, int) and not isinstance(exit_code, bool) and exit_code != 0:
        return "error"
    return record.get("status")


def step_from(row, index, **overrides):
    step = {
        "step": row.get("step_id", row.get("step", index)),
        "label": row.get("label") or row.get("role") or row.get("type"),
        "note": row.get("note"),
        "message": row.get("message", row.get("content")),
        "policy": row.get("reasoning", row.get("reasoning_content", row.get("policy"))),
        "metrics": row.get("metrics", row.get("usage")),
        "timestamp": row.get("timestamp"),
        "calls": [],
        "raw": row,
    }
    step.update(overrides)
    return step
