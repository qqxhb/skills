#!/usr/bin/env python3
"""Generate a markdown runtime observability report from session log JSON."""

from __future__ import annotations

import argparse
import os
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from statistics import median
from typing import Any

from normalize_session_log import load_events_from_path, resolve_session_events


def parse_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or value == "unknown":
        return None
    text = value.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def fmt_duration_ms(value: Any) -> str:
    if isinstance(value, (int, float)):
        return f"{int(value)} ms"
    return "unknown"


def fmt_tokens(value: Any) -> str:
    if isinstance(value, (int, float)):
        return str(int(value))
    return "unknown"


def short_time(value: Any) -> str:
    parsed = parse_timestamp(value)
    return parsed.isoformat() if parsed else "unknown"


def compute_total_duration(events: list[dict[str, Any]]) -> str:
    timestamps = [parse_timestamp(event["timestamp"]) for event in events]
    timestamps = [ts for ts in timestamps if ts is not None]
    if len(timestamps) < 2:
        return "unknown"
    if len({ts.tzinfo is None for ts in timestamps}) > 1:
        return "unknown (mixed timezone-aware and timezone-naive timestamps)"
    seconds = int((max(timestamps) - min(timestamps)).total_seconds())
    return f"about {seconds} seconds (observed timestamp span)"


def model_events(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [event for event in events if event["event_type"] == "model_call"]


def tool_events(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [event for event in events if event["event_type"] == "tool_call"]


def summary_events(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [event for event in events if event["event_type"] == "session_summary"]


def provider_events(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [event for event in events if event.get("source_type") == "session_logs_provider"]


def find_token_spike(models: list[dict[str, Any]]) -> dict[str, Any] | None:
    inputs = [event["input_tokens"] for event in models if isinstance(event["input_tokens"], (int, float))]
    if len(inputs) < 2:
        return None
    max_event = max(
        (event for event in models if isinstance(event["input_tokens"], (int, float))),
        key=lambda event: event["input_tokens"],
    )
    baseline = median(inputs)
    if baseline <= 0:
        return None
    if max_event["input_tokens"] >= baseline * 2:
        return max_event
    return None


def find_redundant_tool_calls(tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    redundant = []
    for current, previous in zip(tools[1:], tools[:-1]):
        if (
            current["tool_name"] == previous["tool_name"]
            and current["input_summary"] == previous["input_summary"]
            and current["tool_name"] != "unknown"
            and current["input_summary"] != "unknown"
            and previous["status"] == "success"
            and not any(current.get("raw", {}).get(key) for key in ("retry", "validation", "poll"))
        ):
            redundant.append(current)
    return redundant


def build_issue_lines(events: list[dict[str, Any]], spike: dict[str, Any] | None, redundant: list[dict[str, Any]]) -> list[str]:
    issues = []
    if redundant:
        for event in redundant:
            issues.append(
                "- Severity: medium; Issue: "
                f"{event['tool_name']} call #{event['step']} is a redundancy candidate; Evidence: it repeats the same tool and input summary "
                "as the previous call; Fix: check whether this was validation, polling, or a justified retry before removing it."
            )
    if spike is not None:
        issues.append(
            "- Severity: medium; Issue: model call "
            f"#{spike['step']} has a token spike; Evidence: it uses {spike['input_tokens']} input tokens, far above neighboring calls; "
            "Fix: review whether the larger context was needed; summarize only demonstrated repeated context."
        )

    missing_duration = [
        event for event in events if event["event_type"] == "model_call" and event["duration_ms"] == "unknown"
    ]
    if missing_duration:
        issues.append(
            "- Severity: low; Issue: exact timing totals are incomplete; Evidence: at least one model call lacks `duration_ms`; "
            "Fix: preserve timing as `unknown` rather than pretending the totals are exact."
        )
    return issues


def cell(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\r", " ").replace("\n", "<br>")


def build_markdown(events: list[dict[str, Any]], source_label: str, source_path: str) -> str:
    models = model_events(events)
    tools = tool_events(events)
    summaries = summary_events(events)
    provider_backed = bool(provider_events(events))
    spike = find_token_spike(models)
    redundant = find_redundant_tool_calls(tools)
    # Telemetry completeness and efficiency cannot establish output correctness.
    # Actual scores require reviewing the final artifact against acceptance criteria.
    total_score = "unknown"

    token_values = [event[field] for event in models for field in ("input_tokens", "output_tokens")]
    known_tokens = [value for value in token_values if type(value) in (int, float)]
    total_tokens = str(int(sum(known_tokens))) if known_tokens else "unknown"
    if known_tokens and len(known_tokens) != len(token_values):
        total_tokens += " (partial; remaining fields unknown)"
    complete = bool(models) and len(known_tokens) == len(token_values) and all(
        event["duration_ms"] != "unknown" for event in models
    )

    session_label = "unknown"
    for event in tools:
        summary = event["input_summary"]
        if isinstance(summary, str) and "sess_" in summary:
            session_label = summary.split()[-1]
            break
    if session_label == "unknown":
        for event in events:
            if event.get("session_id") not in (None, "", "unknown"):
                session_label = str(event["session_id"])
                break

    tool_counts = Counter(event["tool_name"] for event in tools)
    model_totals: dict[str, dict[str, int]] = defaultdict(lambda: {"calls": 0, "input": 0, "output": 0, "input_known": 0, "output_known": 0})
    for event in models:
        model = str(event["model"])
        model_totals[model]["calls"] += 1
        if isinstance(event["input_tokens"], (int, float)):
            model_totals[model]["input"] += int(event["input_tokens"])
            model_totals[model]["input_known"] += 1
        if isinstance(event["output_tokens"], (int, float)):
            model_totals[model]["output"] += int(event["output_tokens"])
            model_totals[model]["output_known"] += 1

    headline = []
    if spike is not None:
        headline.append(
            "- Observed: model call "
            f"#{spike['step']} exceeds twice the session median input-token count."
        )
    else:
        headline.append("- Observed: no clear token spike appears in the provided log.")

    if redundant:
        first = redundant[0]
        headline.append(
            "- Observed: "
            f"{first['tool_name']} call #{first['step']} repeats the previous call with materially the same input."
        )
    else:
        headline.append("- Observed: no obviously redundant consecutive tool call appears in the provided log.")

    if any(event["duration_ms"] == "unknown" for event in models):
        headline.append("- Unknown: some model calls lack `duration_ms`, so exact timing totals are partial.")
    elif models:
        headline.append("- Observed: timing data is present for all model calls.")
    else:
        headline.append("- Unknown: no raw model-level timing data is available in the resolved source.")
    if summaries and not tools and not models:
        headline.append("- Observed: this session-based input was resolved from summarized session memory, so tool-level telemetry is unavailable.")
    if provider_backed:
        headline.append("- Observed: the session id was resolved through an external raw session_logs provider before normalization.")

    lines = [
        "# Runtime Observability Report",
        "",
        "## Execution Summary",
        f"- Session: `{session_label}`",
        f"- Input source: {source_label}",
        f"- Confidence: {'low' if not models else 'high' if complete else 'medium'}",
        f"- Total duration: {compute_total_duration(events)}",
        f"- Total tool calls: {len(tools)}",
        f"- Total model calls: {len(models)}",
        f"- Total summary events: {len(summaries)}",
        f"- Total tokens: {total_tokens} observed",
        f"- Overall quality score: {total_score} (requires artifact and acceptance-criteria review)",
        "",
        "## Headline Findings",
        *headline,
        "",
        "## Execution Timeline",
        "| Step | Time | Type | Name | Duration | Tokens | Notes |",
        "|------|------|------|------|----------|--------|-------|",
    ]

    for event in events:
        name = (
            event["tool_name"]
            if event["tool_name"] != "unknown"
            else event["model"]
            if event["model"] != "unknown"
            else "request" if event["event_type"] == "user_request" else "response" if event["event_type"] == "final_output" else "unknown"
        )
        note = event["output_summary"] if event["output_summary"] != "unknown" else event["input_summary"]
        tokens = "unknown"
        if isinstance(event["input_tokens"], (int, float)) and isinstance(event["output_tokens"], (int, float)):
            tokens = str(int(event["input_tokens"]) + int(event["output_tokens"]))
        lines.append(
            f"| {event['step']} | {short_time(event['timestamp'])} | {cell(event['event_type'])} | {cell(name)} | "
            f"{fmt_duration_ms(event['duration_ms'])} | {tokens} | {cell(note)} |"
        )

    lines.extend(
        [
            "",
            "## Token And Cost Breakdown",
            "",
            "### By tool",
            "| Tool | Calls | Tokens | Share | Notes |",
            "|------|-------|--------|-------|-------|",
        ]
    )
    for tool_name, calls in sorted(tool_counts.items()):
        note = "Repeated-input candidate; verify purpose" if any(event["tool_name"] == tool_name for event in redundant) else "Observed in trace"
        lines.append(f"| {cell(tool_name)} | {calls} | unknown | unknown | {note} |")
    if not tool_counts:
        lines.append("| none | 0 | unknown | unknown | No tool-level events available in the resolved source |")

    lines.extend(
        [
            "",
            "### By model",
            "| Model | Calls | Input tokens | Output tokens | Notes |",
            "|-------|-------|--------------|---------------|-------|",
        ]
    )
    for model_name, totals in sorted(model_totals.items()):
        def token_cell(field: str) -> str:
            known = totals[field + "_known"]
            if known == 0:
                return "unknown"
            return str(totals[field]) + (" (partial)" if known < totals["calls"] else "")
        note = "Input-token spike candidate" if spike is not None and model_name == spike["model"] else "Observed in trace"
        lines.append(
            f"| {cell(model_name)} | {totals['calls']} | {token_cell('input')} | {token_cell('output')} | {note} |"
        )
    if not model_totals:
        lines.append("| none | 0 | unknown | unknown | No model-level events available in the resolved source |")

    lines.extend(["", "- Monetary cost: unknown (requires model pricing, currency, and cache/billing categories).", "", "### Anomalies"])
    if spike is not None:
        lines.append(
            f"- Observed: model call #{spike['step']} consumes {spike['input_tokens']} input tokens, far above the session median."
        )
        lines.append(
            "- Unknown: token volume alone does not establish the cause or monetary cost of the spike."
        )
    if redundant:
        for event in redundant:
            lines.append(
                f"- Observed: {event['tool_name']} call #{event['step']} repeats the preceding tool-call input; purpose requires review."
            )
    if spike is None and not redundant:
        lines.append("- None: no major anomaly was detected with the current heuristic.")
    if summaries and not tools and not models:
        lines.append("- Unknown: the resolved session source is summary-level memory, so token spikes and redundancy can only be inferred at a coarse level.")

    lines.extend(
        [
            "",
            "## Decision Points",
            "- Unknown: tool/model transitions alone do not prove a decision or its rationale; inspect explicit branch or retry evidence.",
            "",
            "## Quality Review",
            "- Output compliance: unknown / 35. Compare the actual final artifact with the requested format and acceptance criteria.",
            "- Factual grounding: unknown / 40. Verify material claims against source evidence.",
            "- Scope discipline: unknown / 25. Compare actions with the authorized task.",
            "- Missing telemetry and token spikes affect observability or efficiency; they do not prove low output quality.",
            "",
            "## Issues",
        ]
    )

    issue_lines = build_issue_lines(events, spike, redundant)
    lines.extend(issue_lines or ["- Severity: low; Issue: no major issue detected; Evidence: the current heuristics found no spike or redundancy; Fix: none."])

    actions = ["Review the final artifact against the request before assigning output-quality scores."]
    if spike:
        actions.append("Inspect the large model call's context; reduce it only if repeated or irrelevant content is demonstrated.")
    if redundant:
        actions.append("Check repeated calls for validation, polling, or retry purpose before removing them.")
    if any(event["duration_ms"] == "unknown" for event in models):
        actions.append("Preserve per-call duration in the upstream log to complete timing analysis.")
    if len(known_tokens) < len(token_values):
        actions.append("Capture upstream model usage counters; current token totals are incomplete.")
    if not events:
        actions.append("Provide a usable event log; this empty trace cannot establish a run history.")
    lines.extend(["", "## Recommended Actions"])
    lines.extend(f"{index}. {action}" for index, action in enumerate(actions, 1))
    lines.extend(["", "## Data Gaps"])

    gap_lines = []
    if any(event["duration_ms"] == "unknown" for event in events):
        gap_lines.append("- Unknown: at least one event lacks `duration_ms`.")
    if any(event["model"] == "unknown" for event in models):
        gap_lines.append("- Unknown: at least one model event lacks `model`.")
    if any(event["tool_name"] == "unknown" for event in tools):
        gap_lines.append("- Unknown: at least one tool event lacks `tool_name`.")
    gap_lines.append("- Unknown: per-tool token attribution is not available unless the source log records it explicitly.")
    if summaries and not tools and not models:
        gap_lines.append("- Unknown: the resolved session id currently maps to session memory summaries rather than raw tool/model event logs.")
    if provider_backed:
        gap_lines.append("- Observed: raw session logs came from an external provider command, so upstream payload fidelity depends on that provider.")
    lines.extend(gap_lines)

    lines.extend(
        [
            "",
            "## Appendix",
            f"- Source logs: `{source_path}`",
            "- Estimation notes: the report uses direct counts when present and heuristic anomaly detection for redundancy and token spikes.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a runtime observability markdown report")
    parser.add_argument("--input", help="Path to the raw or normalized session log JSON/JSONL")
    parser.add_argument("--session-id", help="Session id to resolve from local session artifacts")
    parser.add_argument("--output", required=True, help="Path to the markdown report output")
    parser.add_argument(
        "--source-label",
        default="json_file",
        help="Input source label to write into the report summary",
    )
    parser.add_argument(
        "--memory-root",
        default=os.path.expanduser("~/.trae-cn/memory/projects"),
        help="Root directory used to resolve session_memory_<id>.jsonl files",
    )
    parser.add_argument(
        "--provider-command",
        default=os.environ.get("RUNTIME_OBSERVABILITY_SESSION_PROVIDER_CMD"),
        help="Command template used to fetch raw session logs. Use {session_id} or allow automatic --session-id appending.",
    )
    parser.add_argument(
        "--provider-timeout-sec",
        type=int,
        default=30,
        help="Timeout in seconds for the external session_logs provider command",
    )
    args = parser.parse_args()

    if not args.input and not args.session_id:
        raise SystemExit("One of --input or --session-id is required")

    memory_root = Path(args.memory_root)
    output_path = Path(args.output)
    inferred_source_label = args.source_label
    if args.session_id and args.source_label == "json_file":
        inferred_source_label = "session_logs"
    if args.input:
        input_path = Path(args.input)
        events = load_events_from_path(input_path, session_id=args.session_id)
        source_path = str(input_path)
    else:
        events, source_path = resolve_session_events(
            session_id=args.session_id,
            memory_root=memory_root,
            provider_command=args.provider_command,
            provider_timeout_sec=args.provider_timeout_sec,
        )
    markdown = build_markdown(events, inferred_source_label, source_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
