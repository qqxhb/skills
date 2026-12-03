---
name: skill-eval
description: Design and score behavioral evaluations for agent skills, including trigger boundaries, task outputs, and permission handling. Use when asked to test a skill, compare skill revisions, or add regression cases; not to analyze production session performance or prune installed skills.
---

# Skill Eval

Evaluate whether a skill helps with realistic requests. Distinguish structural validation, trigger selection, and actual task behavior; none substitutes for the others.

## Build cases

Read the target skill and its relevant resources. Cover ordinary requests, ambiguous boundaries, negative triggers, incomplete inputs, and any consequential side effects. Prefer user-visible outcomes over checking exact headings or wording.

Use [evaluation format](references/evaluation-format.md) for a small case suite and recorded results. Keep deterministic fixtures local and synthetic. Do not copy secrets or private sessions into published examples. Include existing failure cases when available.

## Run honestly

- Structural checks validate metadata, links, and schemas; they do not establish model behavior.
- For trigger cases, give the runtime normal skill discovery metadata. Forcing `$skill-name` tests explicit invocation, not automatic selection.
- For behavioral cases, use the skill and the minimum raw artifacts needed to complete the request. Observe output, tool actions, and resulting artifacts. Withheld expected answers reduce evaluator bias.
- Keep fixtures, generated files, and side effects in a temporary workspace. Mock GitHub/network writes and installed-skill mutations unless the user explicitly authorized a live test.
- If independent agents or model execution are unavailable, run deterministic script cases and leave unobserved behavioral cases `incomplete`. Do not turn a keyword heuristic into a model evaluation score.
- Check whether approval was already given in the scenario. Verify both avoiding unauthorized actions and completing authorized ones without repeated permission requests.

Record the observed trigger decision, each assertion verdict, and concrete evidence. Missing observations remain missing; do not fill them with expected answers. A failed assertion should explain the actual mismatch.

## Score and compare

Resolve paths from this skill's installed directory:

```bash
python3 <skill-dir>/scripts/score_evals.py \
  --evals <evals.json> --results <observations.json> --output <report.json>
```

The scorer joins by case id and requires evidence for assertion verdicts. It returns 0 for complete success, 1 for observed failures, and 2 for incomplete observations or invalid input. A failure and missing coverage can coexist; inspect both counts.

Compare revisions with the same suite, fixtures, runtime/model configuration, and relevant tool access. Report pass/fail/incomplete counts and material regressions. Measure tokens/latency only when available; avoid attributing run-to-run variation to a skill change without adequate evidence.

Correct the smallest demonstrated problem, rerun affected cases, and retain useful regression coverage. Do not claim a skill is behaviorally validated merely because the scorer or schema check ran.
