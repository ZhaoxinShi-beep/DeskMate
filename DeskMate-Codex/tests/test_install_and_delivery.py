import base64
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

CORE = Path(__file__).resolve().parents[1] / "core"
sys.path[:0] = [str(CORE / "bin"), str(CORE / "server")]
import avatar_server
import configure_codex
import discover_hosts


class InstallAndDeliveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        env = patch.dict(os.environ, {"DESKMATE_HOME": tmp.name, "DESKMATE_NO_AUTODISCOVER": "1", "DESKMATE_NO_WATCHER": "1"})
        env.start()
        self.addCleanup(env.stop)

    def test_upgrade_adjacent_toml_sections(self):
        config = self.home / "config.toml"
        config.write_text('model = "x"\n[mcp_servers.deskmate]\ncommand = "old"\n[mcp_servers.deskmate.env]\nA = "B"\n[other]\nkeep = true\n[features]', encoding="utf-8")
        for _ in range(2):
            configure_codex._prepare_config_toml(config)
            self.assertEqual(config.read_text(encoding="utf-8"), 'model = "x"\n[other]\nkeep = true\n[features]\nhooks = true\n')

    def test_hook_upgrade_and_removal_preserve_other_actions(self):
        path = self.home / "hooks.json"
        target = str(self.home / "runtime with spaces" / "bin" / "report_state.py")
        external = {"type": "command", "command": 'python "/other/report_state.py" --hook'}
        owned = {"type": "command", "command": f'python "{target}" --hook'}
        group = {"matcher": "special", "hooks": [external, owned]}
        path.write_text(json.dumps({"other": 7, "hooks": {"Stop": [group]}}), encoding="utf-8")
        for _ in range(2):
            configure_codex._merge_hooks_json(path, sys.executable, target)
            groups = json.loads(path.read_text(encoding="utf-8"))["hooks"]["Stop"]
            self.assertEqual(len(groups), 2)
            self.assertEqual(groups[0], dict(group, hooks=[external]))
        configure_codex._merge_hooks_json(path, sys.executable, target, enabled=False)
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"other": 7, "hooks": {"Stop": [dict(group, hooks=[external])]}})

    def test_invalid_existing_hooks_remain_recoverable(self):
        path = self.home / "hooks.json"
        path.write_bytes(b'{"hooks":')
        with self.assertRaises(ValueError):
            configure_codex._merge_hooks_json(path, sys.executable, "report_state.py")
        self.assertEqual(path.read_bytes(), b'{"hooks":')

    def test_agents_migration_preserves_user_notes(self):
        source = self.home / "source.md"
        source.write_text("# DeskMate\n\nPath: C:\\new\\report", encoding="utf-8")
        target = self.home / "AGENTS.md"
        target.write_text(source.read_text() + "\n\n## My workflow\nKeep this\n", encoding="utf-8")
        for _ in range(2):
            configure_codex._merge_agents_md(target, source)
        self.assertEqual(target.read_text().count("deskmate-codex:begin"), 1)
        configure_codex._merge_agents_md(target, source, enabled=False)
        self.assertEqual(target.read_text().strip(), "## My workflow\nKeep this")

    def test_pack_export_import_round_trip(self):
        app = avatar_server.AvatarStateHub()
        gif = self.home / "pixel.gif"
        # A one-pixel GIF with a trailing payload above the previous ZIP-only 8 MiB limit.
        gif.write_bytes(base64.b64decode("R0lGODlhAQABAIAAAAAAAP///ywAAAAAAQABAAACAUwAOw==") + bytes(8 * 1024 * 1024))
        app.install_pack({"id": "test-gif", "scene": {"background": str(gif)}}, activate=False)
        _, archive = app.export_pack_zip("test-gif")
        with zipfile.ZipFile(io.BytesIO(archive)) as z:
            self.assertEqual(z.read("bg.gif"), gif.read_bytes())
        app.delete_pack("test-gif")
        result = app.import_pack_zip(base64.b64encode(archive).decode(), activate=True)
        self.assertEqual((Path(result["packDir"]) / "bg.gif").read_bytes(), gif.read_bytes())
        self.assertEqual(result["qaReport"]["metrics"]["sceneBackground"], {"width": 1, "height": 1, "exists": True})
        self.assertEqual(app.get_config()["scene"], "pack:test-gif")

    def test_continue_drop_claim_only_by_target_preserves_real_cloud(self):
        app = avatar_server.AvatarStateHub()
        app.set_state("reading", session_id="my-session", source="hook")
        with patch.object(avatar_server, "_load_chatgpt_desktop_driver", return_value=None), patch.object(avatar_server, "_bring_host_window_foreground"):
            item = app.handle_file_drop(text="review this", mode="continue", session_id="my-session")
        self.assertFalse(app.pop_inbox(clear=True, claim=True, session_id="other-session"))
        self.assertEqual(app.pop_inbox(clear=True, claim=True, session_id="my-session")[0]["id"], item["id"])
        self.assertIn("my-session", app.sessions)
        self.assertTrue(app.pop_inbox(clear=True)[0]["alreadyInjectedByHook"])
        self.assertEqual(app.pop_inbox(clear=True), [])

    def test_corrupt_config_is_preserved_on_init_and_backed_up_by_hub(self):
        path = self.home / "config.json"
        for data in (b'{"broken":', b'[]'):
            path.write_bytes(data)
            with self.assertRaisesRegex(ValueError, "Invalid DeskMate config"):
                discover_hosts.ensure_deskmate_initialized()
            self.assertEqual(path.read_bytes(), data)
            app = avatar_server.AvatarStateHub()
            app.update_config({"stickyNote": "recovered"})
            self.assertIn(data, [p.read_bytes() for p in self.home.glob("config.json.corrupt.*.bak")])
            self.assertEqual(json.loads(path.read_text(encoding="utf8"))["stickyNote"], "recovered")

    def test_import_failure_restores_prior_assets_and_settings(self):
        app = avatar_server.AvatarStateHub()
        source = self.home / "a.png"
        source.write_bytes(b"original")
        app.install_pack({"id": "saved", "scene": {"background": str(source)}}, activate=False)
        folder = self.home / "packs" / "saved"
        before = (folder / "pack.json").read_bytes()

        def archive(file):
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as z:
                z.writestr("pack.json", json.dumps({"id": "saved", "scene": {"background": file}}))
                z.writestr("bg.png", b"replacement")
            return base64.b64encode(buf.getvalue()).decode()

        with self.assertRaises(ValueError):
            app.import_pack_zip(archive("missing.png"))
        with patch.object(app, "_save_config_locked", side_effect=OSError("cannot persist")):
            with self.assertRaises(OSError):
                app.import_pack_zip(archive("bg.png"))
        self.assertEqual((folder / "bg.png").read_bytes(), b"original")
        self.assertEqual((folder / "pack.json").read_bytes(), before)
        self.assertNotEqual(app.config["scene"], "pack:saved")

    def test_continue_from_placeholder_preserves_real_session_metadata(self):
        app = avatar_server.AvatarStateHub()
        app.set_state("reading", session_id="real", title="original", source="hook")
        app.set_state("thinking", session_id="drop-22", status="queued", source="file-drop", queued=True)
        with patch.object(avatar_server, "_load_chatgpt_desktop_driver", return_value=None), patch.object(avatar_server, "_bring_host_window_foreground"):
            item = app.handle_file_drop(text="hi", mode="continue", session_id="drop-22")
        self.assertEqual(item["targetSessionId"], "real")
        self.assertEqual((app.sessions["real"]["title"], app.sessions["real"]["source"]), ("original", "hook"))
        self.assertEqual(app.pop_inbox(clear=True, claim=True), [])
