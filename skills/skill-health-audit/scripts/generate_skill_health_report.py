#!/usr/bin/env python3
"""Audit a real skill catalog; missing telemetry never counts as zero usage."""
from __future__ import annotations

import argparse
import json
import re
import shlex
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
RISK_WORDS = ("vetter", "security", "incident", "compliance", "emergency", "migration", "backup", "restore")


@dataclass
class SkillRow:
    name: str
    calls_7d: int | None = None
    calls_30d: int | None = None
    calls_90d: int | None = None
    last_used_days: int | None = None
    failure_rate: float | None = None
    corrections: int | None = None
    token_share: float | None = None
    covered_by: tuple[str, ...] = ()
    protected: bool = False


def parse_skill(row: dict[str, Any]) -> SkillRow:
    name = row.get("name")
    if not isinstance(name, str) or not NAME.fullmatch(name) or len(name) > 64:
        raise ValueError(f"Invalid skill name: {name!r}")
    values: dict[str, Any] = {"name": name}
    for field in ("calls_7d", "calls_30d", "calls_90d", "last_used_days", "corrections"):
        value = row.get(field)
        if value is not None and (type(value) is not int or value < 0):
            raise ValueError(f"{name}.{field} must be a nonnegative integer or null")
        values[field] = value
    for field in ("failure_rate", "token_share"):
        value = row.get(field)
        if value is not None and (type(value) not in (int, float) or not 0 <= value <= 1):
            raise ValueError(f"{name}.{field} must be between 0 and 1 or null")
        values[field] = value
    covered = row.get("covered_by", [])
    if not isinstance(covered, list) or any(not isinstance(x, str) or not NAME.fullmatch(x) for x in covered):
        raise ValueError(f"{name}.covered_by must be a list of skill names")
    values["covered_by"] = tuple(covered)
    values["protected"] = row.get("protected", False)
    if type(values["protected"]) is not bool:
        raise ValueError(f"{name}.protected must be boolean")
    for small, large in (("calls_7d", "calls_30d"), ("calls_30d", "calls_90d")):
        if values[small] is not None and values[large] is not None and values[small] > values[large]:
            raise ValueError(f"{name}: {small} cannot exceed {large}")
    age = values["last_used_days"]
    for window in (7, 30, 90):
        calls = values[f"calls_{window}d"]
        if age is not None and calls is not None and age >= window and calls > 0:
            raise ValueError(f"{name}: last_used_days contradicts calls_{window}d")
    return SkillRow(**values)


def scan_catalog(root: Path) -> set[str]:
    if not root.is_dir():
        raise ValueError(f"Skills directory does not exist: {root}")
    return {
        p.name for p in root.iterdir()
        if p.is_dir() and not p.is_symlink() and not p.name.startswith(".")
        and NAME.fullmatch(p.name) and (p / "SKILL.md").is_file()
    }


def classify(skill: SkillRow, catalog: dict[str, SkillRow], keep: set[str]) -> tuple[str, str]:
    if skill.name in keep or skill.protected:
        return "keep", "用户 keep-list 或 protected 标记保护"
    risk = any(word in skill.name.lower() for word in RISK_WORDS)
    if risk:
        return "confirm", "低频高价值风险：安全、应急、迁移或恢复能力，需人工评估"
    if skill.calls_7d is not None and skill.calls_7d > 0:
        return "keep", f"近 7 天调用 {skill.calls_7d} 次"
    if skill.calls_30d is not None and skill.calls_30d >= 3:
        return "keep", f"近 30 天调用 {skill.calls_30d} 次"
    replacement = next((name for name in skill.covered_by if name != skill.name and name in catalog
                        and (catalog[name].calls_30d or 0) > 0), None)
    if skill.calls_30d == 0 and skill.last_used_days is not None and skill.last_used_days >= 60 and replacement:
        return "disable", f"{skill.last_used_days} 天未调用；输入声明由已安装且活跃的 {replacement} 覆盖（覆盖关系待复核）"
    return "confirm", "证据不足；未知数据不视为零调用，低频本身不证明冗余"


def render_disable_script(root: Path, names: list[str], backup_root: Path | None = None) -> str:
    root = root.resolve()
    backup_root = (backup_root or root.parent / f".{root.name}-disabled").resolve()
    if backup_root == root or root in backup_root.parents:
        raise ValueError("Backup directory must be outside the skills discovery root")
    if any(not NAME.fullmatch(name) for name in names):
        raise ValueError("Unsafe skill name in disable plan")
    # All untrusted values are shell-quoted. No mutation without an explicit --apply.
    lines = ["#!/usr/bin/env bash", "set -euo pipefail", "",
             'if [ "${1:-}" != "--apply" ]; then',
             '  echo "Review this script, then run with --apply to disable the listed skills."',
             "  exit 0", "fi", f"SKILLS_DIR={shlex.quote(str(root))}",
             f"BACKUP_ROOT={shlex.quote(str(backup_root))}",
             "NAMES=(" + " ".join(shlex.quote(name) for name in names) + ")",
             'if [ "${#NAMES[@]}" -eq 0 ]; then echo "No skills selected."; exit 0; fi',
             'for name in "${NAMES[@]}"; do',
             '  target="$SKILLS_DIR/$name"',
             '  if [ -L "$target" ] || [ ! -f "$target/SKILL.md" ]; then',
             '    echo "Refusing changed or missing skill: $name" >&2; exit 1', "  fi", "done",
             'mkdir -p "$BACKUP_ROOT"',
             'BACKUP_DIR=$(mktemp -d "$BACKUP_ROOT/batch.XXXXXXXX")',
             'RESTORE="$BACKUP_DIR/restore.sh"',
             "printf '%s\\n' '#!/usr/bin/env bash' 'set -euo pipefail' > \"$RESTORE\"",
             "printf 'SKILLS_DIR=%q\\nBACKUP_DIR=%q\\n' \"$SKILLS_DIR\" \"$BACKUP_DIR\" >> \"$RESTORE\"",
             'for name in "${NAMES[@]}"; do',
             '  mv "$SKILLS_DIR/$name" "$BACKUP_DIR/$name"',
             # Refuse restore collisions; preserve new installations and the backup.
             "  printf 'if [ -e \"$SKILLS_DIR/%s\" ] || [ -L \"$SKILLS_DIR/%s\" ]; then echo \"Restore collision: %s\" >&2; exit 1; fi\\n' \"$name\" \"$name\" \"$name\" >> \"$RESTORE\"",
             "  printf 'if [ -d \"$BACKUP_DIR/%s\" ]; then mv \"$BACKUP_DIR/%s\" \"$SKILLS_DIR/%s\"; fi\\n' \"$name\" \"$name\" \"$name\" >> \"$RESTORE\"",
             '  echo "Disabled: $name"', "done", 'chmod +x "$RESTORE"',
             'echo "Backup: $BACKUP_DIR"', 'echo "Rollback: bash \\"$RESTORE\\""']
    return "\n".join(lines) + "\n"


def generate(root: Path, dataset: dict[str, Any], scan_date: str, keep: set[str]) -> tuple[str, list[str]]:
    names = scan_catalog(root)
    raw_rows = dataset.get("skills", [])
    if not isinstance(raw_rows, list) or any(not isinstance(row, dict) for row in raw_rows):
        raise ValueError("Dataset must contain a skills array of objects")
    parsed = [parse_skill(row) for row in raw_rows]
    if len({row.name for row in parsed}) != len(parsed):
        raise ValueError("Dataset contains duplicate skill names")
    supplied = {row.name: row for row in parsed}
    catalog = {name: supplied.get(name, SkillRow(name)) for name in sorted(names)}
    buckets: dict[str, list[tuple[str, str]]] = {key: [] for key in ("disable", "keep", "confirm")}
    for name, row in catalog.items():
        bucket, reason = classify(row, catalog, keep)
        buckets[bucket].append((name, reason))
    groups = dataset.get("redundancy_groups", [])
    if not isinstance(groups, list):
        raise ValueError("redundancy_groups must be an array")
    valid_groups = []
    for group in groups:
        if not isinstance(group, dict) or not isinstance(group.get("skills"), list):
            raise ValueError("Each redundancy group must contain a skills array")
        members = group["skills"]
        if any(not isinstance(name, str) for name in members):
            raise ValueError("Redundancy group members must be skill names")
        if len(set(members)) >= 2 and all(name in catalog for name in members):
            valid_groups.append(group)
    known = [row for row in catalog.values() if row.calls_30d is not None]
    full_usage = all(all(getattr(row, field) is not None for field in
                         ("calls_7d", "calls_30d", "calls_90d", "last_used_days")) for row in catalog.values())
    lines = [f"# 📊 Skill 健康报告（{scan_date} 扫描）", "",
             f"- 总安装：{len(catalog)} 个（实际目录扫描，排除符号链接和隐藏目录）",
             f"- Confidence: {'medium' if catalog and full_usage else 'low'}",
             f"- 近 30 天被使用：{sum(row.calls_30d > 0 for row in known)} 个已知；{len(catalog) - len(known)} 个 unknown",
             f"- 合并候选：{len(valid_groups)} 组（输入声明，未自动验证）",
             "- 清理收益：unknown；未测量 context 或选择准确率，不生成收益百分比。", "",
             "## 建议停用（可恢复，执行前需确认）", ""]
    for key, title in (("disable", None), ("keep", "建议保留"), ("confirm", "需要你确认")):
        if title:
            lines.extend(["", f"## {title}", ""])
        lines.extend([f"- `{name}`：{reason}" for name, reason in buckets[key]] or ["- 无"])
    lines.extend(["", "## 建议合并（需复核能力差异）", ""])
    for group in valid_groups:
        lines.append(f"- {', '.join(group['skills'])}：{group.get('reason', '输入声明的重叠候选')}")
    if not valid_groups:
        lines.append("- 无已验证的合并证据")
    lines.extend(["", "## 数据与风险", "",
                  "- observed：安装目录；supplied：聚合使用量和覆盖关系；unknown：未提供的指标。",
                  "- 共现不等于重复；本脚本不从原始会话自动计算语义相似度或质量趋势。"])
    extras = set(supplied) - names
    if extras:
        lines.append(f"- 日志包含未安装条目（不计入决策）：{', '.join(sorted(extras))}")
    missing_keep = keep - names
    if missing_keep:
        lines.append(f"- keep-list 中未安装：{', '.join(sorted(missing_keep))}")
    lines.extend(["", "| Skill | 7d | 30d | 90d | Last used (days) | Failure rate | Corrections | Token share |",
                  "|---|---|---|---|---|---|---|---|"])
    for row in catalog.values():
        values = [getattr(row, field) for field in ("calls_7d", "calls_30d", "calls_90d", "last_used_days", "failure_rate", "corrections", "token_share")]
        lines.append(f"| {row.name} | " + " | ".join("unknown" if value is None else str(value) for value in values) + " |")
    return "\n".join(lines) + "\n", [name for name, _ in buckets["disable"]]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skills-dir", type=Path, required=True)
    parser.add_argument("--logs", type=Path, help="Optional aggregate JSON dataset; not raw session logs")
    parser.add_argument("--keep", action="append", default=[], help="Protected skill name; repeatable")
    parser.add_argument("--scan-date", default=str(date.today()))
    parser.add_argument("--output-report", type=Path, required=True)
    parser.add_argument("--output-disable-script", type=Path, required=True)
    parser.add_argument("--backup-dir", type=Path, help="Backup root outside --skills-dir")
    args = parser.parse_args()
    try:
        date.fromisoformat(args.scan_date)
        dataset = json.loads(args.logs.read_text()) if args.logs else {}
        if not isinstance(dataset, dict):
            raise ValueError("Dataset must be a JSON object")
        report, names = generate(args.skills_dir, dataset, args.scan_date, set(args.keep))
        script = render_disable_script(args.skills_dir, names, args.backup_dir)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    for path, text in ((args.output_report, report), (args.output_disable_script, script)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    args.output_disable_script.chmod(0o755)
    print(f"Report: {args.output_report}; disable candidates: {len(names)}")
    print(f"Review script (not executed): {args.output_disable_script}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
