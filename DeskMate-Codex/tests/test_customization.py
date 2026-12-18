import base64
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import uuid
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core" / "server"))
import avatar_server as hub


def portrait(torso_width):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    rows = []
    for y in range(160):
        width = 84 if y < 85 else torso_width
        margin = (128 - width) // 2
        rows.append(b"\0" + b"\0" * (4 * margin) + b"\xfa\xcc\xcc\xff" * width + b"\0" * (4 * margin))
    header = struct.pack(">IIBBBBB", 128, 160, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(b"".join(rows))) + chunk(b"IEND", b"")


class CustomizationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        env = patch.dict(os.environ, DESKMATE_HOME=tmp.name, DESKMATE_NO_AUTODISCOVER="1", DESKMATE_NO_WATCHER="1")
        env.start()
        self.addCleanup(env.stop)
        self.app = hub.AvatarStateHub()

    def test_review_is_per_image_and_rejection_preserves_installed_pack(self):
        path = self.home / "portrait.png"
        happy_path = self.home / "happy_ok.png"
        error_path = self.home / "error_ok.png"
        path.write_bytes(portrait(58))
        happy_path.write_bytes(portrait(56))
        error_path.write_bytes(portrait(54))
        # Missing happy/error must be rejected on standard unified_chibi install
        with self.assertRaisesRegex(ValueError, "三套必做表情"):
            self.app.install_pack({"id": "incomplete", "avatar": {"expressions": {"default": str(path)}}})
        self.assertFalse((self.home / "packs" / "incomplete").exists())

        avatar = {"expressions": {"default": str(path), "happy": str(happy_path), "error": str(error_path)}}
        manifest = {"id": "rabbit", "avatar": avatar}
        with self.assertRaisesRegex(ValueError, "审美"):
            self.app.install_pack(manifest)
        self.assertFalse((self.home / "packs" / "rabbit").exists())
        verdict = dict(cuteAnime=True, balancedProportions=True, observation="大头小身、窄肩清秀的 2D 迷你半身轮廓")
        avatar["aestheticReview"] = {
            hashlib.sha256(p.read_bytes()).hexdigest(): verdict
            for p in (path, happy_path, error_path)
        }
        self.app.install_pack(manifest)
        folder = self.home / "packs" / "rabbit"
        self.assertTrue((folder / "default.png").is_file())
        self.assertTrue((folder / "happy.png").is_file())
        self.assertTrue((folder / "error.png").is_file())
        before = (folder / "pack.json").read_bytes()
        # Reject both stick-thin (<0.36x) and broad-shouldered/barrel-chested (>0.96x)
        for width in (22, 86, 128):
            path.write_bytes(portrait(width))
            avatar["aestheticReview"][hashlib.sha256(path.read_bytes()).hexdigest()] = verdict
            with self.assertRaisesRegex(ValueError, "比例"):
                self.app.install_pack(manifest)
        # Accept petite mini-chibi ratio (~0.45x, matching fluffy wide-ear characters like sheep)
        petite = self.home / "petite.png"
        petite.write_bytes(portrait(38))
        avatar_petite = {
            "expressions": {"default": str(petite), "happy": str(happy_path), "error": str(error_path)},
            "aestheticReview": {
                hashlib.sha256(p.read_bytes()).hexdigest(): verdict
                for p in (petite, happy_path, error_path)
            },
        }
        self.app.install_pack({"id": "petite-chibi", "avatar": avatar_petite})
        extra = self.home / "happy_unreviewed.png"
        extra.write_bytes(portrait(52))
        path.write_bytes(portrait(58))
        avatar["expressions"]["happy"] = str(extra)
        with self.assertRaisesRegex(ValueError, "happy"):
            self.app.install_pack(manifest)
        self.assertEqual(before, (folder / "pack.json").read_bytes())
        self.assertEqual(self.app.config["character"], "pack:petite-chibi")
        _, archive = self.app.export_pack_zip("rabbit")
        self.app.import_pack_zip(base64.b64encode(archive).decode())
        (folder / "default.png").write_bytes(extra.read_bytes())
        self.assertNotIn("rabbit", hub.AvatarStateHub().packs)

    def test_in_place_refinement_reuses_id_preserves_untouched_and_busts_cache(self):
        d1 = self.home / "koala_d.png"
        h1 = self.home / "koala_h1.png"
        e1 = self.home / "koala_e.png"
        h2 = self.home / "koala_h2.png"
        d1.write_bytes(portrait(58))
        h1.write_bytes(portrait(56))
        e1.write_bytes(portrait(54))
        h2.write_bytes(portrait(52))
        verdict = dict(cuteAnime=True, balancedProportions=True, observation="大头小身二次元迷你Q版")

        res1 = self.app.install_pack({
            "id": "koala-ref",
            "name": "萌系考拉",
            "icon": "🐨",
            "kind": "character",
            "avatar": {
                "rigMode": "unified_chibi",
                "expressions": {"default": str(d1), "happy": str(h1), "error": str(e1)},
                "outfit": {"sleeveStyle": "fur", "sleeveColor": "#9CA3AF"},
                "aestheticReview": {
                    hashlib.sha256(p.read_bytes()).hexdigest(): verdict for p in (d1, h1, e1)
                },
            },
        })
        self.assertEqual(res1["packId"], "koala-ref")
        self.assertFalse(res1["overwroteExisting"])
        self.assertIn("koala-ref", res1["reuseIdTip"])
        url1 = res1["pack"]["avatar"]["expressions"]["happy"]
        self.assertIn("?v=", url1)

        # Partial single-expression refinement: unreviewed new happy must still be rejected
        with self.assertRaisesRegex(ValueError, "happy"):
            self.app.install_pack({
                "id": "koala-ref",
                "avatar": {"expressions": {"happy": str(h2)}},
            })

        # Partial single-expression refinement with review only for changed happy inherits untouched default/error & reviews
        h2_hash = hashlib.sha256(h2.read_bytes()).hexdigest()
        h1_hash = hashlib.sha256(h1.read_bytes()).hexdigest()
        res2 = self.app.install_pack({
            "id": "koala-ref",
            "avatar": {
                "expressions": {"happy": str(h2)},
                "aestheticReview": {h2_hash: verdict},
            },
        })
        self.assertEqual(res2["packId"], "koala-ref")
        self.assertTrue(res2["overwroteExisting"])
        self.assertEqual(len(res2["packs"]), 1)
        self.assertEqual(res2["pack"]["name"], "萌系考拉")
        url2 = res2["pack"]["avatar"]["expressions"]["happy"]
        self.assertIn("?v=", url2)
        self.assertNotEqual(url1, url2)

        folder = self.home / "packs" / "koala-ref"
        self.assertEqual((folder / "default.png").read_bytes(), d1.read_bytes())
        self.assertEqual((folder / "happy.png").read_bytes(), h2.read_bytes())
        self.assertEqual((folder / "error.png").read_bytes(), e1.read_bytes())
        saved = json.loads((folder / "pack.json").read_text(encoding="utf-8"))
        saved_reviews = saved["avatar"]["aestheticReview"]
        self.assertNotIn(h1_hash, saved_reviews)
        self.assertIn(h2_hash, saved_reviews)
        self.assertEqual(len(saved_reviews), 3)

    def test_archive_waits_for_end_survives_restart_and_skips_regular_chat(self):
        root = self.home / "sessions"
        root.mkdir()
        pk = "scene-4242"
        token = "launch-token"
        prompt = f"请立即调用 deskmate 的 avatar_poll_inbox(clear=true) （packId: {pk}, DeskMate task {token}）"

        def rollout(messages):
            sid = str(uuid.uuid4())
            path = root / f"rollout-{sid}.jsonl"
            records = [dict(type="session_meta", payload=dict(id=sid, source="cli", padding="x" * 85000))]
            records += [dict(type="event_msg", payload=dict(type="user_message", message=x)) for x in messages]
            path.write_text("".join(json.dumps(x) + "\n" for x in records), encoding="utf8")
            return sid, path

        wrong, _ = rollout(["普通对话", prompt])
        self.app._ephemeral_active[pk] = dict(taskToken=token, createdAt=time.time(), conversationId=wrong)
        self.app._schedule_cleanup_ephemeral_conversation(pack_id=pk)
        app = hub.AvatarStateHub()

        def retry():
            app._archive_jobs[token]["nextAttempt"] = 0
            app._start_due_archives()
            deadline = time.monotonic() + 3
            while app._archive_worker_running and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertFalse(app._archive_worker_running)

        with patch.object(hub, "_get_codex_homes", return_value=[self.home]), patch.object(hub, "_archive_codex_thread") as archive:
            retry()
            self.assertIn(token, app._archive_jobs)
            tid, path = rollout(["# AGENTS.md instructions for test", "<environment_context>", prompt])
            retry()
            archive.assert_not_called()
            with path.open("a", encoding="utf8") as f:
                f.write(json.dumps(dict(type="event_msg", payload=dict(type="task_complete"))) + "\n")
            archive.side_effect = OSError("busy")
            retry()
            self.assertIn(token, app._archive_jobs)
            archive.side_effect = None
            retry()
            archive.assert_called_with(tid, self.home)
        self.assertNotIn(wrong, app._ephemeral_cleaned)
        self.assertFalse(hub.AvatarStateHub()._archive_jobs)
