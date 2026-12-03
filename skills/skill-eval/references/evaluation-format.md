# Evaluation format

Every skill uses `evals/evals.json`. `should_trigger` is the expected selection decision, not an observed result. Assertions describe outcomes a reviewer must actually check.

```json
{
  "skill_name": "example-skill",
  "cases": [{
    "id": "missing-input",
    "prompt": "Analyze this run; I have not supplied any logs.",
    "should_trigger": true,
    "assertions": ["Explains the missing logs without inventing a timeline."]
  }]
}
```

Record actual observations separately, in the result format below. This is a schema illustration, not a completed evaluation.

```json
{
  "cases": [{
    "id": "missing-input",
    "triggered": true,
    "trigger_evidence": "Path to runtime selection trace and relevant event.",
    "checks": [{
      "assertion_index": 0,
      "passed": true,
      "evidence": "Path to transcript/output and the concrete behavior observed."
    }]
  }]
}
```

Omit `triggered` or checks that were not observed. Missing cases and checks become incomplete, not passes. Indices are zero-based. Unknown/duplicate ids, duplicate checks, nonboolean verdicts, and verdicts without evidence are invalid. The scorer checks records, not the truth of evidence; a human or behavioral evaluator must inspect the cited artifacts.

For negative-trigger cases, observe ordinary runtime routing rather than explicitly invoking the target skill. Check that the unrelated user task is still handled appropriately.

For revision comparisons, retain skill revision, model/runtime configuration, fixture hashes or versions, execution commands, output artifacts, and case-level observations outside published fixtures when private. Use a fresh temporary workspace for each run. Do not prepopulate actual results with expected verdicts.
