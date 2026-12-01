"""Hermes Agent plugin registering ToS-compliant ``agy -p`` subagent tools."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from .runner import AGY_MODELS_SCHEMA, AGY_RUN_SCHEMA, list_agy_models, run_agy_task

logger = logging.getLogger(__name__)
_PLUGIN_ROOT = Path(__file__).resolve().parent


def _make_run_handler(default_model: str, default_mode: str, default_timeout: int):
    def handle_agy_run(args: dict[str, Any], **kwargs: Any) -> str:
        del kwargs
        try:
            payload = args if isinstance(args, dict) else {}
            result = run_agy_task(
                prompt=str(payload.get("prompt") or ""),
                model=str(payload.get("model") or default_model or "").strip() or None,
                cwd=payload.get("cwd"),
                mode=str(payload.get("mode") or default_mode or "plan"),
                conversation_id=payload.get("conversation_id"),
                add_dirs=payload.get("add_dirs"),
                sandbox=bool(payload.get("sandbox", False)),
                json_schema=payload.get("json_schema"),
                timeout_seconds=int(payload.get("timeout_seconds") or default_timeout or 300),
            )
            return json.dumps(result, ensure_ascii=False)
        except Exception as exc:
            logger.debug("agy_run handler error: %s", exc, exc_info=True)
            return json.dumps({"ok": False, "status": "ERROR", "error": str(exc)}, ensure_ascii=False)

    return handle_agy_run


def _handle_agy_models(args: dict[str, Any], **kwargs: Any) -> str:
    del args, kwargs
    try:
        return json.dumps(list_agy_models(), ensure_ascii=False)
    except Exception as exc:
        logger.debug("agy_models handler error: %s", exc, exc_info=True)
        return json.dumps({"ok": False, "error": str(exc), "models": []}, ensure_ascii=False)


def register(ctx: Any) -> None:
    """Register ``agy_run``, ``agy_models``, and the bundled ``agy-subagent`` skill."""
    default_model = str(ctx.get_config("default_model", default="") or "").strip()
    default_mode = str(ctx.get_config("default_mode", default="plan") or "plan").strip()
    try:
        default_timeout = int(ctx.get_config("default_timeout", default=300) or 300)
    except (TypeError, ValueError):
        default_timeout = 300

    ctx.register_tool(
        name="agy_run",
        toolset="antigravity",
        schema=AGY_RUN_SCHEMA,
        handler=_make_run_handler(default_model, default_mode, default_timeout),
        description=AGY_RUN_SCHEMA["description"],
    )
    ctx.register_tool(
        name="agy_models",
        toolset="antigravity",
        schema=AGY_MODELS_SCHEMA,
        handler=_handle_agy_models,
        description=AGY_MODELS_SCHEMA["description"],
    )

    skill_md = _PLUGIN_ROOT / "skills" / "agy-subagent" / "SKILL.md"
    if skill_md.is_file() and hasattr(ctx, "register_skill"):
        ctx.register_skill("agy-subagent", skill_md)
