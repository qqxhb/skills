# Verification

From the repository root, run `python3 scripts/validate_skills.py` and `python3 -m unittest discover -s tests -v`.

## File and memory samples

```bash
python3 skills/runtime-observability/scripts/generate_report.py \
  --input skills/runtime-observability/examples/sample-session-log.json \
  --output /tmp/runtime-report.md
python3 skills/runtime-observability/scripts/generate_report.py \
  --input skills/runtime-observability/examples/sample-session-memory.jsonl \
  --output /tmp/memory-report.md
```

Check that the raw sample's input-token spike points to step 4 and repeated browser-input candidate to step 6. The memory sample must disclose summary-only evidence and low confidence. Missing fields and output-quality judgments must remain unknown rather than becoming fabricated measurements.

For a provider-backed sample, use the command in the skill README. Its appendix must point to the provider descriptor. JSONL providers must also work. A failed or malformed provider should fail explicitly rather than silently choosing a different session source.

## Behavioral selection and task quality

Use `evals/evals.json` through your agent runtime, record actual selection and output artifacts, and score them with skill-eval. Structural tests and script regressions do not prove automatic selection. The old keyword-only trigger runner is replaced by recorded-observation evaluation.

Check positive and negative boundaries, missing telemetry, justified retries, and unsupported output-quality scores. Review every material claim against the provided log or actual final artifact. Do not use a synthetic sample as evidence about a user's real run.
