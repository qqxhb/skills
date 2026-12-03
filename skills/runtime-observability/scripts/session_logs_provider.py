#!/usr/bin/env python3
"""Helpers for resolving raw session logs from pluggable providers."""

from __future__ import annotations

import json
import re
import shlex
import subprocess
from pathlib import Path
from typing import Any


def resolve_memory_path(session_id: str, memory_root: Path) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", session_id):
        raise ValueError("session id must contain only letters, digits, underscores or hyphens")
    direct_matches = sorted(memory_root.glob(f"**/session_memory_{session_id}.jsonl"))
    if len(direct_matches) > 1:
        raise ValueError(f"Ambiguous session id {session_id}; use --input with the intended file")
    if direct_matches:
        return direct_matches[0]
    raise FileNotFoundError(
        f"Could not resolve session id {session_id} under {memory_root}"
    )


def build_provider_command(provider_command: str, session_id: str) -> list[str]:
    # Split the trusted template first so an id cannot inject additional arguments.
    parts = shlex.split(provider_command)
    if not parts:
        raise ValueError("provider command must not be empty")
    if "{session_id}" in provider_command:
        return [part.replace("{session_id}", session_id) for part in parts]
    return parts + ["--session-id", session_id]


def parse_provider_stdout(stdout: str) -> Any:
    stripped = stdout.strip()
    if not stripped:
        raise ValueError("session_logs provider returned empty output")

    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        # A JSONL stream commonly starts with '{', just like a JSON object.
        return [json.loads(line) for line in stripped.splitlines() if line.strip()]


def fetch_provider_payload(
    session_id: str,
    provider_command: str,
    timeout_sec: int = 30,
) -> tuple[Any, str]:
    command = build_provider_command(provider_command, session_id)
    completed = subprocess.run(
        command,
        capture_output=True,
        text=True,
        timeout=timeout_sec,
        check=False,
    )
    if completed.returncode != 0:
        stderr = completed.stderr.strip() or "unknown provider error"
        raise RuntimeError(
            f"session_logs provider failed for session {session_id}: {stderr}"
        )
    payload = parse_provider_stdout(completed.stdout)
    return payload, "provider:" + " ".join(command)
