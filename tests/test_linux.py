"""Offline CLI integration tests. The fake codex never contacts a real thread."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid

SOURCE = Path(__file__).resolve().parents[1] / "skills/model-bounce/scripts/model_bounce.py"
ASTRA, SOL = "gpt-6.3-astra", "gpt-6.2-sol"


class LinuxTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="bounce ' $ ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.script = self.root / "model_bounce.py"
        shutil.copyfile(SOURCE, self.script)
        self.sid, self.tid = str(uuid.uuid4()), str(uuid.uuid4())
        self.env = dict(os.environ, CODEX_HOME=temp.name, CODEX_THREAD_ID=self.sid,
                        TMPDIR=temp.name, PATH=temp.name, HOME=temp.name)
        self.hooks = self.root / "hooks.json"
        self.queue = self.root / "queue"
        cli = self.root / "codex"
        cli.write_text('#!/bin/sh\nprintf "%s\\n" "$@" >> "$CODEX_HOME/queue"\nexit "${FAIL:-0}"\n')
        cli.chmod(0o700)
        self.log = self.root / "sessions" / f"rollout-test-{self.sid}.jsonl"
        self.log.parent.mkdir()
        self.event = dict(hook_event_name="Stop", session_id=self.sid, turn_id=self.tid,
                          transcript_path=str(self.log), last_assistant_message="正常")
        self.settings(ASTRA, "max")
        self.turn(ASTRA, "max")

    def cli(self, *args, ok=True, stdin=""):
        proc = subprocess.run([sys.executable, "-I", "-S", self.script, *args],
                              input=stdin, env=self.env, cwd=self.root, text=True, capture_output=True)
        self.assertEqual(proc.returncode == 0, ok, proc.stderr)
        return proc.stdout

    def record(self, kind, **payload):
        with self.log.open("a") as f:
            print(json.dumps(dict(timestamp="test", ordinal=1, type=kind, payload=payload)), file=f)

    def settings(self, model, effort):
        self.record("event_msg", type="thread_settings_applied", thread_id=self.sid,
                    thread_settings=dict(model=model, reasoning_effort=effort))

    def turn(self, model, effort):
        self.record("turn_context", turn_id=self.tid, cwd=str(self.root), model=model, effort=effort)

    def guard(self, block=False, **changes):
        before = self.queue.read_bytes() if self.queue.exists() else None
        event = dict(self.event, **changes)
        result = json.loads(self.cli("guard", stdin=json.dumps(event)))
        if block:
            self.assertEqual(result["decision"], "block")
            self.assertIn("[bounce:auto] $model-bounce", result["reason"])
        else:
            self.assertEqual(result, {})
        self.assertEqual(before, self.queue.read_bytes() if self.queue.exists() else None)

    def test_enable_quoted_path_and_disable(self):
        other = dict(type="command", command="keep")
        original = {"hooks": {"Stop": [{"hooks": [other]}], "SessionStart": [{"hooks": [other]}]}}
        self.hooks.write_text(json.dumps(original))
        self.cli("enable")
        saved = self.hooks.read_bytes()
        self.cli("enable")
        self.assertEqual(saved, self.hooks.read_bytes())
        command = json.loads(saved)["hooks"]["Stop"][-1]["hooks"][0]["command"]
        self.turn(SOL, "low")
        answer = subprocess.check_output(["/bin/sh", "-c", command], input=json.dumps(self.event),
                                         text=True, env=self.env)
        self.assertEqual(json.loads(answer)["decision"], "block")
        self.cli("disable")
        self.cli("disable")
        self.assertEqual(json.loads(self.hooks.read_bytes()), original)
        self.assertEqual(len(list(self.root.glob("*.bak"))), 2)

    def test_missing_or_invalid_config(self):
        self.cli("disable")
        self.assertFalse(self.hooks.exists())
        self.cli("enable")
        self.assertEqual(len(json.loads(self.hooks.read_bytes())["hooks"]["Stop"]), 1)
        self.hooks.write_text("{")
        self.cli("enable", ok=False)
        self.assertEqual(self.hooks.read_text(), "{")

    def test_signature(self):
        self.guard()
        self.guard(last_assistant_message="当前模型：GPT-6.3 Astra（`gpt-6.3-astra`）")
        self.guard(last_assistant_message="当前模型：GPT-6（Codex）\n仅引用")
        self.guard(True, last_assistant_message="**当前模型：GPT-6（Codex）**")

    def test_usage(self):
        self.record("token_usage_record", thread_id="other", turn_id=self.tid, model=SOL)
        self.guard()
        self.record("token_usage_record", thread_id=self.sid, turn_id=self.tid, model=SOL)
        self.guard(True)

    def test_loop_and_identity(self):
        self.turn(SOL, "low")
        self.guard(True)
        self.guard(stop_hook_active=True)
        self.guard(agent_type="subagent")
        self.guard(hook_event_name="SessionStart")
        self.guard(turn_id=str(uuid.uuid4()))
        self.guard(session_id=str(uuid.uuid4()))
        self.record("event_msg", type="user_message", message="[bounce:back] $model-bounce")
        self.guard()

    def test_settings_change_and_stale_turn(self):
        self.turn(SOL, "low")
        self.settings(ASTRA, "high")
        self.guard()
        self.settings(ASTRA, "max")
        self.guard()
        self.tid = str(uuid.uuid4())
        self.turn(SOL, "low")
        self.guard()
        self.guard(True, turn_id=self.tid)

    def test_desktop_transition(self):
        self.tid = str(uuid.uuid4())
        self.record("event_msg", type="task_started", turn_id=self.tid)
        self.record("response_item", role="user", type="message",
                    content=[dict(type="input_text", text="[bounce:done] $model-bounce")])
        self.turn(SOL, "low")
        self.guard(turn_id=self.tid)
        self.tid = str(uuid.uuid4())
        self.turn(SOL, "low")
        self.record("response_item", role="assistant", type="message",
                    content=[dict(type="output_text", text="[bounce:auto] $model-bounce")])
        self.guard(True, turn_id=self.tid)
        self.record("response_item", role="user", type="message",
                    content=[dict(type="input_text", text="[bounce:auto] $model-bounce")])
        self.guard(turn_id=self.tid)

    def test_malformed(self):
        self.assertEqual(json.loads(self.cli("guard", stdin="oops")), {})
        self.log.write_text('{"type":"turn_context",')
        self.guard()
        self.cli("read", ok=False)

    def test_round_trip_and_duplicate(self):
        self.assertEqual(json.loads(self.cli("read"))["thread"], self.sid)
        self.cli("out", ASTRA, "max", ok=False)
        self.settings(SOL, "low")
        self.cli("out", ASTRA, "medium", ok=False)
        self.assertFalse(self.queue.exists())
        self.cli("out", ASTRA, "max")
        self.cli("out", ASTRA, "max", ok=False)
        old, self.tid = self.tid, str(uuid.uuid4())
        self.turn(SOL, "low")
        self.guard(turn_id=self.tid, last_assistant_message="当前模型：GPT-6")
        self.cli("back", ASTRA, "max", old, ok=False)
        self.settings(ASTRA, "max")
        self.cli("back", ASTRA, "max", self.tid, ok=False)
        self.cli("back", ASTRA, "max", old)
        self.cli("back", ASTRA, "max", old, ok=False)
        lines = self.queue.read_text().splitlines()
        self.assertEqual(len(lines), 10)
        for i, tag in [(0, "back"), (5, "done")]:
            self.assertEqual(lines[i:i+4], ["queue", "--thread", self.sid, "--message"])
            self.assertIn(f"[bounce:{tag}] $model-bounce", lines[i+4])
            self.assertIn(ASTRA + "/max", lines[i+4])

    def test_ambiguous_delivery(self):
        self.settings(SOL, "low")
        self.env["FAIL"] = "1"
        self.cli("out", ASTRA, "max", ok=False)
        self.cli("out", ASTRA, "max", ok=False)
        self.assertEqual(len(self.queue.read_text().splitlines()), 5)

    def test_wrong_project(self):
        self.record("turn_context", turn_id=self.tid, cwd="/", model=ASTRA, effort="max")
        self.cli("read", ok=False)
        self.assertFalse(self.queue.exists())
