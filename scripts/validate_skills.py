#!/usr/bin/env python3
"""Validate this catalog's manifests, UI metadata, local links and evaluation suites."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/skill-eval/scripts"))
from score_evals import load_suite


def validate(root: Path = ROOT) -> list[str]:
    errors = []
    for skill in sorted((root / "skills").iterdir()):
        if not skill.is_dir() or skill.name.startswith("."):
            continue
        try:
            text = (skill / "SKILL.md").read_text()
            match = re.match(r"\A---\n(.*?)\n---(?:\n|$)", text, re.S)
            if not match:
                raise ValueError("Missing YAML frontmatter")
            meta = yaml.safe_load(match[1])
            if not isinstance(meta, dict) or meta.get("name") != skill.name or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", skill.name) or len(skill.name) > 64:
                raise ValueError("Manifest name must match the skill directory and naming rules")
            description = meta.get("description")
            if not isinstance(description, str) or not 1 <= len(description.strip()) <= 1024:
                raise ValueError("Description must contain 1–1024 characters")
            ui = yaml.safe_load((skill / "agents/openai.yaml").read_text())["interface"]
            if not isinstance(ui.get("display_name"), str) or not ui["display_name"].strip():
                raise ValueError("Missing UI display_name")
            if not isinstance(ui.get("short_description"), str) or not 25 <= len(ui["short_description"]) <= 64:
                raise ValueError("UI short_description must contain 25–64 characters")
            if not isinstance(ui.get("default_prompt"), str) or f"${skill.name}" not in ui["default_prompt"]:
                raise ValueError("UI default_prompt must mention $skill-name")
            suite = json.loads((skill / "evals/evals.json").read_text())
            cases = load_suite(suite)
            if suite["skill_name"] != skill.name or {case["should_trigger"] for case in cases} != {True, False}:
                raise ValueError("Evaluation suite must match the skill and include positive/negative cases")
            for case in cases:
                for filename in case.get("files", []):
                    if not (root / filename).is_file():
                        raise ValueError(f"Missing eval fixture: {filename}")
        except (OSError, ValueError, TypeError, KeyError, yaml.YAMLError) as exc:
            errors.append(f"{skill.name}: {exc}")
    for doc in root.rglob("*.md"):
        if ".git" in doc.parts:
            continue
        for target in re.findall(r"\[[^\]]*\]\(([^\s)]+)\)", doc.read_text()):
            parsed = urlsplit(target)
            if parsed.scheme or parsed.netloc or not parsed.path:
                continue
            path = (doc.parent / unquote(parsed.path)).resolve()
            if not path.exists():
                errors.append(f"{doc.relative_to(root)}: broken local link {target}")
    return errors


if __name__ == "__main__":
    errors = validate()
    print("\n".join(errors) if errors else "All skill manifests, UI metadata, local links and eval suites are valid.")
    sys.exit(bool(errors))
