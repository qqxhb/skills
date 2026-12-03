---
name: skill-health-audit
description: Audit an installed skills directory for usage, overlapping capabilities, and cleanup candidates. Use for “audit my skills”, “帮我清理 skills”, pruning, or merging skills; not ordinary skill authoring or document editing.
---

# Skill Health Audit

Produce an evidence-based inventory and cleanup plan. Analysis does not authorize changing installed skills.

## Inputs and evidence

Scan the chosen installed-skills directory. Accept an optional keep-list and aggregate usage JSON; see [methodology and input schema](references/methodology.md). Without telemetry, perform a structure-only audit with low confidence.

The bundled script consumes **aggregated signals**, not raw session logs. It scans direct, non-hidden skill subdirectories and excludes symlinks. For nested/vendor-managed installations, identify the correct roots and their manager before proposing cleanup.

Resolve script paths from this skill's installation directory:

```bash
python3 <skill-dir>/scripts/generate_skill_health_report.py \
  --skills-dir <installed-skills> \
  --output-report <report.md> \
  --output-disable-script <disable.sh>
```

Add `--logs <aggregate.json>` for usage data and repeat `--keep <name>` to protect skills. Merely generating a plan does not execute it.

## Decide

- Preserve `unknown`: missing usage is not zero usage, and last used today is `0` days.
- Consider unique capability, failure/correction evidence, replacement availability, and user preferences. Low usage alone does not prove low value.
- Treat description similarity, keyword overlap, and co-invocation as candidates, not verified duplication. Check whether capabilities are complementary before recommending a merge.
- Protect keep-list entries and flag safety, incident, migration, backup, and recovery skills as potentially low-frequency/high-value. Name keywords are a fallback, not a complete risk assessment.
- Label input-provided coverage claims as supplied evidence until checked. The script only suggests disabling an inactive skill if its claimed replacement is installed and active.
- Never invent context savings, accuracy gains, or quality trends. Measure them or use `unknown`.

## Report and execution

Report installed counts, known/unknown usage, disable/merge/keep/confirm recommendations, reasons, risks, and confidence. Do not include uninstalled log entries as installed skills.

Generate a reversible disable script for concrete candidates. Before executing, show exact affected names and backup/restore paths and obtain confirmation for this plan, unless already explicitly approved. Never hard-delete during an audit.

The script requires `--apply`, preflights targets, moves backups outside the discovery root, and creates `restore.sh`. Recheck any changed plan. Restoring must refuse to overwrite a new installation. Do not use the generated moves for package-managed plugins; use their supported lifecycle tools.
