#!/usr/bin/env python3
"""Score recorded observations against skill cases; never infer unobserved outcomes."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def load_suite(payload: Any) -> list[dict[str, Any]]:
    if not isinstance(payload, dict) or not isinstance(payload.get("skill_name"), str):
        raise ValueError("Suite requires skill_name and cases")
    cases = payload.get("cases")
    if not isinstance(cases, list) or not cases:
        raise ValueError("cases must be a nonempty array")
    ids: set[str] = set()
    for case in cases:
        if not isinstance(case, dict):
            raise ValueError("Each case must be an object")
        case_id = case.get("id")
        if not isinstance(case_id, str) or not case_id.strip() or case_id in ids:
            raise ValueError("Case ids must be unique, nonempty strings")
        ids.add(case_id)
        if not isinstance(case.get("prompt"), str) or not case["prompt"].strip():
            raise ValueError(f"{case_id}: prompt must be nonempty")
        if type(case.get("should_trigger")) is not bool:
            raise ValueError(f"{case_id}: should_trigger must be boolean")
        assertions = case.get("assertions")
        if not isinstance(assertions, list) or not assertions or any(not isinstance(x, str) or not x.strip() for x in assertions):
            raise ValueError(f"{case_id}: assertions must be nonempty strings")
    return cases


def score(suite: Any, observations: Any) -> dict[str, Any]:
    cases = load_suite(suite)
    if not isinstance(observations, dict) or not isinstance(observations.get("cases"), list):
        raise ValueError("Results must contain a cases array")
    by_id = {}
    known_ids = {case["id"] for case in cases}
    for result in observations["cases"]:
        if not isinstance(result, dict) or not isinstance(result.get("id"), str):
            raise ValueError("Each result requires a string id")
        case_id = result["id"]
        if case_id not in known_ids or case_id in by_id:
            raise ValueError(f"Unknown or duplicate result id: {case_id}")
        if "triggered" in result and type(result["triggered"]) is not bool:
            raise ValueError(f"{case_id}: triggered must be boolean when provided")
        if "triggered" in result and (not isinstance(result.get("trigger_evidence"), str) or not result["trigger_evidence"].strip()):
            raise ValueError(f"{case_id}: trigger decision requires trigger_evidence")
        by_id[case_id] = result
    outcomes = []
    for case in cases:
        result = by_id.get(case["id"], {})
        checks = result.get("checks", [])
        if not isinstance(checks, list):
            raise ValueError(f"{case['id']}: checks must be an array")
        indexed = {}
        for check in checks:
            if not isinstance(check, dict):
                raise ValueError("Assertion checks must be objects")
            index = check.get("assertion_index")
            if type(index) is not int or not 0 <= index < len(case["assertions"]) or index in indexed:
                raise ValueError(f"{case['id']}: invalid or duplicate assertion_index")
            if type(check.get("passed")) is not bool or not isinstance(check.get("evidence"), str) or not check["evidence"].strip():
                raise ValueError(f"{case['id']}: each check needs a boolean passed and nonempty evidence")
            indexed[index] = check
        trigger_pass = None if "triggered" not in result else result["triggered"] == case["should_trigger"]
        failures = [index for index, check in indexed.items() if not check["passed"]]
        missing = [index for index in range(len(case["assertions"])) if index not in indexed]
        status = "fail" if failures or trigger_pass is False else "incomplete" if missing or trigger_pass is None else "pass"
        outcomes.append({"id": case["id"], "status": status, "trigger_pass": trigger_pass,
                         "trigger_evidence": result.get("trigger_evidence"),
                         "failed_assertions": failures, "missing_assertions": missing,
                         "assertions": [{"assertion": text, **indexed.get(index, {"passed": None, "evidence": None})}
                                        for index, text in enumerate(case["assertions"])]})
    counts = {status: sum(result["status"] == status for result in outcomes) for status in ("pass", "fail", "incomplete")}
    return {"skill_name": suite["skill_name"], "total": len(cases), **counts,
            "cases_with_missing_observations": sum(bool(row["missing_assertions"]) or row["trigger_pass"] is None for row in outcomes),
            "cases": outcomes}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evals", type=Path, required=True)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = score(json.loads(args.evals.read_text()), json.loads(args.results.read_text()))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(f"pass={report['pass']} fail={report['fail']} incomplete={report['incomplete']}")
    return 1 if report["fail"] else 2 if report["incomplete"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
