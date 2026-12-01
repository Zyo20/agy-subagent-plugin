# `agy-subagent` — ToS-Compliant Antigravity CLI Subagent Plugin for Hermes Agent & Claude Code

Delegates self-contained coding, debugging, review, and research tasks to the **unmodified Google Antigravity CLI (`agy -p`)** running its own native agent loop and tools.

## Why This Exists (ToS Compliance)
Google's Antigravity FAQ explicitly permits running the unmodified Antigravity CLI in headless mode (`agy -p`) and calling it as a **tool or subagent** from another harness (for single-user personal use), while prohibiting repurposing Antigravity as a raw model proxy for an external agent loop.

This plugin:
- Invokes unmodified `agy -p --output-format json` (`shell=False`, zero external Python dependencies).
- Lets Antigravity run its own native agent loop, tools, and conversation sessions (`--conversation <id>`).
- Never extracts OAuth tokens, never spoofs headers, and never passes `--dangerously-skip-permissions`.
- Defaults to `mode="plan"` (safe read-only/planning) unless the caller explicitly requests `accept-edits` or `auto`.

## Prerequisites
- Google Antigravity CLI (`agy`) installed and signed in interactively (`agy`).
- Python 3.10+.
- Single-user personal use (do not share one personal Antigravity account across multiple users).

## Tools Provided
- **`agy_run`**: Runs a self-contained task via `agy -p --output-format json`. Supports `prompt`, `model`, `cwd`, `mode` (`plan` | `accept-edits` | `auto`), `conversation_id`, `add_dirs`, `sandbox`, `json_schema`, and `timeout_seconds`.
- **`agy_models`**: Lists exact available model IDs from `agy models`.

---

## Install in Hermes Agent
```bash
hermes plugins install Zyo20/agy-subagent-plugin --enable
```
Or validate/test locally:
```bash
hermes plugins validate /path/to/agy-subagent-plugin
hermes plugins doctor /path/to/agy-subagent-plugin
```

## Install in Claude Code
### Option A: Load as a Claude Code plugin
```bash
claude --plugin-dir /path/to/agy-subagent-plugin
```
This registers the `agy-subagent` MCP server (`.mcp.json`), the `@antigravity` subagent (`agents/antigravity.md`), and the `agy-subagent` skill (`skills/agy-subagent/SKILL.md`).

### Option B: Register the MCP server directly
```bash
claude mcp add agy-subagent -- python3 /path/to/agy-subagent-plugin/mcp_server.py
```

## Environment Variables
- `AGY_CLI_PATH`: optional explicit path to the `agy` binary if it is not on `PATH`.
