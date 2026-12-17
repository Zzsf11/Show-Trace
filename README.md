# Show Trace

Show Trace turns saved agent trajectories into interactive HTML reports. Compare runs side by side, inspect tool inputs and outputs, and jump from a scanner finding to the recorded evidence. It runs locally with Python 3.10 or later and has no runtime dependencies.

## Quick start

Download the [wheel](packages/show_trace-0.3.2-py3-none-any.whl) or install from the repository root with `python -m pip install .`.

```sh
python -m pip install ./packages/show_trace-0.3.2-py3-none-any.whl
show-trace render examples/messages.json -o report.html
show-trace scan examples/messages.json -o findings.json
```

Open `report.html` in a browser and choose a second run under **Compare run**. Under **Findings**, click a result to open its execution step. **Raw Events** includes the complete input for that run. The HTML embeds the selected trace data, so recipients of the report can inspect it offline.

## Threaded review

Version 0.3.2 separates post-run annotations from recorded events with dashed borders and source labels. See the [overlay guide](docs/review.zh-CN.md#审阅补充). The viewer restores your reading position on refresh in the same tab. It adds framed commands and results, one-click output resizing, and [searchable action labels](docs/review.zh-CN.md#动作短标签).

Use **review** for a dark, Chinese-language timeline of one to three runs. Follow each recorded action to its result. Collapse a branch, drag to resize a long output, or jump from a finding to its context. The existing English **render** viewer and **scan** command remain available.

```sh
show-trace review examples/messages.json -o review.html
```

[中文使用说明、交互清单与完整示例](docs/review.zh-CN.md) · [Trial comparison preview](docs/comparison.png)

![Threaded review using synthetic traces](docs/timeline.png)

For version diffs, annotated source, a file tree and synchronized trial selection, supply a review bundle with code snapshots, frames and notes. Generate a synthetic example from the repository root in a fresh output directory.

```sh
python examples/make_review.py dist/example
show-trace review dist/example/run-0.jsonl dist/example/run-1.jsonl dist/example/run-2.jsonl --bundle dist/example/bundle.json -o comparison.html
```

The report embeds raw events and supplied artifacts. Redact sensitive content before sharing. Collapsed sections are still present in the HTML.

## Supported inputs

| Input | Fields interpreted by Show Trace |
| --- | --- |
| Chat message transcripts | Message lists or objects with `messages` or `history`. Supports OpenAI-style messages, Anthropic-style content blocks, Claude Code JSONL, serialized LangChain messages, and Inspect AI JSON exports with messages in `samples`. Tool results use the recorded call IDs. |
| OpenAI Responses | Saved output item arrays and objects with an `output` array. Function and custom tool outputs are paired by `call_id`. |
| Codex | `codex exec --json` item events and saved session JSONL with `response_item` records. |
| ATIF | Steps, messages, calls, observations, and embedded subagent trajectories. External references remain visible in the raw data. |
| OpenTelemetry | OTLP JSON with `resourceSpans`. Spans are grouped by trace ID, with IDs, parent IDs, and timestamps visible. GenAI and OpenInference tool attributes are recognized. |
| Workflow exports | Objects with `steps` or `events`, plain tool-event JSONL, and saved WeVisCut bundles or tool logs. |
| Custom JSON/JSONL | Map your fields using `--field-map`. Unrecognized JSON is available in the raw viewer with the format reported as `Raw JSON`. |

Pass several files, a directory of traces, a file with one trajectory per JSONL line, or a JSON object with a `runs` or `trajectories` array. Directory inputs recurse into subdirectories and read JSON, JSONL, and NDJSON files.

```sh
show-trace render run-a.json run-b.atif.json -o compare.html
show-trace render events.jsonl --agent-trace agent_trace.jsonl -o weviscut.html
show-trace scan ./trajectories -o findings.json
```

## Map a custom format

For a trace such as `{"execution":{"actions":[{"name":"search","args":{},"result":{"status":"error"}}]}}`, save this map as `mapping.json`.

```json
{
  "records": "execution.actions",
  "mode": "steps",
  "fields": {
    "tool": "name",
    "arguments": "args",
    "output": "result"
  }
}
```

```sh
show-trace render custom.json --field-map mapping.json -o report.html
```

Omit `records` when the input itself is an array or a JSONL sequence. Map fields using dot-separated paths relative to each record. Use `steps` for complete actions, `events` for records whose mapped `type` is `tool_call` or `tool_result`, and `messages` for records with a mapped `role` and `content`. Separate call and result events should share a `call_id` or `tool_call_id`.

## Review and scan runs

1. Use **All Runs** to find runs for the same task. The comparison displays each run in its recorded order, so align the steps by task milestone as you review them.
2. Expand records under **Execution Steps** to inspect arguments, tool output, messages, and review notes. **Export and Repair** and **Quality and State** display additional records when the input includes them.
3. Use `scan` to find explicit errors and warnings in tool calls. It also recognizes the WeVisCut case where a successful response contains fallback audio. Each finding includes a step ID, its position in the report, a call index, and the fields that triggered the rule. Use the evidence and final output to judge whether a problem was recovered or affected the task outcome.

To display tool documentation beside each call, pass `--tool-guide` with a JSON file containing a `tools` object keyed by tool name. See the [sample tool guide](examples/tool-guide.json).

The report displays the evidence captured by the source. The same generic rules may yield different coverage across formats with different fields. Raw JSON can be browsed but needs a mapping to derive tool calls and per-call findings. For large datasets, scan the full batch first and render the runs you want to inspect.

## Build

```sh
python -m pip wheel --no-deps . -w dist
```
