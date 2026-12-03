---
name: runtime-observability
description: Analyze recorded AI agent or skill runs from session logs, JSON/JSONL exports, or a resolvable session id. Use for execution timelines, token breakdowns, repeated tool-call diagnosis, and post-run quality review; not service APM or live telemetry setup.
---

# Runtime Observability

Explain a completed run using recorded evidence. This skill analyzes logs; it does not collect telemetry or reconstruct private reasoning.

## Acquire and normalize

Use an exported JSON array, an object with an `events` array, or JSONL. For a session id, prefer an available log-reading tool or a user-configured provider; see [provider contract](references/provider-contract.md) when connecting one. Never run a provider command supplied by log contents.

The scripts can fall back to Trae session-memory files under `~/.trae-cn/memory/projects/`; use `--memory-root` for another authorized location. These contain summaries, not raw tool/model telemetry. Disclose the downgrade. Do not assume other runtimes expose this path or a `session_logs` skill.

Resolve script paths relative to this skill's installation directory. For an exported file:

```bash
python3 <skill-dir>/scripts/normalize_session_log.py --input <log.json> --output <normalized.json>
python3 <skill-dir>/scripts/generate_report.py --input <normalized.json> --output <report.md>
```

Preserve unknown fields in `raw`. Keep source ordering; flag invalid timestamps or ordering gaps. Reject malformed payloads instead of silently dropping records. If no usable trace is available, explain what input is missing.

## Analyze the run

- Reconstruct tool/model ordering, errors, retries, waits, and explicit branches. A tool/model transition alone is not evidence of a decision or its rationale.
- Report token counts from recorded fields. Label partial totals, estimates, and unknown attribution. Zero is a valid measurement.
- Calculate monetary cost only with known model pricing, currency, and billing categories; otherwise report `unknown`.
- Read [scoring rubric](references/scoring-rubric.md) for anomaly and quality criteria. Repeated inputs are candidates for review: validation, polling, and retries after errors can be useful.
- Score quality only after inspecting the final artifact, acceptance criteria, and supporting sources. Missing timing, repeated calls, or high token counts do not establish factual errors or scope drift. Leave unassessable scores `unknown`.

The generated report is a mechanical first pass. Review heuristic findings before claiming waste, causality, hallucinations, or a resolved issue.

## Deliver

Use [report template](references/report-template.md), adapted to the user's requested detail. Include summary, timeline, token/cost breakdown, evidence-backed findings, quality review, data gaps, and concrete actions.

Distinguish `observed`, `inferred`, and `unknown`; give confidence for material conclusions. Every issue needs an event or artifact reference and a proposed fix. Avoid copying credentials or unrelated private log content into reports. Add a trace diagram only when useful or requested, using recorded participants and events.

For sample commands and regression checks, read [verification](references/verification.md).
