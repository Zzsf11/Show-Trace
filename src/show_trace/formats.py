"""Adapters for message, item and span formats used by agent frameworks."""

from collections import defaultdict

from .records import decoded, obj, records, result_status, step_from, tool_call

MESSAGE_ROLES = {"user", "assistant", "system", "developer", "tool", "function"}
ROLE_ALIASES = {"human": "user", "ai": "assistant", "HumanMessage": "user", "AIMessage": "assistant",
                "SystemMessage": "system", "ToolMessage": "tool", "FunctionMessage": "function"}
RESPONSE_TYPES = {"function_call", "function_call_output", "custom_tool_call", "custom_tool_call_output"}
ROLLOUT_TYPES = {"session_meta", "response_item", "event_msg", "turn_context"}


def message_fields(row):
    if row.get("type") == "response_item":
        return obj(row.get("payload")) or row
    if row.get("type") == "constructor":
        identifier = row.get("id")
        if isinstance(identifier, list) and identifier and str(identifier[-1]) in ROLE_ALIASES:
            return {**obj(row.get("kwargs")), "type": identifier[-1]}
    return obj(row.get("message")) or obj(row.get("data")) or row


def message_role(row, message):
    kind = str(message.get("role") or row.get("role") or message.get("type") or row.get("type"))
    return ROLE_ALIASES.get(kind, kind)


def message_run(rows):
    steps = []
    calls = {}
    model = None
    recent_message = None

    def add_result(identifier, result, content, step):
        output = decoded(content)
        status = result_status(result) or obj(output).get("status")
        if identifier is not None and str(identifier) in calls:
            call = calls[str(identifier)]
            call["result"].append(result)
            if call["output"] is None:
                call["output"] = output
            if status and (not call["status"] or str(status).lower() in {"error", "failed", "failure"}):
                call["status"] = status
        else:
            call = tool_call(result.get("name"), None, result=[result], output=output, status=status)
            call["unmatched_result"] = True
            step["calls"].append(call)

    def add_call(identifier, name, arguments, step):
        if identifier is not None and str(identifier) in calls:
            return
        call = tool_call(name, arguments, result=[])
        step["calls"].append(call)
        if identifier is not None:
            calls[str(identifier)] = call

    for index, row in enumerate(rows, 1):
        message = message_fields(row)
        kind = str(message.get("type"))
        role = message_role(row, message)
        content = message.get("content", message.get("text", row.get("text")))
        step = step_from(row, index, label=role, message=content, metrics=message.get("usage"))
        if isinstance(message.get("model"), str) and message["model"] != "<synthetic>":
            model = model or message["model"]
        if kind in RESPONSE_TYPES:
            identifier = message.get("call_id")
            step["message"] = None
            if kind.endswith("_output"):
                add_result(identifier, message, message.get("output"), step)
            else:
                add_call(identifier, message.get("name"), message.get("arguments", message.get("input")), step)
        elif role in {"tool", "function"}:
            step["message"] = None
            add_result(message.get("tool_call_id"), message, content, step)
        elif role in MESSAGE_ROLES:
            for call in records(message.get("tool_calls")):
                function = obj(call.get("function")) or obj(call.get("custom"))
                add_call(call.get("id") or call.get("tool_call_id"),
                         function.get("name") or call.get("name") or call.get("function_name")
                         or (call["function"] if isinstance(call.get("function"), str) else None),
                         function.get("arguments", function.get("input", call.get("args", call.get("arguments")))), step)
            visible = []
            thinking = []
            if isinstance(content, list):
                for block in content:
                    kind = str(obj(block).get("type", ""))
                    if kind in {"tool_use", "server_tool_use"}:
                        add_call(block.get("id"), block.get("name"), block.get("input"), step)
                    elif kind == "tool_result" or kind.endswith("_tool_result"):
                        add_result(block.get("tool_use_id"), block, block.get("content"), step)
                    elif kind in {"thinking", "redacted_thinking"}:
                        thinking.append(block.get("thinking", "[Redacted thinking]"))
                    else:
                        visible.append(block)
                step["message"] = visible or None
            step["policy"] = thinking or message.get("reasoning_content") or message.get("reasoning")
            # Claude Code can serialize one assistant message across several JSONL rows.
            message_id = message.get("id") if role == "assistant" else None
            if message_id is not None and recent_message and recent_message[0] == message_id:
                target = recent_message[1]
                target["calls"].extend(step["calls"])
                for field in ("message", "policy"):
                    original, updated = target[field], step[field]
                    if updated is not None:
                        if original is None:
                            target[field] = updated
                        elif original != updated:
                            target[field] = [*original, *updated] if isinstance(original, list) and isinstance(updated, list) else [original, updated]
                target["metrics"] = step["metrics"] or target["metrics"]
                target["raw"].append(row)
                continue
            recent_message = None
            if message_id is not None and (step["calls"] or step["message"] is not None or step["policy"]):
                recent_message = (message_id, step)
                step["raw"] = [row]
        else:
            continue
        if step["calls"] or step["message"] is not None or step["policy"]:
            steps.append(step)
    return steps, model


def codex_exec_steps(events):
    steps = []
    items = {}
    for event in events:
        kind = str(event.get("type", ""))
        item = obj(event.get("item"))
        if kind not in {"item.started", "item.updated", "item.completed"} or not item:
            if kind in {"error", "turn.failed"}:
                steps.append(step_from(event, len(steps) + 1, message=event.get("error", event.get("message"))))
            continue
        identifier = item.get("id")
        step = items.get(identifier) if identifier is not None else None
        if step is None:
            step = step_from(event, len(steps) + 1, raw=[])
            steps.append(step)
            if identifier is not None:
                items[identifier] = step
        combined = {**obj(step.get("item")), **item}
        step["raw"].append(event)
        step["item"] = combined
        step["label"] = combined.get("type")
        step["message"] = combined.get("text")
        tool = combined.get("tool")
        if combined.get("server") and tool:
            tool = f"{combined['server']}.{tool}"
        if combined.get("type") in {"command_execution", "mcp_tool_call", "dynamic_tool_call", "web_search", "file_change"}:
            step["calls"] = [tool_call(
                tool or combined["type"],
                combined.get("arguments", combined.get("command", combined.get("query", combined.get("changes")))),
                result=combined,
                output=decoded(combined.get("result", combined.get("aggregated_output", combined.get("error")))),
                status=result_status(combined),
            )]
    return steps


def otlp_traces(data):
    """Group OTLP span records by trace ID in original encounter order."""
    spans = defaultdict(list)
    for resource in records(data.get("resourceSpans")):
        for scope in records(resource.get("scopeSpans")):
            for span in records(scope.get("spans")):
                if span.get("traceId"):
                    spans[span["traceId"]].append(span)
    return spans


def otlp_value(value):
    value = obj(value)
    if "arrayValue" in value:
        return [otlp_value(entry) for entry in obj(value["arrayValue"]).get("values", [])]
    if "kvlistValue" in value:
        return otlp_attributes(obj(value["kvlistValue"]).get("values"))
    return next(iter(value.values()), None)


def otlp_attributes(values):
    return {entry["key"]: otlp_value(entry.get("value")) for entry in records(values) if "key" in entry}


def otlp_steps(spans):
    steps = []
    for index, span in enumerate(spans, 1):
        attributes = otlp_attributes(span.get("attributes"))
        span_kind = str(attributes.get("openinference.span.kind", "")).upper()
        operation = attributes.get("gen_ai.operation.name")
        name = attributes.get("gen_ai.tool.name") or attributes.get("tool.name")
        calls = []
        if name or operation == "execute_tool" or span_kind == "TOOL":
            calls.append(tool_call(
                name or span.get("name"),
                decoded(attributes.get("gen_ai.tool.call.arguments", attributes.get("input.value"))),
                output=decoded(attributes.get("gen_ai.tool.call.result", attributes.get("output.value"))),
                status="error" if obj(span.get("status")).get("code") in {2, "STATUS_CODE_ERROR"} else None,
            ))
        steps.append(step_from(
            span, index, label=span.get("name"), calls=calls,
            message=decoded(attributes.get("gen_ai.output.messages", attributes.get("output.value"))),
            metrics={key: value for key, value in attributes.items() if key.startswith(("gen_ai.usage.", "llm.token_count."))},
            timestamp=span.get("startTimeUnixNano"),
            span_id=span.get("spanId"), parent_span_id=span.get("parentSpanId"),
            end_timestamp=span.get("endTimeUnixNano"),
        ))
    return steps
