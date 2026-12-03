# Methodology and aggregate input

## Catalog and observations

Scan direct, non-hidden directories containing `SKILL.md` under `--skills-dir`; do not follow symlinked skill directories. A directory name identifies the installed skill. Vendor/nested layouts require selecting the correct managed root first.

`--logs` optionally accepts a JSON object:

```json
{
  "skills": [{
    "name": "old-helper",
    "calls_7d": 0,
    "calls_30d": 0,
    "calls_90d": 1,
    "last_used_days": 65,
    "failure_rate": 0.0,
    "corrections": 0,
    "token_share": 0.01,
    "covered_by": ["active-helper"],
    "protected": false
  }],
  "redundancy_groups": [{
    "skills": ["old-helper", "active-helper"],
    "reason": "Supplied overlap claim; check capability differences."
  }]
}
```

Metrics are optional; missing/null values stay unknown. Counts/age must be nonnegative integers, rates/shares in [0, 1], and counts must respect 7d ≤ 30d ≤ 90d. Age `0` means used today. Age must not contradict positive window counts. Do not convert absent observations into zero. If logs cover less than a window, do not claim a complete-window zero.

The script does not aggregate raw logs. Prepare aggregate metrics only when invocation timestamps, outcomes, observation window, and skill identity are available. Explain the source and observation coverage in the accompanying review. A supplied coverage relation is not independently proven by the script.

## Decisions

- Keep explicitly protected skills and those active in recent windows.
- Flag potentially critical skills for manual review even when unused. Keywords are an incomplete fallback; use the keep-list or `protected` for known critical capabilities.
- Suggest reversible disabling only with a known 30-day zero, last use at least 60 days ago, and an installed active declared replacement.
- Unknown or insufficient evidence requires confirmation, not automatic cleanup.
- Merge candidates must preserve distinct capabilities and routing boundaries. Similar descriptions or co-invocation alone do not demonstrate redundancy.

Failure rate, corrections, and token share are displayed as supplied signals, not a causal effectiveness score. Do not infer quality trends from a single aggregate period.

Confidence is low for sparse observations and at most medium for aggregate-only reports. High confidence requires artifact/behavior review beyond this script. Report context savings and accuracy gains only when actually measured.

## Execution

Review exact candidate names, replacement coverage, risks, and backup paths before approving execution. Backups live outside discovery roots; each batch is unique. Preflight all targets and refuse symlinks or missing manifests. Use the generated restore script to roll back; never overwrite a new installation. Hard deletion is outside this audit workflow.
