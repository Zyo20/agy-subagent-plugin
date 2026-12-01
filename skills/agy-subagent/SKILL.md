---
name: agy-subagent
description: Delegate self-contained coding, research, or second-opinion tasks to Google Antigravity CLI (`agy -p`) as a ToS-compliant subagent.
---

# Using the `agy-subagent` Tools

Use `agy_run` and `agy_models` to delegate discrete, self-contained tasks to the unmodified Google Antigravity CLI (`agy -p`), where Antigravity runs its own native agent loop and tools.

## When to Use
- Second-opinion code reviews, architecture critiques, or bug investigations using Antigravity models (e.g. Gemini 4 Neon/Hydrogen/Carbon or Claude 5.5 via Antigravity).
- Self-contained implementation or research tasks delegated to a workspace directory.

## How to Call
1. Call `agy_models` if you want to inspect the exact currently available model IDs (e.g. `gemini-4-neon-high`, `gemini-4-hydrogen-medium`).
2. Call `agy_run` with:
   - `prompt`: clear, self-contained task description and expected deliverable.
   - `cwd`: target workspace directory (optional; defaults to current directory).
   - `mode`: `"plan"` (read-only/planning, default), `"accept-edits"`, or `"auto"`.
   - `model`: optional exact ID from `agy_models`.
   - `conversation_id`: pass the ID from a prior `agy_run` result to continue the same Antigravity session.

## ToS Boundary
- Always use `agy_run` as a genuine subagent/tool call for your own single-user account.
- Do not use it to proxy another agent's raw message loop or share one personal Antigravity subscription across multiple users.
