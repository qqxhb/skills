# Skill Health Audit

Audit an actual installed-skills directory and generate a reviewable, reversible cleanup plan. See [SKILL.md](SKILL.md) and [methodology/input schema](references/methodology.md).

Structure-only audit from the repository root:

```bash
python3 skills/skill-health-audit/scripts/generate_skill_health_report.py \
  --skills-dir skills \
  --output-report /tmp/skill-health-report.md \
  --output-disable-script /tmp/disable-skills.sh
```

Add aggregated usage data and a keep-list:

```bash
python3 skills/skill-health-audit/scripts/generate_skill_health_report.py \
  --skills-dir skills \
  --logs skills/skill-health-audit/examples/sample-skill-usage.json \
  --keep github-issue-agent \
  --scan-date 2026-12-03 \
  --output-report /tmp/skill-health-report.md \
  --output-disable-script /tmp/disable-skills.sh
```

The sample is synthetic and is not real repository usage. Missing usage is unknown. The script rejects inconsistent counters and unsafe names, excludes uninstalled log entries, and only suggests disabling when an inactive skill has an installed active replacement declared in the input. Coverage claims still require review.

Generating the script does not execute it. After confirmation of the exact plan, `bash /tmp/disable-skills.sh --apply` moves selected folders to unique backups outside the skills discovery directory and generates `restore.sh`. The default backup root is a sibling named `.<skills-directory-name>-disabled`; `--backup-dir` can select another location outside the discovery root. Restore refuses to overwrite newly installed skills. Use package lifecycle tools for package-managed plugins.

The script consumes aggregate metrics, not arbitrary raw session logs. It does not automatically measure semantic overlap, quality trends, context savings, or selection accuracy. Such values must be measured separately or left unknown.

For regression checks, see the [root README](../../README.md). Cleanup tests execute only inside temporary fixture directories.
