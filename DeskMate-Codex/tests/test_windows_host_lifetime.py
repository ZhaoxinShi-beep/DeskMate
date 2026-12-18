import os
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import Mock, patch

CORE = Path(__file__).resolve().parents[1] / "core"
sys.path.insert(0, str(CORE / "bin"))
sys.path.insert(0, str(CORE / "desktop"))
import avatar_desktop
import host_watcher


class EndOfSamples(BaseException):
    """End a monitor loop without invoking its general error-retry handler."""


class WindowsHostLifetimeTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(host_watcher, "IS_WIN", True))
        self.stack.enter_context(patch.object(host_watcher, "detect_installed_hosts", return_value={"codex": True}))
        self.procs = {100: (9, "chatgpt.exe"), 110: (100, "chatgpt.exe"), 120: (100, "codex.exe")}
        self.snapshot = self.stack.enter_context(patch.object(host_watcher, "_snapshot_processes_win", return_value=self.procs))
        self.windows = self.stack.enter_context(patch.object(host_watcher, "_list_visible_windows_by_pid_win", return_value=(True, {})))
        self.stack.enter_context(patch.object(host_watcher, "_reconcile_cached_host_hwnds_win",
                                             side_effect=lambda key, live, windows: live.intersection(windows)))

    def test_close_to_tray_restore_and_exit(self):
        self.windows.return_value = True, {100: {40}}
        running = host_watcher.inspect_active_gui_hosts()["running"]["codex"]
        self.assertEqual(running, {100})
        for windows in ({}, {}, {100: {55}}, {}):
            self.windows.return_value = True, windows
            info = host_watcher.inspect_active_gui_hosts(previous_host_pids=running)
            self.assertEqual(info["active"]["codex"], set(windows))
            running = info["running"]["codex"]
            self.assertEqual(running, {100})
        del self.procs[100]
        for accessible in (True, False):
            self.windows.return_value = accessible, {}
            self.assertFalse(host_watcher.inspect_active_gui_hosts(previous_host_pids=running)["running"]["codex"])
            self.assertFalse(host_watcher.inspect_active_gui_hosts()["running"]["codex"])

    def test_attach_while_in_tray(self):
        info = host_watcher.inspect_active_gui_hosts()
        self.assertEqual(info["running"]["codex"], {100})
        self.assertFalse(info["active"]["codex"])

    def test_failed_process_snapshot_is_inconclusive(self):
        self.snapshot.return_value = {}
        with self.assertRaises(OSError):
            host_watcher.inspect_active_gui_hosts(previous_host_pids={100})

    def exercise_monitor(self, desktop):
        states = iter(("open", "tray", "tray", "restored", "tray", "exit"))
        phase = []
        exits = []

        def snapshot():
            current = next(states, None)
            if current is None:
                raise EndOfSamples()
            phase.append(current)
            self.windows.return_value = True, ({100: {55}} if current in ("open", "restored") else {})
            if current == "exit":
                del self.procs[100]
            return self.procs

        self.snapshot.side_effect = snapshot
        self.stack.enter_context(patch.object(host_watcher, "wait_for_any_pid_exit_win"))
        self.stack.enter_context(patch.object(host_watcher.time, "sleep"))
        if desktop:
            app = Mock(_quitting=False, start_dock=True)
            app.quit.side_effect = lambda **kw: exits.append((phase[-1], kw))
            self.stack.enter_context(patch.object(avatar_desktop, "_load_host_watcher_module", return_value=host_watcher))
            self.stack.enter_context(patch.dict(os.environ, {"DESKMATE_NO_AUTOSTART": "1", "DESKMATE_HEADLESS": "0", "DESKMATE_KEEP_ALIVE_WITHOUT_HOST": "0"}))
            thread = self.stack.enter_context(patch.object(avatar_desktop.threading, "Thread"))
            avatar_desktop.FloatingAvatarApp._start_host_exit_monitor(app)
            thread.call_args.kwargs["target"]()
            self.assertEqual(exits, [("exit", {"by_user": False, "immediate": True})])
            app._stealth_hide_for_host_exit.assert_not_called()
        else:
            home = self.stack.enter_context(tempfile.TemporaryDirectory())
            self.stack.enter_context(patch.object(host_watcher, "_deskmate_home", return_value=Path(home)))
            self.stack.enter_context(patch.object(host_watcher, "_acquire_watcher_single_instance", return_value=True))
            self.stack.enter_context(patch.object(host_watcher, "is_deskmate_running", return_value=True))
            self.stack.enter_context(patch.object(host_watcher, "request_deskmate_shutdown",
                                                 side_effect=lambda **kw: exits.append(phase[-1])))
            with self.assertRaises(EndOfSamples):
                host_watcher.run_watcher()
            self.assertEqual(exits, ["exit"])

    def test_desktop_monitor_exits_only_on_host_exit(self):
        self.exercise_monitor(desktop=True)

    def test_watcher_exits_only_on_host_exit(self):
        self.exercise_monitor(desktop=False)

    @unittest.skipUnless(sys.platform == "win32", "Windows shutdown deadline")
    def test_host_exit_while_ui_is_blocked(self):
        # Run the actual process-exit code in a disposable worker.
        program = """
import sys, time
from unittest.mock import Mock
sys.path.insert(0, sys.argv[1])
import avatar_desktop
app = Mock(_quitting=False)
app._stealth_hide_for_host_exit.side_effect = lambda: time.sleep(5)
print(time.perf_counter(), flush=True)
avatar_desktop.FloatingAvatarApp.quit(app, by_user=False, immediate=True)
"""
        result = subprocess.run(
            [sys.executable, "-B", "-c", program, str(CORE / "desktop")],
            capture_output=True, text=True, timeout=15, check=True,
        )
        self.assertLess(time.perf_counter() - float(result.stdout.strip()), 1.0)
