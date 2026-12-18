import json
import os
import sqlite3
import sys
import tempfile
import time
import unittest
from contextlib import ExitStack, closing
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core/server"))
import avatar_server as server


class SessionFamilyTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.home = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        stack.enter_context(patch.dict(os.environ, {
            "DESKMATE_HOME": str(self.home), "DESKMATE_NO_AUTODISCOVER": "1", "DESKMATE_NO_WATCHER": "1",
        }))
        stack.enter_context(patch.object(server, "_get_codex_homes", return_value=[self.home]))
        stack.enter_context(patch.object(server, "_get_live_host_presence", return_value={"enforced": False}))
        stack.enter_context(patch.object(server, "_load_chatgpt_desktop_driver", return_value=None))
        self.hub = server.AvatarStateHub()
        stack.enter_context(patch.object(self.hub, "_schedule_cleanup_ephemeral_conversation"))

    def work(self, sid, state="coding", **kwargs):
        self.hub.set_state(state, session_id=sid, source="hook", **kwargs)

    def test_cancel_tree_and_late_events(self):
        # Simulate both SQLite relationship formats; the intermediate thread need
        # not currently have a visible bubble.
        with closing(sqlite3.connect(self.home / "state_5.sqlite")) as db, db:
            db.execute("CREATE TABLE thread_spawn_edges(parent_thread_id, child_thread_id, status)")
            db.execute("INSERT INTO thread_spawn_edges VALUES('root','child','running')")
            db.execute("CREATE TABLE threads(id, attached_thread_parent_id)")
            db.execute("INSERT INTO threads VALUES('grandchild','child')")
        for sid in ("independent", "root", "child", "grandchild"):
            self.work(sid)
        self.hub._deferred_transitions["child"] = [{"state": "success", "readyAt": 0}]
        self.hub._pending_tools["grandchild"] = {"call": {"startedAt": 0}}
        result = self.hub.cancel_session_task("root")
        self.assertEqual([s["id"] for s in result["sessions"]], ["independent"])
        self.assertEqual((self.hub.current["sessionId"], self.hub.current["state"]), ("independent", "coding"))
        self.assertNotIn("child", self.hub._deferred_transitions)
        self.assertNotIn("grandchild", self.hub._pending_tools)
        self.hub.report_tool("read_file", session_id="grandchild")
        self.work("late-child", parent_id="root")
        self.work("child", state="success", finish_sequence=True)
        self.hub.process_deferred_and_idle_states()
        self.assertEqual(set(self.hub.sessions), {"independent"})
        self.work("root", state="listening", next_state="thinking", title="第二轮")
        self.work("new-child", parent_id="root")
        self.work("late-child", state="running")
        self.assertEqual(set(self.hub.sessions), {"root", "new-child", "independent"})

    def test_no_remaining_work_stays_idle_on_poll(self):
        for sid, st in (("done", "success"), ("root", "coding"), ("child", "thinking")):
            self.work(sid, st, parent_id="root" if sid == "child" else None)
        old = dict(self.hub.sessions["child"], _mtime=time.time(), title="子任务")
        self.hub.cancel_session_task("root", from_hook=True)
        with patch.object(server, "discover_real_local_sessions", return_value=[old]):
            self.hub.sync_real_sessions(force=True)
        self.assertEqual(set(self.hub.sessions), {"done"})
        self.assertEqual(self.hub.current["state"], "idle")

    def test_green_click_keeps_running_animation_and_rejects_stale_click(self):
        self.work("live", "reading", progress=32)
        self.work("other-done", "success")
        self.work("clicked", "success")
        self.hub.dismiss_session("clicked")
        self.assertEqual((self.hub.current["sessionId"], self.hub.current["state"], self.hub.current["progress"]),
                         ("live", "reading", 32))
        self.assertEqual(self.hub.dismiss_session("live", turn_id="old")["action"], "unchanged")
        self.hub.report_tool("write_file", session_id="live")
        self.assertIn("live", self.hub.sessions)
        self.assertNotIn("live", self.hub._dismissed_mtimes)

    def test_commentary_is_not_completion(self):
        path = self.home / "turn.jsonl"
        path.write_text(json.dumps({"type": "response_item", "payload": {
            "type": "message", "role": "assistant", "phase": "commentary", "content": "正在检查",
        }}) + "\n", encoding="utf8")
        self.assertEqual(server.parse_codex_transcript(path)["status"], "running")

    def test_previous_turn_tool_and_stop_cannot_change_new_turn(self):
        for tid in ("first", "second"):
            self.work("root", state="listening", next_state="thinking", turn_id=tid)
        before = self.hub.get_snapshot()
        self.hub.report_tool("write_file", session_id="root", turn_id="first", tool_call_id="late")
        self.work("root", state="success", finish_sequence=True, turn_id="first")
        self.assertEqual(before, self.hub.get_snapshot())
        self.assertEqual(self.hub.sessions["root"]["turnId"], "second")

    def test_cancel_onboarding_by_pack_when_placeholder_is_gone(self):
        self.hub._ephemeral_active["avatar-123"] = {"conversationId": "actual"}
        self.work("actual", state="coding", pack_id="avatar-123")
        response = self.hub.cancel_session_task("avatar-123")
        self.assertEqual(response["sessionId"], "actual")
        self.assertTrue(self.hub.is_session_cancel_requested("actual")["cancel"])

    def test_explicit_resubmit_on_same_clock_tick_as_stop(self):
        with patch.object(server.time, "time", return_value=time.time()):
            self.work("root", state="listening", next_state="thinking", turn_id="old")
            self.hub.cancel_session_task("root")
            self.work("root", state="listening", next_state="thinking", turn_id="old")
            self.assertNotIn("root", self.hub.sessions)
            self.work("root", state="listening", next_state="thinking", turn_id="new")
            self.assertEqual(self.hub.sessions["root"]["turnId"], "new")

    def test_restore_active_turn_after_legacy_green_click_but_not_explicit_stop(self):
        now = time.time()
        path = self.home / "dismissed_sessions_codex.json"
        path.write_text(json.dumps({"green": now - 10, "stop": {"at": now - 10, "reason": "stopped"}}))
        hub = server.AvatarStateHub()
        def record(sid):
            return dict(id=sid, title=sid, state="coding", status="running", source="codex-log",
                        progress=0, brief="正在修改", message="仍在工作", updatedAt=now, _mtime=now,
                        _lastWorkAt=now, turnSummaryAt=now - 100, _confirmedLive=True)
        with patch.object(server, "discover_real_local_sessions", return_value=[record("green"), record("stop")]):
            hub.sync_real_sessions()
            self.assertEqual(set(hub.sessions), {"green"})
            self.assertEqual(hub.current["state"], "coding")
            hub.sessions["green"]["updatedAt"] -= 240
            hub.sync_real_sessions()
            self.assertEqual(hub.sessions["green"]["status"], "running")
