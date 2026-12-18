import json
import os
import sqlite3
import sys
import tempfile
import time
import unittest
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core" / "server"))
import avatar_server as hub


class TurnSummaryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.rollout = self.home / "sessions" / "rollout-12345678-1234-4321-8765-123456789012.jsonl"
        self.rollout.parent.mkdir()

    def append(self, record):
        with self.rollout.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    def test_latest_user_turn_survives_large_tool_output_and_sqlite_merge(self):
        self.append({"type": "event_msg", "payload": {"type": "user_message", "message": "安装插件"}})
        first = hub.parse_codex_transcript(self.rollout)
        self.assertEqual(first["turnSummary"], "安装插件")
        self.append({"type": "response_item", "payload": {"type": "message", "role": "user",
                     "content": [{"type": "input_text", "text": "检查关窗行为"}]}})
        self.append({"type": "response_item", "payload": {"type": "function_call_output", "output": "x" * 95000}})
        self.append({"type": "response_item", "payload": {"type": "message", "role": "user",
                     "content": [{"type": "input_text", "text": "<environment_context>runtime</environment_context>"}]}})
        with patch.object(hub, "_get_codex_homes", return_value=[self.home]), patch.object(
            hub, "discover_chatgpt_desktop_sessions", return_value=[dict(first, title="首轮标题")]
        ):
            for cold in (False, True):
                if cold:
                    hub._ROLLOUT_PROMPTS.clear()
                merged, = hub.discover_real_local_sessions()
                self.assertEqual(merged["id"], first["id"])
                self.assertEqual(merged["title"], "首轮标题")
                self.assertEqual(merged["turnSummary"], "检查关窗行为")

    def test_desktop_history_is_bound_to_its_conversation(self):
        with closing(sqlite3.connect(self.home / ".codex-global-state.sqlite")) as db, db:
            db.execute("CREATE TABLE settings(key, value)")
            db.executemany("INSERT INTO settings VALUES(?,?)", [
                ("prompt-history", json.dumps({"local-chatgpt:a": [{"markdown": "上一轮"}, {"markdown": "当前轮"}],
                                              "global": [{"markdown": "别的会话"}]})),
                ("client-thread-bindings-v1", json.dumps({"local-chatgpt:a": "chat-a"})),
                ("chatgpt-conversation-resume-tokens-v1", json.dumps({
                    json.dumps(["account", cid]): {"expiresAtMs": int((time.time() + 14400) * 1000)}
                    for cid in ("chat-a", "chat-b")
                })),
            ])
        with patch.object(hub, "_get_codex_homes", return_value=[self.home]), patch.object(hub, "_get_codex_log_dirs", return_value=[]):
            sessions = {s["hostSessionId"]: s for s in hub.discover_chatgpt_desktop_sessions()}
        self.assertEqual(sessions["chat-a"]["turnSummary"], "当前轮")
        self.assertNotIn("turnSummary", sessions["chat-b"])

    def test_hook_and_poll_update_the_same_cloud_during_animation(self):
        env = {"DESKMATE_HOME": str(self.home), "DESKMATE_NO_AUTODISCOVER": "1", "DESKMATE_NO_WATCHER": "1"}
        with patch.dict(os.environ, env):
            state = hub.AvatarStateHub()
        for prompt in ("安装插件", "检查托盘"):
            state.set_state("listening", session_id="s", title=prompt, next_state="thinking", source="hook")
            cloud, = state.get_sessions_snapshot()["sessions"]
            self.assertEqual(cloud["turnSummary"], prompt)
        submitted = cloud["turnSummaryAt"]
        record = dict(cloud, title="首轮会话标题", state="coding", _mtime=time.time(), turnSummary="安装插件")
        with patch.object(hub, "discover_real_local_sessions", return_value=[record]), patch.object(
            hub, "_get_live_host_presence", return_value={"enforced": False}
        ), patch.object(hub, "_detect_archived_or_deleted_codex_sessions", return_value=set()):
            record["turnSummaryAt"] = submitted - 1
            self.assertEqual(state.sync_real_sessions()["sessions"][0]["turnSummary"], "检查托盘")
            record.update(turnSummary="气泡摘要", turnSummaryAt=submitted + 1)
            cloud, = state.sync_real_sessions()["sessions"]
            self.assertEqual((cloud["id"], cloud["turnSummary"], cloud["state"]), ("s", "气泡摘要", "listening"))

    def test_stop_edit_resend_without_submit_hook(self):
        sid = "12345678-1234-4321-8765-123456789012"
        branch = "22222222-2222-4222-8222-222222222222"
        original = self.rollout
        self.rollout = original.with_name("rollout-2026-12-10T15-15-00-" + sid + ".jsonl")
        original = self.rollout
        now = time.time()

        def prompt(turn, at):
            self.append({"type": "event_msg", "payload": {"type": "task_started", "turn_id": turn}})
            self.append({"type": "response_item", "timestamp": datetime.fromtimestamp(at, timezone.utc).isoformat(),
                         "payload": {"role": "user", "content": [{"type": "input_text", "text": "继续检查"}]}})

        env = {"DESKMATE_HOME": str(self.home), "DESKMATE_NO_AUTODISCOVER": "1", "DESKMATE_NO_WATCHER": "1"}
        with patch.dict(os.environ, env):
            state = hub.AvatarStateHub()
        prompt("old", now - 1)
        with patch.object(hub, "_get_codex_homes", return_value=[self.home]), patch.object(
            hub, "_get_codex_log_dirs", return_value=[]
        ), patch.object(hub, "_get_live_host_presence", return_value={"enforced": False}), patch.object(
            hub, "_load_chatgpt_desktop_driver", return_value=None
        ), patch.object(state, "_schedule_cleanup_ephemeral_conversation"):
            self.assertEqual(state.sync_real_sessions()["sessions"][0]["turnId"], "old")
            state.cancel_session_task(sid)
            cancelled_at = state.is_session_cancel_requested(sid)["requestedAt"]
            self.append({"type": "event_msg", "payload": {"type": "turn_aborted", "turn_id": "old"}})
            self.assertFalse(state.sync_real_sessions()["sessions"])
            self.rollout = original.with_name("rollout-2026-12-10T15-16-00-" + sid + "_" + branch + ".jsonl")
            # Even identical wording submitted inside the old one-second debounce is a new turn.
            prompt("new", cancelled_at + 0.05)
            os.utime(original, (now + 1, now + 1))  # late writes to the abandoned branch
            cloud, = state.sync_real_sessions()["sessions"]
            self.assertEqual((cloud["id"], cloud["turnId"], cloud["state"]), (sid, "new", "thinking"))
            self.assertFalse(state.is_session_cancel_requested(sid)["cancel"])
            state.cancel_session_task(sid, from_hook=True, turn_id="old", requested_at=cancelled_at)
            self.assertEqual(state.get_sessions_snapshot()["sessions"][0]["turnId"], "new")
            state.cancel_session_task(sid, from_hook=True, turn_id="new")
            self.assertFalse(state.get_sessions_snapshot()["sessions"])

    def test_sqlite_active_rollout_overrides_filename_and_mtime(self):
        sid = "12345678-1234-4321-8765-123456789012"
        old_path = self.rollout
        self.append({"type": "event_msg", "payload": {"type": "turn_aborted"}})
        self.rollout = old_path.with_name("rollout-2026-12-10T15-10-00-" + sid + "_22222222-2222-4222-8222-222222222222.jsonl")
        self.append({"type": "event_msg", "payload": {"type": "user_message", "message": "编辑后重发"}})
        with closing(sqlite3.connect(self.home / "state_5.sqlite")) as db, db:
            db.execute("CREATE TABLE threads(id, title, updated_at, archived, rollout_path)")
            db.execute("INSERT INTO threads VALUES(?,?,?,?,?)", (sid, "原会话", int(time.time()), 0, str(self.rollout)))
        os.utime(old_path, (time.time() + 5, time.time() + 5))
        with patch.object(hub, "_get_codex_homes", return_value=[self.home]), patch.object(hub, "_get_codex_log_dirs", return_value=[]):
            item, = hub.discover_real_local_sessions()
            self.assertEqual((item["id"], item["status"], item["turnSummary"]), (sid, "running", "编辑后重发"))
