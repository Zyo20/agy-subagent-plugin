"""Zero-dependency runner for Google Antigravity CLI headless mode (``agy -p``).

Invokes the unmodified ``agy`` binary via ``subprocess.run(..., shell=False)`` as a
ToS-compliant subagent/tool backend for Hermes Agent and Claude Code.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

_VALID_MODES = ("plan", "auto", "accept-edits")
_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
_SPINNER_RE = re.compile(r"^[\r\s⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏]+")
_MIN_TIMEOUT_SECONDS = 5
_MAX_TIMEOUT_SECONDS = 1800

AGY_RUN_SCHEMA: dict[str, Any] = {
    "name": "agy_run",
    "description": (
        "Delegate a self-contained coding, debugging, research, or review task to the "
        "unmodified Google Antigravity CLI (`agy -p`) running its own native agent loop "
        "and tools. Returns the agent's final response, token usage, and a conversation_id "
        "you can pass back to continue the same Antigravity session."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "prompt": {
                "type": "string",
                "description": "Clear, self-contained task prompt for Antigravity to execute.",
            },
            "model": {
                "type": "string",
                "description": (
                    "Optional exact Antigravity model ID from `agy_models` "
                    "(e.g. 'gemini-4-neon-high', 'gemini-4-hydrogen-medium', 'claude-opus-5-5-high'). "
                    "Omit to use agy's default model."
                ),
            },
            "cwd": {
                "type": "string",
                "description": "Optional working directory for agy (defaults to current working directory).",
            },
            "mode": {
                "type": "string",
                "enum": ["plan", "auto", "accept-edits"],
                "description": (
                    "Antigravity execution mode: 'plan' (read-only/planning, default), "
                    "'accept-edits' (approve workspace file edits), or 'auto' (edits and safe commands)."
                ),
            },
            "conversation_id": {
                "type": "string",
                "description": "Optional conversation_id returned by a previous agy_run call to resume that session.",
            },
            "add_dirs": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Optional additional workspace directories to pass via --add-dir.",
            },
            "sandbox": {
                "type": "boolean",
                "description": "Run agy with terminal sandbox restrictions enabled (--sandbox).",
            },
            "json_schema": {
                "type": "string",
                "description": "Optional JSON schema string to enforce structured output (--json-schema).",
            },
            "timeout_seconds": {
                "type": "integer",
                "description": "Timeout in seconds (5-1800, default 300).",
            },
        },
        "required": ["prompt"],
    },
}

AGY_MODELS_SCHEMA: dict[str, Any] = {
    "name": "agy_models",
    "description": "List available Google Antigravity CLI models (`agy models`) for use with `agy_run`.",
    "parameters": {
        "type": "object",
        "properties": {},
    },
}


def resolve_agy_command(explicit: str | None = None) -> str | None:
    """Resolve the ``agy`` executable path without invoking a shell."""
    candidates = [
        (explicit or "").strip(),
        os.environ.get("AGY_CLI_PATH", "").strip(),
    ]
    for candidate in candidates:
        if not candidate:
            continue
        expanded = os.path.abspath(os.path.expanduser(candidate))
        if os.path.isfile(expanded) and os.access(expanded, os.X_OK):
            return expanded
        found = shutil.which(candidate)
        if found:
            return found

    found = shutil.which("agy")
    if found:
        return found

    local_bin = Path.home() / ".local" / "bin" / "agy"
    if local_bin.is_file() and os.access(local_bin, os.X_OK):
        return str(local_bin)
    return None


def _clean_line(line: str) -> str:
    text = _ANSI_RE.sub("", line)
    if "\r" in text:
        text = text.rsplit("\r", 1)[-1]
    return _SPINNER_RE.sub("", text).strip()


def parse_models_output(output: str) -> list[dict[str, str]]:
    """Parse ``agy models`` stdout into ``[{"id": ..., "label": ...}]``."""
    models: list[dict[str, str]] = []
    seen: set[str] = set()
    for raw_line in (output or "").splitlines():
        line = _clean_line(raw_line)
        if not line or line.lower().startswith("fetching available models"):
            continue
        parts = re.split(r"\t+|\s{2,}", line, maxsplit=1)
        model_id = parts[0].strip()
        if not model_id or " " in model_id or model_id in seen:
            continue
        label = parts[1].strip() if len(parts) > 1 and parts[1].strip() else model_id
        seen.add(model_id)
        models.append({"id": model_id, "label": label})
    return models


def _parse_json_envelope(stdout: str) -> dict[str, Any] | None:
    """Parse the final JSON envelope printed by ``agy -p --output-format json``."""
    text = (stdout or "").strip()
    if not text:
        return None
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    for line in reversed(text.splitlines()):
        candidate = line.strip()
        if not candidate.startswith("{"):
            continue
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            continue
    return None


def list_agy_models(
    *,
    command: str | None = None,
    timeout_seconds: float = 15.0,
) -> dict[str, Any]:
    """Run ``agy models`` and return available model IDs and labels."""
    binary = resolve_agy_command(command)
    if not binary:
        return {
            "ok": False,
            "error": "Could not find the `agy` CLI. Install Google Antigravity CLI or set AGY_CLI_PATH.",
            "models": [],
        }
    try:
        proc = subprocess.run(
            [binary, "models"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            stdin=subprocess.DEVNULL,
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"`agy models` timed out after {timeout_seconds}s.", "models": []}
    except OSError as exc:
        return {"ok": False, "error": f"Failed to run `agy models`: {exc}", "models": []}

    models = parse_models_output(proc.stdout)
    if proc.returncode != 0 and not models:
        err = (proc.stderr or proc.stdout or f"exit code {proc.returncode}").strip()
        return {"ok": False, "error": err, "models": []}
    return {"ok": True, "command": binary, "models": models}


def run_agy_task(
    *,
    prompt: str,
    model: str | None = None,
    cwd: str | None = None,
    mode: str = "plan",
    conversation_id: str | None = None,
    add_dirs: list[str] | None = None,
    sandbox: bool = False,
    json_schema: str | dict[str, Any] | None = None,
    timeout_seconds: int = 300,
    command: str | None = None,
) -> dict[str, Any]:
    """Run a single headless Antigravity CLI task (``agy -p --output-format json``)."""
    prompt_text = str(prompt or "").strip()
    if not prompt_text:
        return {"ok": False, "status": "ERROR", "error": "`prompt` must be a non-empty string."}

    binary = resolve_agy_command(command)
    if not binary:
        return {
            "ok": False,
            "status": "ERROR",
            "error": "Could not find the `agy` CLI. Install Google Antigravity CLI or set AGY_CLI_PATH.",
        }

    normalized_mode = str(mode or "plan").strip().lower() or "plan"
    if normalized_mode not in _VALID_MODES:
        return {
            "ok": False,
            "status": "ERROR",
            "error": f"Invalid mode {mode!r}; expected one of: {', '.join(_VALID_MODES)}.",
        }

    try:
        clamped_timeout = max(_MIN_TIMEOUT_SECONDS, min(_MAX_TIMEOUT_SECONDS, int(timeout_seconds)))
    except (TypeError, ValueError):
        clamped_timeout = 300

    effective_cwd: str | None = None
    if cwd:
        resolved_cwd = os.path.abspath(os.path.expanduser(str(cwd)))
        if not os.path.isdir(resolved_cwd):
            return {"ok": False, "status": "ERROR", "error": f"Working directory does not exist: {resolved_cwd}"}
        effective_cwd = resolved_cwd

    argv: list[str] = [
        binary,
        "-p",
        prompt_text,
        "--output-format",
        "json",
        "--disable-slash-commands",
        "--mode",
        normalized_mode,
        "--print-timeout",
        f"{clamped_timeout}s",
    ]

    model_id = str(model or "").strip()
    if model_id:
        argv.extend(["--model", model_id])

    conv_id = str(conversation_id or "").strip()
    if conv_id:
        argv.extend(["--conversation", conv_id])

    for extra_dir in add_dirs or ():
        dir_text = str(extra_dir or "").strip()
        if not dir_text:
            continue
        resolved_dir = os.path.abspath(os.path.expanduser(dir_text))
        if not os.path.isdir(resolved_dir):
            return {"ok": False, "status": "ERROR", "error": f"Additional directory does not exist: {resolved_dir}"}
        argv.extend(["--add-dir", resolved_dir])

    if sandbox:
        argv.append("--sandbox")

    if json_schema is not None:
        schema_str = json.dumps(json_schema) if isinstance(json_schema, dict) else str(json_schema).strip()
        if schema_str:
            argv.extend(["--json-schema", schema_str])

    try:
        proc = subprocess.run(
            argv,
            cwd=effective_cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            stdin=subprocess.DEVNULL,
            timeout=clamped_timeout + 15,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "status": "TIMEOUT",
            "error": f"`agy -p` timed out after {clamped_timeout}s.",
        }
    except OSError as exc:
        return {"ok": False, "status": "ERROR", "error": f"Failed to execute `agy -p`: {exc}"}

    envelope = _parse_json_envelope(proc.stdout)
    if envelope is not None:
        status = str(envelope.get("status") or ("SUCCESS" if proc.returncode == 0 else "ERROR"))
        error_msg = str(envelope.get("error") or "").strip()
        ok = proc.returncode == 0 and status.upper() == "SUCCESS" and not error_msg
        result: dict[str, Any] = {
            "ok": ok,
            "status": status,
            "response": str(envelope.get("response") or "").strip(),
            "conversation_id": str(envelope.get("conversation_id") or ""),
            "duration_seconds": envelope.get("duration_seconds"),
            "num_turns": envelope.get("num_turns"),
            "usage": envelope.get("usage") or {},
        }
        if "structured_output" in envelope:
            result["structured_output"] = envelope["structured_output"]
        if error_msg:
            result["error"] = error_msg
        elif not ok:
            stderr_text = (proc.stderr or "").strip()
            result["error"] = stderr_text or f"`agy -p` exited with code {proc.returncode} (status={status})."
        return result

    stdout_text = (proc.stdout or "").strip()
    stderr_text = (proc.stderr or "").strip()
    if proc.returncode == 0 and stdout_text:
        return {
            "ok": True,
            "status": "SUCCESS",
            "response": stdout_text,
            "conversation_id": conv_id,
            "usage": {},
        }
    return {
        "ok": False,
        "status": "ERROR",
        "error": stderr_text or stdout_text or f"`agy -p` exited with code {proc.returncode}.",
    }
