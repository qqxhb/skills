# Runtime Observability

Analyze recorded agent runs from JSON/JSONL, summarized session memory, or a configured external provider. See [SKILL.md](SKILL.md) for the workflow and [provider contract](references/provider-contract.md) for integrations.

From the repository root:

```bash
python3 skills/runtime-observability/scripts/normalize_session_log.py \
  --input skills/runtime-observability/examples/sample-session-log.json \
  --output /tmp/normalized-session.json
python3 skills/runtime-observability/scripts/generate_report.py \
  --input /tmp/normalized-session.json --output /tmp/runtime-report.md
```

For an external provider:

```bash
python3 skills/runtime-observability/scripts/generate_report.py \
  --session-id provider_demo \
  --provider-command 'python3 skills/runtime-observability/examples/mock_session_logs_provider.py --session-id {session_id}' \
  --output /tmp/provider-report.md
```

For session-memory fallback, use `--session-id <id>` and optionally `--memory-root <directory>`. Multiple matches are rejected; select the intended file with `--input`. The default Trae path is runtime-specific, not a universal session API.

Unknown telemetry remains unknown; partial totals are labeled. Token volume does not establish monetary cost, and missing telemetry does not determine output quality. The generator leaves quality scores unknown for artifact-based review. Repeated calls are review candidates rather than proven waste.

Run the repository's validation and tests as documented in the [root README](../../README.md). [Verification](references/verification.md) covers sample paths. [Evaluation cases](evals/evals.json) describe behavioral tests; a keyword matcher cannot validate actual runtime selection.
