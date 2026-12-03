# Agent Skills

Reusable skills for inspecting agent runs, handling GitHub issues, and maintaining a skill catalog.

| Skill | Use it for | Boundary |
|---|---|---|
| [runtime-observability](skills/runtime-observability/SKILL.md) | Recorded timelines, tokens, repeated-call diagnosis | Post-run analysis; no live APM setup |
| [github-issue-agent](skills/github-issue-agent/SKILL.md) | Issue triage, verified replies, requested fixes and PRs | Issue-specific work; posting needs exact-text approval |
| [skill-health-audit](skills/skill-health-audit/SKILL.md) | Installed inventory, usage, overlap and reversible cleanup | No deletion based solely on missing or low usage |
| [skill-eval](skills/skill-eval/SKILL.md) | Trigger boundaries, behavioral cases, revision comparisons | Observed results; no simulated pass rates |

## Install

Each folder under `skills/` is a standalone skill. Copy the desired folder into your agent runtime's skill directory. Keep its scripts, references, examples, and metadata together. For Codex, a common personal location is `~/.codex/skills/<skill-name>`; use your configured skills location when different. Installing these does not require copying the entire repository or installing skill-creator again.

Commands in this README assume the repository root. Installed skills resolve script paths from their own directory. Bundled runtime, health-audit, and evaluation scripts use Python 3.10+ standard-library modules. Repository validation additionally uses PyYAML.

## Verify

```bash
python3 -m pip install -r requirements-dev.txt
python3 scripts/validate_skills.py
python3 -m unittest discover -s tests -v
```

The checks validate frontmatter, UI metadata, local links, evaluation schemas, log parsing, evidence handling, and reversible cleanup behavior in temporary directories. GitHub Actions runs the same checks on Python 3.10 and 3.13.

These checks do **not** prove model behavior. Each skill has positive and negative cases in `evals/evals.json`. Run them in your actual runtime, retain the observed artifacts, and use [skill-eval](skills/skill-eval/SKILL.md) to score the observations. Missing results remain incomplete.

## Contribute

Keep `SKILL.md` focused on routing, task decisions, and operational constraints. Put conditional procedures in linked references. Give new skills distinct trigger boundaries and realistic evaluation cases. Preserve existing authorization and user preferences; do not make a skill ask again for actions the user already approved.

Use synthetic fixtures. Keep credentials, private logs, generated cleanup backups, and evaluation outputs out of version control. See each skill's instructions for its execution boundaries.

## License

Apache-2.0. See [LICENSE](LICENSE).
