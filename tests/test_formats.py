import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from show_trace.traces import load_runs, trajectory


def calls(run):
    return [call for step in run["steps"] for call in step["calls"]]


class TraceFormatsTest(unittest.TestCase):
    def test_chat_results_match_call_ids_across_reverse_completion_order(self):
        rows = [
            {"role": "assistant", "tool_calls": [
                {"id": "a", "function": {"name": "search", "arguments": "{}"}},
                {"id": "b", "name": "lookup", "args": {"item": "x"}},
            ]},
            {"role": "tool", "tool_call_id": "b", "content": "Found"},
            {"role": "tool", "tool_call_id": "a", "content": '{"status":"error"}'},
            {"role": "tool", "tool_call_id": "unknown", "content": "Unmatched"},
        ]
        run, = trajectory(rows, "chat")
        first, second, orphan = calls(run)
        self.assertEqual(first["output"], {"status": "error"})
        self.assertEqual(second["output"], "Found")
        self.assertTrue(orphan["unmatched_result"])
        self.assertEqual(run["findings"][0]["call_index"], 1)
        self.assertEqual(run["raw"], rows)

    def test_claude_session_merges_message_blocks_and_retains_usage(self):
        rows = [
            {"type": "assistant", "sessionId": "session", "message":
             {"id": "m", "model": "example", "usage": {"output_tokens": 4}, "content":
              [{"type": "text", "text": "I will look it up."}]}},
            {"type": "assistant", "sessionId": "session", "message":
             {"id": "m", "usage": {"output_tokens": 4}, "content":
              [{"type": "tool_use", "id": "c", "name": "lookup", "input": {"item": "x"}}]}},
            {"type": "user", "sessionId": "session", "message":
             {"content": [{"type": "tool_result", "tool_use_id": "c", "content": "Unavailable", "is_error": True}]}},
        ]
        run, = trajectory(rows, "claude")
        self.assertEqual((run["format"], run["id"], run["model"]), ("Claude Code", "session", "example"))
        step, = run["steps"]
        self.assertEqual(step["raw"], rows[:2])
        self.assertEqual(step["metrics"], {"output_tokens": 4})
        self.assertEqual(calls(run)[0]["output"], "Unavailable")
        self.assertEqual(run["findings"][0]["rule"], "tool_error")

    def test_responses_and_codex_session_pair_by_call_id(self):
        output = [
            {"type": "function_call", "id": "fc", "call_id": "c", "name": "lookup", "arguments": "{}"},
            {"type": "function_call_output", "id": "fo", "call_id": "c", "output": "Found"},
        ]
        run, = trajectory({"output": output}, "response")
        self.assertEqual(run["format"], "Responses API")
        (call,) = calls(run)
        self.assertEqual(call["output"], "Found")
        records = [{"type": "session_meta", "payload": {"id": "session"}}]
        records.extend({"type": "response_item", "payload": item} for item in output)
        run, = trajectory(records, "session")
        self.assertEqual((run["format"], run["id"]), ("Codex session", "session"))
        self.assertEqual(calls(run)[0]["output"], "Found")

    def test_codex_exec_retains_latest_item_without_counting_it_twice(self):
        item = {"id": "item_1", "type": "command_execution", "command": "example"}
        records = [
            {"type": "thread.started", "thread_id": "thread"},
            {"type": "item.started", "item": item},
            {"type": "item.completed", "item": {**item, "exit_code": 1, "aggregated_output": "Could not read input"}},
            {"type": "turn.completed", "usage": {"output_tokens": 4}},
        ]
        run, = trajectory(records, "exec")
        self.assertEqual((run["format"], run["id"]), ("Codex exec", "thread"))
        (call,) = calls(run)
        self.assertEqual(call["output"], "Could not read input")
        self.assertEqual(run["findings"][0]["rule"], "tool_error")

    def test_otlp_separates_traces_and_keeps_timing_and_hierarchy(self):
        batch = {"resourceSpans": [{"scopeSpans": [{"spans": [
            {"traceId": "a", "spanId": "parent", "name": "agent"},
            {"traceId": "b", "spanId": "other", "name": "another agent"},
            {"traceId": "a", "spanId": "child", "parentSpanId": "parent",
             "name": "lookup", "startTimeUnixNano": "100", "endTimeUnixNano": "200",
             "status": {"code": "STATUS_CODE_ERROR"}, "attributes": [
                 {"key": "gen_ai.operation.name", "value": {"stringValue": "execute_tool"}}
             ]},
        ]}]}]}
        a, b = trajectory(batch, "spans")
        self.assertEqual((a["id"], b["id"]), ("a", "b"))
        self.assertEqual(a["steps"][1]["parent_span_id"], "parent")
        self.assertEqual(a["steps"][1]["end_timestamp"], "200")
        self.assertEqual(a["findings"][0]["tool"], "lookup")
        self.assertFalse(calls(b))

    def test_mapped_records_and_raw_fallback(self):
        payload = {"execution": {"actions": [{"name": "lookup", "result": {"status": "warning"}}]}}
        with TemporaryDirectory() as folder:
            directory = Path(folder)
            trace = directory / "custom.json"
            mapping = directory / "map.json"
            trace.write_text(json.dumps(payload), encoding="utf-8")
            mapping.write_text(json.dumps({
                "records": "execution.actions", "fields": {"tool": "name", "output": "result"},
            }), encoding="utf-8")
            fallback, = load_runs([trace])
            mapped, = load_runs([trace], field_map=mapping)
            self.assertEqual(fallback["format"], "Raw JSON")
            self.assertEqual(fallback["steps"][0]["message"], payload)
            self.assertEqual(mapped["findings"][0]["rule"], "tool_warning")
            self.assertEqual(mapped["raw"], payload)

    def test_langchain_and_inspect_message_exports(self):
        langchain = [
            {"type": "ai", "data": {"content": "", "tool_calls": [{"id": "c", "name": "lookup", "args": {}}]}},
            {"type": "constructor", "id": ["langchain", "schema", "messages", "ToolMessage"],
             "kwargs": {"content": "Found", "tool_call_id": "c"}},
        ]
        run, = trajectory(langchain, "langchain")
        self.assertEqual(calls(run)[0]["output"], "Found")
        samples = {"samples": [{"id": "example", "messages": [
            {"role": "assistant", "content": "", "tool_calls": [{"id": "c", "function": "lookup", "arguments": {}}]},
            {"role": "tool", "content": "Unavailable", "tool_call_id": "c", "error": {"message": "timeout"}},
        ]}]}
        with TemporaryDirectory() as folder:
            trace = Path(folder) / "inspect.json"
            trace.write_text(json.dumps(samples), encoding="utf-8")
            run, = load_runs([trace])
            self.assertEqual(run["id"], "example")
            self.assertEqual(run["findings"][0]["rule"], "tool_error")
            self.assertEqual(run["findings"][0]["tool"], "lookup")


if __name__ == "__main__":
    unittest.main()
