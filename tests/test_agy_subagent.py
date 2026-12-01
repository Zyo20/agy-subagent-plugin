"""Unit and protocol tests for the agy-subagent Hermes & Claude Code plugin."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PLUGIN_ROOT = Path(__file__).resolve().parent.parent


def _load_plugin():
    if "agy_subagent_pkg" in sys.modules:
        return sys.modules["agy_subagent_pkg"]
    spec = importlib.util.spec_from_file_location(
        "agy_subagent_pkg",
        PLUGIN_ROOT / "__init__.py",
        submodule_search_locations=[str(PLUGIN_ROOT)],
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["agy_subagent_pkg"] = mod
    spec.loader.exec_module(mod)
    return mod


def _load_mcp_server():
    if "agy_subagent_mcp" in sys.modules:
        return sys.modules["agy_subagent_mcp"]
    spec = importlib.util.spec_from_file_location("agy_subagent_mcp", PLUGIN_ROOT / "mcp_server.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["agy_subagent_mcp"] = mod
    spec.loader.exec_module(mod)
    return mod


class RunnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _load_plugin()
        from agy_subagent_pkg import runner

        cls.runner = runner

    def test_parse_models_output_strips_spinner_and_ansi(self):
        raw = (
            "\r\x1b[36m⠋ Fetching available models...\x1b[0m\n"
            "\r⠙ Fetching available models...\r"
            "gemini-4-neon-high             Gemini 4 Neon (High)\n"
            "gemini-4-hydrogen-low\tGemini 4 Hydrogen (Low)\n"
            "gemini-4-neon-high             Gemini 4 Neon (High)\n"
        )
        models = self.runner.parse_models_output(raw)
        self.assertEqual(
            models,
            [
                {"id": "gemini-4-neon-high", "label": "Gemini 4 Neon (High)"},
                {"id": "gemini-4-hydrogen-low", "label": "Gemini 4 Hydrogen (Low)"},
            ],
        )

    def test_run_agy_task_builds_safe_argv_and_parses_json_envelope(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fake_envelope = {
                "conversation_id": "conv-abc",
                "status": "SUCCESS",
                "response": "All tests pass.\n",
                "duration_seconds": 4.2,
                "num_turns": 1,
                "usage": {"input_tokens": 100, "output_tokens": 20, "total_tokens": 120},
                "structured_output": {"ok": True},
            }
            fake_completed = subprocess.CompletedProcess(
                args=[], returncode=0, stdout=json.dumps(fake_envelope), stderr=""
            )
            with (
                mock.patch.object(self.runner, "resolve_agy_command", return_value="/usr/local/bin/agy"),
                mock.patch("subprocess.run", return_value=fake_completed) as run_mock,
            ):
                res = self.runner.run_agy_task(
                    prompt="Review auth flow",
                    model="gemini-4-hydrogen-low",
                    cwd=tmpdir,
                    mode="plan",
                    conversation_id="conv-prev",
                    add_dirs=[tmpdir],
                    sandbox=True,
                    json_schema={"type": "object"},
                    timeout_seconds=120,
                )

            argv = run_mock.call_args.args[0]
            self.assertEqual(argv[0], "/usr/local/bin/agy")
            self.assertIn("-p", argv)
            self.assertIn("--output-format", argv)
            self.assertIn("json", argv)
            self.assertIn("--disable-slash-commands", argv)
            self.assertIn("--model", argv)
            self.assertIn("gemini-4-hydrogen-low", argv)
            self.assertIn("--conversation", argv)
            self.assertIn("conv-prev", argv)
            self.assertIn("--add-dir", argv)
            self.assertIn("--sandbox", argv)
            self.assertIn("--json-schema", argv)
            self.assertNotIn("--dangerously-skip-permissions", argv)

            self.assertTrue(res["ok"])
            self.assertEqual(res["conversation_id"], "conv-abc")
            self.assertEqual(res["response"], "All tests pass.")
            self.assertEqual(res["structured_output"], {"ok": True})
            self.assertEqual(res["usage"]["total_tokens"], 120)

    def test_run_agy_task_validation_and_error_paths(self):
        self.assertFalse(self.runner.run_agy_task(prompt="   ")["ok"])
        self.assertFalse(self.runner.run_agy_task(prompt="hi", mode="invalid")["ok"])
        self.assertFalse(self.runner.run_agy_task(prompt="hi", cwd="/nonexistent/path/xyz")["ok"])

        with mock.patch.object(self.runner, "resolve_agy_command", return_value=None):
            res = self.runner.run_agy_task(prompt="hi")
            self.assertFalse(res["ok"])
            self.assertIn("agy", res["error"])

        with (
            mock.patch.object(self.runner, "resolve_agy_command", return_value="/usr/local/bin/agy"),
            mock.patch("subprocess.run", side_effect=subprocess.TimeoutExpired(cmd=["agy"], timeout=10)),
        ):
            res = self.runner.run_agy_task(prompt="hi", timeout_seconds=10)
            self.assertFalse(res["ok"])
            self.assertEqual(res["status"], "TIMEOUT")


class HermesRegistrationTests(unittest.TestCase):
    def test_register_wires_tools_and_skill(self):
        plugin = _load_plugin()
        tools: dict[str, dict] = {}
        skills: dict[str, Path] = {}

        class FakeCtx:
            def get_config(self, key, default=None):
                return {"default_model": "gemini-4-hydrogen-low", "default_mode": "plan", "default_timeout": 90}.get(
                    key, default
                )

            def register_tool(self, *, name, toolset, schema, handler, description=""):
                tools[name] = {"toolset": toolset, "schema": schema, "handler": handler, "description": description}

            def register_skill(self, name, path):
                skills[name] = path

        plugin.register(FakeCtx())
        self.assertEqual(set(tools.keys()), {"agy_run", "agy_models"})
        self.assertIn("agy-subagent", skills)
        self.assertTrue(skills["agy-subagent"].is_file())

        with mock.patch.object(plugin, "run_agy_task", return_value={"ok": True, "response": "PONG"}) as run_mock:
            out = json.loads(tools["agy_run"]["handler"]({"prompt": "Say PONG"}, session_id="s1"))
        self.assertEqual(out, {"ok": True, "response": "PONG"})
        self.assertEqual(run_mock.call_args.kwargs["model"], "gemini-4-hydrogen-low")
        self.assertEqual(run_mock.call_args.kwargs["timeout_seconds"], 90)


class McpServerTests(unittest.TestCase):
    def test_rpc_handlers_and_stdio_smoke(self):
        mcp = _load_mcp_server()
        init = mcp.handle_rpc_message({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}})
        self.assertEqual(init["result"]["protocolVersion"], "2025-03-26")
        self.assertIsNone(mcp.handle_rpc_message({"jsonrpc": "2.0", "method": "notifications/initialized"}))

        listed = mcp.handle_rpc_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = [t["name"] for t in listed["result"]["tools"]]
        self.assertEqual(names, ["agy_run", "agy_models"])

        with mock.patch.object(mcp, "run_agy_task", return_value={"ok": True, "response": "OK"}):
            called = mcp.handle_rpc_message({
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "agy_run", "arguments": {"prompt": "hi"}},
            })
        self.assertFalse(called["result"]["isError"])
        self.assertEqual(json.loads(called["result"]["content"][0]["text"])["response"], "OK")

        # Real stdio subprocess check
        req_lines = (
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}}) + "\n"
            + json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}) + "\n"
        )
        proc = subprocess.run(
            [sys.executable, str(PLUGIN_ROOT / "mcp_server.py")],
            input=req_lines,
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
        responses = [json.loads(line) for line in proc.stdout.strip().splitlines()]
        self.assertEqual(len(responses), 2)
        self.assertEqual(responses[0]["result"]["serverInfo"]["name"], "agy-subagent")
        self.assertEqual([t["name"] for t in responses[1]["result"]["tools"]], ["agy_run", "agy_models"])


if __name__ == "__main__":
    unittest.main()
