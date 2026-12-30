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
    prefix = "bounce ' $ "

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix=self.prefix)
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

    def desktop_start(self, actual=ASTRA):
        self.log.write_text("")
        self.record("event_msg", type="task_started", turn_id=self.tid)
        self.record("response_item", role="developer", type="message", content=[])
        self.turn(actual, "max")
        self.settings(ASTRA, "max")

    def test_initial_check_and_signature(self):
        self.desktop_start()
        self.assertEqual(json.loads(self.cli("check"))["action"], "continue")
        self.guard(last_assistant_message="当前模型：GPT-6.3 Astra")
        self.guard(True, last_assistant_message="当前模型：GPT-6")
        self.record("token_usage_record", thread_id=self.sid, turn_id=self.tid, model=SOL)
        result = json.loads(self.cli("check"))
        self.assertEqual((result["usageModel"], result["action"]), (SOL, "recover"))
        self.guard(True)
        self.assertFalse(self.queue.exists())

    def test_pause_then_restore(self):
        self.desktop_start(SOL)
        self.record("event_msg", type="user_message", message="private request")
        self.assertEqual(json.loads(self.cli("check"))["action"], "recover")
        self.guard(True)
        self.assertFalse(self.queue.exists())
        self.settings(SOL, "low")
        self.cli("out", ASTRA, "max")
        old, self.tid = self.tid, str(uuid.uuid4())
        self.turn(SOL, "low")
        self.record("event_msg", type="user_message", message="[bounce:back] $model-bounce")
        self.assertEqual(json.loads(self.cli("check"))["action"], "skip")
        self.settings(ASTRA, "max")
        self.cli("back", ASTRA, "max", old)
        self.tid = str(uuid.uuid4())
        self.turn(ASTRA, "max")
        self.record("event_msg", type="user_message", message="[bounce:done] $model-bounce")
        restored = json.loads(self.cli("check"))
        self.assertEqual((restored["model"], restored["effort"]), (ASTRA, "max"))
        self.assertEqual(restored["action"], "skip")
        queued = self.queue.read_text()
        self.assertNotIn("private request", queued)
        self.assertEqual(queued.count("[bounce:"), 2)
        self.assertIn("已做过的步骤不重做", queued)
        self.assertIn("用户叫停则保持暂停", queued)

    def test_late_initial_setting_or_manual_change(self):
        self.log.write_text("")
        self.turn(SOL, "low")
        self.record("response_item", role="assistant", type="message", content=[])
        self.settings(ASTRA, "max")
        self.assertEqual(json.loads(self.cli("check"))["action"], "skip")
        self.guard()
        self.desktop_start(SOL)
        self.settings(ASTRA, "high")
        self.settings(ASTRA, "max")
        self.assertEqual(json.loads(self.cli("check"))["action"], "skip")
        self.guard()
        self.record("event_msg", type="task_started", turn_id=str(uuid.uuid4()))
        self.cli("check", ok=False)
        self.guard()

    def test_startup_only_no_transcript(self):
        event = dict(hook_event_name="SessionStart", source="startup", session_id=self.sid,
                     transcript_path=None, prompt="private request")
        result = json.loads(self.cli("guard", stdin=json.dumps(event)))
        self.assertEqual(list(result), ["hookSpecificOutput"])
        extra = result["hookSpecificOutput"]
        self.assertEqual(extra["hookEventName"], "SessionStart")
        self.assertIn("$model-bounce", extra["additionalContext"])
        self.assertIn("check", extra["additionalContext"])
        self.assertNotIn("private request", extra["additionalContext"])
        for source in ("resume", "clear", "fork", "compact"):
            self.guard(hook_event_name="SessionStart", source=source)
        self.guard(hook_event_name="SessionStart", source="startup", agent_type="subagent")
        self.assertFalse(self.queue.exists())

    def test_upgrade_preserves_existing_stop(self):
        self.cli("enable")
        config = json.loads(self.hooks.read_bytes())
        config["hooks"].pop("SessionStart")
        config["hooks"]["Stop"].append({"hooks": [{"type": "command", "command": "keep"}]})
        self.hooks.write_text(json.dumps(config))
        self.cli("enable")
        hooks = json.loads(self.hooks.read_bytes())["hooks"]
        self.assertEqual(hooks["Stop"], config["hooks"]["Stop"])
        self.assertEqual(len(hooks["SessionStart"]), 1)
        self.assertEqual(hooks["SessionStart"][0]["matcher"], "startup")
        self.assertEqual(hooks["SessionStart"][0]["hooks"], hooks["Stop"][0]["hooks"])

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


@unittest.skipUnless(shutil.which("pwsh"), "PowerShell 7 optional")
class PowerShellTests(LinuxTests):
    """Exercise the same contract on a POSIX test host with PowerShell 7."""
    prefix = "bounce ' "

    def setUp(self):
        super().setUp()
        for script in SOURCE.parent.glob("*.ps1"):
            shutil.copyfile(script, self.root / script.name)
        (self.root / "pwsh").symlink_to(shutil.which("pwsh"))
        self.env.update(POWERSHELL_TELEMETRY_OPTOUT="1", POWERSHELL_UPDATECHECK="Off",
                        XDG_CACHE_HOME=str(self.root), XDG_CONFIG_HOME=str(self.root))

    def cli(self, step, *args, ok=True, stdin=""):
        if step in ("enable", "disable"):
            command = ["enable.ps1"] + (["-Disable"] if step == "disable" else [])
        elif step == "guard":
            command = ["guard.ps1"]
        else:
            command = ["hop.ps1", step]
            if args:
                command += ["-Model", args[0], "-Effort", args[1]]
                if len(args) == 3:
                    command += ["-From", args[2]]
        proc = subprocess.run(["pwsh", "-NoLogo", "-NoProfile", "-NonInteractive", "-File", *command],
                              input=stdin, env=self.env, cwd=self.root, text=True, capture_output=True)
        self.assertEqual(proc.returncode == 0, ok, proc.stderr)
        return proc.stdout
