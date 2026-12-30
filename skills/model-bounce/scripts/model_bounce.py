"""Linux support for model-bounce. Python 3.8+, standard library only."""

import argparse
import datetime
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import uuid

SOL = ("gpt-6.2-sol", "low")
EFFORTS = ("low", "medium", "high", "xhigh", "max", "ultra")
SCRIPT = Path(__file__).resolve()
COMMAND = shlex.join([sys.executable, "-I", "-S", str(SCRIPT), "guard"])
START_CONTEXT = (
    "本次新会话首次处理任务前，先按 $model-bounce 做一次只读 check。"
    "仅 recover 时暂停原任务，按技能核实后往返一次，恢复成功再续做未完成的部分。"
    "其他结果或无法核实时不切换。尊重用户改选和叫停。每轮末行如实写当前模型。"
)


def home():
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").resolve()


def configure(enable):
    root = home()
    path = root / "hooks.json"
    if path.is_symlink():
        raise ValueError("hooks.json 是符号链接，请先核对目标")
    original = path.read_bytes() if path.exists() else None
    config = json.loads(original) if original is not None else {}
    hooks = config.setdefault("hooks", {})
    changed = False
    for event in ("Stop", "SessionStart"):
        groups = []
        found = False
        for group in hooks.get(event, []):
            keep = []
            for hook in group["hooks"]:
                if hook.get("type") == "command" and hook.get("command") == COMMAND:
                    found = True
                else:
                    keep.append(hook)
            if keep or not group["hooks"]:
                groups.append(dict(group, hooks=keep))
        if found == enable:
            continue  # Preserve the position and trust identity of an existing Stop hook.
        if enable:
            group = {"hooks": [{"type": "command", "command": COMMAND, "timeout": 10}]}
            if event == "SessionStart":
                group["matcher"] = "startup"
            groups.append(group)
        hooks[event] = groups
        changed = True
    if not changed:
        print("无需变更")
        return
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=root, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write((json.dumps(config, ensure_ascii=False, indent=2) + "\n").encode())
            f.flush()
            if original is None:
                os.link(tmp, path)  # Do not overwrite a concurrently created file.
            else:
                if path.read_bytes() != original:
                    raise ValueError("配置已变化，请重新核对")
                backup = root / ("hooks.json.before-model-bounce-" + uuid.uuid4().hex + ".bak")
                os.link(path, backup)
                os.replace(tmp, path)
        finally:
            if tmp.exists():
                tmp.unlink()
    print("已登记 SessionStart 和 Stop 钩子，请在 /hooks 中审核并信任。" if enable else "已移除自动检查。")


def label(text):
    last = text.rstrip().split("\n")[-1].translate(str.maketrans("", "", "*_`"))
    match = re.fullmatch(r"\s*当前模型\s*[：:]\s*(.+)", last)
    if not match:
        return None
    value = match[1].strip().lower()
    slug = re.search(r"[（(]\s*(gpt-[\w.-]+)\s*[)）]$", value)
    if slug:
        return slug[1]
    short = re.fullmatch(
        r"(gpt-\d+(?:\.\d+)?)(?:[ -](astra|sol|luna|terra))?(?:\s*[（(]codex[）)])?", value
    )
    if short:
        return "-".join(filter(None, short.groups()))
    return None


def valid(setting):
    model, effort = setting
    return bool(re.fullmatch(r"gpt-[a-z0-9.-]+", model or "")) and effort in EFFORTS


def is_transition(message):
    return message.startswith(("[bounce:auto]", "[bounce:back]", "[bounce:done]"))


def scan(path, sid):
    """Keep only routing fields for the last turn. Never pass transcript text to the CLI."""
    selected = initial = (None, None)
    turn = usage = None
    changed = transition = False
    pending = None
    first_setting_line = None
    with path.open("rb") as stream:
        for number, line in enumerate(stream):
            # Skip large tool results and model output without decoding them.
            head = line[:256]
            if b'"response_item"' in head:
                if b'"user"' not in head or b'[bounce:' not in line:
                    continue
            elif b'"event_msg"' in head:
                if not any(tag in head for tag in
                           (b'"thread_settings_applied"', b'"task_started"', b'"user_message"')):
                    continue
            elif b'"turn_context"' not in head and b'"token_usage_record"' not in head:
                continue
            record = json.loads(line)
            kind = record["type"]
            data = record["payload"]
            if kind == "event_msg" and data.get("type") == "task_started":
                pending = data.get("turn_id")
                transition = False
            elif kind == "event_msg" and data.get("type") == "thread_settings_applied":
                if data["thread_id"] != sid:
                    raise ValueError("会话不符")
                settings = data["thread_settings"]
                selected = (settings.get("model"), settings.get("reasoning_effort"))
                if number == first_setting_line:
                    # Desktop may persist the initial selection *after* the first
                    # context. Only the immediately adjacent record is unambiguous.
                    initial = selected
                changed |= selected != initial
            elif kind == "turn_context":
                if turn is None and selected == (None, None) and pending in (None, data["turn_id"]):
                    first_setting_line = number + 1
                if not turn or turn["turn_id"] != data["turn_id"]:
                    initial = selected
                    changed = False
                    transition = pending == data["turn_id"] and transition
                    usage = None
                pending = None
                turn = data
            elif turn and kind == "token_usage_record":
                if (data.get("thread_id") == sid and data.get("turn_id") == turn["turn_id"]
                        and data.get("model")):
                    usage = data["model"]
            elif kind == "event_msg" and data.get("type") == "user_message":
                transition |= is_transition(data.get("message", ""))
            elif kind == "response_item" and data.get("role") == "user":
                transition |= any(is_transition(part.get("text", "")) for part in data["content"])
    if pending or not turn or not valid(selected):
        raise ValueError("缺少本轮上下文或有效的会话设置")
    return turn, selected, initial, usage, changed, transition


def action(turn, selected, usage, changed, transition, signature=None):
    if not turn.get("model") or changed or transition or selected == SOL:
        return "skip"
    if any(value and value != selected[0] for value in (turn["model"], usage, signature)):
        return "recover"
    return "continue"


def guard(event):
    if event.get("agent_type") == "subagent" or event.get("stop_hook_active"):
        return {}
    if event.get("hook_event_name") == "SessionStart" and event.get("source") == "startup":
        # There may be no transcript or turn ID yet. Never reject the first prompt.
        return {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": START_CONTEXT}}
    if event.get("hook_event_name") != "Stop":
        return {}
    sid = str(uuid.UUID(event["session_id"]))
    tid = str(uuid.UUID(event["turn_id"]))
    path = Path(event["transcript_path"])
    if not path.is_file() or not path.match("rollout-*-" + sid + ".jsonl"):
        return {}
    turn, selected, _, usage, changed, transition = scan(path, sid)
    if turn["turn_id"] != tid:
        return {}
    model, effort = selected
    signature = label(event.get("last_assistant_message") or "")
    if action(turn, selected, usage, changed, transition, signature) == "recover":
        return {"decision": "block", "reason": (
            f"[bounce:auto] $model-bounce 检测到本轮型号或署名偏离所选 {model}/{effort}。"
            "暂停原任务，核对仍为该设置后执行一次 Sol Low 往返。恢复后只续做未完成部分。若用户改选或叫停，跳过恢复。"
        )}
    return {}


def session_log(sid):
    sessions = home() / "sessions"
    pattern = "rollout-*-" + sid + ".jsonl"
    logs = []
    if sid[14] == "7":
        day = datetime.datetime.fromtimestamp((uuid.UUID(sid).int >> 80) / 1000)
        logs = list((sessions / day.strftime("%Y/%m/%d")).glob(pattern))
    if not logs:
        logs = list(sessions.rglob(pattern))
    if len(logs) != 1 or not logs[0].is_file():
        raise ValueError("无法唯一定位当前会话")
    return logs[0]


def hop(args):
    sid = str(uuid.UUID(os.environ["CODEX_THREAD_ID"]))
    turn, selected, initial, usage, changed, transition = scan(session_log(sid), sid)
    tid = str(uuid.UUID(turn["turn_id"]))
    if Path(turn["cwd"]).resolve() != Path.cwd():
        raise ValueError("当前项目目录不符")
    current = (turn["model"], turn["effort"])
    report = dict(thread=sid, turn=tid, model=current[0], effort=current[1],
                  selected=selected[0], selectedEffort=selected[1])
    if args.step == "check":
        report.update(usageModel=usage, action=action(turn, selected, usage, changed, transition))
    print(json.dumps(report), flush=True)
    if args.step in ("read", "check"):
        return
    original = (args.model, args.effort)
    if not valid(original) or original == SOL:
        raise ValueError("请核对原设置")
    if args.step == "out":
        if initial != original or selected != SOL:
            raise ValueError("原设置或 Sol Low 预设不符")
        tag, instruction = "back", "只切回原设置，排一次回程核验。"
    else:
        if (str(uuid.UUID(args.previous)) == tid or current != SOL
                or initial != SOL or selected != original):
            raise ValueError("未核实 Sol 新轮或回程预设")
        tag, instruction = "done", "核实已恢复后，接着完成因快切暂停的工作。已做过的步骤不重做，用户叫停则保持暂停。"
    message = (f"[bounce:{tag}] $model-bounce 原设置 {args.model}/{args.effort}，"
               f"上一轮 {tid}。{instruction}")
    marker = Path(tempfile.gettempdir()) / f"model-bounce-{sid}-{tid}.sent"
    try:
        marker.touch(mode=0o600, exist_ok=False)
    except FileExistsError:
        raise ValueError("当前轮已提交或待核对，勿重复排队") from None
    # Ambiguous delivery must leave the marker intact.
    subprocess.run(["codex", "queue", "--thread", sid, "--message", message], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="step", required=True)
    for name in ("enable", "disable", "guard", "read", "check"):
        commands.add_parser(name)
    for name in ("out", "back"):
        cmd = commands.add_parser(name)
        cmd.add_argument("model")
        cmd.add_argument("effort", choices=EFFORTS)
        if name == "back":
            cmd.add_argument("previous")
    args = parser.parse_args()
    if args.step == "guard":
        try:
            result = guard(json.load(sys.stdin))
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
            result = {}
        print(json.dumps(result, ensure_ascii=False))
    elif args.step in ("enable", "disable"):
        configure(args.step == "enable")
    else:
        hop(args)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError:
        sys.exit("排队未确认，请先核对，勿重发")
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        sys.exit(str(exc))
