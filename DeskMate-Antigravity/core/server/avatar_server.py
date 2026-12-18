#!/usr/bin/env python3
"""
DeskMate Local State Hub (HTTP REST + SSE Real-Time Broadcast Server)
Zero external dependencies — uses Python 3 standard library only.

Features:
  - Multi-session management (concurrent agent sessions with cloud briefings, z-order focus, completed dismiss)
  - Automatic tool-call -> avatar state classifier (POST /api/tool)
  - Drag-and-drop / clipboard file intake & quick local analyzer (POST /api/drop, GET /api/inbox)
  - Optional Antigravity ConversationService auto-launcher when LS credentials are captured
"""

import argparse
import base64
import datetime
import io
import json
import math
import mimetypes
import os
import queue
import re
import shutil
import struct
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile
import zlib
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

_UUID_RE = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")
_ALLOWED_PACK_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
_ALLOWED_PACK_ZIP_EXTS = _ALLOWED_PACK_IMAGE_EXTS | {".json"}
_MAX_PACK_ASSET_BYTES = 16 * 1024 * 1024
_MAX_PACK_ZIP_BYTES = 24 * 1024 * 1024
_MAX_PACK_ZIP_UNCOMPRESSED_BYTES = 32 * 1024 * 1024
_MAX_LARGE_BODY_BYTES = 36 * 1024 * 1024


def _is_synthetic_session_id(sid):
    s = str(sid or "").strip()
    return (not s) or s == "default" or s.startswith(("drop-", "avatar-", "scene-", "custom-"))


def _atomic_write_text(path: Path, text: str, encoding="utf-8"):
    """Crash-safe atomic text write preventing 0-byte truncation under multi-process concurrency."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        tmp.write_text(text, encoding=encoding)
        os.replace(tmp, path)
    finally:
        try:
            if tmp.exists():
                tmp.unlink(missing_ok=True)
        except Exception:
            pass


def _is_loopback_host(host_header: str) -> bool:
    if not host_header:
        return True
    h = str(host_header).strip().lower()
    if h.startswith("["):
        h = h.split("]", 1)[0].lstrip("[")
    else:
        h = h.split(":", 1)[0]
    return h in ("127.0.0.1", "localhost", "::1")


def _is_loopback_origin(origin: str) -> bool:
    if not origin:
        return False
    try:
        p = urlparse(origin.strip())
        if p.scheme not in ("http", "https"):
            return False
        return (p.hostname or "").lower() in ("127.0.0.1", "localhost", "::1")
    except Exception:
        return False


class ExclusiveThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = sys.platform != "win32"


def _load_discovered_paths(refresh=False):
    """Read dynamically discovered arbitrary host install paths (~/.deskmate/paths.json) or run live discovery."""
    pfile = Path(os.environ.get("DESKMATE_HOME") or (Path.home() / ".deskmate")) / "paths.json"
    if not refresh and pfile.is_file():
        try:
            data = json.loads(pfile.read_text(encoding="utf-8-sig"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    try:
        import importlib.util
        here = Path(__file__).resolve().parent
        candidates = [
            here.parent / "bin" / "discover_hosts.py",
        ]
        if getattr(sys, "frozen", False):
            meipass = getattr(sys, "_MEIPASS", None)
            if meipass:
                candidates.append(Path(meipass) / "bin" / "discover_hosts.py")
            candidates.append(Path(sys.executable).resolve().parent / "discover_hosts.py")
        candidates.append(Path.home() / ".gemini" / "config" / "plugins" / "deskmate" / "bin" / "discover_hosts.py")
        script = next((p for p in candidates if p.is_file()), None)
        if script:
            spec = importlib.util.spec_from_file_location("deskmate_discover_hosts", str(script))
            if spec and spec.loader:
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                return mod.ensure_deskmate_initialized(force_refresh=refresh)
    except Exception:
        pass
    return {}


def _open_os_uri(uri):
    """Open a registered desktop deep-link URI on Windows, Linux, or macOS."""
    if not uri or os.environ.get("DESKMATE_NO_URI_LAUNCH") == "1":
        return False
    import shutil
    import subprocess

    try:
        if sys.platform == "win32":
            os.startfile(str(uri))
            return True
        opener = shutil.which("open") if sys.platform == "darwin" else shutil.which("xdg-open")
        if opener:
            subprocess.Popen(
                [opener, str(uri)],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
                close_fds=True,
            )
            return True
    except Exception:
        pass
    return False


def _bring_host_window_foreground(app_hint="antigravity"):
    """Bring the Antigravity desktop application window to the foreground cleanly."""
    if os.environ.get("DESKMATE_NO_URI_LAUNCH") == "1":
        return False
    hint_l = str(app_hint or "").strip().lower()
    if not hint_l:
        return False
    try:
        if sys.platform == "win32":
            import ctypes
            import ctypes.wintypes as wt

            user32 = ctypes.WinDLL("user32", use_last_error=True)
            WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
            user32.IsWindowVisible.argtypes = [wt.HWND]
            user32.IsWindowVisible.restype = wt.BOOL
            user32.GetWindowTextLengthW.argtypes = [wt.HWND]
            user32.GetWindowTextLengthW.restype = ctypes.c_int
            user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
            user32.GetWindowTextW.restype = ctypes.c_int
            user32.EnumWindows.argtypes = [WNDENUMPROC, wt.LPARAM]
            user32.EnumWindows.restype = wt.BOOL
            user32.IsIconic.argtypes = [wt.HWND]
            user32.IsIconic.restype = wt.BOOL
            user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
            user32.ShowWindow.restype = wt.BOOL
            user32.SetForegroundWindow.argtypes = [wt.HWND]
            user32.SetForegroundWindow.restype = wt.BOOL

            matched = []

            @WNDENUMPROC
            def _enum_cb(hwnd, _lp):
                if not user32.IsWindowVisible(hwnd):
                    return True
                length = user32.GetWindowTextLengthW(hwnd)
                if length <= 0:
                    return True
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                title = buf.value.lower()
                if hint_l in title and "deskmate" not in title:
                    matched.append(hwnd)
                    return False
                return True

            user32.EnumWindows(_enum_cb, 0)
            if matched:
                hwnd = matched[0]
                if user32.IsIconic(hwnd):
                    user32.ShowWindow(hwnd, 9)  # SW_RESTORE
                user32.SetForegroundWindow(hwnd)
                return True
            return False

        import shutil
        import subprocess

        wmctrl = shutil.which("wmctrl")
        if wmctrl:
            res = subprocess.run([wmctrl, "-a", app_hint], timeout=1.2, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if res.returncode == 0:
                return True
        xdotool = shutil.which("xdotool")
        if xdotool:
            res = subprocess.run(
                [xdotool, "search", "--name", app_hint, "windowactivate"],
                timeout=1.2,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return res.returncode == 0
    except Exception:
        pass
    return False

VALID_CHARACTERS = {
    "lab-leader",
    "pixel-bot",
    "custom",
}

VALID_SCENES = {
    "ai-lab",
    "cozy-dorm",
    "cyber-tokyo",
    "zen-cafe",
    "space-station",
    "bamboo-study",
    "pixel-arcade",
    "sunlit-garden",
    "magic-study",
    "starry-camp",
    "snow-onsen",
    "cat-cafe",
    "custom",
}

VALID_APP_MODES = {"work", "snake"}

VALID_SNAKE_SKINS = {
    "cat",
    "dog",
    "rabbit",
    "red_panda",
    "giant_panda",
}

VALID_SNAKE_SCENES = {"meadow", "sakura", "starry", "candy"}
VALID_SNAKE_DIFFICULTIES = {"easy", "normal", "hard"}

DEFAULT_MODULES = {
    "workStates": True,
    "sessionClouds": True,
    "physicalGags": True,
    "fileDrop": True,
    "pomodoro": True,
    "stickyNote": True,
    "sfx": True,
}

DEFAULT_CONFIG = {
    "onboardingCompleted": False,
    "appMode": "work",
    "character": "lab-leader",
    "scene": "ai-lab",
    "customAvatar": None,
    "customScene": None,
    "stickyNote": "",
    "dnd": False,
    "unifiedCustomArms": True,
    "opacity": 1.0,
    "sound": True,
    "snakeSkin": "cat",
    "snakeScene": "meadow",
    "snakeDifficulty": "normal",
    "snakeBgmVol": 0.45,
    "snakeSfxVol": 0.65,
    "snakeMasterVol": 0.80,
    "snakeMuted": False,
    "snakeHighScores": {},
    "modules": dict(DEFAULT_MODULES),
}

RIG_ARCHETYPE_PRESETS = {
    "chibi_human": {
        "shoulderSpanFrac": [0.22, 0.78],
        "shoulderYFrac": 0.65,
        "armLengthScale": 1.0,
        "armWidthScale": 0.96,
        "shoulderOverlapPx": 15,
        "dof": {
            "shoulderMinDeg": -148,
            "shoulderMaxDeg": 18,
            "elbowMinDeg": 6,
            "elbowMaxDeg": 114,
            "stretchMin": 0.64,
            "stretchMax": 1.14,
        },
        "faceSafeZone": {"cx": 0, "cy": -164, "rx": 56, "ry": 50},
    },
    "plush_animal": {
        "shoulderSpanFrac": [0.20, 0.80],
        "shoulderYFrac": 0.66,
        "armLengthScale": 0.88,
        "armWidthScale": 1.04,
        "shoulderOverlapPx": 16,
        "dof": {
            "shoulderMinDeg": -140,
            "shoulderMaxDeg": 16,
            "elbowMinDeg": 6,
            "elbowMaxDeg": 108,
            "stretchMin": 0.66,
            "stretchMax": 1.10,
        },
        "faceSafeZone": {"cx": 0, "cy": -160, "rx": 58, "ry": 50},
    },
    "compact_mascot": {
        "shoulderSpanFrac": [0.18, 0.82],
        "shoulderYFrac": 0.68,
        "armLengthScale": 0.76,
        "armWidthScale": 1.02,
        "shoulderOverlapPx": 16,
        "dof": {
            "shoulderMinDeg": -130,
            "shoulderMaxDeg": 14,
            "elbowMinDeg": 6,
            "elbowMaxDeg": 98,
            "stretchMin": 0.68,
            "stretchMax": 1.08,
        },
        "faceSafeZone": {"cx": 0, "cy": -156, "rx": 60, "ry": 52},
    },
}

VALID_SLEEVE_STYLES = {"jacket", "hoodie", "sweater", "shirt", "short_sleeve", "fur", "robot", "plaid"}
VALID_HAND_STYLES = {"human", "paw", "mitten", "robot"}

PACK_PROTOCOL_DOC = {
    "schemaVersion": "deskmate.pack/v3",
    "backwardCompatibleWith": ["deskmate.pack/v2", "deskmate.pack/v1"],
    "packsDir": str(Path.home() / ".deskmate" / "packs"),
    "rigArchetypes": RIG_ARCHETYPE_PRESETS,
    "validSleeveStyles": sorted(VALID_SLEEVE_STYLES),
    "validHandStyles": sorted(VALID_HAND_STYLES),
    "imageSpecs": {
        "characterUpperBody": {
            "recommendedSize": "512x640 PNG (4:5 portrait) — pure transparent OR clean solid pure white (#FFFFFF) background",
            "framingBlueprint": {
                "topMargin": "6%~10% above hair/ears (never crop top of head)",
                "headHeightRatio": "50%~56% of visible character height (chin cleanly at y=58%~62%)",
                "torsoWidthToHeadWidth": "0.95x ~ 1.18x head width (comfortable rounded chibi shoulders, never pencil-thin or overly wide)",
                "bottomAnchor": "Armless torso/waist extends cleanly to bottom edge (y=94%~100%) so character sits flush behind foreground desk",
                "strictArmlessCut": "MANDATORY for unified_chibi: Show ONLY head + neck + clean rounded shoulders + central torso/outfit. ZERO hanging arms, ZERO sleeves extending to sides, ZERO elbows, ZERO hands, ZERO held props!",
            },
            "requiredExpressions": ["default", "happy", "error"],
            "optionalExpressions": ["thinking", "coding", "sleeping"],
        },
        "characterPoseSheet": {
            "recommendedSize": "512x640 PNG per pose (ONLY for non-humanoid cloaks/capes/winged blobs via rigMode='pose_sheet')",
            "poses": ["idle", "working", "thinking", "happy", "error", "sleeping"],
            "framing": "Complete Soft Chibi upper-body WITH baked arms in each pose; waist flush at bottom edge; DeskMate disables dynamic vector arms automatically.",
        },
        "sceneBackground": {
            "recommendedSize": "960x580 PNG or JPG (16:10 landscape)",
            "framing": "Upper 72% is room/background wall & window; lower 28% (y > 420) sits behind foreground desk. ZERO characters and ZERO foreground desk/monitor.",
        },
    },
    "imageToCartoonRules": {
        "overview": "All user-uploaded reference images MUST be re-generated into DeskMate's adorable Soft Chibi 2D picture-book illustration style. Under deskmate.pack/v3, DeskMate renders UNIFIED cel-shaded Soft-Chibi articulated arms automatically (rigMode='unified_chibi') — DO NOT generate separate arm_left.png / arm_right.png cutouts! ALWAYS inspect generated PNGs via read_file AND check qaReport returned by deskmate_install_pack.",
        "sharedArtDirection": {
            "style": "Soft Chibi Japanese picture-book / cozy designer blind-box 2D illustration (Nintendo Animal Crossing / Sanrio-level kawaii polish)",
            "proportions": "2 to 2.5 head-tall cute chibi proportions (head = 50%~56% of visible height; armless torso width = 0.95~1.18x head width), chubby soft cheeks, fluffy airy hair/ears, big luminous expressive eyes with dual catchlights, tiny dainty nose/mouth, soft peachy-pink blush (#FDA4AF)",
            "linework": "Smooth, rounded warm dark-cocoa / plum-charcoal outlines (#3A2B28 ~ #2F2530), consistent medium stroke weight, crisp readability at 420px floating widget scale",
            "shading": "Warm cream & cozy pastel-vibrant flat colors with clean 2-tone soft cel shading and crisp warm highlights",
            "antiUglyGuardrails": [
                "NO photorealistic skin pores, wrinkles, nasolabial folds, deep eyebags, greasy highlights, or uncanny realistic eyes/teeth",
                "NO stiff tall adult proportions, NO deadpan passport stare, NO muddy gray/black shadows",
                "NO text, watermarks, badges with garbled letters, extra limbs, or raw uploaded photo reuse",
            ],
        },
        "avatarStylization": {
            "mustInclude": [
                "Track A (Default & Recommended rigMode='unified_chibi'): MUST generate all 3 required expressions — default.png (neutral happy smile), happy.png (joyful/petted laughing eyes + blush), and error.png (flustered/sweat-drop/dizzy error face) — each 512x640 STRICTLY ARMLESS Soft-Chibi upper-body bust (head + neck + tidy rounded shoulders + central outfit torso flush to bottom edge, torso width 0.95~1.18x head width). Generate happy.png and error.png by editing/referencing the approved default.png so hair, outfit, scale, and framing stay 100% identical with ONLY facial expression changed!",
                "Accurate structured outfit metadata sampled from the generated bust: outfit.sleeveStyle ('jacket'|'hoodie'|'sweater'|'shirt'|'short_sleeve'|'fur'|'robot'|'plaid'), outfit.primaryColor, outfit.sleeveColor, outfit.cuffColor, outfit.handColor, outfit.handStyle ('human'|'paw'|'mitten'|'robot'), and outfit.outlineColor (matched to torso outline!)",
                "Clean pure transparent or uniform pure solid white (#FFFFFF) background",
                "Track B (Optional ONLY for huge capes/cloaks/winged blobs): rigMode='pose_sheet' with 4-6 baked-arm poses (poses.idle, working, thinking, happy, error, sleeping)",
            ],
            "mustExclude": [
                "ANY arms, sleeves hanging downward, crossed arms, elbows, hands, or held objects inside default.png / happy.png / error.png when rigMode='unified_chibi' (strict armless mannequin/bust cut prevents 4-arms bug!)",
                "Separate arm_left.png / arm_right.png raster cutouts (deprecated in v3; DeskMate's unified Soft-Chibi arm rig handles all 12 states & 13 physical gags seamlessly!)",
                "Generating ONLY a severed floating head without upper torso/outfit",
                "Uncanny realistic faces, pinched narrow torso (< 0.85x head width), foreground desk/keyboard/chair/monitor, text, watermarks, or reusing the raw uploaded photo",
            ],
            "mandatorySteps": [
                "1. Call deskmate_get_pack_protocol to confirm deskmate.pack/v3 unified_chibi rules and rigArchetypes.",
                "2. Call read_file on referenceAvatarPath, extract structured appearance traits (hair, glasses/accessories, expression, outfit type & exact colors), and select rig.archetype ('chibi_human' | 'plush_animal' | 'compact_mascot') + outfit.sleeveStyle + outfit.handStyle.",
                "3. Call Antigravity's built-in image-generator subagent via invoke_subagent(TypeName='image-generator', Role='Soft Chibi Avatar Artist', Prompt=...) (powered by built-in Nano Banana — ZERO OPENAI_API_KEY needed! Never ask for OpenAI keys) to generate ALL 3 REQUIRED 512x640 Soft Chibi STRICTLY ARMLESS upper-body busts: first default.png (clean rounded shoulders without sleeves/arms/hands, waist flush at bottom, pure white or transparent bg), then happy.png (joyful laughing/sparkly eyes + rosy blush) and error.png (flustered sweat-drop/dizzy expression) strictly matching default.png's exact hair, outfit, proportions, and framing (ONLY changing facial expression!). Copy all 3 PNGs into targetPackDir as default.png, happy.png, and error.png. Do NOT generate separate arm PNGs!",
                "4. MANDATORY VISUAL QA GATE: Call read_file on ALL 3 generated PNGs (default.png, happy.png, error.png) to verify: (a) truly adorable Soft Chibi style and 100% outfit/hair/framing consistency across all 3 expressions; (b) ZERO arms/hands protruding from the torso sides; (c) torso width ~0.95~1.18x head width and flush to bottom; (d) exact hex colors for sleeveColor, cuffColor, handColor, outlineColor. Regenerate once if arms appeared, expressions drift in outfit/framing, or art looks flawed!",
                "5. Write valid deskmate.pack/v3 pack.json (rigMode='unified_chibi', bodyMode='upper_body', armsBaked=false, expressions={'default': 'default.png', 'happy': 'happy.png', 'error': 'error.png'}, rig.archetype, complete outfit colors/sleeveStyle/handStyle/outlineColor, + 2 customAnimations) and call deskmate_install_pack(manifest, activate=true). Check returned qaReport.warnings; if a critical baked-arms or aspect warning is flagged, regenerate once cleanly!",
            ],
        },
        "sceneStylization": {
            "mustInclude": [
                "Cozy Soft Chibi 2D picture-book cartoon room/environment backdrop (960x580, 16:10) with warm #3A2B28 soft outlines inspired by reference image's layout, palette, lighting, and decor",
                "Hero architectural details (windows, skyline, shelves, lamps, plants) concentrated in the upper 72% (y: 0..420)",
                "Calm, uncluttered lower 28% (y > 420) behind where DeskMate's foreground desk sits",
            ],
            "mustExclude": [
                "ANY characters, people, pets, or silhouettes in the background",
                "ANY foreground computer desk, keyboard, mouse, swivel chair, or close-up monitor",
                "Text, watermarks, photorealistic photography, muddy harsh shadows, or directly reusing the raw uploaded photo",
            ],
            "mandatorySteps": [
                "1. Call read_file on referenceScenePath and extract structured spatial traits: theme, architectural layout, palette, lighting, and cozy props.",
                "2. Call Antigravity's built-in image-generator subagent via invoke_subagent(TypeName='image-generator', Role='Cartoon Scene Artist', Prompt=...) (ZERO OPENAI_API_KEY needed!) to generate 960x580 (16:10) Soft Chibi cartoon bg.png with explicit mustInclude/mustExclude constraints, then copy the returned PNG to targetPackDir/bg.png.",
                "3. Visual QA Gate: Call read_file on bg.png to verify cleanliness, warmth, and zero characters/foreground desks.",
                "4. Write pack.json (schemaVersion='deskmate.pack/v3', kind='scene', NO avatar field) and call deskmate_install_pack(manifest, activate=true).",
            ],
        },
    },
    "packManifestExample": {
        "schemaVersion": "deskmate.pack/v3",
        "id": "silver-dev-v3",
        "name": "银发酷哥",
        "icon": "🕶️",
        "kind": "character",
        "avatar": {
            "rigMode": "unified_chibi",
            "bodyMode": "upper_body",
            "armsBaked": False,
            "frameShape": "cutout",
            "bodyScale": 1.0,
            "headOffsetY": 0,
            "expressions": {"default": "default.png", "happy": "happy.png", "error": "error.png"},
            "rig": {
                "archetype": "chibi_human",
                "shoulderOverlapPx": 15,
                "zOrder": "auto",
            },
            "outfit": {
                "style": "jacket",
                "sleeveStyle": "jacket",
                "primaryColor": "#27272A",
                "sleeveColor": "#27272A",
                "cuffColor": "#18181B",
                "handColor": "#FFE6D5",
                "handStyle": "human",
                "outlineColor": "#3A2B28",
                "accentColor": "#E4E4E7",
                "trimColor": "#3F3F46",
                "badgeText": "DEV",
            },
        },
        "customAnimations": [
            {
                "id": "cool_cheer",
                "label": "高能庆祝",
                "icon": "✨",
                "duration": 2.6,
                "bindToState": "success",
                "bubbleText": "一次跑通！优雅收工~",
                "sound": "chime",
                "motion": {
                    "bobAmp": 14,
                    "bobFreq": 9,
                    "tiltAmp": 0.10,
                    "tiltFreq": 7,
                    "headNodAmp": 0.12,
                    "scaleSquash": 0.08,
                    "moveX": 0,
                    "armPose": "cheer",
                },
                "particles": {"kind": "stars", "count": 24, "color": "#FACC15"},
                "overlay": {"blush": True, "halo": True, "auraColor": "#FDE047"},
            }
        ],
    },
}

VALID_STATES = {
    "idle",
    "listening",
    "thinking",
    "searching",
    "reading",
    "coding",
    "debugging",
    "running",
    "speaking",
    "waiting",
    "success",
    "error",
    "sleeping",
}

VALID_REACTIONS = {
    "poke",
    "pet_head",
    "coffee",
    "ramen",
    "duck",
    "slap_rack",
    "kick_rack",
    "whiteboard",
    "idea",
    "confetti",
    "stretch",
    "dance",
    "catch_file",
}

_LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _inspect_image_metrics(img_path: Path):
    """
    Pure-stdlib PNG/JPEG/WebP geometric & color QA inspector (zero PIL dependency!).
    Returns dimensions, background cleanliness, head/torso silhouette metrics, and sampled palette.
    """
    info = {
        "exists": False,
        "format": None,
        "width": 0,
        "height": 0,
        "cleanBg": None,
        "headWidthFrac": None,
        "shoulderWidthFrac": None,
        "lowerTorsoWidthFrac": None,
        "torsoToHeadRatio": None,
        "sampledSleeveColor": None,
        "sampledOutlineColor": None,
        "sampledSkinColor": None,
    }
    try:
        if not img_path or not img_path.is_file():
            return info
        raw = img_path.read_bytes()
        info["exists"] = True
        if len(raw) >= 10 and raw[:6] in (b"GIF87a", b"GIF89a"):
            info["format"] = "gif"
            w, h = struct.unpack("<HH", raw[6:10])
            info["width"], info["height"] = int(w), int(h)
            return info
        if len(raw) < 24:
            return info

        # JPEG header parse
        if raw[:2] == b"\xff\xd8":
            info["format"] = "jpeg"
            pos = 2
            while pos + 9 < len(raw):
                if raw[pos] != 0xFF:
                    pos += 1
                    continue
                marker = raw[pos + 1]
                if marker in (0xC0, 0xC1, 0xC2):
                    h, w = struct.unpack(">HH", raw[pos + 5 : pos + 9])
                    info["width"], info["height"] = int(w), int(h)
                    break
                if marker in (0xD8, 0xD9, 0x01) or (0xD0 <= marker <= 0xD7):
                    pos += 2
                else:
                    seg_len = struct.unpack(">H", raw[pos + 2 : pos + 4])[0]
                    pos += 2 + max(2, seg_len)
            return info

        # WebP header parse
        if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
            info["format"] = "webp"
            chunk = raw[12:16]
            if chunk == b"VP8X" and len(raw) >= 30:
                info["width"] = 1 + int.from_bytes(raw[24:27], "little")
                info["height"] = 1 + int.from_bytes(raw[27:30], "little")
            elif chunk == b"VP8 " and len(raw) >= 30:
                w, h = struct.unpack("<HH", raw[26:30])
                info["width"], info["height"] = w & 0x3FFF, h & 0x3FFF
            elif chunk == b"VP8L" and len(raw) >= 25:
                bits = struct.unpack("<I", raw[21:25])[0]
                info["width"] = (bits & 0x3FFF) + 1
                info["height"] = ((bits >> 14) & 0x3FFF) + 1
            return info

        # PNG full header + fast pure-Python scanline QA (8-bit RGB/RGBA non-interlaced)
        if raw[:8] != b"\x89PNG\r\n\x1a\n":
            return info
        info["format"] = "png"
        pos = 8
        w = h = bit_depth = color_type = interlace = 0
        idat_chunks = []
        while pos + 12 <= len(raw):
            clen = struct.unpack(">I", raw[pos : pos + 4])[0]
            ctype = raw[pos + 4 : pos + 8]
            cdata = raw[pos + 8 : pos + 8 + clen]
            pos += 12 + clen
            if ctype == b"IHDR" and len(cdata) >= 13:
                w, h, bit_depth, color_type, _, _, interlace = struct.unpack(">IIBBBBB", cdata[:13])
            elif ctype == b"IDAT":
                idat_chunks.append(cdata)
            elif ctype == b"IEND":
                break
        info["width"], info["height"] = int(w), int(h)
        if w < 16 or h < 16 or w > 2048 or h > 2048 or bit_depth != 8 or interlace != 0 or color_type not in (2, 6):
            return info

        bpp = 4 if color_type == 6 else 3
        stride = w * bpp
        expected_len = h * (stride + 1)
        decomp = zlib.decompressobj()
        decompressed = decomp.decompress(b"".join(idat_chunks), expected_len + 1024)
        if len(decompressed) < expected_len:
            return info

        # Reconstruct PNG scanlines into flat RGB/RGBA bytearray
        recon = bytearray(h * stride)
        prev_row = bytearray(stride)
        for y in range(h):
            off = y * (stride + 1)
            ftype = decompressed[off]
            row = bytearray(decompressed[off + 1 : off + 1 + stride])
            if ftype == 1:
                for i in range(bpp, stride):
                    row[i] = (row[i] + row[i - bpp]) & 0xFF
            elif ftype == 2:
                for i in range(stride):
                    row[i] = (row[i] + prev_row[i]) & 0xFF
            elif ftype == 3:
                for i in range(stride):
                    a = row[i - bpp] if i >= bpp else 0
                    row[i] = (row[i] + ((a + prev_row[i]) >> 1)) & 0xFF
            elif ftype == 4:
                for i in range(stride):
                    a = row[i - bpp] if i >= bpp else 0
                    b = prev_row[i]
                    c = prev_row[i - bpp] if i >= bpp else 0
                    p = a + b - c
                    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                    pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                    row[i] = (row[i] + pr) & 0xFF
            recon[y * stride : (y + 1) * stride] = row
            prev_row = row

        def px(x, y):
            i = y * stride + x * bpp
            if bpp == 4:
                return recon[i], recon[i + 1], recon[i + 2], recon[i + 3]
            return recon[i], recon[i + 1], recon[i + 2], 255

        corners = [px(0, 0), px(w - 1, 0), px(0, h - 1), px(w - 1, h - 1)]
        has_alpha_bg = any(c[3] < 24 for c in corners)
        r0, g0, b0, _ = corners[0]
        uniform_solid = all(abs(c[0] - r0) + abs(c[1] - g0) + abs(c[2] - b0) < 42 for c in corners)
        info["cleanBg"] = bool(has_alpha_bg or uniform_solid)

        def is_fg(x, y):
            r, g, b, a = px(x, y)
            if has_alpha_bg:
                return a > 32
            if uniform_solid:
                return (abs(r - r0) + abs(g - g0) + abs(b - b0)) > 62
            return a > 32

        step = max(2, min(w, h) // 96)
        min_x, min_y, max_x, max_y = w, h, -1, -1
        for y in range(0, h, step):
            for x in range(0, w, step):
                if is_fg(x, y):
                    if x < min_x:
                        min_x = x
                    if x > max_x:
                        max_x = x
                    if y < min_y:
                        min_y = y
                    if y > max_y:
                        max_y = y

        if max_x <= min_x + 12 or max_y <= min_y + 16:
            return info

        bw = max_x - min_x + 1
        bh = max_y - min_y + 1

        def band_span(f_start, f_end):
            spans = []
            y0 = max(0, min(h - 1, int(min_y + bh * f_start)))
            y1 = max(y0, min(h - 1, int(min_y + bh * f_end)))
            for yy in range(y0, y1 + 1, max(2, step)):
                rl, rr = -1, -1
                for xx in range(min_x, max_x + 1, 2):
                    if is_fg(xx, yy):
                        if rl < 0:
                            rl = xx
                        rr = xx
                if rl >= 0 and rr > rl + 6:
                    spans.append((rl, rr, (rr - rl) / float(bw)))
            return spans

        head_rows = band_span(0.16, 0.48)
        neck_rows = band_span(0.48, 0.66)
        head_w = max((s[2] for s in head_rows), default=0.0)
        neck_frac = 0.58
        if neck_rows:
            # Find row index with narrowest horizontal span
            y0_n = int(min_y + bh * 0.48)
            min_sp = 999.0
            for idx_n, sp in enumerate(neck_rows):
                if sp[2] < min_sp:
                    min_sp = sp[2]
                    neck_frac = 0.48 + (idx_n / max(1, len(neck_rows))) * 0.18

        sh_f0 = min(0.84, max(0.58, neck_frac + 0.08))
        sh_f1 = min(0.90, sh_f0 + 0.12)
        sh_rows = band_span(sh_f0, sh_f1)
        lo_rows = band_span(0.80, 0.94)

        sh_w = sum(s[2] for s in sh_rows) / len(sh_rows) if sh_rows else 0.0
        lo_w = max((s[2] for s in lo_rows), default=sh_w)

        info["headWidthFrac"] = round(head_w, 3) if head_w > 0 else None
        info["shoulderWidthFrac"] = round(sh_w, 3) if sh_w > 0 else None
        info["lowerTorsoWidthFrac"] = round(lo_w, 3) if lo_w > 0 else None
        if head_w > 0.1 and sh_w > 0.1:
            info["torsoToHeadRatio"] = round(sh_w / head_w, 2)

        # Sample shoulder interior color, outer outline ink, and face skin tone
        sleeve_rgb, outline_rgb, skin_rgb = [], [], []
        y0_s = max(0, min(h - 1, int(min_y + bh * sh_f0)))
        y1_s = max(y0_s, min(h - 1, int(min_y + bh * sh_f1)))
        for yy in range(y0_s, y1_s + 1, max(2, step)):
            rl, rr = -1, -1
            for xx in range(min_x, max_x + 1, 2):
                if is_fg(xx, yy):
                    if rl < 0:
                        rl = xx
                    rr = xx
            if rl >= 0 and rr > rl + 16:
                rw = rr - rl
                for ox in (rl + 1, rl + 2, rr - 1, rr - 2):
                    if 0 <= ox < w:
                        r, g, b, a = px(ox, yy)
                        if a > 180 and (0.299 * r + 0.587 * g + 0.114 * b) < 105:
                            outline_rgb.append((r, g, b))
                for sx_off in (max(4, int(rw * 0.14)), max(6, int(rw * 0.22))):
                    for sx_p in (rl + sx_off, rr - sx_off):
                        if 0 <= sx_p < w:
                            r, g, b, a = px(sx_p, yy)
                            if a > 200:
                                sleeve_rgb.append((r, g, b))

        fy0 = max(0, min(h - 1, int(min_y + bh * 0.36)))
        fy1 = max(fy0, min(h - 1, int(min_y + bh * 0.48)))
        fx0 = max(0, min(w - 1, int(min_x + bw * 0.40)))
        fx1 = max(fx0, min(w - 1, int(min_x + bw * 0.60)))
        for yy in range(fy0, fy1 + 1, max(2, step)):
            for xx in range(fx0, fx1 + 1, max(2, step)):
                r, g, b, a = px(xx, yy)
                if a > 200:
                    lum = 0.299 * r + 0.587 * g + 0.114 * b
                    if 150 < lum < 252 and r >= g - 8 and r >= b - 4:
                        skin_rgb.append((r, g, b))

        def med_hex(samples):
            if len(samples) < 3:
                return None
            rs = sorted(c[0] for c in samples)
            gs = sorted(c[1] for c in samples)
            bs = sorted(c[2] for c in samples)
            m = len(samples) // 2
            return f"#{rs[m]:02X}{gs[m]:02X}{bs[m]:02X}"

        info["sampledSleeveColor"] = med_hex(sleeve_rgb)
        info["sampledOutlineColor"] = med_hex(outline_rgb)
        info["sampledSkinColor"] = med_hex(skin_rgb)
    except Exception:
        pass
    return info


_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_WIN_PATH_RE = re.compile(r"[A-Za-z]:\\[^\s\"'`]+")
_POSIX_PATH_RE = re.compile(r"(?:~|/(?:Users|home|var|tmp|opt|etc|usr))[^\s\"'`]+")
_URL_RE = re.compile(r"https?://[^\s)\"'`]+", re.I)

# Self-avatar tools that should NEVER overwrite the character's speech bubble
SILENT_META_TOOLS = {
    "avatar_set_state",
    "avatar_say",
    "avatar_react",
    "avatar_get_state",
    "avatar_configure",
}

# Visual priority for live stage arbitration: ensures high-value animations (coding / debugging / error / waiting)
# are NEVER instantaneously wiped by low-signal housekeeping tools or rapid mid-turn PreInvocation ticks.
STATE_VISUAL_PRIORITY = {
    "waiting": 100,
    "error": 90,
    "coding": 85,
    "debugging": 80,
    "running": 75,
    "reading": 70,
    "searching": 68,
    "speaking": 65,
    "thinking": 50,
    "listening": 45,
    "success": 40,
    "idle": 10,
    "sleeping": 5,
}

# Showcase dwell (seconds) for active tool animations so the companion visibly works instead of flickering back to thinking!
STATE_DWELL_SECONDS = {
    "coding": 5.8,
    "debugging": 5.2,
    "running": 4.8,
    "reading": 4.4,
    "searching": 4.4,
    "error": 3.6,
    "speaking": 3.2,
    "listening": 1.6,
}


def _is_sandbox_permission_error(error, tool_name=None, args=None):
    """Detect routine sandbox/permission probe blocks (e.g. Windows sandbox Access is denied before BypassSandbox retry).
    These are normal agent workflow probes, NOT catastrophic errors, and should NEVER spam red '权限受限' alarms!"""
    raw = _ANSI_RE.sub("", str(error or "")).strip()
    if not raw:
        return False
    low = raw.lower()
    if any(
        k in low
        for k in (
            "access is denied",
            "unauthorizedaccessexception",
            "itemexistsunauthorizedaccesserror",
            "permissiondenied",
            "permissionerror",
            "permission denied",
            "eperm",
            "eacces",
            "operation not permitted",
            "access to a cim resource",
            "拒绝访问",
            "sandbox",
        )
    ):
        return True
    name = _tool_base_name(tool_name)
    a = args if isinstance(args, dict) else {}
    bypass = str(a.get("BypassSandbox") or a.get("bypass_sandbox") or "").strip().lower() in ("1", "true", "yes")
    if name in ("run_command", "run_shell_command", "bash", "shell", "exec") and not bypass:
        if any(k in low for k in ("无法连接到远程服务器", "actively refused", "could not connect", "failed to connect")):
            return True
    return False


def _infer_state_from_step_text(text):
    """Infer an expressive working state from a phase/step title (update_focus / update_steps)."""
    low = str(text or "").strip().lower()
    if not low:
        return "thinking"
    if any(k in low for k in ("fix", "bug", "debug", "test", "verify", "diagnos", "lint", "check", "修复", "排查", "排障", "测试", "验证", "校验", "自检")):
        return "debugging"
    if any(k in low for k in ("write", "edit", "creat", "implement", "refactor", "upgrad", "patch", "updat", "cod", "编写", "修改", "重写", "重构", "新增", "更新", "实现")):
        return "coding"
    if any(k in low for k in ("build", "pack", "install", "sync", "run", "start", "launch", "deploy", "clean", "打包", "编译", "安装", "同步", "启动", "清理", "运行")):
        return "running"
    if any(k in low for k in ("search", "find", "grep", "scan", "discover", "locat", "检索", "搜索", "查找", "扫描", "探测")):
        return "searching"
    if any(k in low for k in ("read", "inspect", "audit", "review", "analyz", "阅读", "研读", "审查", "检查", "查看", "分析")):
        return "reading"
    if any(k in low for k in ("report", "summar", "reply", "汇报", "总结")):
        return "speaking"
    return "thinking"


def _tool_base_name(tool_name):
    raw = str(tool_name or "").strip().lower()
    if "/" in raw:
        raw = raw.rsplit("/", 1)[-1]
    if "__" in raw:
        raw = raw.rsplit("__", 1)[-1]
    if ":" in raw:
        raw = raw.rsplit(":", 1)[-1]
    return raw


def _shorten_filename(path_or_name, max_len=16):
    raw = str(path_or_name or "").strip().strip('"').strip("'")
    if not raw:
        return ""
    norm_fwd = raw.replace("\\", "/")
    if "/.system_generated/steps/" in norm_fwd and norm_fwd.lower().endswith("/output.txt"):
        return "步骤输出"
    name = Path(raw).name or raw
    low = name.lower()
    if low.startswith("rollout-") and (low.endswith(".jsonl") or low.endswith(".jsonl.zst")):
        return "会话日志"
    if low in ("transcript.jsonl", "transcript_full.jsonl"):
        return "会话记录"
    if len(name) <= max_len:
        return name
    stem, dot, ext = name.rpartition(".")
    if dot and len(ext) <= 6 and len(stem) >= 6:
        keep = max(4, max_len - len(ext) - 2)
        head = max(3, keep - 3)
        return f"{stem[:head]}…{stem[-2:]}.{ext}"
    return name[: max_len - 1] + "…"


def _extract_domain(url_str):
    s = str(url_str or "").strip()
    if not s:
        return ""
    try:
        parsed = urlparse(s if "://" in s else ("https://" + s))
        host = (parsed.hostname or "").lower()
        if host in ("127.0.0.1", "localhost", "::1"):
            return "本地服务"
        if host.startswith("www."):
            host = host[4:]
        return host[:20] if host else ""
    except Exception:
        return ""


def _is_noisy_pattern(text):
    """Detect regexes, CLI flag dumps, code snippets, or raw paths that look ugly in a speech bubble."""
    s = str(text or "").strip()
    if not s:
        return True
    if "\n" in s or len(s) > 48:
        return True
    if _WIN_PATH_RE.search(s) or _POSIX_PATH_RE.search(s):
        return True
    if any(tok in s for tok in ("|", ".*", "\\w", "\\d", "\\s", "^(", ")$", "--", "==", "=>", "{", "}", ";", "&&")):
        return True
    sym_cnt = sum(1 for ch in s if ch in r"^$*+?()[]{}\|/\\=<>~`\"';")
    if sym_cnt >= 3 and (sym_cnt / max(1, len(s))) > 0.14:
        return True
    return False


def _summarize_error(error):
    """Distill noisy tracebacks/stderr/ANSI output into a crisp human-readable Chinese error summary."""
    raw = _ANSI_RE.sub("", str(error or "")).strip()
    if not raw:
        return "步骤异常", "步骤执行异常，正在排查原因"
    low = raw.lower()
    if any(k in low for k in ("permissionerror", "unauthorizedaccessexception", "access is denied", "eperm", "eacces", "permission denied")):
        return "环境访问受阻", "当前环境访问受阻，正在调整方式"
    if any(k in low for k in ("filenotfounderror", "no such file", "enoent", "cannot find path", "pathnotfound", "not found")):
        return "路径未找到", "目标路径未找到，核对目录中"
    if any(k in low for k in ("modulenotfounderror", "importerror", "cannot find module")):
        return "缺少依赖", "缺少运行依赖，正在检查环境"
    if any(k in low for k in ("syntaxerror", "indentationerror", "parseexception", "unexpected token")):
        return "语法报错", "代码存在语法问题，定位修复中"
    if any(k in low for k in ("timeouterror", "timed out", "etimedout", "deadline exceeded")):
        return "执行超时", "操作超时，正在检查阻塞原因"
    if any(k in low for k in ("cuda out of memory", "out of memory", "oom")):
        return "内存不足", "显存或内存不足，正在排查占用"
    if any(k in low for k in ("connectionrefused", "econnrefused", "http 401", "http 403", "http 404", "http 500", "http 502", "network")):
        return "连接异常", "目标接口连接失败，核查端口中"
    if re.search(r"exit(?:ed with)?\s+code\s+\d+", low):
        return "指令返回异常", "命令返回非零状态，正在查看输出"

    skip_prefixes = ("traceback (most recent", "at line:", "file \"", "+ ", "categoryinfo", "fullyqualifiederrorid")
    meaningful = []
    for ln in raw.splitlines():
        clean = re.sub(r"\s+", " ", ln).strip()
        if not clean or len(clean) < 3:
            continue
        cl = clean.lower()
        if any(cl.startswith(p) for p in skip_prefixes) or set(clean) <= set("~^+ -"):
            continue
        meaningful.append(clean)
    picked = meaningful[-1] if meaningful else raw.splitlines()[0].strip()
    picked = _WIN_PATH_RE.sub(lambda m: _shorten_filename(m.group(0), 14), picked)
    short = picked[:16] + ("…" if len(picked) > 16 else "")
    return f"报错: {short}", f"异常摘要：{picked[:22]}{'…' if len(picked) > 22 else ''}"


def summarize_shell_command(cmd_str, tool_summary=None):
    """Translate arbitrary long/complex shell commands into (state, concise_action, friendly_speech).
    Preserves crisp file/target details without copying raw CLI flags, long PowerShell pipelines, or chopped code.
    """
    raw = str(cmd_str or "").strip()
    summary_hint = str(tool_summary or "").strip()

    # Strip Windows PowerShell UTF-8 wrapper & leading cd/set-location boilerplate
    cleaned = re.sub(r"^try\s*\{[^}]*OutputEncoding[^}]*\}\s*catch\s*\{\s*\}\s*;\s*", "", raw, flags=re.I)
    cleaned = re.sub(r"^(?:cd|set-location|push-location)\s+[^;&\n]+[;&]+\s*", "", cleaned, flags=re.I).strip()
    low = cleaned.lower()

    def _extract_code_fname(text):
        m = re.search(
            r"([A-Za-z0-9_.\-]+\.(?:py|ps1|sh|js|ts|tsx|jsx|mjs|cjs|json|yaml|yml|toml|html|css|md|go|rs|java|c|cpp|h|sql|bat|cmd))\b",
            text,
            flags=re.I,
        )
        return _shorten_filename(m.group(1), 16) if m else ""

    # 0. Shell-based file/script writing & code generation -> coding!
    is_shell_write = (
        any(k in low for k in ("set-content", "out-file", "add-content", "writealltext", "writealllines"))
        or bool(re.search(r"\bnew-item\b.*-itemtype\s+file\b", low))
        or bool(re.search(r"\b(?:cat|tee)\b.*(?:<<|>)", low))
        or bool(re.search(r"(?:echo|printf)\s+.+?>\s*['\"]?[^\s|;&]+\.(?:py|ps1|sh|js|ts|json|yaml|yml|html|css|md|go|rs|c|cpp)\b", low))
    )
    if is_shell_write:
        fname = _extract_code_fname(cleaned)
        if fname:
            return "coding", f"编写 {fname}", f"编写代码：{fname}"
        return "coding", "编写脚本文件", "生成脚本代码文件"

    # 1. Unit / integration tests -> debugging
    if any(k in low for k in ("pytest", "unittest", "jest", "vitest", "cargo test", "go test", "npm test", "pnpm test", "yarn test", "mocha", "ctest")):
        tname = _extract_code_fname(cleaned)
        if tname:
            return "debugging", f"测试 {tname}", f"运行单测：{tname}"
        return "debugging", "运行单元测试", "运行单元测试验证"

    # 2. Syntax / static type / lint verification -> debugging
    if any(k in low for k in ("node --check", "py_compile", "tsc ", "eslint", "ruff ", "flake8", "mypy ", "pylint", "bash -n", "prettier --check")):
        fname = _extract_code_fname(cleaned)
        if fname:
            return "debugging", f"校验 {fname}", f"静态校验：{fname}"
        return "debugging", "校验代码语法", "执行代码语法校验"

    # 3. Build / package / bundle
    if any(k in low for k in ("pyinstaller", "build_exe", "npm run build", "pnpm build", "yarn build", "vite build", "webpack", "cargo build", "go build", "cmake ", "msbuild", "dotnet build", "mvn ", "gradle")):
        return "running", "打包编译项目", "编译打包构建产物"

    # 4. Install / uninstall / dependency sync
    if any(k in low for k in ("uninstall.ps1", "uninstall.sh")):
        return "running", "执行卸载清理", "执行卸载脚本清理"
    if any(k in low for k in ("install.ps1", "install.sh")):
        return "running", "同步安装插件", "同步安装插件与配置"
    if any(k in low for k in ("pip install", "pip3 install", "conda install", "npm install", "npm ci", "pnpm install", "pnpm add", "yarn add", "cargo add", "uv pip")):
        return "running", "安装更新依赖", "安装更新项目依赖"

    # 5. Git version control
    if re.search(r"\bgit\s+status\b", low):
        return "searching", "查看 Git 状态", "检查 Git 工作区变更"
    if re.search(r"\bgit\s+diff\b", low):
        return "reading", "对比代码差异", "比对 Git 代码差异"
    if re.search(r"\bgit\s+log\b", low):
        return "reading", "查看提交记录", "查阅近期 Git 提交"
    if re.search(r"\bgit\s+commit\b", low):
        return "coding", "提交代码变更", "提交整理代码变更"
    if re.search(r"\bgit\s+push\b", low):
        return "running", "推送远程代码", "推送提交到远程仓库"
    if re.search(r"\bgit\s+(?:pull|fetch)\b", low):
        return "running", "拉取远程代码", "拉取远程仓库更新"
    if re.search(r"\bgit\s+(?:checkout|switch|branch|merge|rebase)\b", low):
        return "running", "管理代码分支", "切换整理 Git 分支"
    if re.search(r"\bgit\s+clone\b", low):
        return "running", "克隆代码仓库", "克隆远程代码仓库"

    # 6. Process / Scheduled Task / Registry / Environment inspection
    if any(k in low for k in ("stop-process", "taskkill", "pkill ", "kill -")):
        return "running", "结束旧后台进程", "清理旧版后台进程"
    if any(k in low for k in ("get-scheduledtask", "start-scheduledtask", "register-scheduledtask", "unregister-scheduledtask", "schtasks")):
        return "searching", "检查计划任务", "核查系统计划任务"
    if any(k in low for k in ("win32_process", "get-process", "tasklist", "enumwindows", "gettopwindow", "get-itemproperty", "netstat", "lsof", "ss -")):
        return "searching", "排查进程与环境", "排查本机进程与环境"

    # 7. Code search / directory scan / file diff & inspection
    if any(k in low for k in ("select-string", "rg ", "ripgrep", "grep ", "findstr")):
        return "searching", "检索代码内容", "代码库关键词检索"
    if any(k in low for k in ("compare-object", "diff -", "fc ")):
        return "reading", "对比文件差异", "比对目标文件差异"
    if any(k in low for k in ("get-childitem", "tree ", "dir ", "ls ", "find ")):
        return "searching", "浏览目录结构", "扫描项目文件结构"
    if any(k in low for k in ("get-content", "cat ", "head ", "tail ")):
        fname = _extract_code_fname(cleaned)
        if fname:
            return "reading", f"查看 {fname}", f"查看文件：{fname}"
        return "reading", "查看文件内容", "查看日志与文件内容"

    # 8. File copy / remove / create
    if any(k in low for k in ("remove-item", "rm -", "del ", "rmdir")):
        return "running", "清理临时文件", "清理临时与缓存文件"
    if any(k in low for k in ("copy-item", "move-item", "cp ", "mv ", "robocopy", "rsync")):
        return "running", "同步整理文件", "复制同步目标文件"

    # 9. Local/Remote API & Network probes
    if any(k in low for k in ("conversationservice", "urllib.request", "invoke-restmethod", "invoke-webrequest", "curl ", "wget ", "requests.")):
        return "running", "调试接口请求", "探测本地或远程接口"

    # 10. Containers / Dev servers
    if any(k in low for k in ("docker ", "kubectl ", "helm ")):
        return "running", "操作容器服务", "管理容器与服务实例"
    if any(k in low for k in ("npm run dev", "pnpm dev", "yarn dev", "uvicorn", "flask run", "next dev", "vite ")):
        return "running", "启动本地服务", "启动本地预览服务"

    # 11. Script execution (explicit script file vs inline -c/-e script)
    m_script = re.search(r"([A-Za-z0-9_.\-]+\.(?:py|ps1|sh|js|ts|mjs|bat|cmd))\b", cleaned, flags=re.I)
    if m_script and "-c " not in low and "-e " not in low:
        raw_sname = m_script.group(1)
        sname = _shorten_filename(raw_sname, 16)
        s_low = raw_sname.lower()
        if any(s_low.startswith(p) for p in ("test_", "verify_", "check_", "debug_")) or "_test." in s_low or ".test." in s_low:
            return "debugging", f"验证 {sname}", f"运行验证：{sname}"
        return "running", f"运行 {sname}", f"执行脚本：{sname}"
    if re.search(r"\b(?:python|python3|py)\b.*(?:\s-c\b|<<)", low):
        if any(k in low for k in ("write_text", "write_bytes", ", 'w'", ', "w"', ",'w'", ',"w"')):
            return "coding", "脚本生成代码", "Python 生成代码文件"
        if any(k in low for k in ("assert ", "unittest", "py_compile", "traceback")):
            return "debugging", "运行验证测试", "Python 校验与单测"
        return "running", "运行 Python 脚本", "执行 Python 校验脚本"
    if re.search(r"\bnode\b.*\s-e\b", low):
        if any(k in low for k in ("writefilesync", "writefile")):
            return "coding", "脚本写入文件", "Node 写入代码文件"
        if "assert" in low:
            return "debugging", "运行 Node 验证", "Node 语法与逻辑校验"
        return "running", "运行 Node 脚本", "执行 Node 校验脚本"

    # 12. Clean toolSummary provided by Antigravity (e.g., "Check agentapi CLI options")
    if summary_hint and not _is_noisy_pattern(summary_hint):
        short_s = summary_hint[:16] + ("…" if len(summary_hint) > 16 else "")
        inferred_st = _infer_state_from_step_text(summary_hint)
        st = inferred_st if inferred_st in ("coding", "debugging", "searching", "reading", "running") else "running"
        return st, short_s, f"执行步骤：{summary_hint[:24]}{'…' if len(summary_hint) > 24 else ''}"

    return "running", "执行终端指令", "执行终端命令"


def summarize_user_intent(raw_text, max_title=15):
    """Turn raw user prompt (potentially multiline, numbered, code/path/log heavy) into:
    (clean_title, thinking_brief, thinking_speech).
    """
    s = str(raw_text or "").strip()
    if not s:
        return None, "💡 深度思考中", "大脑超频思考中..."

    m_req = re.search(r"<USER_REQUEST>(.*?)</USER_REQUEST>", s, flags=re.S)
    if m_req:
        s = m_req.group(1).strip()

    if (
        "【DeskMate 标准化图生卡通任务" in s
        or "[DeskMate 自动共创任务]" in s
        or "【DeskBuddy 标准化图生卡通任务" in s
        or "[DeskBuddy 自动共创任务]" in s
    ):
        if "SCENE_ONLY" in s:
            return "定制卡通场景", "🎨 构思卡通场景", "收到！开始构思治愈系卡通场景~"
        return "定制软萌形象", "🎨 构思软萌形象", "收到！开始构思软萌卡通形象~"
    if (
        "拖入 DeskMate 的文件" in s
        or "投喂给 DeskMate" in s
        or "拖入 DeskBuddy 的文件" in s
        or "投喂给 DeskBuddy" in s
    ):
        return "分析拖入文件", "📖 研读拖入文件", "收到你拖来的文件，这就细细研读~"

    # Detect pasted error logs / stack traces
    low = s.lower()
    if any(k in low for k in ("traceback (most recent", "exception:", "error:", "syntaxerror", "typeerror", "command exited with code")):
        if len(s) > 80 or "\n" in s:
            return "排查报错日志", "🛠️ 分析报错原因", "收到报错日志，正在定位罪魁祸首~"

    # Detect pasted raw code blocks
    if s.startswith(("```", "def ", "class ", "function ", "import ", "const ", "let ", "var ", "{", "<html", "<div")):
        return "分析代码片段", "💡 拆解代码逻辑", "正在拆解你发来的代码逻辑~"

    # Clean markdown / list bullets / raw Windows or POSIX paths
    clean = re.sub(r"```.*?```", " ", s, flags=re.S)
    clean = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", clean)
    clean = _WIN_PATH_RE.sub(lambda m: _shorten_filename(m.group(0), 14), clean)
    clean = _POSIX_PATH_RE.sub(lambda m: _shorten_filename(m.group(0), 14), clean)
    clean = _URL_RE.sub(lambda m: _extract_domain(m.group(0)) or "链接", clean)
    clean = re.sub(r"[`*_>#~|]+", " ", clean)

    picked = ""
    for ln in clean.splitlines():
        cand = re.sub(r"^\s*(?:[\(（]?\d+[\)）\.、:\s]+|[-•·*]+\s*)", "", ln).strip()
        cand = re.sub(r"\s+", " ", cand)
        if len(cand) >= 2:
            picked = cand
            break
    if not picked:
        picked = re.sub(r"\s+", " ", clean).strip()

    # Keep first short clause if sentence is long
    first_clause = re.split(r"[。！？!?；;]", picked)[0].strip() or picked
    title = first_clause[:max_title] + ("…" if len(first_clause) > max_title else "")
    brief_core = first_clause[:14] + ("…" if len(first_clause) > 14 else "")
    speech_core = first_clause[:20] + ("…" if len(first_clause) > 20 else "")
    return title, f"💡 思考: {brief_core}", f"收到！正在思考：{speech_core}"


def classify_tool_call_rich(tool_name, args=None, error=None):
    """Map any Agent tool name + args into (avatar_state, concise_cloud_brief, concise_step_summary)."""
    name = _tool_base_name(tool_name)
    raw_args = args if isinstance(args, dict) else {}
    args = {k: _parse_arg_value(v) for k, v in raw_args.items()}

    if error:
        if _is_sandbox_permission_error(error, tool_name=tool_name, args=args):
            return "debugging", "🔑 沙盒边界 · 切换方式", "沙盒边界拦截，正在切换方式重试"
        err_brief, err_msg = _summarize_error(error)
        return "error", f"🚨 {err_brief}", err_msg

    # Extract concise file target hint (always shortened cleanly)
    file_target = ""
    for key in (
        "Path", "path", "file_path", "TargetFile", "TargetPath", "target_file",
        "AbsolutePath", "file", "filePath", "filename", "DirectoryPath",
        "SearchPath", "SearchDirectory", "ScriptPath", "notebook_path",
    ):
        if args.get(key):
            file_target = _shorten_filename(args[key], max_len=16)
            break

    # 0. Image generation / creative drawing tools -> thinking
    if any(k in name for k in ("image_gen", "generate_image", "generate_cartoon", "draw", "dalle")):
        return "thinking", "🎨 绘制软萌素材", "生成软萌卡通素材"

    # 1. Planning / step checklist / focus tools -> infer active action state + crisp milestone summary!
    if name == "update_focus":
        focus_txt = str(args.get("focus") or "").strip()
        if focus_txt and not _is_noisy_pattern(focus_txt):
            st = _infer_state_from_step_text(focus_txt)
            icon = {"coding": "⌨️", "debugging": "🛠️", "running": "⚡", "searching": "🔎", "reading": "📖", "speaking": "📢"}.get(st, "💡")
            short_f = focus_txt[:15] + ("…" if len(focus_txt) > 15 else "")
            msg_f = focus_txt[:24] + ("…" if len(focus_txt) > 24 else "")
            return st, f"{icon} {short_f}", f"步骤：{msg_f}"
        return "thinking", "💡 推进当前阶段", "推进当前任务阶段"

    if name == "update_steps":
        steps = args.get("steps")
        if isinstance(steps, list):
            active_step = next(
                (str(st.get("title") or "").strip() for st in steps if isinstance(st, dict) and st.get("status") == "in_progress" and st.get("title")),
                "",
            )
            if active_step:
                st = _infer_state_from_step_text(active_step)
                icon = {"coding": "⌨️", "debugging": "🛠️", "running": "⚡", "searching": "🔎", "reading": "📖", "speaking": "📢"}.get(st, "📋")
                short_st = active_step[:15] + ("…" if len(active_step) > 15 else "")
                msg_st = active_step[:24] + ("…" if len(active_step) > 24 else "")
                return st, f"{icon} {short_st}", f"阶段：{msg_st}"
        return "thinking", "📋 更新任务清单", "同步任务执行清单"

    if any(k in name for k in ("plan", "think", "reason")):
        return "thinking", "💡 规划执行方案", "梳理方案与实现步骤"

    # 2. Subagents / Swarm / Asking user
    if name in ("ask_question", "ask_user_question", "request_user_input"):
        return "waiting", "🔔 有问题等你确认", "等待你的确认选择"

    if "subagent" in name or name == "swarm":
        sub_type = str(args.get("TypeName") or args.get("type") or "").strip().lower()
        role = str(args.get("Role") or args.get("name") or "").strip()
        if "image" in sub_type:
            return "thinking", "🎨 派发绘图助手", "协作绘制卡通素材"
        if "browser" in sub_type:
            return "searching", "🌐 派发浏览器助手", "浏览器巡检目标页面"
        if "research" in sub_type:
            return "searching", "🔎 派发调研助手", "并行调研代码与文档"
        if role and not _is_noisy_pattern(role):
            return "speaking", f"🤝 协同 {role[:10]}", f"协同「{role[:14]}」并行推进"
        return "speaking", "🤝 调度子任务助手", "调度助手并行处理"

    if any(k in name for k in ("send_message", "speak", "reply")):
        return "speaking", "📢 同步协作进度", "同步当前阶段进展"

    # 3. MCP tool wrappers (call_mcp_tool / mcp__*)
    if name == "call_mcp_tool":
        srv = str(args.get("ServerName") or args.get("server_name") or "").strip()
        mtool = str(args.get("ToolName") or args.get("tool_name") or "").strip()
        srv_clean = srv.replace("_", " ").strip()[:12]
        mtool_clean = mtool.replace("_", " ").strip()[:14]
        if srv_clean and mtool_clean:
            return "running", f"🔌 {srv_clean}: {mtool_clean[:10]}", f"调用扩展：{srv_clean} · {mtool_clean}"
        if srv_clean:
            return "running", f"🔌 调用 {srv_clean}", f"调用扩展：{srv_clean}"
        if mtool_clean:
            return "running", f"🔌 调用 {mtool_clean}", f"调用扩展：{mtool_clean}"
        return "running", "🔌 调用扩展工具", "调用 MCP 扩展工具"

    # 4. File reading / document & terminal browsing -> reading
    if name in ("read_terminal", "command_status"):
        return "reading", "📖 查看终端输出", "查看终端执行输出"

    if name in ("read", "open", "view", "cat") or any(
        k in name for k in ("read_file", "view_file", "view_code", "view_image", "read_resource", "notebook_read", "open_file", "cat_file")
    ):
        sl = args.get("StartLine") or args.get("start_line")
        el = args.get("EndLine") or args.get("end_line")
        line_hint = f" L{sl}-{el}" if (sl and el) else ""
        if file_target:
            return "reading", f"📖 研读 {file_target}", f"研读 {file_target}{line_hint}"
        return "reading", "📖 研读文档源码", "研读目标文件内容"

    # 5. Code / document writing & editing -> coding (Antigravity write_file / write_to_file / edit_file)
    if name in ("write", "save", "create") or any(
        k in name for k in ("write_file", "write_to_file", "create_file", "save_file", "create_or_update_file", "update_file", "rewrite_file", "append_file")
    ):
        if file_target:
            return "coding", f"⌨️ 编写 {file_target}", f"编写 {file_target}"
        return "coding", "⌨️ 编写新代码", "编写新代码文件"

    if any(k in name for k in ("delete_file", "remove_file")):
        if file_target:
            return "coding", f"🗑️ 清理 {file_target}", f"清理冗余：{file_target}"
        return "coding", "🗑️ 清理冗余文件", "清理冗余文件"

    if name in ("edit", "multiedit", "patch") or any(
        k in name for k in ("edit", "replace", "patch", "apply_patch", "apply_diff", "str_replace", "insert", "multi_replace", "notebook_edit")
    ):
        edits = args.get("Edits") or args.get("ReplacementChunks")
        is_multi = isinstance(edits, list) and len(edits) > 1
        if file_target:
            if is_multi:
                return "coding", f"⌨️ 改 {file_target} ({len(edits)}处)", f"修改 {file_target}（{len(edits)}处）"
            return "coding", f"⌨️ 修改 {file_target}", f"修改 {file_target}"
        return "coding", "⌨️ 修改代码实现", "更新代码逻辑实现"

    # 6. Search / grep / web / browser / list_dir -> searching
    if any(k in name for k in ("search_web", "web_search", "search_marketplace")):
        raw_q = args.get("query") or args.get("Query") or ""
        if not raw_q and isinstance(args.get("queries"), list) and args["queries"]:
            raw_q = str(args["queries"][0])
        q_str = str(raw_q).strip()
        if q_str and not _is_noisy_pattern(q_str):
            sq = q_str[:12] + ("…" if len(q_str) > 12 else "")
            return "searching", f"🌐 搜索 {sq}", f"搜索资料「{q_str[:16]}{'…' if len(q_str) > 16 else ''}」"
        return "searching", "🌐 检索网络资料", "检索在线参考资料"

    if any(k in name for k in ("browser", "fetch", "read_url", "web_fetch")):
        dom = _extract_domain(args.get("url") or args.get("Url") or "")
        if dom:
            return "searching", f"🌐 访问 {dom}", f"访问网页：{dom}"
        return "searching", "🌐 浏览网页内容", "浏览目标网页内容"

    if name in ("list_resources", "list_plugin_accounts"):
        return "searching", "🔍 查询扩展资源", "查询可用插件资源"

    if any(k in name for k in ("list_dir", "list_files", "find_by_name", "find_files", "glob")):
        if file_target:
            return "searching", f"📂 浏览 {file_target}", f"扫描目录：{file_target}"
        return "searching", "📂 浏览项目目录", "扫描项目目录结构"

    if any(k in name for k in ("grep", "search", "find", "ripgrep")):
        raw_q = str(args.get("Query") or args.get("query") or args.get("Pattern") or args.get("pattern") or "").strip()
        if raw_q and not _is_noisy_pattern(raw_q):
            sq = raw_q[:12] + ("…" if len(raw_q) > 12 else "")
            return "searching", f"🔍 查找 {sq}", f"检索代码「{sq}」"
        if file_target:
            return "searching", f"🔍 检索 {file_target}", f"检索 {file_target} 源码"
        return "searching", "🔍 检索代码符号", "源码关键符号检索"

    # 7. Workflow & Shell / Command execution -> smart semantic summary!
    if "workflow" in name:
        desc = str(args.get("Description") or "").strip()
        if desc and not _is_noisy_pattern(desc):
            sd = desc[:14] + ("…" if len(desc) > 14 else "")
            return "running", f"⚡ 编排: {sd}", f"运行工作流：{desc[:20]}"
        return "running", "⚡ 运行并行工作流", "编排执行并行工作流"

    if any(k in name for k in ("run_command", "bash", "shell", "exec", "terminal")):
        cmd_str = str(args.get("CommandLine") or args.get("command") or args.get("cmd") or "")
        st, action, speech = summarize_shell_command(cmd_str, tool_summary=args.get("toolSummary"))
        icon = (
            "⌨️" if st == "coding"
            else ("🛠️" if st == "debugging" else ("🔍" if st == "searching" else ("📖" if st == "reading" else "⚡")))
        )
        return st, f"{icon} {action}", speech

    if any(k in name for k in ("debug", "fix", "diagnose", "lint", "test", "verify")):
        return "debugging", f"🛠️ 排障 {file_target}" if file_target else "🛠️ 定位排查问题", f"定位排查：{file_target or '当前问题'}"

    if name in ("manage_task", "manage_subagents", "schedule", "send_command_input"):
        act = str(args.get("Action") or "").strip().lower()
        if act == "kill":
            return "running", "🧹 清理后台任务", "结束清理后台任务"
        return "running", "⚙️ 协调后台任务", "检查协调后台任务"

    # Clean fallback: convert snake_case tool names without dumping raw internal prefixes
    pretty = name.replace("_", " ").strip()[:14]
    return "running", (f"⚙️ {pretty}" if pretty else "⚙️ 执行工具中"), (f"执行工具：{pretty}" if pretty else "执行任务工具")


def classify_tool_call(tool_name, args=None, error=None):
    """Map any Agent tool name + args into (avatar_state, concise_brief)."""
    state, brief, _msg = classify_tool_call_rich(tool_name, args=args, error=error)
    return state, brief


def analyze_local_file(file_path):
    """Lightweight built-in quick file analyzer (zero external deps)."""
    p = Path(file_path)
    if not p.exists():
        return {
            "name": p.name or str(file_path),
            "path": str(file_path),
            "exists": False,
            "summary": "文件暂不可读取",
        }
    if p.is_dir():
        try:
            items = list(p.iterdir())
            return {
                "name": p.name,
                "path": str(p.resolve()),
                "exists": True,
                "kind": "folder",
                "count": len(items),
                "summary": f"文件夹({len(items)}项): {', '.join(x.name for x in items[:4])}",
            }
        except Exception:
            return {"name": p.name, "path": str(p), "exists": True, "kind": "folder", "summary": "文件夹"}

    size = p.stat().st_size
    ext = p.suffix.lower()
    size_str = f"{size/1024:.1f}KB" if size >= 1024 else f"{size}B"
    text_exts = {
        ".py", ".js", ".ts", ".tsx", ".jsx", ".html", ".css", ".json", ".md", ".txt",
        ".toml", ".yaml", ".yml", ".csv", ".sql", ".sh", ".ps1", ".c", ".cpp", ".h",
        ".java", ".go", ".rs", ".xml", ".log", ".ini", ".cfg",
    }
    if ext in text_exts and size < 2 * 1024 * 1024:
        try:
            content = p.read_text(encoding="utf-8", errors="replace")
            lines = content.splitlines()
            # Pull first heading or function/class signature for instant smart brief!
            hints = []
            for ln in lines[:120]:
                s = ln.strip()
                if s.startswith(("# ", "## ", "def ", "class ", "function ", "export ")):
                    hints.append(s[:36])
                    if len(hints) >= 2:
                        break
            hint_text = (" · " + " / ".join(hints)) if hints else ""
            return {
                "name": p.name,
                "path": str(p.resolve()),
                "exists": True,
                "kind": ext.lstrip(".") or "text",
                "lines": len(lines),
                "size": size_str,
                "summary": f"{len(lines)}行 ({size_str}){hint_text}",
            }
        except Exception:
            pass

    return {
        "name": p.name,
        "path": str(p.resolve()),
        "exists": True,
        "kind": ext.lstrip(".") or "file",
        "size": size_str,
        "summary": f"{ext.upper().lstrip('.') or 'FILE'} ({size_str})",
    }


def _clean_markdown_snippet(text, max_len=28):
    """Strip markdown / XML tags and return a crisp human-readable snippet from real logs."""
    if not text:
        return ""
    s = str(text)
    # Extract inside <USER_REQUEST>...</USER_REQUEST> when present
    m = re.search(r"<USER_REQUEST>(.*?)</USER_REQUEST>", s, flags=re.S)
    if m:
        s = m.group(1)
    # Remove markdown links [label](url) -> label
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
    # Remove code fences / inline backticks / headings / emphasis / bullets
    s = re.sub(r"```.*?```", " ", s, flags=re.S)
    s = re.sub(r"[`*_>#~|]+", " ", s)
    # Pick first meaningful non-empty line
    for ln in s.splitlines():
        clean = re.sub(r"^\s*[\d\-\.\)\•]+\s*", "", ln).strip()
        clean = re.sub(r"\s+", " ", clean)
        if len(clean) >= 2:
            return clean[:max_len] + ("…" if len(clean) > max_len else "")
    s = re.sub(r"\s+", " ", s).strip()
    return s[:max_len] + ("…" if len(s) > max_len else "")


def _read_tail_lines(path: Path, max_bytes=98304):
    """Read tail lines of a potentially large JSONL file quickly in O(1) memory."""
    size = path.stat().st_size
    with path.open("rb") as f:
        if size > max_bytes:
            f.seek(size - max_bytes)
            f.readline()  # discard partial first line
        raw = f.read()
    return raw.decode("utf-8", errors="replace").splitlines()


def _read_head_lines(path: Path, max_lines=20, max_bytes=65536):
    lines = []
    with path.open("rb") as f:
        raw = f.read(max_bytes)
    for ln in raw.decode("utf-8", errors="replace").splitlines():
        if ln.strip():
            lines.append(ln)
            if len(lines) >= max_lines:
                break
    return lines


def _parse_arg_value(val):
    if isinstance(val, str) and len(val) >= 2 and val[0] == '"' and val[-1] == '"':
        try:
            return json.loads(val)
        except Exception:
            return val.strip('"')
    return val


def _is_truthy_val(val):
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return val != 0
    return str(val or "").strip().lower() in ("true", "1", "yes", "on")


def _parse_nested_arg_dict(val):
    if isinstance(val, dict):
        return val
    if isinstance(val, str):
        s = val.strip()
        if s.startswith("{") and s.endswith("}"):
            try:
                parsed = json.loads(s)
                if isinstance(parsed, dict):
                    return parsed
            except Exception:
                pass
    return {}


def _compute_pending_tool_wait_spec(tool_name, args=None, outside_workspace=False):
    """Return (promote_after_sec, label) for tools that can silently pause on a native Allow prompt,
    or None for tools that legitimately run long without a predictable approval boundary.
    """
    tl = str(tool_name or "").strip().lower()
    a = args if isinstance(args, dict) else {}

    def _fname():
        tp = (
            a.get("Path")
            or a.get("TargetFile")
            or a.get("AbsolutePath")
            or a.get("DirectoryPath")
            or a.get("SearchPath")
            or a.get("SearchDirectory")
            or a.get("file_path")
            or a.get("path")
            or ""
        )
        return Path(str(tp)).name if tp else ""

    # 1. Local file write / edit / delete tools normally finish in <0.4s
    if any(k in tl for k in ("write_file", "write_to_file", "save_file", "rewrite_file", "edit_file", "replace_file_content", "multi_replace_file_content", "delete_file")):
        fn = _fname()
        label = f"申请修改 {fn[:14]}" if fn else "申请修改文件"
        return (1.6 if outside_workspace else 2.4, label)

    # 2. Local file read / list / search tools normally finish in <0.6s; outside-workspace prompts quickly
    if any(k in tl for k in ("read_file", "view_file", "list_dir", "find_by_name", "grep_search")):
        fn = _fname()
        if outside_workspace:
            label = f"申请访问 {fn[:14]}" if fn else "申请访问工作区外文件"
            return (1.8, label)
        label = f"申请读取 {fn[:14]}" if fn else "申请读取文件"
        return (3.5, label)

    # 3. Sandboxed run_command always returns or backgrounds around WaitMsBeforeAsync (+ shell startup margin);
    #    if still pending well past WaitMsBeforeAsync, Antigravity is awaiting user Run/Allow confirmation!
    if tl in ("run_command", "run_shell_command") and not _is_truthy_val(a.get("BypassSandbox") or a.get("bypass_sandbox")):
        try:
            wait_ms = float(a.get("WaitMsBeforeAsync") or a.get("wait_ms_before_async") or 5000)
        except Exception:
            wait_ms = 5000.0
        wait_ms = max(500.0, min(10000.0, wait_ms))
        promote_after = max(8.0, (wait_ms / 1000.0) + 7.0)
        summary = str(a.get("toolSummary") or "").strip()
        cmd = str(a.get("CommandLine") or a.get("command") or "").strip()
        _, cmd_action, _ = summarize_shell_command(cmd, tool_summary=summary)
        label = f"申请{cmd_action}" if cmd_action else "申请执行命令"
        return (promote_after, label)

    return None


def _detect_antigravity_approval_in_calls(tcalls, age=0.0):
    """Inspect pending Antigravity tool_calls for tools that display an Allow / Approve / Question prompt."""
    for tc in (tcalls or []):
        if not isinstance(tc, dict):
            continue
        tname = str(tc.get("name") or "").strip().lower()
        raw_args = tc.get("args") or {}
        clean_args = {k: _parse_arg_value(v) for k, v in raw_args.items()} if isinstance(raw_args, dict) else {}
        if tname in ("run_command", "run_shell_command") and _is_truthy_val(
            clean_args.get("BypassSandbox") or clean_args.get("bypass_sandbox")
        ):
            summary = str(clean_args.get("toolSummary") or "").strip()
            cmd = str(clean_args.get("CommandLine") or clean_args.get("command") or "").strip()
            _, cmd_action, _ = summarize_shell_command(cmd, tool_summary=summary)
            return f"申请{cmd_action}" if cmd_action else "申请沙盒外执行命令"
        if tname in ("ask_question", "ask_user_question"):
            return "有问题等你确认"
    # Fast local file / bounded run_command tools that stay pending past their normal execution window
    for tc in (tcalls or []):
        if not isinstance(tc, dict):
            continue
        tname = str(tc.get("name") or "").strip().lower()
        raw_args = tc.get("args") or {}
        clean_args = {k: _parse_arg_value(v) for k, v in raw_args.items()} if isinstance(raw_args, dict) else {}
        spec = _compute_pending_tool_wait_spec(tname, clean_args, outside_workspace=False)
        if spec and age >= spec[0]:
            return spec[1]
    return None


def _pick_best_tool_call(tcalls, start_idx=0):
    """Select the highest-priority non-silent tool call from an Antigravity PLANNER_RESPONSE batch."""
    if not isinstance(tcalls, list) or not tcalls:
        return None
    candidates = []
    ordered = list(tcalls[start_idx:]) + list(tcalls[:start_idx])
    for idx, tc in enumerate(ordered):
        if not isinstance(tc, dict):
            continue
        tname = str(tc.get("name") or "").strip()
        if not tname or _tool_base_name(tname) in SILENT_META_TOOLS:
            continue
        raw_args = tc.get("args") or {}
        clean_args = {k: _parse_arg_value(v) for k, v in raw_args.items()} if isinstance(raw_args, dict) else {}
        st, brief, rich_msg = classify_tool_call_rich(tname, args=clean_args)
        prio = STATE_VISUAL_PRIORITY.get(st, 50)
        candidates.append((prio, -idx, tname, clean_args, st, brief, rich_msg))
    if not candidates:
        return None
    candidates.sort(reverse=True)
    _, _, tname, clean_args, st, brief, rich_msg = candidates[0]
    return (tname, clean_args, st, brief, rich_msg)


def _extract_latest_reply_snippet(transcript_path_str, max_len=24):
    """Fast tail-read of an Antigravity transcript to grab a clean one-line reply summary for Stop."""
    if not transcript_path_str:
        return ""
    try:
        tp = Path(str(transcript_path_str)).expanduser()
        if not tp.is_file():
            return ""
        for ln in reversed(_read_tail_lines(tp, max_bytes=16384)):
            if not ln.strip():
                continue
            try:
                obj = json.loads(ln)
            except Exception:
                continue
            if obj.get("type") == "PLANNER_RESPONSE" and obj.get("content") and not obj.get("tool_calls"):
                return _clean_markdown_snippet(obj["content"], max_len=max_len)
    except Exception:
        pass
    return ""


_AGY_TRANSCRIPT_PROMPTS_LOCK = threading.Lock()
_AGY_TRANSCRIPT_PROMPTS = OrderedDict()


def _parse_iso_utc_ts(raw):
    s = str(raw or "").strip()
    if not s:
        return 0.0
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        return datetime.datetime.fromisoformat(s).timestamp()
    except Exception:
        return 0.0


def _latest_antigravity_prompt(path: Path):
    """Incrementally index USER_INPUT records across turns so large tool outputs never hide the latest user prompt."""
    with _AGY_TRANSCRIPT_PROMPTS_LOCK, path.open("rb") as stream:
        stat = os.fstat(stream.fileno())
        key = str(path)
        cached = _AGY_TRANSCRIPT_PROMPTS.get(key)
        offset, summary, submitted = 0, None, 0.0
        if cached and cached[0] == stat.st_ino and cached[1] <= stat.st_size:
            _, size, mtime, offset, summary, submitted = cached
            if size == stat.st_size:
                if mtime == stat.st_mtime_ns:
                    return summary, submitted
                offset, summary, submitted = 0, None, 0.0
        stream.seek(offset)
        for line in stream:
            if b'"USER_INPUT"' in line:
                try:
                    record = json.loads(line)
                    if (
                        isinstance(record, dict)
                        and record.get("type") == "USER_INPUT"
                        and str(record.get("source") or "").upper() != "SYSTEM"
                        and record.get("content")
                    ):
                        cand, _, _ = summarize_user_intent(record["content"], max_title=15)
                        if cand:
                            summary = cand
                            submitted = _parse_iso_utc_ts(record.get("created_at") or record.get("timestamp")) or 0.0
                except (ValueError, UnicodeError):
                    pass
            if line.endswith(b"\n"):
                offset = stream.tell()
        _AGY_TRANSCRIPT_PROMPTS[key] = (stat.st_ino, stat.st_size, stat.st_mtime_ns, offset, summary, submitted)
        _AGY_TRANSCRIPT_PROMPTS.move_to_end(key)
        if len(_AGY_TRANSCRIPT_PROMPTS) > 32:
            _AGY_TRANSCRIPT_PROMPTS.popitem(last=False)
        return summary, submitted


def _apply_turn_summary(session, summary, submitted, force=False):
    """Keep slow polling results and step updates from replacing a newer submitted user prompt."""
    if not summary:
        return False
    sub_ts = float(submitted or 0.0)
    prev_ts = float(session.get("turnSummaryAt") or 0.0)
    if not force and sub_ts < prev_ts:
        return False
    clean_sum = str(summary).strip()[:24]
    if not clean_sum:
        return False
    changed = session.get("turnSummary") != clean_sum
    session["turnSummary"] = clean_sum
    session["turnSummaryAt"] = max(sub_ts, prev_ts) if force else sub_ts
    return changed


def parse_antigravity_transcript(transcript_path: Path):
    """Parse a real Antigravity transcript.jsonl into authentic session briefing metadata."""
    try:
        st = transcript_path.stat()
    except OSError:
        return None
    conv_id = transcript_path.parent.parent.parent.name
    mtime = st.st_mtime

    # 1. Extract real initial topic from head USER_INPUT + latest per-turn prompt across full file
    title = None
    for ln in _read_head_lines(transcript_path, max_lines=16):
        try:
            obj = json.loads(ln)
        except Exception:
            continue
        if obj.get("type") == "USER_INPUT" and obj.get("content"):
            title, _, _ = summarize_user_intent(obj["content"], max_title=15)
            if title:
                break

    turn_summary, submitted_at = _latest_antigravity_prompt(transcript_path)

    # 2. Extract real live activity from tail lines
    tail = _read_tail_lines(transcript_path)
    last_user = None
    last_planner = None
    last_generic = None
    generics_since_planner = []
    last_step_type = None
    last_step_status = None
    generics_after_planner = 0

    for ln in tail:
        if not ln.strip():
            continue
        try:
            obj = json.loads(ln)
        except Exception:
            continue
        tp = obj.get("type")
        if tp == "SYSTEM_MESSAGE":
            continue
        last_step_type = tp
        last_step_status = obj.get("status")
        if tp == "USER_INPUT" and obj.get("content"):
            last_user, _, _ = summarize_user_intent(obj["content"], max_title=20)
            generics_after_planner = 0
            generics_since_planner = []
        elif tp == "PLANNER_RESPONSE":
            last_planner = obj
            generics_after_planner = 0
            generics_since_planner = []
        elif tp == "GENERIC":
            last_generic = obj
            if last_planner is not None:
                generics_after_planner += 1
                generics_since_planner.append(obj)

    if not title:
        title = turn_summary or (last_user[:15] if last_user else f"会话 {conv_id[:6]}")
    if not turn_summary and last_user:
        turn_summary = last_user[:15]
    display_title = turn_summary or title

    age = time.time() - mtime
    state = "idle"
    status = "running"
    brief = last_user or turn_summary or "处理中..."
    message = brief

    _st_up = str(last_step_status or "").upper()
    if _st_up and "CANCEL" in _st_up:
        state = "idle"
        status = "completed"
        brief = "⛔ 已取消"
        message = f"【{display_title}】已取消"
    elif _st_up and any(k in _st_up for k in ("WAITING", "APPROVAL", "PERMISSION", "CONFIRM")):
        state = "waiting"
        status = "running"
        brief = "🔔 待你批准 · 点我跳转"
        message = f"【{display_title}】老大~ 需要你点一下批准哦！"
    elif last_step_type == "USER_INPUT" and age < 180:
        state = "thinking"
        status = "running"
        brief = f"💡 思考: {display_title}"
        message = f"正在思考：{display_title}"
    elif last_planner:
        tcalls = last_planner.get("tool_calls") or []
        reply_text = last_planner.get("content") or ""
        pending_count = max(0, len(tcalls) - generics_after_planner) if tcalls else 0
        if tcalls and last_step_type in ("PLANNER_RESPONSE", "GENERIC"):
            if pending_count > 0:
                approval_label = _detect_antigravity_approval_in_calls(tcalls, age=age)
                if approval_label and age < 600:
                    state = "waiting"
                    status = "running"
                    brief = f"🔔 {approval_label} · 待批准"
                    message = f"【{display_title}】老大~ {approval_label}，等你点批准哦！"
                elif age < 150:
                    active_idx = min(generics_after_planner, len(tcalls) - 1)
                    picked = _pick_best_tool_call(tcalls, start_idx=active_idx)
                    if picked:
                        _, _, state, brief, rich_msg = picked
                        status = "running"
                        message = rich_msg
                    else:
                        state = "thinking"
                        status = "running"
                        brief = "💡 深度思考中"
                        message = "正在推进任务中~"
                else:
                    state = "success"
                    status = "completed"
                    brief = "✅ 本轮已完成"
                    message = "本轮任务搞定啦！点头上绿云朵可收起~"
            else:
                # All tool calls in last_planner have finished -> inspect ANY error in the batch,
                # retain recent fast-tool states (e.g. write_file/edit_file) briefly, or advance to thinking!
                err_hint = None
                err_tc_idx = len(tcalls) - 1
                for g_idx, g_obj in enumerate(generics_since_planner):
                    g_st = str(g_obj.get("status") or "").upper()
                    gtxt = str(g_obj.get("error") or g_obj.get("content") or "")
                    if g_st == "ERROR" or "Command exited with code 1" in gtxt or "Traceback (most recent" in gtxt:
                        err_hint = gtxt or "执行报错"
                        if g_idx < len(tcalls):
                            err_tc_idx = g_idx
                if err_hint and age < 150:
                    err_tc = tcalls[err_tc_idx] if isinstance(tcalls[err_tc_idx], dict) else {}
                    tname = err_tc.get("name") or ""
                    raw_args = err_tc.get("args") or {}
                    clean_args = {k: _parse_arg_value(v) for k, v in raw_args.items()} if isinstance(raw_args, dict) else {}
                    state, brief, rich_msg = classify_tool_call_rich(tname, args=clean_args, error=err_hint)
                    is_sb_err = _is_sandbox_permission_error(err_hint, tool_name=tname, args=clean_args)
                    status = "running" if is_sb_err else "error"
                    message = rich_msg
                elif last_generic and str(last_generic.get("status") or "").upper() == "RUNNING" and age < 150:
                    state = "running"
                    status = "running"
                    brief = "⚡ 后台任务运行中"
                    message = "后台任务运行中"
                elif age < 8.5:
                    # Fast local tools (write_file/edit_file/read_file/grep_search) finish in <20ms!
                    # Keep surfacing the highest-priority tool from this batch so active animations shine.
                    picked = _pick_best_tool_call(tcalls, start_idx=0)
                    if picked:
                        _, _, state, brief, rich_msg = picked
                        status = "running"
                        message = rich_msg
                    else:
                        state = "thinking"
                        status = "running"
                        brief = "💡 分析执行结果"
                        message = "整理执行结果，规划下一步"
                elif age < 90:
                    picked = _pick_best_tool_call(tcalls, start_idx=0)
                    if picked and picked[2] in ("coding", "debugging", "running", "reading", "searching"):
                        _, _, state, brief, rich_msg = picked
                        status = "running"
                        message = rich_msg
                    else:
                        state = "thinking"
                        status = "running"
                        brief = "💡 分析执行结果"
                        message = "整理执行结果，规划下一步"
                else:
                    state = "success"
                    status = "completed"
                    brief = "✅ 本轮已完成"
                    message = "本轮任务搞定啦！点头上绿云朵可收起~"
        elif reply_text and not tcalls:
            # Final assistant response delivered -> task completed!
            snippet = _clean_markdown_snippet(reply_text, max_len=24)
            state = "success"
            status = "completed"
            brief = f"✅ {snippet}" if snippet else "✅ 本轮已完成"
            message = f"搞定啦！{snippet}" if snippet else "本轮任务已完成~"
        else:
            state = "thinking" if age < 90 else "success"
            status = "running" if age < 90 else "completed"
            brief = f"💡 {last_user or turn_summary or '思考中...'}" if status == "running" else f"✅ {last_user or turn_summary or '已完成'}"
            message = f"【{display_title}】{brief}"

    out_item = {
        "id": conv_id,
        "hostSessionId": conv_id,
        "hostPlatform": "antigravity",
        "title": title,
        "state": state,
        "brief": brief[:42],
        "message": message[:80],
        "status": status,
        "progress": 100 if status == "completed" else 0,
        "source": "antigravity-log",
        "updatedAt": mtime,
        "_mtime": mtime,
    }
    _apply_turn_summary(out_item, turn_summary, submitted_at)
    return out_item


_HOST_WATCHER_MOD = None
_HOST_PRESENCE_CACHE = {"ts": 0.0, "data": None}


def _load_host_watcher_helper():
    global _HOST_WATCHER_MOD
    if _HOST_WATCHER_MOD is not None:
        return _HOST_WATCHER_MOD
    try:
        import importlib.util
        here = Path(__file__).resolve().parent
        candidates = [here.parent / "bin" / "host_watcher.py"]
        if getattr(sys, "frozen", False):
            meipass = getattr(sys, "_MEIPASS", None)
            if meipass:
                candidates.append(Path(meipass) / "bin" / "host_watcher.py")
            candidates.append(Path(sys.executable).resolve().parent / "host_watcher.py")
        candidates.append(Path.home() / ".gemini" / "config" / "plugins" / "deskmate" / "bin" / "host_watcher.py")
        script = next((p for p in candidates if p.is_file()), None)
        if script:
            spec = importlib.util.spec_from_file_location("deskmate_host_watcher_srv", str(script))
            if spec and spec.loader:
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                _HOST_WATCHER_MOD = mod
                return mod
    except Exception:
        pass
    return None


def _get_live_host_presence(ttl=1.2):
    """Fast zero-subprocess snapshot of whether Antigravity is currently running."""
    if os.environ.get("DESKMATE_SKIP_HOST_LIVENESS") == "1":
        return {"enforced": False, "antigravityAlive": True}
    now = time.time()
    cached = _HOST_PRESENCE_CACHE.get("data")
    if cached is not None and (now - _HOST_PRESENCE_CACHE.get("ts", 0.0) < ttl):
        return cached
    hw = _load_host_watcher_helper()
    if not hw or not hasattr(hw, "list_host_pids") or not getattr(hw, "IS_SUPPORTED_PLATFORM", True):
        return {"enforced": False, "antigravityAlive": True}
    try:
        pids = hw.list_host_pids()
        agy_pids = set(pids.get("antigravity") or set())
        data = {
            "enforced": True,
            "antigravityAlive": bool(agy_pids),
        }
        _HOST_PRESENCE_CACHE["ts"] = now
        _HOST_PRESENCE_CACHE["data"] = data
        return data
    except Exception:
        return {"enforced": False, "antigravityAlive": True}


_CONV_UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def _get_antigravity_brain_dirs():
    """Return deduplicated list of existing Antigravity brain directories on this host."""
    home = Path.home()
    cached_paths = _load_discovered_paths(refresh=False)
    agy_brains = []
    if os.environ.get("ANTIGRAVITY_DATA_DIR"):
        agy_brains.append(Path(os.environ["ANTIGRAVITY_DATA_DIR"]).expanduser() / "brain")
    for bd in ((cached_paths.get("antigravity") or {}).get("brainDirs") or []):
        agy_brains.append(Path(bd).expanduser())
    agy_brains.append(home / ".gemini" / "antigravity" / "brain")
    seen = set()
    out = []
    for agy_brain in agy_brains:
        try:
            res_b = agy_brain.resolve()
        except Exception:
            res_b = agy_brain
        if res_b in seen or not agy_brain.is_dir():
            continue
        seen.add(res_b)
        out.append(agy_brain)
    return out


def discover_real_local_sessions(
    max_age_sec=1800,
    limit=6,
    min_ts=None,
    include_antigravity=True,
):
    """Discover real, currently live local conversations from Antigravity."""
    now = time.time()
    candidates = []

    if include_antigravity:
        for agy_brain in _get_antigravity_brain_dirs():
            try:
                for conv_dir in agy_brain.iterdir():
                    tfile = conv_dir / ".system_generated" / "logs" / "transcript.jsonl"
                    if tfile.is_file():
                        mt = tfile.stat().st_mtime
                        if now - mt <= max_age_sec:
                            candidates.append((mt, tfile))
            except Exception:
                pass

    candidates.sort(key=lambda x: x[0], reverse=True)
    merged = {}
    for _, fpath in candidates[: max(limit, 8)]:
        parsed = parse_antigravity_transcript(fpath)
        if parsed:
            merged[parsed["id"]] = parsed

    results = sorted(merged.values(), key=lambda x: x.get("_mtime", x.get("updatedAt", 0)), reverse=True)
    return results[:limit]


class AvatarStateHub:
    def __init__(self):
        self._lock = threading.Lock()
        self._subscribers = set()
        self._z_counter = 1
        self._inbox = []
        self._ls_bridge = {
            "address": os.environ.get("ANTIGRAVITY_LS_ADDRESS", ""),
            "csrf": os.environ.get("ANTIGRAVITY_CSRF_TOKEN", ""),
            "projectId": os.environ.get("ANTIGRAVITY_PROJECT_ID", ""),
        }
        self.sessions = {}
        self.active_session_id = None
        self._host_focused_session_id = None
        self._pending_tools = {}  # sid -> {tool_call_id: {toolName, label, startedAt, promoteAfter, promoted, title}}
        self._waiting_tools = {}  # sid -> {tool_call_id: startedAt} (tracks active approval tool IDs against parallel races)
        self._cancel_requested = {}  # sid -> {requestedAt, title, hostSessionId, hostPlatform, turnSteps, turnSeq} (per-session hook pause)
        self._active_turns = {}  # sid -> {seq, startedAt, turnSteps} (explicit turn-epoch tracker for cancel-then-resend safety)
        self._last_cancelled_turn = {}  # sid -> {cancelledAt, turnSteps, turnSeq} (suppresses late old-turn events after cancel)
        self._superseded_cancels = {}  # sid -> {clearedAt, newTurnSeq, consumed} (ignores 1 late Stop from superseded cancel)
        self._state_hold = {}  # sid -> {"state": str, "priority": int, "startedAt": float, "until": float}
        self._deferred_transitions = {}  # sid -> list of scheduled transition dicts
        self._recent_error_ts = {}  # sid -> float (last error ts for error -> debugging handoff)
        self._session_context = {}  # sid -> {"lastWorkState", "lastTarget", "intentKind", "beatStep", "lastBeatAt"}
        self._last_activity_ts = time.time()
        self._last_manual_ts = 0.0
        self._user_pinned_sid = None
        self._user_pinned_until = 0.0
        self._started_at = time.time()
        self._host_started_at = {"antigravity": self._started_at}
        self._prev_host_alive = {"antigravity": None}
        self._dismissed_mtimes = {}  # Remember dismissed completed/cancelled sessions until new activity arrives
        self._cancelled_ids = set()  # Synthetic queued/co-create session IDs explicitly cancelled by user
        self._deleted_conv_ids = {}  # conv_id -> deleted_ts (prevents late ghost hooks from resurrecting deleted convs)
        self._archived_conv_ids = {}  # conv_id -> archived_ts (suppresses archived convs until user unarchives them)
        self._brain_seen_sids = set()  # UUID sessions observed with an Antigravity brain directory on disk
        self._brain_missing_strikes = {}  # sid -> consecutive missing brain dir ticks (offline FS deletion fallback)
        self._last_synced_sig = {}
        self._bridge_alive = False
        self._last_launch_error = None
        default_home = Path(os.environ.get("DESKMATE_HOME") or os.environ.get("DESKBUDDY_HOME") or (Path.home() / ".deskmate"))
        if not os.environ.get("DESKMATE_HOME") and not os.environ.get("DESKMATE_CONFIG") and not os.environ.get("DESKBUDDY_CONFIG"):
            try:
                legacy_home = Path.home() / ".deskbuddy"
                if legacy_home.is_dir() and not (default_home / "config.json").is_file():
                    default_home.mkdir(parents=True, exist_ok=True)
                    for fname in ("config.json", "dismissed_sessions.json"):
                        src_f = legacy_home / fname
                        dst_f = default_home / fname
                        if src_f.is_file() and not dst_f.is_file():
                            shutil.copy2(src_f, dst_f)
                    for dname in ("packs", "orb_cache", "uploads"):
                        src_d = legacy_home / dname
                        dst_d = default_home / dname
                        if src_d.is_dir():
                            dst_d.mkdir(parents=True, exist_ok=True)
                            for it in src_d.iterdir():
                                tg = dst_d / it.name
                                if not tg.exists():
                                    if it.is_dir():
                                        shutil.copytree(it, tg)
                                    elif it.is_file():
                                        shutil.copy2(it, tg)
            except Exception:
                pass
        self._config_path = Path(
            os.environ.get("DESKMATE_CONFIG") or os.environ.get("DESKBUDDY_CONFIG") or str(default_home / "config.json")
        )
        self._bridge_path = self._config_path.parent / "bridge.json"
        self._sidecar_path = self._config_path.parent / "sidecar.json"
        self._session_boot_path = self._config_path.parent / "session_boot.json"
        self._dismissed_sessions_path = self._config_path.parent / "dismissed_sessions.json"
        self._host_path = self._config_path.parent / "host.json"
        self._ephemeral_convs_path = self._config_path.parent / "ephemeral_convs.json"
        self._uploads_dir = self._config_path.parent / "uploads"
        self._packs_dir = Path(
            os.environ.get("DESKMATE_PACKS_DIR", str(self._config_path.parent / "packs"))
        )
        self._ephemeral_active = {}
        self._ephemeral_cleaned = set()
        self._sidecar_url = ""
        self._sidecar_alive = False
        self._sidecar_last_probe = 0.0
        self._sidecar_probing = False
        self._load_ephemeral_convs()
        self._load_dismissed_mtimes()
        self.host_platform = self._detect_host_platform()
        self._bridge_mtime = 0.0
        self._load_persisted_bridge()
        self.packs = self._scan_packs()
        self._packs_sig = self._compute_packs_sig(self.packs)
        self.config = self._load_config()
        self.current = {
            "state": "idle",
            "message": "DeskMate 已就绪！打开任意会话干活或拖文件给我试试~",
            "progress": 0,
            "intensity": 1.0,
            "source": "hub",
            "sessionId": "default",
            "updatedAt": time.time(),
        }
        # Warm sidecar probe, zero-config path discovery & real multi-session clouds asynchronously!
        if os.environ.get("DESKMATE_NO_AUTODISCOVER") != "1":
            if not (self._config_path.parent / "paths.json").is_file():
                threading.Thread(target=_load_discovered_paths, kwargs={"refresh": False}, daemon=True).start()
        self._schedule_sidecar_probe_async(ttl=0.0)
        if os.environ.get("AGENT_AVATAR_NO_WATCHER") != "1" and os.environ.get("DESKMATE_NO_WATCHER") != "1":
            threading.Thread(target=self._real_session_watcher_loop, daemon=True).start()

    def _is_valid_character_id(self, ch):
        return (ch in VALID_CHARACTERS) or (str(ch).startswith("pack:") and len(str(ch)) > 5)

    def _is_valid_scene_id(self, sc):
        return (sc in VALID_SCENES) or (str(sc).startswith("pack:") and len(str(sc)) > 5)

    def _backup_corrupted_config(self, reason):
        """Preserve a user's corrupted config.json as a timestamped backup before defaults are ever written."""
        try:
            if not self._config_path.is_file():
                return
            raw_bytes = self._config_path.read_bytes()
            existing_baks = sorted(self._config_path.parent.glob(f"{self._config_path.name}.corrupt.*.bak"))
            if existing_baks:
                try:
                    if existing_baks[-1].read_bytes() == raw_bytes:
                        return
                except Exception:
                    pass
            stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
            bak_path = self._config_path.with_name(f"{self._config_path.name}.corrupt.{stamp}.bak")
            bak_path.write_bytes(raw_bytes)
            sys.stderr.write(
                f"[DeskMateHub] Warning: corrupted config '{self._config_path}' ({reason}); "
                f"original preserved at '{bak_path}'\n"
            )
            sys.stderr.flush()
        except Exception:
            pass

    def _load_config(self):
        cfg = dict(DEFAULT_CONFIG)
        cfg["modules"] = dict(DEFAULT_MODULES)
        try:
            if self._config_path.is_file():
                raw = json.loads(self._config_path.read_text(encoding="utf-8-sig"))
                if isinstance(raw, dict):
                    for k in DEFAULT_CONFIG:
                        if k == "modules" and isinstance(raw.get("modules"), dict):
                            merged_m = dict(DEFAULT_MODULES)
                            for mk in DEFAULT_MODULES:
                                if mk in raw["modules"]:
                                    merged_m[mk] = bool(raw["modules"][mk])
                            cfg["modules"] = merged_m
                        elif k in raw:
                            cfg[k] = raw[k]
                else:
                    self._backup_corrupted_config("root JSON value is not an object")
        except Exception as exc:
            self._backup_corrupted_config(str(exc))
        if cfg.get("appMode") not in VALID_APP_MODES:
            cfg["appMode"] = "work"
        if cfg.get("snakeSkin") not in VALID_SNAKE_SKINS:
            cfg["snakeSkin"] = "cat"
        if cfg.get("snakeScene") not in VALID_SNAKE_SCENES:
            cfg["snakeScene"] = "meadow"
        if cfg.get("snakeDifficulty") not in VALID_SNAKE_DIFFICULTIES:
            cfg["snakeDifficulty"] = "normal"
        if not self._is_valid_character_id(cfg.get("character")):
            cfg["character"] = "lab-leader"
        if not self._is_valid_scene_id(cfg.get("scene")):
            cfg["scene"] = "ai-lab"
        try:
            cfg["opacity"] = max(0.35, min(1.0, float(cfg.get("opacity", 1.0))))
        except Exception:
            cfg["opacity"] = 1.0
        # Unified Soft-Chibi dynamic arm rig is mandatory and cannot be disabled by config
        cfg["unifiedCustomArms"] = True
        return cfg

    def _save_config_locked(self):
        try:
            _atomic_write_text(
                self._config_path,
                json.dumps(self.config, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    def _detect_host_platform(self):
        """Pin DeskMate exclusively to Antigravity."""
        return "antigravity"

    def get_config(self):
        with self._lock:
            out = dict(self.config)
            out["modules"] = dict(self.config.get("modules") or DEFAULT_MODULES)
            out["hostPlatform"] = self.host_platform
            return out

    def update_config(self, patch):
        if not isinstance(patch, dict):
            raise ValueError("Config payload must be a JSON object")
        with self._lock:
            if "character" in patch:
                ch = str(patch["character"])
                if not self._is_valid_character_id(ch):
                    raise ValueError(f"Invalid character '{ch}'. Valid: {sorted(VALID_CHARACTERS)} or pack:<id>")
                self.config["character"] = ch
            if "scene" in patch:
                sc = str(patch["scene"])
                if not self._is_valid_scene_id(sc):
                    raise ValueError(f"Invalid scene '{sc}'. Valid: {sorted(VALID_SCENES)} or pack:<id>")
                self.config["scene"] = sc
            if "customAvatar" in patch:
                val = patch["customAvatar"]
                self.config["customAvatar"] = str(val) if val else None
            if "customScene" in patch:
                val = patch["customScene"]
                self.config["customScene"] = str(val) if val else None
            if "stickyNote" in patch:
                self.config["stickyNote"] = str(patch["stickyNote"] or "")[:80]
            if "dnd" in patch:
                self.config["dnd"] = bool(patch["dnd"])
            # Always keep unified Soft-Chibi arm rig permanently enforced
            self.config["unifiedCustomArms"] = True
            if "sound" in patch:
                self.config["sound"] = bool(patch["sound"])
            if "onboardingCompleted" in patch:
                self.config["onboardingCompleted"] = bool(patch["onboardingCompleted"])
            if "opacity" in patch:
                self.config["opacity"] = round(max(0.35, min(1.0, float(patch["opacity"]))), 2)
            if "appMode" in patch:
                mode = str(patch["appMode"]).strip().lower()
                if mode not in VALID_APP_MODES:
                    raise ValueError(f"Invalid appMode '{mode}'. Valid: {sorted(VALID_APP_MODES)}")
                self.config["appMode"] = mode
            if "snakeSkin" in patch:
                sk = str(patch["snakeSkin"]).strip().lower()
                if sk not in VALID_SNAKE_SKINS:
                    raise ValueError(f"Invalid snakeSkin '{sk}'. Valid: {sorted(VALID_SNAKE_SKINS)}")
                self.config["snakeSkin"] = sk
            if "snakeScene" in patch:
                ssc = str(patch["snakeScene"]).strip().lower()
                if ssc not in VALID_SNAKE_SCENES:
                    raise ValueError(f"Invalid snakeScene '{ssc}'. Valid: {sorted(VALID_SNAKE_SCENES)}")
                self.config["snakeScene"] = ssc
            if "snakeDifficulty" in patch:
                sdf = str(patch["snakeDifficulty"]).strip().lower()
                if sdf not in VALID_SNAKE_DIFFICULTIES:
                    raise ValueError(f"Invalid snakeDifficulty '{sdf}'. Valid: {sorted(VALID_SNAKE_DIFFICULTIES)}")
                self.config["snakeDifficulty"] = sdf
            if "snakeBgmVol" in patch:
                self.config["snakeBgmVol"] = round(max(0.0, min(1.0, float(patch["snakeBgmVol"]))), 2)
            if "snakeSfxVol" in patch:
                self.config["snakeSfxVol"] = round(max(0.0, min(1.0, float(patch["snakeSfxVol"]))), 2)
            if "snakeMasterVol" in patch:
                self.config["snakeMasterVol"] = round(max(0.0, min(1.0, float(patch["snakeMasterVol"]))), 2)
            if "snakeMuted" in patch:
                self.config["snakeMuted"] = bool(patch["snakeMuted"])
            if "snakeHighScores" in patch and isinstance(patch["snakeHighScores"], dict):
                cur_hs = dict(self.config.get("snakeHighScores") or {})
                for df_key, rec in patch["snakeHighScores"].items():
                    if df_key in VALID_SNAKE_DIFFICULTIES and isinstance(rec, dict):
                        cur_hs[df_key] = {
                            "score": max(0, int(rec.get("score", 0))),
                            "length": max(0, int(rec.get("length", 0))),
                            "catches": max(0, int(rec.get("catches", 0))),
                        }
                self.config["snakeHighScores"] = cur_hs
            if "modules" in patch and isinstance(patch["modules"], dict):
                mods = dict(self.config.get("modules") or DEFAULT_MODULES)
                for mk in DEFAULT_MODULES:
                    if mk in patch["modules"]:
                        mods[mk] = bool(patch["modules"][mk])
                self.config["modules"] = mods
                if "sfx" in patch["modules"]:
                    self.config["sound"] = bool(mods["sfx"])
            self._save_config_locked()
            snap = dict(self.config)
            snap["modules"] = dict(self.config.get("modules") or DEFAULT_MODULES)
        self.broadcast("config", snap)
        return snap

    # =========================================================================
    # Open Pack Protocol (~/.deskmate/packs/<pack-id>/pack.json) & Co-Creation
    # =========================================================================

    def _normalize_pack(self, pack_id, raw):
        if not isinstance(raw, dict):
            return None
        pid = re.sub(r"[^a-zA-Z0-9_-]", "-", str(pack_id or raw.get("id") or "custom-pack")).strip("-")[:40] or "custom-pack"
        kind = str(raw.get("kind") or "bundle").lower()
        if kind not in ("character", "scene", "bundle"):
            kind = "bundle"

        def asset_url(val):
            if not val or not isinstance(val, str):
                return None
            if val.startswith("data:") or val.startswith("http://") or val.startswith("https://") or val.startswith("/api/"):
                return val
            clean = Path(val).name
            return f"/api/packs/{pid}/assets/{clean}"

        avatar = None
        raw_sv = str(raw.get("schemaVersion") or "")
        is_v3_pack = raw_sv.endswith("/v3")
        is_v2_pack = raw_sv.endswith("/v2")
        if isinstance(raw.get("avatar"), dict):
            av = raw["avatar"]
            raw_expr = av.get("expressions") if isinstance(av.get("expressions"), dict) else {}
            expr_urls = {str(k): asset_url(v) for k, v in raw_expr.items() if asset_url(v)}
            if not expr_urls and av.get("image"):
                u = asset_url(av.get("image"))
                if u:
                    expr_urls["default"] = u

            # Legacy v2: Optional bespoke synchronized arm cutouts (arms.left / arms.right)
            raw_arms = av.get("arms") if isinstance(av.get("arms"), dict) else None
            arms_spec = None
            if raw_arms:
                arm_l = asset_url(raw_arms.get("left"))
                arm_r = asset_url(raw_arms.get("right"))
                if arm_l or arm_r:
                    is_v2_pack = True
                    sp = raw_arms.get("shoulderPivot") if isinstance(raw_arms.get("shoulderPivot"), dict) else {}
                    hs = raw_arms.get("handSocket") if isinstance(raw_arms.get("handSocket"), dict) else {}
                    arms_spec = {
                        "left": arm_l,
                        "right": arm_r,
                        "restAngleDeg": max(-45.0, min(45.0, float(raw_arms.get("restAngleDeg", 0.0)))),
                        "shoulderPivot": {
                            "x": max(0.25, min(0.75, float(sp.get("x", 0.50)))),
                            "y": max(0.05, min(0.32, float(sp.get("y", 0.14)))),
                        },
                        "elbowRatio": max(0.35, min(0.68, float(raw_arms.get("elbowRatio", 0.51)))),
                        "handSocket": {
                            "x": max(0.25, min(0.75, float(hs.get("x", 0.50)))),
                            "y": max(0.70, min(0.96, float(hs.get("y", 0.88)))),
                        },
                        "lengthScale": max(0.72, min(1.20, float(raw_arms.get("lengthScale", 1.0)))),
                        "widthScale": max(0.72, min(1.22, float(raw_arms.get("widthScale", 1.0)))),
                    }

            # Track B: Optional pose_sheet key poses with bespoke baked arms
            raw_poses = av.get("poses") if isinstance(av.get("poses"), dict) else {}
            pose_urls = {str(k): asset_url(v) for k, v in raw_poses.items() if asset_url(v)}
            if pose_urls:
                is_v2_pack = True

            # Determine rigMode cleanly with strict v3/v2/v1 compatibility
            raw_rig_mode = str(av.get("rigMode") or "").strip().lower()
            if raw_rig_mode not in ("unified_chibi", "layered_2dof", "pose_sheet", "procedural"):
                if pose_urls:
                    raw_rig_mode = "pose_sheet"
                elif arms_spec and not is_v3_pack:
                    raw_rig_mode = "layered_2dof"
                else:
                    raw_rig_mode = "unified_chibi"
            elif raw_rig_mode == "layered_2dof" and not arms_spec:
                raw_rig_mode = "unified_chibi"
            elif raw_rig_mode == "pose_sheet" and not pose_urls:
                raw_rig_mode = "unified_chibi"
            if raw_rig_mode == "unified_chibi":
                is_v3_pack = True

            # Unified clamped rig constraints & body archetype preset
            raw_rig = av.get("rig") if isinstance(av.get("rig"), dict) else {}
            archetype = str(raw_rig.get("archetype") or "chibi_human").strip().lower()
            if archetype not in RIG_ARCHETYPE_PRESETS:
                archetype = "chibi_human"
            preset = RIG_ARCHETYPE_PRESETS[archetype]
            raw_dof = raw_rig.get("dof") if isinstance(raw_rig.get("dof"), dict) else {}
            p_dof = preset["dof"]
            raw_fsz = raw_rig.get("faceSafeZone") if isinstance(raw_rig.get("faceSafeZone"), dict) else {}
            p_fsz = preset["faceSafeZone"]
            z_order = str(raw_rig.get("zOrder") or "auto").strip().lower()
            if z_order not in ("auto", "front", "back"):
                z_order = "auto"

            rig_spec = {
                "archetype": archetype,
                "shoulderSpanFrac": list(preset["shoulderSpanFrac"]),
                "shoulderYFrac": float(preset["shoulderYFrac"]),
                "armLengthScale": max(0.68, min(1.18, float(raw_rig.get("armLengthScale", preset["armLengthScale"])))),
                "armWidthScale": max(0.76, min(1.20, float(raw_rig.get("armWidthScale", preset["armWidthScale"])))),
                "shoulderOverlapPx": max(10.0, min(26.0, float(raw_rig.get("shoulderOverlapPx", preset["shoulderOverlapPx"])))),
                "dof": {
                    "shoulderMinDeg": max(-160.0, min(-45.0, float(raw_dof.get("shoulderMinDeg", p_dof["shoulderMinDeg"])))),
                    "shoulderMaxDeg": max(8.0, min(22.0, float(raw_dof.get("shoulderMaxDeg", p_dof["shoulderMaxDeg"])))),
                    "elbowMinDeg": max(0.0, min(30.0, float(raw_dof.get("elbowMinDeg", p_dof["elbowMinDeg"])))),
                    "elbowMaxDeg": max(55.0, min(134.0, float(raw_dof.get("elbowMaxDeg", p_dof["elbowMaxDeg"])))),
                    "stretchMin": max(0.62, min(0.95, float(raw_dof.get("stretchMin", p_dof["stretchMin"])))),
                    "stretchMax": max(1.0, min(1.22, float(raw_dof.get("stretchMax", p_dof["stretchMax"])))),
                },
                "faceSafeZone": {
                    "cx": max(-20.0, min(20.0, float(raw_fsz.get("cx", p_fsz["cx"])))),
                    "cy": max(-205.0, min(-120.0, float(raw_fsz.get("cy", p_fsz["cy"])))),
                    "rx": max(34.0, min(78.0, float(raw_fsz.get("rx", p_fsz["rx"])))),
                    "ry": max(32.0, min(72.0, float(raw_fsz.get("ry", p_fsz["ry"])))),
                },
                "zOrder": z_order,
            }

            outfit = av.get("outfit") if isinstance(av.get("outfit"), dict) else {}
            body_mode = str(av.get("bodyMode") or ("upper_body" if (raw_rig_mode in ("unified_chibi", "layered_2dof", "pose_sheet") or arms_spec or pose_urls) else "head_only")).lower()
            if body_mode not in ("upper_body", "head_only"):
                body_mode = "upper_body"
            raw_style = str(outfit.get("style") or "hoodie").strip().lower()
            raw_sleeve_style = str(outfit.get("sleeveStyle") or "").strip().lower()
            if raw_sleeve_style not in VALID_SLEEVE_STYLES:
                raw_sleeve_style = raw_style if raw_style in VALID_SLEEVE_STYLES else "hoodie"
            hand_style = str(outfit.get("handStyle") or ("robot" if raw_style == "robot" else "human")).strip().lower()
            if hand_style not in VALID_HAND_STYLES:
                hand_style = "human"
            primary_col = str(outfit.get("primaryColor") or "#4F46E5")
            arms_baked = True if raw_rig_mode == "pose_sheet" else bool(av.get("armsBaked", False))
            avatar = {
                "rigMode": raw_rig_mode,
                "expressions": expr_urls,
                "arms": arms_spec,
                "poses": pose_urls if pose_urls else None,
                "rig": rig_spec,
                "bodyMode": body_mode,
                "armsBaked": arms_baked,
                "frameShape": str(av.get("frameShape") or "cutout"),
                "bodyScale": max(0.7, min(1.4, float(av.get("bodyScale", av.get("headScale", 1.0))))),
                "headScale": max(0.6, min(1.5, float(av.get("headScale", 1.0)))),
                "headOffsetY": max(-40, min(40, float(av.get("headOffsetY", 0)))),
                "outfit": {
                    "style": raw_style,
                    "sleeveStyle": raw_sleeve_style,
                    "primaryColor": primary_col,
                    "sleeveColor": str(outfit.get("sleeveColor") or primary_col),
                    "cuffColor": str(outfit.get("cuffColor") or ""),
                    "handColor": str(outfit.get("handColor") or ""),
                    "handStyle": hand_style,
                    "outlineColor": str(outfit.get("outlineColor") or ""),
                    "accentColor": str(outfit.get("accentColor") or "#EEF2FF"),
                    "trimColor": str(outfit.get("trimColor") or "#C7D2FE"),
                    "badgeText": str(outfit.get("badgeText") or "AI")[:8],
                },
            }

        scene_spec = None
        if isinstance(raw.get("scene"), dict):
            sc = raw["scene"]
            scene_spec = {
                "background": asset_url(sc.get("background")),
                "ambientEffect": str(sc.get("ambientEffect") or "dust"),
                "boardTheme": str(sc.get("boardTheme") or "lab"),
                "palette": sc.get("palette") if isinstance(sc.get("palette"), dict) else {},
            }

        anims = []
        for a in (raw.get("customAnimations") or []):
            if not isinstance(a, dict) or not a.get("id"):
                continue
            aid = re.sub(r"[^a-zA-Z0-9_-]", "_", str(a["id"]))[:32]
            motion = a.get("motion") if isinstance(a.get("motion"), dict) else {}
            particles = a.get("particles") if isinstance(a.get("particles"), dict) else {}
            overlay = a.get("overlay") if isinstance(a.get("overlay"), dict) else {}
            anims.append({
                "id": aid,
                "packId": pid,
                "label": str(a.get("label") or aid)[:12],
                "icon": str(a.get("icon") or "✨")[:4],
                "duration": max(0.5, min(10.0, float(a.get("duration", 2.6)))),
                "bindToState": str(a["bindToState"]) if a.get("bindToState") in VALID_STATES else None,
                "bubbleText": str(a.get("bubbleText") or "")[:64],
                "sound": str(a.get("sound") or "pop"),
                "motion": {
                    "bobAmp": max(0.0, min(36.0, float(motion.get("bobAmp", 10.0)))),
                    "bobFreq": max(0.5, min(30.0, float(motion.get("bobFreq", 8.0)))),
                    "tiltAmp": max(0.0, min(0.35, float(motion.get("tiltAmp", 0.1)))),
                    "tiltFreq": max(0.5, min(24.0, float(motion.get("tiltFreq", 6.0)))),
                    "headNodAmp": max(0.0, min(0.35, float(motion.get("headNodAmp", 0.1)))),
                    "scaleSquash": max(0.0, min(0.25, float(motion.get("scaleSquash", 0.06)))),
                    "moveX": max(-140.0, min(140.0, float(motion.get("moveX", 0.0)))),
                    "armPose": str(motion.get("armPose") or "cheer"),
                },
                "particles": {
                    "kind": str(particles.get("kind") or "stars"),
                    "count": max(0, min(60, int(particles.get("count", 18)))),
                    "color": str(particles.get("color") or "#FACC15"),
                },
                "overlay": {
                    "sunglasses": bool(overlay.get("sunglasses", False)),
                    "halo": bool(overlay.get("halo", False)),
                    "blush": bool(overlay.get("blush", False)),
                    "auraColor": str(overlay.get("auraColor") or "") if overlay.get("auraColor") else None,
                },
            })

        return {
            "schemaVersion": "deskmate.pack/v3" if is_v3_pack else ("deskmate.pack/v2" if is_v2_pack else "deskmate.pack/v1"),
            "id": pid,
            "name": str(raw.get("name") or pid)[:20],
            "icon": str(raw.get("icon") or "✨")[:4],
            "kind": kind,
            "avatar": avatar,
            "scene": scene_spec,
            "customAnimations": anims,
            "updatedAt": raw.get("updatedAt") or time.time(),
        }

    def _scan_packs(self):
        packs = {}
        try:
            if self._packs_dir.is_dir():
                for sub in sorted(self._packs_dir.iterdir()):
                    manifest = sub / "pack.json"
                    if sub.is_dir() and manifest.is_file():
                        try:
                            raw = json.loads(manifest.read_text(encoding="utf-8-sig"))
                            norm = self._normalize_pack(sub.name, raw)
                            if norm:
                                packs[norm["id"]] = norm
                        except Exception:
                            pass
        except Exception:
            pass
        return packs

    def list_packs(self, rescan=False):
        with self._lock:
            if rescan:
                self.packs = self._scan_packs()
            return list(self.packs.values())

    def resolve_pack_asset(self, pack_id, filename):
        pid = re.sub(r"[^a-zA-Z0-9_-]", "-", str(pack_id or ""))
        clean_name = Path(str(filename or "")).name
        if not pid or not clean_name or Path(clean_name).suffix.lower() not in _ALLOWED_PACK_IMAGE_EXTS:
            return None
        pack_root = (self._packs_dir / pid).resolve()
        target = (pack_root / clean_name).resolve()
        try:
            target.relative_to(pack_root)
        except ValueError:
            return None
        return target if target.is_file() else None

    def install_pack(self, manifest, activate=True, _from_archive=False):
        if not isinstance(manifest, dict):
            raise ValueError("Pack manifest must be a JSON object")
        pid = re.sub(r"[^a-zA-Z0-9_-]", "-", str(manifest.get("id") or manifest.get("name") or f"pack-{int(time.time())}")).strip("-")[:40]
        if not pid:
            pid = f"pack-{int(time.time())}"
        pack_dir = self._packs_dir / pid
        pack_dir.mkdir(parents=True, exist_ok=True)

        # Persist raw manifest (copying any local absolute image paths into pack_dir cleanly!)
        saved_manifest = json.loads(json.dumps(manifest))
        saved_manifest["id"] = pid
        av_in = saved_manifest.get("avatar") if isinstance(saved_manifest.get("avatar"), dict) else {}
        raw_sv_in = str(saved_manifest.get("schemaVersion") or "")
        is_v3_in = (
            raw_sv_in.endswith("/v3")
            or av_in.get("rigMode") == "unified_chibi"
            or (isinstance(saved_manifest.get("avatar"), dict) and not av_in.get("arms") and not av_in.get("poses"))
        )
        is_v2_in = (
            raw_sv_in.endswith("/v2")
            or bool(av_in.get("arms"))
            or bool(av_in.get("poses"))
            or bool(av_in.get("rig"))
            or av_in.get("rigMode") in ("layered_2dof", "pose_sheet")
        )
        saved_manifest["schemaVersion"] = "deskmate.pack/v3" if is_v3_in else ("deskmate.pack/v2" if is_v2_in else "deskmate.pack/v1")
        saved_manifest["updatedAt"] = time.time()

        def localize_file(val, fallback_name):
            if not val or not isinstance(val, str):
                return val
            if val.startswith("data:") or val.startswith("http://") or val.startswith("https://") or val.startswith("/api/"):
                return val
            p = Path(val)
            if p.is_absolute() and p.is_file():
                if p.suffix.lower() not in _ALLOWED_PACK_IMAGE_EXTS:
                    raise ValueError(f"Unsupported pack asset extension: '{p.suffix}'")
                if p.stat().st_size > _MAX_PACK_ASSET_BYTES:
                    raise ValueError(f"Pack asset '{p.name}' exceeds 16 MB limit")
                dest_name = p.name or fallback_name
                dest = pack_dir / dest_name
                if dest.resolve() != p.resolve():
                    dest.write_bytes(p.read_bytes())
                return dest_name
            return Path(val).name

        if isinstance(saved_manifest.get("avatar"), dict):
            av = saved_manifest["avatar"]
            if isinstance(av.get("expressions"), dict):
                av["expressions"] = {
                    k: localize_file(v, f"{k}.png") for k, v in av["expressions"].items() if v
                }
            if av.get("image"):
                av["image"] = localize_file(av["image"], "default.png")
            if isinstance(av.get("arms"), dict):
                if av["arms"].get("left"):
                    av["arms"]["left"] = localize_file(av["arms"]["left"], "arm_left.png")
                if av["arms"].get("right"):
                    av["arms"]["right"] = localize_file(av["arms"]["right"], "arm_right.png")
            if isinstance(av.get("poses"), dict):
                av["poses"] = {
                    k: localize_file(v, f"pose_{k}.png") for k, v in av["poses"].items() if v
                }
        if isinstance(saved_manifest.get("scene"), dict) and saved_manifest["scene"].get("background"):
            saved_manifest["scene"]["background"] = localize_file(saved_manifest["scene"]["background"], "bg.png")

        # Programmatic Geometric & Palette QA Gate (runs on actual localized image assets!)
        qa_warnings = []
        qa_metrics = {}
        if isinstance(saved_manifest.get("avatar"), dict):
            av = saved_manifest["avatar"]
            is_pose_sheet = str(av.get("rigMode") or "").strip().lower() == "pose_sheet" and bool(av.get("poses"))
            body_mode_in = str(av.get("bodyMode") or "upper_body").strip().lower()
            if not _from_archive and not is_pose_sheet and body_mode_in != "head_only":
                expr_map_req = av.get("expressions") if isinstance(av.get("expressions"), dict) else {}
                missing_exprs = []
                for req_k in ("default", "happy", "error"):
                    fname = expr_map_req.get(req_k)
                    if not fname or not isinstance(fname, str):
                        missing_exprs.append(f"{req_k}.png")
                    elif not fname.startswith(("data:", "http://", "https://", "/api/")):
                        if not (pack_dir / Path(fname).name).is_file():
                            missing_exprs.append(f"{req_k}.png")
                if missing_exprs:
                    raise ValueError(
                        f"角色包必须完整包含 default.png、happy.png、error.png 三套必做表情立绘（当前缺少：{', '.join(missing_exprs)}），"
                        "请基于 default.png 保持同造型同构图补齐缺失表情并经 read_file 自检后重新调用 deskmate_install_pack 安装。"
                    )
            expr_map = av.get("expressions") if isinstance(av.get("expressions"), dict) else {}
            hero_name = expr_map.get("default") or av.get("image") or next(iter(expr_map.values()), None)
            if hero_name and isinstance(hero_name, str) and not hero_name.startswith(("data:", "http://", "https://", "/api/")):
                hero_path = pack_dir / Path(hero_name).name
                m = _inspect_image_metrics(hero_path)
                qa_metrics["avatarDefault"] = m
                if not m["exists"]:
                    qa_warnings.append(f"Avatar asset '{hero_name}' not found in pack directory.")
                elif m["width"] > 0 and m["height"] > 0:
                    if m["width"] < 128 or m["height"] < 128:
                        qa_warnings.append(f"Avatar resolution {m['width']}x{m['height']} is too small (recommended 512x640).")
                    if m["width"] > m["height"] * 1.25:
                        qa_warnings.append(f"Avatar aspect {m['width']}x{m['height']} is landscape; expected 4:5 portrait (512x640).")
                    if m["cleanBg"] is False:
                        qa_warnings.append("Avatar background corners are not transparent or uniform solid white; auto-cutout may leave background box.")
                    rig_mode_eff = str(av.get("rigMode") or "unified_chibi").lower()
                    if rig_mode_eff in ("unified_chibi", "layered_2dof") and not av.get("armsBaked"):
                        ratio = m.get("torsoToHeadRatio")
                        if ratio is not None and ratio > 1.48:
                            qa_warnings.append(
                                f"Torso/shoulder width ratio ({ratio}x head width) is unusually wide — verify NO baked arms/sleeves protrude from sides of default.png!"
                            )
                    # Auto-calibrate outfit colors from actual portrait pixels when omitted or default placeholder
                    outfit = av.setdefault("outfit", {}) if isinstance(av.get("outfit"), dict) else {}
                    av["outfit"] = outfit
                    if m.get("sampledSleeveColor") and (not outfit.get("sleeveColor") or str(outfit.get("sleeveColor")).lower() == "#4f46e5"):
                        outfit["sleeveColor"] = m["sampledSleeveColor"]
                        if not outfit.get("primaryColor") or str(outfit.get("primaryColor")).lower() == "#4f46e5":
                            outfit["primaryColor"] = m["sampledSleeveColor"]
                    if m.get("sampledOutlineColor") and not outfit.get("outlineColor"):
                        outfit["outlineColor"] = m["sampledOutlineColor"]
                    if m.get("sampledSkinColor") and not outfit.get("handColor") and str(outfit.get("handStyle") or "human") == "human":
                        outfit["handColor"] = m["sampledSkinColor"]

        if isinstance(saved_manifest.get("scene"), dict) and saved_manifest["scene"].get("background"):
            bg_name = saved_manifest["scene"]["background"]
            if isinstance(bg_name, str) and not bg_name.startswith(("data:", "http://", "https://", "/api/")):
                bg_m = _inspect_image_metrics(pack_dir / Path(bg_name).name)
                qa_metrics["sceneBackground"] = {"width": bg_m["width"], "height": bg_m["height"], "exists": bg_m["exists"]}
                if not bg_m["exists"]:
                    qa_warnings.append(f"Scene background '{bg_name}' not found in pack directory.")
                elif bg_m["width"] > 0 and bg_m["height"] > 0 and bg_m["height"] > bg_m["width"]:
                    qa_warnings.append(f"Scene background {bg_m['width']}x{bg_m['height']} is portrait; expected 16:10 landscape (960x580).")

        norm = self._normalize_pack(pid, saved_manifest)
        if not norm:
            raise ValueError("Normalized pack manifest is invalid")
        ephemeral_conv_id = None
        with self._lock:
            _atomic_write_text(pack_dir / "pack.json", json.dumps(saved_manifest, ensure_ascii=False, indent=2), encoding="utf-8")
            self.packs[pid] = norm
            self._packs_sig = self._compute_packs_sig(self.packs)
            packs_list = list(self.packs.values())
            ephem_info = self._ephemeral_active.get(pid)
            if ephem_info:
                ephemeral_conv_id = ephem_info.get("conversationId")

        self.broadcast("packs", {"packs": packs_list})
        self.broadcast("pack_installed", {"pack": norm})

        # Default activate=True: newly generated avatar/scene takes effect immediately!
        if activate:
            patch = {}
            if norm.get("avatar"):
                patch["character"] = f"pack:{pid}"
            if norm.get("scene"):
                patch["scene"] = f"pack:{pid}"
            if patch:
                self.update_config(patch)

        # Clean up any ephemeral Antigravity conversation created solely for generating this pack!
        cleaned_conv_id = self._schedule_cleanup_ephemeral_conversation(
            pack_id=pid,
            conv_id=ephemeral_conv_id,
            reason="completed",
            immediate=False,
        )
        if not cleaned_conv_id:
            # No ephemeral conversation to delete (e.g. installed from user's own chat); mark any matching cloud completed.
            completed_sessions_snap = None
            with self._lock:
                for s in self.sessions.values():
                    if s.get("packId") == pid or s.get("id") == pid:
                        s["status"] = "completed"
                        s["queued"] = False
                        s["state"] = "success"
                        s["brief"] = f"✅ 「{norm['name']}」已热加载生效"
                        s["progress"] = 100
                        s["updatedAt"] = time.time()
                        completed_sessions_snap = self._sessions_payload_locked()
            if completed_sessions_snap is not None:
                self.broadcast("sessions", completed_sessions_snap)
        else:
            self.set_message(
                f"🎉 专属卡通「{norm['name']}」已直接生效，已自动清理临时生图会话~",
                duration=5.0,
                source="co-create",
            )

        return {
            "pack": norm,
            "packDir": str(pack_dir.resolve()),
            "packs": packs_list,
            "ephemeralConversationCleaned": cleaned_conv_id,
            "qaReport": {
                "passed": len(qa_warnings) == 0,
                "warnings": qa_warnings,
                "metrics": qa_metrics,
            },
        }

    def export_pack_zip(self, pack_id):
        """Export a user custom pack folder into an in-memory .zip archive for one-click sharing."""
        raw_id = str(pack_id or "").strip()
        if raw_id.startswith("pack:"):
            raw_id = raw_id[5:]
        pid = re.sub(r"[^a-zA-Z0-9_-]", "-", raw_id).strip("-")[:40]
        if not pid or pid in VALID_CHARACTERS or pid in VALID_SCENES:
            raise ValueError("内置形象/场景不可导出，仅支持自定义包")
        pack_root = self._packs_dir.resolve()
        target_dir = (pack_root / pid).resolve()
        try:
            target_dir.relative_to(pack_root)
        except ValueError:
            raise ValueError("Invalid pack path")
        if not target_dir.is_dir() or not (target_dir / "pack.json").is_file():
            raise ValueError(f"Custom pack '{pid}' not found")

        allowed_ext = _ALLOWED_PACK_ZIP_EXTS
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for f in sorted(target_dir.iterdir()):
                if f.is_file() and f.suffix.lower() in allowed_ext:
                    zf.write(f, arcname=f.name)
        return f"{pid}.deskmate.zip", buf.getvalue()

    def import_pack_zip(self, data_b64, activate=True):
        """Safely import a .deskmate.zip custom pack archive with zip-slip, extension & size validation."""
        if not data_b64 or not isinstance(data_b64, str):
            raise ValueError("Missing 'dataBase64' field")
        payload = data_b64.split(",", 1)[1] if "," in data_b64[:80] else data_b64
        try:
            raw_zip = base64.b64decode(payload, validate=False)
        except Exception as exc:
            raise ValueError(f"Invalid base64 archive payload: {exc}")
        if len(raw_zip) > _MAX_PACK_ZIP_BYTES:
            raise ValueError(f"Pack archive exceeds {_MAX_PACK_ZIP_BYTES // (1024 * 1024)} MB limit")

        allowed_ext = _ALLOWED_PACK_ZIP_EXTS
        extracted = {}
        total_uncompressed = 0
        try:
            with zipfile.ZipFile(io.BytesIO(raw_zip), "r") as zf:
                infos = [zi for zi in zf.infolist() if not zi.is_dir()]
                if len(infos) > 32:
                    raise ValueError("Too many files in pack archive")
                for zi in infos:
                    if zi.file_size > _MAX_PACK_ASSET_BYTES:
                        raise ValueError(
                            f"File '{zi.filename}' exceeds {_MAX_PACK_ASSET_BYTES // (1024 * 1024)} MB limit"
                        )
                    parts = [p for p in Path(zi.filename.replace("\\", "/")).parts if p not in ("", ".")]
                    if not parts or any(p == ".." for p in parts):
                        continue
                    fname = parts[-1]
                    ext = Path(fname).suffix.lower()
                    if ext not in allowed_ext:
                        continue
                    with zf.open(zi, "r") as member:
                        chunk = member.read(_MAX_PACK_ASSET_BYTES + 1)
                    if len(chunk) > _MAX_PACK_ASSET_BYTES:
                        raise ValueError(
                            f"File '{fname}' exceeds {_MAX_PACK_ASSET_BYTES // (1024 * 1024)} MB unpacked limit"
                        )
                    total_uncompressed += len(chunk)
                    if total_uncompressed > _MAX_PACK_ZIP_UNCOMPRESSED_BYTES:
                        raise ValueError(
                            f"Archive uncompressed size exceeds {_MAX_PACK_ZIP_UNCOMPRESSED_BYTES // (1024 * 1024)} MB limit"
                        )
                    extracted[fname] = chunk
        except zipfile.BadZipFile:
            raise ValueError("Invalid or corrupted .zip archive")

        if "pack.json" not in extracted:
            raise ValueError("Archive does not contain a valid pack.json")
        try:
            manifest = json.loads(extracted["pack.json"].decode("utf-8-sig"))
        except Exception as exc:
            raise ValueError(f"Invalid pack.json encoding or syntax: {exc}")
        if not isinstance(manifest, dict):
            raise ValueError("Invalid pack.json manifest")

        pid = re.sub(r"[^a-zA-Z0-9_-]", "-", str(manifest.get("id") or manifest.get("name") or f"import-{int(time.time()) % 100000}")).strip("-")[:40]
        if not pid or pid in VALID_CHARACTERS or pid in VALID_SCENES:
            pid = f"import-{int(time.time()) % 100000}"
        manifest["id"] = pid
        if not self._normalize_pack(pid, manifest):
            raise ValueError("Invalid pack.json manifest structure")
        pack_dir = self._packs_dir / pid
        created_new = not pack_dir.exists()
        pack_dir.mkdir(parents=True, exist_ok=True)
        try:
            for fname, content in extracted.items():
                if fname != "pack.json":
                    (pack_dir / fname).write_bytes(content)
            return self.install_pack(manifest, activate=bool(activate), _from_archive=True)
        except Exception:
            if created_new:
                shutil.rmtree(pack_dir, ignore_errors=True)
            raise

    def delete_pack(self, pack_id):
        """Delete a user-created custom pack while strictly protecting all built-in characters and scenes."""
        raw_id = str(pack_id or "").strip()
        if raw_id.startswith("pack:"):
            raw_id = raw_id[5:]
        if not raw_id:
            raise ValueError("Missing packId")
        if raw_id in VALID_CHARACTERS or raw_id in VALID_SCENES:
            raise ValueError(f"内置形象/场景 '{raw_id}' 受保护，不可删除")
        pid = re.sub(r"[^a-zA-Z0-9_-]", "-", raw_id).strip("-")[:40]
        if not pid or pid in VALID_CHARACTERS or pid in VALID_SCENES:
            raise ValueError("内置形象/场景受保护，不可删除")

        pack_root = self._packs_dir.resolve()
        target_dir = (pack_root / pid).resolve()
        try:
            target_dir.relative_to(pack_root)
        except ValueError:
            raise ValueError("Invalid pack path")

        existed = False
        if target_dir.is_dir():
            import shutil
            shutil.rmtree(target_dir, ignore_errors=True)
            existed = True

        fallback_patch = {}
        with self._lock:
            if pid in self.packs:
                self.packs.pop(pid, None)
                existed = True
            self._packs_sig = self._compute_packs_sig(self.packs)
            packs_list = list(self.packs.values())
            if self.config.get("character") == f"pack:{pid}":
                fallback_patch["character"] = "lab-leader"
            if self.config.get("scene") == f"pack:{pid}":
                fallback_patch["scene"] = "ai-lab"

        if not existed:
            raise ValueError(f"Custom pack '{pid}' not found")

        self.broadcast("packs", {"packs": packs_list})
        if fallback_patch:
            self.update_config(fallback_patch)
        return {"deletedId": pid, "packs": packs_list, "config": self.get_config()}

    def trigger_custom_animation(self, animation_id, pack_id=None):
        with self._lock:
            target = None
            for p in self.packs.values():
                if pack_id and p["id"] != pack_id:
                    continue
                for a in p.get("customAnimations") or []:
                    if a["id"] == animation_id:
                        target = a
                        break
                if target:
                    break
        if not target:
            raise ValueError(f"Custom animation '{animation_id}' not found in installed packs")
        self.broadcast("custom_animation", target)
        return target

    def save_uploaded_reference(self, kind, data_url, filename=None):
        """Save user's uploaded raw portrait/scene image to ~/.deskmate/uploads/ for Agent cartoon stylization."""
        if not data_url or not isinstance(data_url, str):
            raise ValueError("Missing 'dataUrl' field")
        kind_clean = "scene" if str(kind).lower() == "scene" else "avatar"
        hdr = data_url[:48].lower()
        ext = ".jpg" if ("image/jpeg" in hdr or "image/jpg" in hdr) else (".webp" if "image/webp" in hdr else ".png")
        _, b64 = data_url.split(",", 1) if "," in data_url else ("", data_url)
        raw = base64.b64decode(b64)
        self._uploads_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S") + f"-{int(time.time() * 1000) % 1000:03d}"
        out_path = (self._uploads_dir / f"ref-{kind_clean}-{stamp}{ext}").resolve()
        out_path.write_bytes(raw)
        return {"kind": kind_clean, "path": str(out_path), "filename": out_path.name, "bytes": len(raw)}

    def launch_co_create_session(
        self,
        idea="",
        want_character=True,
        want_scene=False,
        want_animations=True,
        reference_avatar_path=None,
        reference_scene_path=None,
        overwrite_pack_id=None,
    ):
        self._load_persisted_bridge(force=True)
        host_plat = self.host_platform

        is_ref_avatar = bool(reference_avatar_path)
        is_ref_scene = bool(reference_scene_path)
        is_image_to_cartoon = is_ref_avatar or is_ref_scene

        ow_clean = ""
        if overwrite_pack_id:
            cand = str(overwrite_pack_id).strip()
            if cand.startswith("pack:"):
                cand = cand[5:]
            cand = re.sub(r"[^a-zA-Z0-9_-]", "-", cand).strip("-")[:40]
            if cand and cand not in VALID_CHARACTERS and cand not in VALID_SCENES:
                ow_clean = cand

        slug_prefix = "avatar" if (is_ref_avatar and not is_ref_scene) else ("scene" if (is_ref_scene and not is_ref_avatar) else "custom")
        slug = ow_clean or f"{slug_prefix}-{int(time.time()) % 100000}"
        pack_dir = (self._packs_dir / slug).resolve()
        overwrite_note = f"- overwriteMode: TRUE（必须使用固定 id `{slug}` 覆盖原定制包！）\n" if ow_clean else ""
        hub_host = os.environ.get("DESKMATE_HOST") or os.environ.get("AGENT_AVATAR_HOST") or "127.0.0.1"
        hub_port = os.environ.get("DESKMATE_PORT") or os.environ.get("AGENT_AVATAR_PORT") or "17890"
        hub_url = f"http://{hub_host}:{hub_port}"

        if is_image_to_cartoon:
            if is_ref_avatar and not is_ref_scene:
                task_title = "覆盖重绘软萌卡通形象" if ow_clean else "参考头像转软萌卡通形象"
                idea_clean = task_title
                prompt = (
                    f"【DeskMate 标准化图生卡通任务 · deskmate.pack/v3 · 模式: AVATAR_ONLY】\n"
                    f"本任务无自由文本 Prompt，请严格按下方 v3 软萌统一骨骼规范执行，无需向用户反问确认，直接完成视觉自检、检查安装 QA 报告并热加载生效！\n\n"
                    f"【输入与目标信息（参考图仅提取特征，严禁直接复用原图）】：\n"
                    f"- referenceAvatarPath: `{reference_avatar_path}`\n"
                    f"- targetPackId: `{slug}`\n"
                    f"- targetPackDir: `{pack_dir}`\n"
                    f"- localHubUrl: `{hub_url}`（若本会话未挂载 MCP 工具，直接用等价 HTTP 接口，严禁因缺少 MCP 工具而中止任务！）\n"
                    f"{overwrite_note}\n"
                    f"【核心画风与严格构图蓝图 — Soft Chibi 软萌绘本风（v3 统一手臂架构）】：\n"
                    f"✅ 必须严格满足：\n"
                    f"  1. **必须完整生成 3 套无臂软萌上半身表情立绘（缺一不可：`default.png` + `happy.png` + `error.png`）**：每张均为 `512x640` (4:5 竖版)，纯透明底或干净纯白底 (`#FFFFFF`)；**严禁再单独生成 `arm_left.png` / `arm_right.png`**（DeskMate v3 内置统一 Soft-Chibi 赛璐璐骨骼手臂，自动贴合体型与配色，彻底杜绝怪异手臂姿势！）。\n"
                    f"     - `default.png`：日常元气微笑表情；\n"
                    f"     - `happy.png`：开心庆祝 / 被摸头时的弯弯笑眼或闪亮大笑 + 粉红腮红表情（**必须参照 `default.png` 保持发型、服装、头身比例与构图机位 100% 一致，仅切换面部表情！**）；\n"
                    f"     - `error.png`：报错慌张 / 委屈汗滴 / 眩晕眼表情（**同样参照 `default.png` 保持发型、服装、头身比例与构图机位 100% 一致，仅切换面部表情！**）。\n"
                    f"  2. **严格无臂人台裁切（Strict Armless Bust Cut）**：画面仅包含「完整头部 + 脖颈 + 圆润整洁收肩 + 中央上半身服装躯干至底部腰际」。**双肩两侧绝对不能画出垂下的手臂、袖管、手肘、小手或任何手持道具**！腰际自然齐平底部边缘（`y: 94%~100%`）。\n"
                    f"  3. **可爱学黄金比例**：2~2.5 头身 Soft Chibi 日系绘本/盲盒潮玩 2D 插画，头部占可见高度 `50%~56%`（头顶留白 `6%~10%`，下巴位于 `y=58%~62%`），**无臂躯干肩宽保持在 `0.95~1.18×` 头宽**；大而清澈的双高光亮眼、极简精致鼻嘴、柔和粉橘腮红 (`#FDA4AF`)、柔和深可可棕圆润描边 (`#3A2B28`) 与干净 2 阶暖调软赛璐璐上色。\n"
                    f"  4. **完整 `outfit` 配色元数据**：根据成品图精确填写 `outfit.sleeveStyle`（`jacket`/`hoodie`/`sweater`/`shirt`/`short_sleeve`/`fur`/`robot`/`plaid`）、`sleeveColor`、`cuffColor`、`handColor`、`handStyle`（`human`/`paw`/`mitten`/`robot`）与 `outlineColor`。\n"
                    f"   （仅当角色穿超大斗篷/翅膀等完全无法拆臂时，才改用轨道 B `rigMode: \"pose_sheet\"` 生成自带双臂的 `poses.idle / working / thinking / happy / error`。）\n"
                    f"❌ 严禁出现（红线）：\n"
                    f"  - 严禁在 `default.png` 中画出任何手臂/袖子/手部（否则会与统一动态手臂重叠产生四只手！）；\n"
                    f"  - 严禁写实人脸纹理、皱纹/法令纹/油腻反光/恐怖谷五官、孤立无躯干浮空头、前景书桌/键盘/椅子/文字水印或复用原图。\n\n"
                    f"【强制执行步骤】：\n"
                    f"1. **读取协议（MCP 优先，支持本地 HTTP 等价回退）**：优先调用 `deskmate_get_pack_protocol`；若当前会话未挂载 DeskMate MCP 工具，严禁中断任务，直接执行本地 `GET {hub_url}/api/protocol`（如在沙箱下无法连回环地址则以 `BypassSandbox: true` 请求）获取完全一致的 `deskmate.pack/v3`、`rigArchetypes` 与 `imageToCartoonRules`。\n"
                    f"2. 用 `read_file` 读取 `{reference_avatar_path}`，提取外貌与服装特征，归类 `rig.archetype`（`chibi_human` / `plush_animal` / `compact_mascot`）及 `outfit.sleeveStyle` / `handStyle`。\n"
                    f"3. 通过 `invoke_subagent(TypeName=\"image-generator\", Role=\"Soft Chibi Avatar Artist\", Prompt=...)` 调用 Antigravity 内置 Nano Banana 图像生成子代理（**完全内置免配置，严禁索要或依赖 `OPENAI_API_KEY`！**）**必做生成全套 3 张** `512x640` 严格无臂 Soft Chibi 半身立绘：先生成并自检 `default.png`，再基于 `default.png` 保持完全一致的造型、服装与构图仅切换表情生成 `happy.png` 与 `error.png`，拿到返回路径后全部复制到 `{pack_dir}`（`default.png` / `happy.png` / `error.png` 缺一不可，后端会校验）。不要生成独立手臂贴图！\n"
                    f"4. **强制视觉自检门禁**：调用 `read_file` 亲自目视检查全部 3 张成品（`default.png` / `happy.png` / `error.png`）——确认软萌可爱、三张图的发型/服装/位置高度一致、**双肩干净绝对无垂臂无手部**、躯干宽约 `0.95~1.18×` 头宽、背景干净无裁切，并从图上核准 `sleeveColor` / `cuffColor` / `handColor` / `outlineColor`；若误画出双臂或画崩，立即重绘一次！\n"
                    f"5. **安装并热加载（MCP 优先，支持本地 HTTP 等价回退）**：组装合法 `deskmate.pack/v3` manifest（`id: \"{slug}\"`, `kind: \"character\"`, `avatar.rigMode: \"unified_chibi\"`, `avatar.bodyMode: \"upper_body\"`, `avatar.armsBaked: false`, `avatar.expressions: {{\"default\": \"default.png\", \"happy\": \"happy.png\", \"error\": \"error.png\"}}`, `avatar.rig: {{\"archetype\": ...}}`, 完整 `outfit` 配色与 `sleeveStyle`/`handStyle`/`outlineColor` + 2 个 `customAnimations`，不含 `scene` 与 `arms` 字段），写入 `{pack_dir / 'pack.json'}` 后，优先调用 `deskmate_install_pack(manifest, activate=true)`；若未挂载 MCP 工具，直接发送 `POST {hub_url}/api/packs`（JSON body: `{{\"manifest\": <manifest>, \"activate\": true}}`，与 MCP 工具共用同一后端 QA 门禁与秒级热加载逻辑）！\n"
                    f"6. 检查返回值中的 `qaReport.warnings`：若提示疑似包含残余手臂或严重比例异常，立即优化重绘并重新安装一次；通过后用一句简短确认结束本会话（DeskMate 将自动清理本临时会话）。"
                )
            elif is_ref_scene and not is_ref_avatar:
                task_title = "覆盖重绘卡通场景" if ow_clean else "参考背景转卡通场景"
                idea_clean = task_title
                prompt = (
                    f"【DeskMate 标准化图生卡通任务 · deskmate.pack/v3 · 模式: SCENE_ONLY】\n"
                    f"本任务无自由文本 Prompt，请严格按下方正/负面约束执行，无需向用户反问确认，直接完成视觉自检并热加载生效！\n\n"
                    f"【输入与目标信息（参考图仅提取特征，严禁直接复用原图）】：\n"
                    f"- referenceScenePath: `{reference_scene_path}`\n"
                    f"- targetPackId: `{slug}`\n"
                    f"- targetPackDir: `{pack_dir}`\n"
                    f"- localHubUrl: `{hub_url}`（若本会话未挂载 MCP 工具，直接用等价 HTTP 接口，严禁因缺少 MCP 工具而中止任务！）\n"
                    f"{overwrite_note}\n"
                    f"【生图核心正/负面约束（务必逐条写进生图模型 Prompt！）】：\n"
                    f"✅ 必须包含（MUST INCLUDE）：\n"
                    f"  - `960x580` (16:10 横屏) Soft Chibi 日系治愈绘本风 2D 卡通房间背景，柔和深可可棕描边（`#3A2B28`）+ 温暖清透赛璐璐光影；\n"
                    f"  - 上方 72% (`y: 0~420`) 集中呈现核心窗景、墙面、书架、灯光与氛围摆件；下方 28% (`y > 420`) 保持简洁柔和留白（会被前景书桌遮挡）。\n"
                    f"❌ 严禁包含（STRICTLY EXCLUDE）：\n"
                    f"  - 严禁出现任何人物、动物角色或剪影；\n"
                    f"  - 严禁画前景电脑桌、键盘、鼠标、椅子或近景显示器；\n"
                    f"  - 严禁文字、水印、写实照片质感，严禁直接复用原始照片。\n\n"
                    f"【强制执行步骤】：\n"
                    f"1. **读取协议（MCP 优先，支持本地 HTTP 等价回退）**：优先调用 `deskmate_get_pack_protocol`；若未挂载 MCP 工具，直接请求 `GET {hub_url}/api/protocol` 获取 `deskmate.pack/v3` 与 `imageToCartoonRules.sceneStylization`。\n"
                    f"2. 用 `read_file` 读取 `{reference_scene_path}` 提取空间主题、布局、主色调与灯光氛围。\n"
                    f"3. 通过 `invoke_subagent(TypeName=\"image-generator\", Role=\"Cartoon Scene Artist\", Prompt=...)` 调用 Antigravity 内置图像生成子代理（**完全内置免配置，严禁索要或依赖 `OPENAI_API_KEY`！**）重新绘制无人治愈系卡通场景，将返回图片复制到 `{pack_dir / 'bg.png'}` 并调用 `read_file` 目视自检确认干净温暖无穿帮。\n"
                    f"4. 组装合法 `deskmate.pack/v3` manifest（`id: \"{slug}\"`, `kind: \"scene\"`），匹配 `scene.ambientEffect` 与 `scene.boardTheme`，不要包含 `avatar` 字段。\n"
                    f"5. 写入 `{pack_dir / 'pack.json'}` 并优先调用 `deskmate_install_pack(manifest, activate=true)`（若未挂载 MCP 工具，直接 `POST {hub_url}/api/packs`，JSON body `{{\"manifest\": <manifest>, \"activate\": true}}`）秒级热加载生效！安装成功后用一句简短确认直接结束本会话（DeskMate 会自动清理本临时生图会话）。"
                )
            else:
                task_title = "覆盖重绘软萌套装" if ow_clean else "参考图转软萌卡通套装"
                idea_clean = task_title
                prompt = (
                    f"【DeskMate 标准化图生卡通任务 · deskmate.pack/v3 · 模式: BUNDLE】\n"
                    f"本任务无自由文本 Prompt，请严格按 `deskmate.pack/v3` 软萌绘本风与统一无臂骨骼规范执行，直接完成自检并热加载生效！\n\n"
                    f"【输入参考图（严禁直接复用原图）】：\n"
                    f"- referenceAvatarPath: `{reference_avatar_path}`\n"
                    f"- referenceScenePath: `{reference_scene_path}`\n"
                    f"- targetPackId: `{slug}`\n"
                    f"- targetPackDir: `{pack_dir}`\n"
                    f"- localHubUrl: `{hub_url}`（若本会话未挂载 MCP 工具，直接用等价 HTTP 接口，严禁因缺少 MCP 工具而中止任务！）\n"
                    f"{overwrite_note}\n"
                    f"【强制执行步骤】：\n"
                    f"1. 优先调用 `deskmate_get_pack_protocol`（若未挂载 MCP 工具，直接 `GET {hub_url}/api/protocol`）读取 `deskmate.pack/v3` 与 `rigArchetypes`。\n"
                    f"2. 用 `read_file` 分别提取头像与场景特征，通过 `invoke_subagent(TypeName=\"image-generator\", ...)` 调用 Antigravity 内置图像生成子代理（**严禁索要或依赖 `OPENAI_API_KEY`！**）重绘并将返回文件复制到 `{pack_dir}`：\n"
                    f"   - `default.png` + `happy.png` + `error.png`（**三套表情必做，缺一不可**）：均为 `512x640` Soft Chibi 严格无臂上半身立绘（仅头+脖颈+圆润收肩+中央躯干至底部，绝对无手臂无手部、躯干宽约 `0.95~1.18×` 头宽、`#3A2B28` 柔和描边；`happy.png` 开心笑眼与 `error.png` 报错慌张表情必须参照 `default.png` 保持同造型同服装同构图仅换表情；不要生成独立手臂 PNG，由 DeskMate v3 `rigMode: \"unified_chibi\"` 统一驱动并填写完整 `outfit` 配色与 `sleeveStyle`/`handStyle`/`outlineColor`）；\n"
                    f"   - `bg.png`：`960x580` (16:10) 无人且无前景电脑桌的治愈系卡通场景背景。\n"
                    f"3. 用 `read_file` 自检全部成品图，写入 `deskmate.pack/v3` `{pack_dir / 'pack.json'}`（`id: \"{slug}\"`, `kind: \"bundle\"`），优先调用 `deskmate_install_pack(manifest, activate=true)`（若未挂载 MCP 工具，直接 `POST {hub_url}/api/packs`，JSON body `{{\"manifest\": <manifest>, \"activate\": true}}`）并检查返回的 `qaReport` 热加载生效！安装成功后用一句简短确认结束本会话。"
                )
        else:
            idea_clean = str(idea or "").strip() or "一套 DeskMate Soft Chibi 软萌卡通定制包"
            task_title = f"定制桌伴: {idea_clean[:12]}"
            parts = []
            if want_character:
                parts.append("必做生成全套 3 张 512×640 纯透明/纯白底 Soft Chibi 严格无臂上半身表情立绘 PNG（default.png + happy.png + error.png 缺一不可，happy/error 基于 default 保持同造型同构图仅换表情），使用 rigMode='unified_chibi' 并填写完整 outfit 配色与 sleeveStyle/handStyle/outlineColor")
            if want_scene:
                parts.append("生成 960×580 (16:10) 无人卡通房间背景 PNG（上方 72% 主景，下方留给书桌）")
            if want_animations:
                parts.append("设计 2 个声明式 `customAnimations` JSON 互动动作")
            prompt = (
                f"【DeskMate 标准化定制任务 · deskmate.pack/v3】\n"
                f"目标主题：{idea_clean}\n"
                f"输出目录：`{pack_dir}`（`id`: `{slug}`）\n"
                f"本地 Hub：`{hub_url}`（未挂载 MCP 时直接用等价 HTTP 接口，严禁中止任务）\n"
                f"定制清单：\n- " + "\n- ".join(parts) + "\n\n"
                f"请严格执行：\n"
                f"1. 优先调用 `deskmate_get_pack_protocol`（若未挂载 MCP 工具，直接 `GET {hub_url}/api/protocol`）确认 `deskmate.pack/v3` 与 Soft Chibi 统一无臂骨骼规范。\n"
                f"2. 通过 `invoke_subagent(TypeName=\"image-generator\", ...)` 调用 Antigravity 内置图像生成子代理（**严禁索要或依赖 `OPENAI_API_KEY`！**）生成对应素材，经 `read_file` 自检后复制保存到 `{pack_dir}`。\n"
                f"3. 写入合法的 `pack.json` 并优先调用 `deskmate_install_pack(manifest, activate=true)`（若未挂载 MCP 工具，直接 `POST {hub_url}/api/packs`，JSON body `{{\"manifest\": <manifest>, \"activate\": true}}`）热加载生效！"
            )

        # Antigravity direct dispatch (ConversationService RPC -> Sidecar agentapi)
        created_conv_id = self._try_create_antigravity_conversation(task_title, prompt, tags=["deskmate", "co-create", "ephemeral"])
        launched_agent = "antigravity" if created_conv_id else None
        is_auto = bool(launched_agent)

        if created_conv_id and not str(created_conv_id).startswith("ag-sidecar-"):
            with self._lock:
                self._ephemeral_active[slug] = {
                    "platform": "antigravity",
                    "conversationId": created_conv_id,
                    "title": task_title,
                    "createdAt": time.time(),
                }
                self._save_ephemeral_convs_locked()

        # Antigravity image-to-cartoon uploads require direct sidecar launch (strict no-queue policy).
        allow_queue_fallback = not is_image_to_cartoon
        needs_sidecar_enable = not is_auto
        if is_auto:
            delivery_mode = "auto_launched"
        elif allow_queue_fallback:
            delivery_mode = "hook_or_clipboard"
        else:
            delivery_mode = "sidecar_required"

        item = {
            "id": f"cocreate-{int(time.time() * 1000)}",
            "mode": "image-to-cartoon" if is_image_to_cartoon else "co-create",
            "sessionId": created_conv_id or slug,
            "title": task_title,
            "idea": idea_clean,
            "packId": slug,
            "packDir": str(pack_dir),
            "referenceAvatarPath": reference_avatar_path,
            "referenceScenePath": reference_scene_path,
            "prompt": prompt,
            "createdConversationId": created_conv_id,
            "hostPlatform": "antigravity",
            "launchedAgent": launched_agent,
            "autoStarted": is_auto,
            "deepLinkOpened": False,
            "deepLinkUri": None,
            "queued": (not is_auto) and allow_queue_fallback,
            "deliveryMode": delivery_mode,
            "needsSidecarEnable": needs_sidecar_enable,
            "launchError": None if is_auto else self._last_launch_error,
            "createdAt": time.time(),
        }
        if (not is_auto) and allow_queue_fallback:
            with self._lock:
                self._inbox.append(item)
                if len(self._inbox) > 30:
                    self._inbox = self._inbox[-30:]

        if is_auto:
            msg = "🚀 已直接启动 Antigravity 新会话进行图生卡通重绘！完成后将自动热加载生效并清理临时会话..."
            self.set_state(
                state="thinking",
                message=msg,
                session_id=created_conv_id or slug,
                title=task_title[:16],
                brief="🚀 Antigravity 新会话生图中...",
                status="running",
                source="co-create",
                pack_id=slug,
                inbox_id=None,
                queued=False,
            )
        elif not allow_queue_fallback:
            msg = "⚠️ 无法直启 Antigravity 新会话（未排队）：请在 Antigravity 的 Automations 面板启用一次「DeskMate 直启会话桥接」，开启后重启也可直接生图！"
            self.set_message(msg, duration=6.5, source="co-create")
        else:
            msg = "📥 当前未连上最新 Antigravity 桥接，任务已暂存排队（右键任务云朵可随时取消）~"
            self.set_state(
                state="thinking",
                message=msg,
                session_id=slug,
                title=task_title[:16],
                brief="📥 排队中 · 右键可取消",
                status="queued",
                source="co-create",
                pack_id=slug,
                inbox_id=item["id"],
                queued=True,
            )
        self.broadcast("inbox", item)
        return item

    def _load_dismissed_mtimes(self):
        """Restore previously dismissed completed/cancelled session timestamps across DeskMate/IDE restarts."""
        try:
            if not self._dismissed_sessions_path.is_file():
                return
            raw = json.loads(self._dismissed_sessions_path.read_text(encoding="utf-8-sig"))
            if not isinstance(raw, dict):
                return
            cutoff = time.time() - 86400 * 30
            cleaned = {}
            for sid, ts in raw.items():
                try:
                    fts = float(ts)
                    if fts >= cutoff:
                        cleaned[str(sid)] = fts
                except Exception:
                    continue
            self._dismissed_mtimes = cleaned
        except Exception:
            pass

    def _save_dismissed_mtimes_locked(self):
        try:
            cutoff = time.time() - 86400 * 30
            pruned = {
                str(sid): float(ts)
                for sid, ts in self._dismissed_mtimes.items()
                if isinstance(ts, (int, float)) and float(ts) >= cutoff
            }
            if len(pruned) > 500:
                pruned = dict(sorted(pruned.items(), key=lambda kv: kv[1], reverse=True)[:500])
            self._dismissed_mtimes = pruned
            _atomic_write_text(
                self._dismissed_sessions_path,
                json.dumps(pruned, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    def clear_completed_sessions(self):
        cleared = []
        with self._lock:
            now = time.time()
            done_ids = [sid for sid, s in self.sessions.items() if s.get("status") == "completed"]
            for sid in done_ids:
                removed = self.sessions.pop(sid, None)
                if removed:
                    self._dismissed_mtimes[sid] = max(removed.get("updatedAt", 0), now)
                    self._last_synced_sig.pop(sid, None)
                    cleared.append(sid)
            if done_ids:
                self._save_dismissed_mtimes_locked()
                if self.sessions:
                    top_sess = max(self.sessions.values(), key=lambda s: s["zOrder"])
                    self.active_session_id = top_sess["id"]
                    self.current["state"] = top_sess["state"]
                    self.current["message"] = top_sess.get("brief") or f"继续关注：{top_sess['title']}"
                    self.current["sessionId"] = top_sess["id"]
                else:
                    self.active_session_id = None
                    self.current["state"] = "idle"
                    self.current["message"] = f"已一键清理 {len(cleared)} 个已完成会话，清爽~"
                    self.current["sessionId"] = "default"
                self.current["updatedAt"] = now
            state_snap = dict(self.current)
            sessions_snap = self._sessions_payload_locked()
        if cleared:
            self.broadcast("sessions", sessions_snap)
            self.broadcast("state", state_snap)
        return {"cleared": cleared, "count": len(cleared), **sessions_snap}

    def save_snapshot(self, data_url):
        if not data_url or not isinstance(data_url, str):
            raise ValueError("Missing 'dataUrl' field")
        if "," in data_url:
            _, b64 = data_url.split(",", 1)
        else:
            b64 = data_url
        raw = base64.b64decode(b64)
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        filename = f"DeskMate-{stamp}.png"
        import tempfile
        candidates = [
            Path.home() / "Desktop",
            Path.home() / "Pictures",
            self._config_path.parent / "snapshots",
            Path(tempfile.gettempdir()) / "DeskMate-Snapshots",
        ]
        last_err = None
        for d in candidates:
            try:
                d.mkdir(parents=True, exist_ok=True)
                out_path = d / filename
                out_path.write_bytes(raw)
                return {"path": str(out_path.resolve()), "filename": filename, "bytes": len(raw)}
            except Exception as exc:
                last_err = exc
        raise OSError(f"Could not save snapshot to any directory: {last_err}")

    def _real_session_watcher_loop(self):
        first = True
        tick = 0
        while True:
            try:
                self.check_pending_tool_approvals()
                self.process_deferred_and_idle_states()
                if first or (tick % 2 == 0):
                    self.sync_real_sessions(force=first)
                    first = False
                    self._watch_packs_dir_tick()
                    self._schedule_sidecar_probe_async(ttl=6.0)
            except Exception:
                pass
            tick += 1
            time.sleep(0.5)

    def process_deferred_and_idle_states(self, now=None):
        """Advance due deferred state transitions (listening->thinking, dwell->thinking/debugging, speaking->success)
        and naturally transition idle completed sessions (success -> idle -> sleeping) so all 13 states stay alive!
        """
        now = time.time() if now is None else now
        emitted = []
        idle_snap = None
        with self._lock:
            for sid in list(self._deferred_transitions.keys()):
                q_steps = self._deferred_transitions.get(sid)
                if not q_steps:
                    self._deferred_transitions.pop(sid, None)
                    continue
                if (
                    sid in self._deleted_conv_ids
                    or sid in self._archived_conv_ids
                    or self._is_session_cancel_requested_locked(sid, now=now)[0] is not None
                ):
                    self._deferred_transitions.pop(sid, None)
                    continue
                cur_sess = self.sessions.get(sid)
                if cur_sess is None:
                    self._deferred_transitions.pop(sid, None)
                    continue
                if cur_sess and cur_sess.get("state") == "waiting" and cur_sess.get("status") != "completed":
                    # Never interrupt an active permission approval prompt!
                    self._deferred_transitions.pop(sid, None)
                    continue
                head = q_steps[0]
                if now < float(head.get("readyAt") or 0):
                    continue
                q_steps.pop(0)
                if not q_steps:
                    self._deferred_transitions.pop(sid, None)

                st = head.get("state")
                if st not in VALID_STATES:
                    continue
                status = head.get("status")
                brief = head.get("brief")
                msg = head.get("message")
                title = head.get("title")
                source = head.get("source") or "hook"
                progress = head.get("progress")
                silent = bool(head.get("silent", False))
                dwell_sec = float(head.get("dwellSec") or 0.0)
                if status in ("completed", "error") or st in ("success", "error"):
                    self._clear_session_tool_tracking_locked(sid)
                    self._state_hold.pop(sid, None)
                elif dwell_sec > 0:
                    self._state_hold[sid] = {
                        "state": st,
                        "priority": int(head.get("priority") or STATE_VISUAL_PRIORITY.get(st, 50)),
                        "startedAt": now,
                        "until": now + dwell_sec,
                    }
                else:
                    self._state_hold.pop(sid, None)

                self._upsert_session_locked(
                    sid,
                    st,
                    title=title,
                    brief=brief,
                    message=msg,
                    status=status,
                    progress=progress,
                    source=source,
                )
                self._last_activity_ts = now
                if self.active_session_id == sid:
                    self.current["state"] = st
                    self.current["message"] = str(msg) if msg is not None else None
                    if progress is not None:
                        self.current["progress"] = max(0, min(100, float(progress)))
                    self.current["source"] = str(source)
                    self.current["sessionId"] = sid
                    self.current["updatedAt"] = now
                    snap = dict(self.current)
                    snap["silent"] = silent
                    emitted.append((snap, self._sessions_payload_locked()))
                else:
                    emitted.append((None, self._sessions_payload_locked()))

            # Active Work Momentum Engine: keep running sessions lively & expressive instead of freezing in 'thinking'!
            # Only triggers when the focused running session has sat idle in thinking (>=3.8s) or one state (>=6.8s)
            # with NO pending deferred queue, NO active tool hold, and NOT waiting for user approval.
            momentum_snap = None
            momentum_sess_snap = None
            active_sid = self.active_session_id
            active_sess = self.sessions.get(active_sid) if active_sid else None
            if (
                active_sess
                and active_sid not in self._deleted_conv_ids
                and active_sid not in self._archived_conv_ids
                and active_sess.get("status") == "running"
                and not active_sess.get("queued")
                and active_sess.get("state") not in ("waiting", "error", "success", "idle", "sleeping")
                and not self._deferred_transitions.get(active_sid)
                and (now - float(self._last_manual_ts or 0)) >= 4.0
            ):
                hold_m = self._state_hold.get(active_sid)
                hold_active = bool(hold_m and now < float(hold_m.get("until") or 0))
                cur_st_m = str(self.current.get("state") or "idle")
                cur_age_m = now - float(self.current.get("updatedAt") or now)
                sess_age_m = now - float(active_sess.get("updatedAt") or now)
                stale_gap = 3.8 if cur_st_m == "thinking" else 6.8
                if (not hold_active) and cur_age_m >= stale_gap and sess_age_m <= 110.0:
                    ctx = self._session_context.setdefault(active_sid, {})
                    last_ws = str(ctx.get("lastWorkState") or "")
                    ik = str(ctx.get("intentKind") or "")
                    tgt = str(ctx.get("lastTarget") or active_sess.get("title") or "").strip()[:12]
                    qt = f"「{tgt}」" if tgt else ""
                    if ik == "debugging" or last_ws == "debugging":
                        track = [
                            ("debugging", f"🛠️ 排查{qt or '问题'}线索", f"深入排查{qt or '当前问题'}线索"),
                            ("searching", f"🔎 核查关联调用", f"检索{qt or '目标模块'}关联逻辑"),
                            ("reading", f"📖 复核{qt or '关键'}源码", f"核对{qt or '核心'}代码实现"),
                            ("coding", f"⌨️ 构思修复方案", f"组织{qt or '当前'}修复代码"),
                        ]
                    elif ik == "coding" or last_ws == "coding":
                        track = [
                            ("coding", f"⌨️ 编写{qt or '核心'}逻辑", f"推进{qt or '当前'}代码实现"),
                            ("reading", f"📖 复核{qt or '相关'}上下文", f"核对{qt or '目标'}上下文细节"),
                            ("debugging", f"🛠️ 校验逻辑边界", f"检查{qt or '改动'}边界条件"),
                            ("thinking", f"💡 推演下一步改动", f"规划{qt or '后续'}实现步骤"),
                        ]
                    else:
                        track = [
                            ("reading", f"📖 梳理{qt or '任务'}要点", f"梳理{qt or '当前任务'}核心细节"),
                            ("searching", f"🔎 查证上下文线索", f"核查{qt or '相关'}代码线索"),
                            ("coding", f"⌨️ 整理实现方案", f"整理{qt or '目标'}可执行方案"),
                            ("speaking", f"📢 组织阶段摘要", f"组织{qt or '本阶段'}结论摘要"),
                            ("thinking", f"💡 综合分析推进", f"综合分析{qt or '下一步'}策略"),
                        ]
                    b_idx = int(ctx.get("beatStep") or 0)
                    picked_beat = None
                    for off in range(len(track)):
                        cand = track[(b_idx + off) % len(track)]
                        if cand[0] != cur_st_m:
                            picked_beat = cand
                            ctx["beatStep"] = (b_idx + off + 1) % len(track)
                            break
                    if picked_beat:
                        m_st, m_brief, m_msg = picked_beat
                        ctx["lastBeatAt"] = now
                        self._state_hold[active_sid] = {
                            "state": m_st,
                            "priority": 46,
                            "startedAt": now,
                            "until": now + 3.6,
                        }
                        active_sess["state"] = m_st
                        active_sess["brief"] = m_brief[:42]
                        active_sess["message"] = m_msg
                        self.current["state"] = m_st
                        self.current["message"] = m_msg
                        self.current["source"] = "momentum"
                        self.current["sessionId"] = active_sid
                        self.current["updatedAt"] = now
                        momentum_snap = dict(self.current)
                        momentum_snap["silent"] = True
                        momentum_sess_snap = self._sessions_payload_locked()

            # Natural post-task relaxation (success -> idle) and inactivity auto-sleep (idle -> sleeping)
            has_live_work = any(
                (s.get("status") == "running" or s.get("state") == "waiting")
                for s in self.sessions.values()
            )
            if not has_live_work and not self._deferred_transitions:
                try:
                    relax_sec = float(os.environ.get("DESKMATE_AUTO_IDLE_SEC") or "18.0")
                except Exception:
                    relax_sec = 18.0
                try:
                    sleep_sec = float(os.environ.get("DESKMATE_AUTO_SLEEP_SEC") or "120.0")
                except Exception:
                    sleep_sec = 120.0

                cur_state = self.current.get("state")
                cur_upd = float(self.current.get("updatedAt") or now)
                manual_age = now - float(self._last_manual_ts or 0)
                if relax_sec > 0 and cur_state == "success" and (now - cur_upd) >= relax_sec and manual_age >= max(relax_sec, 25.0):
                    self.current["state"] = "idle"
                    self.current["message"] = "☕ 任务收官，先喝口咖啡歇会儿~"
                    self.current["source"] = "hub"
                    self.current["updatedAt"] = now
                    idle_snap = dict(self.current)
                    idle_snap["silent"] = True
                elif (
                    sleep_sec > 0
                    and cur_state == "idle"
                    and (now - cur_upd) >= sleep_sec
                    and (now - float(self._last_activity_ts or now)) >= sleep_sec
                    and manual_age >= sleep_sec
                ):
                    self.current["state"] = "sleeping"
                    self.current["message"] = "呼噜噜...进入低功耗梦游模式...Zzz"
                    self.current["source"] = "hub"
                    self.current["updatedAt"] = now
                    idle_snap = dict(self.current)
                    idle_snap["silent"] = True

        for snap, sess_snap in emitted:
            if snap is not None:
                self.broadcast("state", snap)
            self.broadcast("sessions", sess_snap)
        if momentum_snap is not None:
            self.broadcast("state", momentum_snap)
            if momentum_sess_snap is not None:
                self.broadcast("sessions", momentum_sess_snap)
        if idle_snap is not None:
            self.broadcast("state", idle_snap)
        return len(emitted) + (1 if momentum_snap is not None else 0) + (1 if idle_snap is not None else 0)

    def _prune_waiting_tools_locked(self, sid, now=None):
        now = time.time() if now is None else now
        wt = self._waiting_tools.get(sid)
        if not wt:
            return {}
        for k in list(wt.keys()):
            if (now - float(wt.get(k) or 0)) >= 600.0:
                wt.pop(k, None)
        if not wt:
            self._waiting_tools.pop(sid, None)
            return {}
        return wt

    def _clear_session_tool_tracking_locked(self, sid):
        self._pending_tools.pop(sid, None)
        self._waiting_tools.pop(sid, None)

    def _norm_cancel_sid(self, sid):
        return str(sid or "").strip()

    def _prune_cancel_requests_locked(self, now=None, ttl=180.0):
        now = time.time() if now is None else now
        for k in list(self._cancel_requested.keys()):
            entry = self._cancel_requested.get(k) or {}
            if (now - float(entry.get("requestedAt") or 0)) >= ttl:
                self._cancel_requested.pop(k, None)

    def _is_session_cancel_requested_locked(self, sid, now=None):
        query = str(sid or "").strip()
        if not query or query == "default":
            return None, None
        self._prune_cancel_requests_locked(now=now)
        if query in self._cancel_requested:
            return query, self._cancel_requested[query]
        q_norm = self._norm_cancel_sid(query)
        for k, entry in self._cancel_requested.items():
            h_sid = str((entry or {}).get("hostSessionId") or "").strip()
            if (
                query == h_sid
                or q_norm == self._norm_cancel_sid(k)
                or (h_sid and q_norm == self._norm_cancel_sid(h_sid))
            ):
                return k, entry
        return None, None

    def _clear_session_cancel_locked(self, sid, clear_dismissed=True):
        query = str(sid or "").strip()
        if not query or query == "default":
            return False
        q_norm = self._norm_cancel_sid(query)
        removed_keys = []
        related_ids = {query, q_norm}
        sess_ref = self.sessions.get(query)
        if isinstance(sess_ref, dict) and sess_ref.get("hostSessionId"):
            related_ids.add(str(sess_ref["hostSessionId"]).strip())
        for k in list(self._cancel_requested.keys()):
            entry = self._cancel_requested.get(k) or {}
            h_sid = str(entry.get("hostSessionId") or "").strip()
            if (
                k == query
                or h_sid == query
                or self._norm_cancel_sid(k) == q_norm
                or (h_sid and self._norm_cancel_sid(h_sid) == q_norm)
            ):
                self._cancel_requested.pop(k, None)
                removed_keys.append(k)
                related_ids.add(k)
                if h_sid:
                    related_ids.add(h_sid)
        dismissed_changed = False
        if clear_dismissed:
            for rid in list(related_ids):
                if rid in self._dismissed_mtimes:
                    self._dismissed_mtimes.pop(rid, None)
                    dismissed_changed = True
                self._last_cancelled_turn.pop(rid, None)
            if dismissed_changed:
                self._save_dismissed_mtimes_locked()
        return bool(removed_keys)

    def _parse_optional_int(self, val):
        if val is None or str(val).strip() == "":
            return None
        try:
            return int(val)
        except Exception:
            return None

    def is_session_cancel_requested(
        self,
        session_id,
        consume=False,
        event_name=None,
        turn_steps=None,
        invocation_num=None,
    ):
        sid = str(session_id or "").strip()
        if not sid or sid == "default":
            return {"cancel": False}
        now = time.time()
        ev_l = str(event_name or "").strip().lower()
        parsed_steps = self._parse_optional_int(turn_steps)
        parsed_inv = self._parse_optional_int(invocation_num)
        with self._lock:
            key, entry = self._is_session_cancel_requested_locked(sid, now=now)
            if not key or not entry:
                return {"cancel": False}

            active_turn = self._active_turns.get(sid) or self._active_turns.get(key)
            entry_seq = int(entry.get("turnSeq") or 0)
            if active_turn and int(active_turn.get("seq") or 0) > entry_seq:
                self._clear_session_cancel_locked(sid, clear_dismissed=False)
                return {"cancel": False, "cleared": True}

            # For Antigravity PreInvocation, distinguish a continuation within the cancelled turn
            # from a brand-new user prompt (so immediate resends are NEVER deadlocked!).
            if ev_l == "preinvocation":
                saved_steps = self._parse_optional_int(entry.get("turnSteps"))
                is_same_turn = False
                if parsed_inv is not None:
                    is_same_turn = parsed_inv >= 1
                elif saved_steps is not None and parsed_steps is not None:
                    is_same_turn = parsed_steps <= saved_steps

                if not is_same_turn:
                    self._clear_session_cancel_locked(sid, clear_dismissed=True)
                    self._superseded_cancels[sid] = {
                        "clearedAt": now,
                        "newTurnSeq": None,
                        "consumed": False,
                    }
                    return {"cancel": False, "cleared": True}

            res = {
                "cancel": True,
                "sessionId": key,
                "hostSessionId": entry.get("hostSessionId") or key,
                "title": entry.get("title") or "",
                "reason": "⏸ 已从 DeskMate 取消并暂停当前任务，随时可发送新指令继续。",
            }
            if consume:
                h_sid = str(entry.get("hostSessionId") or "").strip()
                self._clear_session_cancel_locked(sid, clear_dismissed=False)
                # Record exact current timestamp (NEVER a +2.0s future grace that traps immediate Windows resends!)
                self._dismissed_mtimes[key] = max(float(self._dismissed_mtimes.get(key) or 0), now)
                self._dismissed_mtimes[sid] = max(float(self._dismissed_mtimes.get(sid) or 0), now)
                if h_sid:
                    self._dismissed_mtimes[h_sid] = max(float(self._dismissed_mtimes.get(h_sid) or 0), now)
                self._last_cancelled_turn[sid] = {
                    "cancelledAt": now,
                    "turnSteps": parsed_steps if parsed_steps is not None else self._parse_optional_int(entry.get("turnSteps")),
                    "turnSeq": entry_seq,
                }
                if h_sid and h_sid != sid:
                    self._last_cancelled_turn[h_sid] = dict(self._last_cancelled_turn[sid])
                self._save_dismissed_mtimes_locked()
            return res

    def clear_session_cancel(self, session_id):
        sid = str(session_id or "").strip()
        if not sid or sid == "default":
            return {"cleared": False}
        with self._lock:
            cleared = self._clear_session_cancel_locked(sid, clear_dismissed=True)
        return {"cleared": bool(cleared), "sessionId": sid}

    def check_pending_tool_approvals(self, now=None):
        """Promote hook-tracked pending tools to 'waiting' once they stay open past their normal execution window."""
        now = time.time() if now is None else now
        promoted_events = []
        with self._lock:
            for sid in list(self._pending_tools.keys()):
                pmap = self._pending_tools.get(sid)
                if not pmap:
                    self._pending_tools.pop(sid, None)
                    continue
                if (
                    sid in self._deleted_conv_ids
                    or sid in self._archived_conv_ids
                    or self._is_session_cancel_requested_locked(sid, now=now)[0] is not None
                ):
                    self._clear_session_tool_tracking_locked(sid)
                    continue
                sess = self.sessions.get(sid)
                if sess is None or sess.get("status") in ("completed", "error"):
                    self._clear_session_tool_tracking_locked(sid)
                    continue
                for tid, info in list(pmap.items()):
                    elapsed = now - float(info.get("startedAt") or now)
                    if elapsed >= 600.0:
                        pmap.pop(tid, None)
                        continue
                    if info.get("promoted"):
                        continue
                    if elapsed >= float(info.get("promoteAfter") or 2.5):
                        info["promoted"] = True
                        wt_map = self._waiting_tools.setdefault(sid, {})
                        wt_map.pop("__anon__", None)
                        wt_map[tid] = now
                        label = str(info.get("label") or "需要你批准操作")
                        title = info.get("title") or (sess.get("title") if sess else None)
                        prev_cur_state = self.current.get("state")
                        self._upsert_session_locked(
                            sid,
                            "waiting",
                            title=title,
                            brief=f"🔔 {label} · 点我跳转",
                            message=f"🔔 老大~ {label}，等你点批准哦！",
                            status="running",
                            source="hook",
                        )
                        self._z_counter += 1
                        if sid in self.sessions:
                            self.sessions[sid]["zOrder"] = self._z_counter
                        self.active_session_id = sid
                        self.current["state"] = "waiting"
                        self.current["message"] = f"🔔 老大~ {label}，等你点批准哦！"
                        self.current["source"] = "hook"
                        self.current["sessionId"] = sid
                        self.current["updatedAt"] = now
                        snap = dict(self.current)
                        snap["silent"] = (prev_cur_state == "waiting")
                        promoted_events.append((snap, self._sessions_payload_locked()))
                if not pmap:
                    self._pending_tools.pop(sid, None)
        for snap, sess_snap in promoted_events:
            self.broadcast("state", snap)
            self.broadcast("sessions", sess_snap)
        return len(promoted_events)

    def _compute_packs_sig(self, packs_dict):
        return json.dumps(packs_dict, sort_keys=True, ensure_ascii=False)

    def _watch_packs_dir_tick(self):
        """Auto-detect packs written directly to ~/.deskmate/packs/ by any local Agent and hot-reload!"""
        fresh = self._scan_packs()
        sig = self._compute_packs_sig(fresh)
        if sig == getattr(self, "_packs_sig", None):
            return
        with self._lock:
            old_ids = set(self.packs.keys())
            self.packs = fresh
            self._packs_sig = sig
            new_ids = [pid for pid in fresh.keys() if pid not in old_ids]
            packs_list = list(self.packs.values())
        self.broadcast("packs", {"packs": packs_list})
        if new_ids:
            newest = fresh[new_ids[-1]]
            self.broadcast("pack_installed", {"pack": newest})
            patch = {}
            if newest.get("avatar"):
                patch["character"] = f"pack:{newest['id']}"
            if newest.get("scene"):
                patch["scene"] = f"pack:{newest['id']}"
            if patch:
                self.update_config(patch)
            cleaned_conv = self._schedule_cleanup_ephemeral_conversation(
                pack_id=newest["id"],
                reason="completed",
                immediate=False,
            )
            msg = (
                f"🎉 专属定制包「{newest['name']}」已自动热加载生效，正在清理临时生图会话~"
                if cleaned_conv
                else f"🎉 专属定制包「{newest['name']}」已自动热加载生效！"
            )
            self.set_message(msg, duration=5.0, source="co-create")

    def _load_ephemeral_convs(self):
        try:
            if self._ephemeral_convs_path.is_file():
                raw = json.loads(self._ephemeral_convs_path.read_text(encoding="utf-8-sig"))
                if isinstance(raw, dict):
                    act = raw.get("active")
                    if isinstance(act, dict):
                        self._ephemeral_active = dict(act)
                    cln = raw.get("cleaned")
                    if isinstance(cln, list):
                        self._ephemeral_cleaned = set(str(x) for x in cln if x)
        except Exception:
            pass

    def _save_ephemeral_convs_locked(self):
        try:
            self._ephemeral_convs_path.parent.mkdir(parents=True, exist_ok=True)
            cleaned_list = list(self._ephemeral_cleaned)[-80:]
            self._ephemeral_cleaned = set(cleaned_list)
            payload = {
                "active": dict(self._ephemeral_active),
                "cleaned": cleaned_list,
            }
            _atomic_write_text(
                self._ephemeral_convs_path,
                json.dumps(payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    def _get_antigravity_conversation(self, conv_id):
        self._load_persisted_bridge(force=not self._bridge_alive)
        with self._lock:
            addr = self._ls_bridge.get("address")
            csrf = self._ls_bridge.get("csrf")
            sidecar_url = self._sidecar_url
        if not conv_id:
            return None
        if addr and csrf:
            try:
                req = urllib.request.Request(
                    f"http://{addr}/product.v1.ConversationService/GetConversation",
                    data=json.dumps({"conversationId": str(conv_id)}).encode("utf-8"),
                    headers={
                        "Content-Type": "application/json",
                        "Connect-Protocol-Version": "1",
                        "x-antigravity-csrf-token": csrf,
                    },
                    method="POST",
                )
                with _LOCAL_OPENER.open(req, timeout=3.0) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    self._bridge_alive = True
                    return data.get("conversation") if isinstance(data.get("conversation"), dict) else data
            except urllib.error.HTTPError as exc:
                if exc.code == 404:
                    return {"_notFound": True}
            except Exception:
                pass
        if sidecar_url:
            try:
                req = urllib.request.Request(
                    f"{sidecar_url.rstrip('/')}/get",
                    data=json.dumps({"conversationId": str(conv_id)}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with _LOCAL_OPENER.open(req, timeout=4.0) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    if data.get("ok") and isinstance(data.get("conversation"), dict):
                        self._sidecar_alive = True
                        return data["conversation"]
            except Exception:
                pass
        return None

    def _delete_antigravity_conversation(self, conv_id):
        self._load_persisted_bridge(force=True)
        with self._lock:
            addr = self._ls_bridge.get("address")
            csrf = self._ls_bridge.get("csrf")
            sidecar_url = self._sidecar_url
        if not conv_id:
            return False
        if addr and csrf:
            try:
                req = urllib.request.Request(
                    f"http://{addr}/product.v1.ConversationService/DeleteConversation",
                    data=json.dumps({"conversationId": str(conv_id)}).encode("utf-8"),
                    headers={
                        "Content-Type": "application/json",
                        "Connect-Protocol-Version": "1",
                        "x-antigravity-csrf-token": csrf,
                    },
                    method="POST",
                )
                with _LOCAL_OPENER.open(req, timeout=5.0) as resp:
                    resp.read()
                    self._bridge_alive = True
                    return True
            except urllib.error.HTTPError as exc:
                if exc.code == 404:
                    return True
            except Exception:
                pass
        if sidecar_url:
            try:
                req = urllib.request.Request(
                    f"{sidecar_url.rstrip('/')}/delete",
                    data=json.dumps({"conversationId": str(conv_id)}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with _LOCAL_OPENER.open(req, timeout=6.0) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    if data.get("ok"):
                        self._sidecar_alive = True
                        return True
            except Exception:
                pass
        return False

    def _schedule_cleanup_ephemeral_conversation(self, pack_id=None, conv_id=None, reason="completed", immediate=False):
        """
        Clean up an ephemeral Antigravity conversation created exclusively for DeskMate image-to-cartoon.
        Safety guarantee: NEVER deletes a user's regular conversation — only tracked entries in `_ephemeral_active`.
        """
        target_conv_id = None
        matched_pack_id = None
        sessions_snap = None
        state_snap = None
        now = time.time()

        with self._lock:
            matched_info = None
            if pack_id and pack_id in self._ephemeral_active:
                matched_info = self._ephemeral_active.pop(pack_id, None)
                matched_pack_id = pack_id
            elif conv_id:
                for pk, info in list(self._ephemeral_active.items()):
                    if isinstance(info, dict) and str(info.get("conversationId") or "") == str(conv_id):
                        matched_info = self._ephemeral_active.pop(pk, None)
                        matched_pack_id = pk
                        break
            if not isinstance(matched_info, dict):
                return None

            raw_cid = matched_info.get("conversationId") or conv_id
            target_conv_id = str(raw_cid) if raw_cid else None
            if not target_conv_id:
                return None

            self._ephemeral_cleaned.add(target_conv_id)
            self._dismissed_mtimes[target_conv_id] = now + 3600.0
            self._last_synced_sig.pop(target_conv_id, None)
            if matched_pack_id:
                self._dismissed_mtimes[matched_pack_id] = now + 3600.0
                self._last_synced_sig.pop(matched_pack_id, None)
            self._save_dismissed_mtimes_locked()
            self._save_ephemeral_convs_locked()

            removed_any = False
            for sid_cand in (target_conv_id, matched_pack_id):
                if sid_cand and sid_cand in self.sessions:
                    self.sessions.pop(sid_cand, None)
                    removed_any = True
            if removed_any:
                if self.sessions:
                    top_sess = max(self.sessions.values(), key=lambda s: s["zOrder"])
                    self.active_session_id = top_sess["id"]
                    self.current["state"] = top_sess["state"]
                    self.current["sessionId"] = top_sess["id"]
                else:
                    self.active_session_id = None
                    self.current["state"] = "idle"
                    self.current["sessionId"] = "default"
                self.current["updatedAt"] = now
                sessions_snap = self._sessions_payload_locked()
                state_snap = dict(self.current)

        if sessions_snap is not None:
            self.broadcast("session_dismissed", {"sessionId": target_conv_id, "reason": reason})
            self.broadcast("sessions", sessions_snap)
            self.broadcast("state", state_snap)

        grace_delay = float(os.environ.get("DESKMATE_CLEANUP_GRACE_SEC", "1.8"))
        max_wait = float(os.environ.get("DESKMATE_CLEANUP_MAX_WAIT_SEC", "24.0"))
        poll_interval = float(os.environ.get("DESKMATE_CLEANUP_POLL_SEC", "1.5"))

        def _worker():
            if not immediate:
                time.sleep(max(0.05, grace_delay))
                deadline = time.time() + max(0.5, max_wait)
                while time.time() < deadline:
                    info = self._get_antigravity_conversation(target_conv_id)
                    if not info or info.get("_notFound"):
                        break
                    rs = str((info.get("state") or {}).get("runState") or "")
                    if rs != "RUN_STATE_RUNNING":
                        break
                    time.sleep(max(0.1, poll_interval))
            deleted = self._delete_antigravity_conversation(target_conv_id)
            if not deleted:
                time.sleep(2.0)
                deleted = self._delete_antigravity_conversation(target_conv_id)
            if deleted:
                self.broadcast(
                    "ephemeral_session_cleaned",
                    {
                        "conversationId": target_conv_id,
                        "packId": matched_pack_id or pack_id,
                        "platform": "antigravity",
                        "reason": reason,
                    },
                )

        threading.Thread(target=_worker, daemon=True).start()
        return target_conv_id

    def _load_persisted_bridge(self, force=False):
        """Always reload live env, ~/.deskmate/bridge.json, and ~/.deskmate/sidecar.json (BOM-safe!)."""
        try:
            if self._sidecar_path.is_file():
                sdata = json.loads(self._sidecar_path.read_text(encoding="utf-8-sig"))
                if isinstance(sdata, dict) and sdata.get("url"):
                    with self._lock:
                        self._sidecar_url = str(sdata["url"]).strip()
        except Exception:
            pass
        env_addr = os.environ.get("ANTIGRAVITY_LS_ADDRESS")
        env_csrf = os.environ.get("ANTIGRAVITY_CSRF_TOKEN")
        env_proj = os.environ.get("ANTIGRAVITY_PROJECT_ID")
        if env_addr and env_csrf:
            with self._lock:
                self._ls_bridge["address"] = str(env_addr)
                self._ls_bridge["csrf"] = str(env_csrf)
                if env_proj:
                    self._ls_bridge["projectId"] = str(env_proj)
            return
        try:
            if self._bridge_path.is_file():
                mt = self._bridge_path.stat().st_mtime
                if force or mt > getattr(self, "_bridge_mtime", 0.0) or not self._ls_bridge.get("address"):
                    saved = json.loads(self._bridge_path.read_text(encoding="utf-8-sig"))
                    if isinstance(saved, dict) and saved.get("address") and saved.get("csrf"):
                        with self._lock:
                            self._ls_bridge["address"] = str(saved["address"])
                            self._ls_bridge["csrf"] = str(saved["csrf"])
                            if saved.get("projectId"):
                                self._ls_bridge["projectId"] = str(saved["projectId"])
                            self._bridge_mtime = mt
        except Exception:
            pass

    def _probe_sidecar_alive(self):
        self._load_persisted_bridge(force=False)
        with self._lock:
            url = self._sidecar_url
        if not url:
            self._sidecar_alive = False
            self._sidecar_last_probe = time.time()
            return False
        try:
            with _LOCAL_OPENER.open(f"{url.rstrip('/')}/health", timeout=0.35) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                ok = bool(isinstance(data, dict) and data.get("ok"))
                self._sidecar_alive = ok
                self._sidecar_last_probe = time.time()
                return ok
        except Exception:
            self._sidecar_alive = False
            self._sidecar_last_probe = time.time()
            return False

    def _schedule_sidecar_probe_async(self, ttl=4.0):
        """Non-blocking cached sidecar health refresh so /api/health always returns in <5ms."""
        now = time.time()
        with self._lock:
            if self._sidecar_probing:
                return
            if ttl > 0 and (now - self._sidecar_last_probe) < ttl:
                return
            self._sidecar_probing = True

        def _worker():
            try:
                self._probe_sidecar_alive()
            finally:
                with self._lock:
                    self._sidecar_probing = False

        threading.Thread(target=_worker, daemon=True).start()

    def _prune_deleted_conv_ids_locked(self, now=None, ttl=1800.0):
        now = time.time() if now is None else now
        for store in (self._deleted_conv_ids, self._archived_conv_ids):
            if not store:
                continue
            expired = [k for k, ts in store.items() if (now - float(ts or 0)) > ttl]
            for k in expired:
                store.pop(k, None)
            if len(store) > 200:
                keep = dict(sorted(store.items(), key=lambda kv: kv[1], reverse=True)[:200])
                store.clear()
                store.update(keep)

    def _evict_deleted_session_locked(self, sid, now, reason="deleted"):
        """Completely evict a deleted/archived Antigravity conversation and immediately stop its animations."""
        removed = self.sessions.pop(sid, None)
        self._last_synced_sig.pop(sid, None)
        self._deferred_transitions.pop(sid, None)
        self._state_hold.pop(sid, None)
        self._session_context.pop(sid, None)
        self._recent_error_ts.pop(sid, None)
        self._brain_seen_sids.discard(sid)
        self._brain_missing_strikes.pop(sid, None)
        self._clear_session_tool_tracking_locked(sid)
        self._clear_session_cancel_locked(sid, clear_dismissed=False)

        target_store = self._archived_conv_ids if reason == "archived" else self._deleted_conv_ids
        target_store[sid] = now
        self._dismissed_mtimes[sid] = max(
            float(self._dismissed_mtimes.get(sid) or 0),
            float((removed or {}).get("updatedAt") or 0),
            now + 30.0,
        )
        host_sid = str((removed or {}).get("hostSessionId") or "").strip()
        if host_sid and host_sid != "default":
            target_store[host_sid] = now
            if host_sid != sid:
                self._dismissed_mtimes[host_sid] = max(
                    float(self._dismissed_mtimes.get(host_sid) or 0),
                    now + 30.0,
                )

        if self._host_focused_session_id in (sid, host_sid):
            self._host_focused_session_id = None
        if self._user_pinned_sid == sid:
            self._user_pinned_sid = None
            self._user_pinned_until = 0.0

        active_state_snap = None
        was_focused = (
            self.active_session_id == sid
            or self.current.get("sessionId") == sid
            or (host_sid and self.current.get("sessionId") == host_sid)
        )
        if was_focused:
            live_candidates = [
                s for s in self.sessions.values()
                if (s.get("status") == "running" or s.get("state") == "waiting") and not s.get("queued")
            ]
            if live_candidates:
                live_candidates.sort(
                    key=lambda s: (1 if s.get("state") == "waiting" else 0, int(s.get("zOrder") or 0)),
                    reverse=True,
                )
                nxt = live_candidates[0]
                self.active_session_id = nxt["id"]
                self.current["state"] = nxt.get("state") or "idle"
                self.current["message"] = nxt.get("message") or nxt.get("brief") or ""
                self.current["progress"] = nxt.get("progress", 0)
                self.current["source"] = nxt.get("source") or "hub"
                self.current["sessionId"] = nxt["id"]
                self.current["updatedAt"] = now
            else:
                if self.sessions:
                    top_sess = max(self.sessions.values(), key=lambda s: int(s.get("zOrder") or 0))
                    self.active_session_id = top_sess["id"]
                else:
                    self.active_session_id = None
                self.current["state"] = "idle"
                self.current["message"] = "📦 会话已归档，随时待命~" if reason == "archived" else "☕ 会话已移除，随时待命~"
                self.current["progress"] = 0
                self.current["source"] = "hub"
                self.current["sessionId"] = "default"
                self.current["updatedAt"] = now
            active_state_snap = dict(self.current)
            active_state_snap["silent"] = True
        return removed, active_state_snap

    def sync_real_sessions(self, force=False, include_dismissed=False):
        """Pull STRICTLY LIVE sessions from currently running Antigravity and immediately evict deleted ones."""
        presence = _get_live_host_presence()
        ls_map = self._fetch_antigravity_conversations_map() if (presence["antigravityAlive"] or not presence["enforced"]) else {}
        agy_alive = bool(presence["antigravityAlive"] or self._bridge_alive) if presence["enforced"] else True

        now_sync = time.time()
        if presence["enforced"]:
            if self._prev_host_alive.get("antigravity") is False and agy_alive:
                self._host_started_at["antigravity"] = now_sync
            self._prev_host_alive["antigravity"] = agy_alive

        agy_floor = max(self._started_at, self._host_started_at.get("antigravity", self._started_at))

        real_items = discover_real_local_sessions(
            max_age_sec=3600,
            limit=6,
            min_ts=agy_floor,
            include_antigravity=agy_alive,
        )

        # Authoritative deletion/archive detection for tracked Antigravity UUID sessions (run outside _lock!)
        with self._lock:
            tracked_sessions = [(sid, dict(sobj)) for sid, sobj in self.sessions.items()]
            brain_seen_snapshot = set(self._brain_seen_sids)
            missing_strikes_snapshot = dict(self._brain_missing_strikes)
            has_sidecar = bool(self._sidecar_url)
        brain_dirs = _get_antigravity_brain_dirs() if agy_alive else []
        confirmed_deleted = {}  # sid -> reason
        newly_seen_brain = set()
        updated_missing_strikes = {}
        cleared_missing_strikes = set()

        if agy_alive and tracked_sessions:
            for ex_sid, ex_obj in tracked_sessions:
                if ex_obj.get("queued") or ex_obj.get("status") == "queued":
                    continue
                conv_id = str(ex_obj.get("hostSessionId") or ex_sid).strip()
                if not _CONV_UUID_RE.match(conv_id):
                    continue
                has_brain = any((bd / conv_id).is_dir() for bd in brain_dirs) if brain_dirs else False
                if has_brain:
                    newly_seen_brain.add(ex_sid)
                    cleared_missing_strikes.add(ex_sid)
                if conv_id in ls_map:
                    cleared_missing_strikes.add(ex_sid)
                    continue
                if self._bridge_alive or has_sidecar:
                    info = self._get_antigravity_conversation(conv_id)
                    if isinstance(info, dict):
                        if info.get("_notFound"):
                            confirmed_deleted[ex_sid] = "deleted"
                            continue
                        ann = info.get("annotations") if isinstance(info.get("annotations"), dict) else {}
                        st_obj = info.get("state") if isinstance(info.get("state"), dict) else {}
                        if info.get("archived") or info.get("isArchived") or ann.get("archived") or st_obj.get("archived"):
                            confirmed_deleted[ex_sid] = "archived"
                            continue
                        ls_map[conv_id] = {
                            "title": ann.get("title") or st_obj.get("summary") or "",
                            "runState": st_obj.get("runState") or "",
                        }
                        cleared_missing_strikes.add(ex_sid)
                        continue
                # Offline fallback (when neither LS RPC nor sidecar responded): detect deleted brain directory on disk
                if brain_dirs and (not has_brain) and (ex_sid in brain_seen_snapshot or ex_obj.get("source") == "antigravity-log"):
                    strikes = int(missing_strikes_snapshot.get(ex_sid) or 0) + 1
                    updated_missing_strikes[ex_sid] = strikes
                    if strikes >= 2:
                        confirmed_deleted[ex_sid] = "deleted"

        # Enrich Antigravity items with authoritative ConversationService runStates
        for item in real_items:
            if item.get("source") != "antigravity-log":
                continue
            info = ls_map.get(item["id"])
            if info:
                if info.get("title"):
                    item["title"] = info["title"][:16]
                rs = info.get("runState")
                rs_up = str(rs or "").upper()
                if rs_up and any(k in rs_up for k in ("WAITING", "APPROVAL", "PERMISSION")):
                    item["status"] = "running"
                    item["state"] = "waiting"
                    item["brief"] = "🔔 待你批准 · 点我跳转"
                    item["message"] = f"【{item.get('turnSummary') or item['title']}】老大~ 需要你点一下批准哦！"
                    item["_confirmedLive"] = True
                elif rs == "RUN_STATE_RUNNING":
                    item["status"] = "running"
                    item["_confirmedLive"] = True
                elif rs == "RUN_STATE_CANCELLING":
                    item["status"] = "completed"
                    item["state"] = "idle"
                    item["brief"] = "⛔ 已取消"
                    item["_confirmedLive"] = False
                elif rs in ("RUN_STATE_IDLE", "RUN_STATE_COMPLETED"):
                    if item.get("status") == "running":
                        item["status"] = "completed"
                        item["state"] = "success"
                        item["brief"] = "✅ 本轮已完成"
                    item["_confirmedLive"] = False
            elif self._bridge_alive:
                item["_staleArchived"] = True

        changed = False
        dismissed_dirty = False
        active_state_snap = None
        evicted_events = []
        now = time.time()
        with self._lock:
            self._prune_deleted_conv_ids_locked(now=now)
            # Automatically release archived suppression if the user unarchived a conversation!
            if self._bridge_alive and self._archived_conv_ids:
                for unarch_cid in [k for k in self._archived_conv_ids.keys() if k in ls_map]:
                    self._archived_conv_ids.pop(unarch_cid, None)
                    ls_rs_u = str((ls_map.get(unarch_cid) or {}).get("runState") or "").upper()
                    if ls_rs_u == "RUN_STATE_RUNNING" or any(k in ls_rs_u for k in ("WAITING", "APPROVAL", "PERMISSION")):
                        if unarch_cid in self._dismissed_mtimes:
                            self._dismissed_mtimes.pop(unarch_cid, None)
                            dismissed_dirty = True
            for b_sid in newly_seen_brain:
                self._brain_seen_sids.add(b_sid)
            for c_sid in cleared_missing_strikes:
                self._brain_missing_strikes.pop(c_sid, None)
            for u_sid, u_cnt in updated_missing_strikes.items():
                self._brain_missing_strikes[u_sid] = u_cnt

            # 1. Immediately prune bubbles if Antigravity is NO LONGER running
            if presence["enforced"] and not agy_alive:
                for dead_sid in list(self.sessions.keys()):
                    s_obj = self.sessions.get(dead_sid) or {}
                    src = str(s_obj.get("source") or "")
                    if src in ("file-drop", "co-create", "mcp", "hook", "agent"):
                        continue
                    self.sessions.pop(dead_sid, None)
                    self._last_synced_sig.pop(dead_sid, None)
                    if self.active_session_id == dead_sid:
                        self.active_session_id = None
                    changed = True

            # 1b. Immediately evict conversations confirmed deleted or archived in Antigravity!
            for del_sid, del_reason in confirmed_deleted.items():
                if del_sid not in self.sessions:
                    continue
                removed_s, evict_snap = self._evict_deleted_session_locked(del_sid, now, reason=del_reason)
                if removed_s is not None:
                    evicted_events.append((del_sid, del_reason))
                    dismissed_dirty = True
                    changed = True
                    if evict_snap is not None:
                        active_state_snap = evict_snap

            # 2. Reconcile cancelled / finished / stale "running" bubbles (covers BOTH antigravity-log AND hook sessions!)
            for ex_sid, ex_obj in list(self.sessions.items()):
                if ex_obj.get("status") != "running" or ex_obj.get("queued"):
                    continue
                ex_src = str(ex_obj.get("source") or "")
                if ex_src not in ("antigravity-log", "hook", "tool-hook", "co-create", "file-drop"):
                    continue
                conv_id = str(ex_obj.get("hostSessionId") or ex_sid).strip()
                ls_info = ls_map.get(conv_id)
                ls_rs = str((ls_info or {}).get("runState") or "").upper()
                if ls_rs == "RUN_STATE_RUNNING" or any(k in ls_rs for k in ("WAITING", "APPROVAL", "PERMISSION")):
                    continue

                ex_age = now - float(ex_obj.get("updatedAt") or 0)
                if ls_rs == "RUN_STATE_CANCELLING":
                    ex_obj["status"] = "completed"
                    ex_obj["state"] = "idle"
                    ex_obj["progress"] = 0
                    ex_obj["brief"] = "⛔ 已取消"
                    ex_obj["updatedAt"] = now
                    self._clear_session_tool_tracking_locked(ex_sid)
                    self._deferred_transitions.pop(ex_sid, None)
                    self._state_hold.pop(ex_sid, None)
                    self._session_context.pop(ex_sid, None)
                    if self.active_session_id == ex_sid:
                        self.current["state"] = "idle"
                        self.current["message"] = "⛔ 本轮任务已取消~"
                        self.current["progress"] = 0
                        self.current["updatedAt"] = now
                        active_state_snap = dict(self.current)
                        active_state_snap["silent"] = True
                    changed = True
                    continue

                if ls_rs in ("RUN_STATE_IDLE", "RUN_STATE_COMPLETED") and ex_age > 6.0 and not self._deferred_transitions.get(ex_sid):
                    ex_obj["status"] = "completed"
                    ex_obj["state"] = "success"
                    ex_obj["progress"] = 100
                    ex_obj["brief"] = "✅ 本轮已完成"
                    ex_obj["updatedAt"] = now
                    self._clear_session_tool_tracking_locked(ex_sid)
                    self._state_hold.pop(ex_sid, None)
                    self._session_context.pop(ex_sid, None)
                    if self.active_session_id == ex_sid:
                        self.current["state"] = "success"
                        self.current["message"] = "本轮任务已完成~"
                        self.current["progress"] = 100
                        self.current["updatedAt"] = now
                        active_state_snap = dict(self.current)
                        active_state_snap["silent"] = True
                    changed = True
                    continue

                if ex_src in ("antigravity-log", "hook", "tool-hook"):
                    stale_limit = 600.0 if ex_obj.get("state") == "waiting" else 120.0
                    if ex_age > stale_limit:
                        ex_obj["status"] = "completed"
                        ex_obj["state"] = "success"
                        ex_obj["progress"] = 100
                        ex_obj["brief"] = "✅ 本轮已完成"
                        ex_obj["updatedAt"] = now
                        self._clear_session_tool_tracking_locked(ex_sid)
                        self._deferred_transitions.pop(ex_sid, None)
                        self._state_hold.pop(ex_sid, None)
                        self._session_context.pop(ex_sid, None)
                        if self.active_session_id == ex_sid:
                            self.current["state"] = "success"
                            self.current["message"] = "本轮任务已完成~"
                            self.current["progress"] = 100
                            self.current["updatedAt"] = now
                            active_state_snap = dict(self.current)
                            active_state_snap["silent"] = True
                        changed = True

            # 3. Strict anti-history gate for Antigravity
            for item in real_items:
                sid = item["id"]
                mtime = item.get("_mtime", item["updatedAt"])

                if sid in self._ephemeral_cleaned or sid in self._deleted_conv_ids or sid in self._archived_conv_ids:
                    continue

                if item.get("_staleArchived"):
                    continue

                cancel_key, _ = self._is_session_cancel_requested_locked(sid, now=now)
                if cancel_key is not None:
                    self._dismissed_mtimes[sid] = max(float(self._dismissed_mtimes.get(sid) or 0), float(mtime or 0), now)
                    dismissed_dirty = True
                    continue

                dismissed_mt = self._dismissed_mtimes.get(sid)
                if not include_dismissed and dismissed_mt is not None:
                    if mtime <= dismissed_mt + 0.25:
                        continue
                    self._dismissed_mtimes.pop(sid, None)
                    dismissed_dirty = True
                elif include_dismissed and dismissed_mt is not None:
                    self._dismissed_mtimes.pop(sid, None)
                    dismissed_dirty = True

                if sid not in self.sessions:
                    if item.get("status") != "running":
                        if mtime < (agy_floor - 1.0):
                            continue
                    elif not item.get("_confirmedLive") and mtime < (agy_floor - 15.0):
                        continue

                existing = self.sessions.get(sid)
                if existing and _apply_turn_summary(existing, item.get("turnSummary"), item.get("turnSummaryAt", 0)):
                    # Publish latest user prompt immediately even while a tool animation holds dwell!
                    changed = True

                sig = (item["state"], item["brief"], item["status"], item["title"], item.get("turnSummary"))
                if not force and self._last_synced_sig.get(sid) == sig and sid in self.sessions:
                    continue

                is_urgent_override = (item.get("state") == "waiting") or (item.get("brief") == "⛔ 已取消")
                if not is_urgent_override:
                    hold_info = self._state_hold.get(sid)
                    if hold_info and now < float(hold_info.get("until") or 0):
                        continue
                    if self._deferred_transitions.get(sid):
                        continue
                if existing and existing.get("source") in ("hook", "tool-hook", "mcp", "agent", "file-drop", "co-create"):
                    ex_upd = float(existing.get("updatedAt") or 0)
                    if existing.get("state") == "waiting":
                        wait_age = now - ex_upd
                        log_is_newer = float(mtime or 0) > (ex_upd + 0.6)
                        moved_past_tool = log_is_newer and item.get("state") in ("thinking", "success", "error", "idle")
                        if item.get("status") not in ("completed", "error") and not moved_past_tool and wait_age < 600.0:
                            continue
                    elif now - ex_upd < 4.0 and not force:
                        continue

                if item.get("status") in ("completed", "error"):
                    self._clear_session_tool_tracking_locked(sid)

                prev_cur_state = self.current.get("state")
                was_already_completed = bool(existing and existing.get("status") == "completed")
                self._last_synced_sig[sid] = sig
                self._upsert_session_locked(
                    sid,
                    item["state"],
                    title=item["title"],
                    brief=item["brief"],
                    message=item["message"],
                    status=item["status"],
                    progress=item["progress"],
                    source=item["source"],
                    host_session_id=item.get("hostSessionId") or sid,
                    host_platform="antigravity",
                )
                if sid in self.sessions:
                    _apply_turn_summary(self.sessions[sid], item.get("turnSummary"), item.get("turnSummaryAt", 0))
                changed = True

                if item["state"] == "waiting" and item.get("status") != "completed":
                    self._z_counter += 1
                    if sid in self.sessions:
                        self.sessions[sid]["zOrder"] = self._z_counter
                    self.active_session_id = sid

                if self.active_session_id == sid and not (
                    was_already_completed and item.get("status") == "completed" and prev_cur_state in ("idle", "sleeping")
                ):
                    entering_waiting = (item["state"] == "waiting" and prev_cur_state != "waiting")
                    self.current["state"] = item["state"]
                    self.current["message"] = item["message"]
                    self.current["progress"] = item["progress"]
                    self.current["source"] = item["source"]
                    self.current["sessionId"] = sid
                    self.current["updatedAt"] = now
                    self._last_activity_ts = now
                    active_state_snap = dict(self.current)
                    active_state_snap["silent"] = (not entering_waiting)

            if self.active_session_id is None and self.sessions:
                top_sess = max(self.sessions.values(), key=lambda s: s["zOrder"])
                self.active_session_id = top_sess["id"]
            elif not self.sessions and changed:
                self.current["state"] = "idle"
                self.current["progress"] = 0
                self.current["sessionId"] = "default"
                self.current["updatedAt"] = now
                active_state_snap = dict(self.current)
                active_state_snap["silent"] = True

            if dismissed_dirty:
                self._save_dismissed_mtimes_locked()
            sessions_snap = self._sessions_payload_locked()

        for del_sid, del_reason in evicted_events:
            self.broadcast("session_dismissed", {"sessionId": del_sid, "reason": del_reason})
        if changed or force:
            self.broadcast("sessions", sessions_snap)
            if active_state_snap:
                self.broadcast("state", active_state_snap)
        return sessions_snap

    def _fetch_antigravity_conversations_map(self):
        self._load_persisted_bridge(force=not self._bridge_alive)
        with self._lock:
            addr = self._ls_bridge.get("address")
            csrf = self._ls_bridge.get("csrf")
        if not addr or not csrf:
            self._bridge_alive = False
            return {}
        try:
            req = urllib.request.Request(
                f"http://{addr}/product.v1.ConversationService/ListConversations",
                data=b'{"pageSize": 100, "includeArchived": false}',
                headers={
                    "Content-Type": "application/json",
                    "Connect-Protocol-Version": "1",
                    "x-antigravity-csrf-token": csrf,
                },
                method="POST",
            )
            with _LOCAL_OPENER.open(req, timeout=2.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            self._bridge_alive = True
            out = {}
            for c in data.get("conversations") or []:
                cid = c.get("id")
                if not cid:
                    continue
                ann = c.get("annotations") or {}
                st = c.get("state") or {}
                out[cid] = {
                    "title": ann.get("title") or st.get("summary") or "",
                    "runState": st.get("runState") or "",
                }
            return out
        except Exception:
            self._bridge_alive = False
            return {}

    def subscribe(self):
        q = queue.Queue(maxsize=96)
        with self._lock:
            self._subscribers.add(q)
        return q

    def unsubscribe(self, q):
        with self._lock:
            self._subscribers.discard(q)

    def broadcast(self, event_type, payload):
        frame = f"event: {event_type}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n".encode("utf-8")
        with self._lock:
            dead = []
            for q in list(self._subscribers):
                try:
                    q.put_nowait(frame)
                except queue.Full:
                    # Drop oldest queued frame so slow SSE consumers NEVER freeze silently!
                    try:
                        q.get_nowait()
                        q.put_nowait(frame)
                    except Exception:
                        try:
                            q.put_nowait(None)
                        except Exception:
                            pass
                        dead.append(q)
            for q in dead:
                self._subscribers.discard(q)

    def register_ls_bridge(self, address=None, csrf=None, project_id=None, sidecar_url=None):
        with self._lock:
            changed = False
            if address and self._ls_bridge.get("address") != str(address):
                self._ls_bridge["address"] = str(address)
                changed = True
            if csrf and self._ls_bridge.get("csrf") != str(csrf):
                self._ls_bridge["csrf"] = str(csrf)
                changed = True
            if project_id and self._ls_bridge.get("projectId") != str(project_id):
                self._ls_bridge["projectId"] = str(project_id)
                changed = True
            if sidecar_url:
                self._sidecar_url = str(sidecar_url).strip()
                self._sidecar_alive = True
            snap = dict(self._ls_bridge)
        if changed and snap.get("address") and snap.get("csrf"):
            self._bridge_alive = True
            self._last_launch_error = None
            try:
                _atomic_write_text(self._bridge_path, json.dumps(snap, ensure_ascii=False, indent=2), encoding="utf-8")
                self._bridge_mtime = self._bridge_path.stat().st_mtime
            except Exception:
                pass
            try:
                _atomic_write_text(
                    self._session_boot_path,
                    json.dumps(
                        {"lsAddress": snap["address"], "startedAt": time.time(), "source": "hub_bridge"},
                        ensure_ascii=False,
                        indent=2,
                    ),
                    encoding="utf-8",
                )
            except Exception:
                pass

    def _sessions_payload_locked(self):
        items = sorted(self.sessions.values(), key=lambda s: s["zOrder"])
        return {
            "activeSessionId": self.active_session_id,
            "sessions": [dict(s) for s in items],
        }

    def get_sessions_snapshot(self):
        with self._lock:
            return self._sessions_payload_locked()

    def _upsert_session_locked(
        self,
        session_id,
        state,
        title=None,
        brief=None,
        message=None,
        status=None,
        progress=None,
        source="agent",
        pack_id=None,
        inbox_id=None,
        queued=None,
        host_session_id=None,
        host_platform=None,
    ):
        sid = str(session_id or "default")
        now = time.time()
        existing = self.sessions.get(sid)
        self._z_counter += 1

        if status is None:
            if state == "success":
                status = "completed"
            elif state == "error":
                status = "error"
            elif state in ("idle", "sleeping") and existing:
                status = existing.get("status", "running")
            else:
                status = "running"

        inferred_plat = host_platform or "antigravity"

        eff_host_sid = str(host_session_id or (existing.get("hostSessionId") if existing else None) or sid)

        if existing:
            existing["state"] = state
            if title:
                existing["title"] = str(title)[:24]
            if brief is not None:
                existing["brief"] = str(brief)[:42]
            elif message:
                existing["brief"] = str(message)[:42]
            if message is not None:
                existing["message"] = str(message)
            existing["status"] = status
            if progress is not None:
                existing["progress"] = max(0, min(100, float(progress)))
            existing["source"] = str(source or existing.get("source", "agent"))
            existing["hostSessionId"] = eff_host_sid
            if inferred_plat:
                existing["hostPlatform"] = inferred_plat
            if pack_id is not None:
                existing["packId"] = str(pack_id)
            if inbox_id is not None:
                existing["inboxId"] = str(inbox_id)
            if queued is not None:
                existing["queued"] = bool(queued)
            elif status == "queued":
                existing["queued"] = True
            elif status in ("completed", "error"):
                existing["queued"] = False
            existing["updatedAt"] = now
            # Keep active focused session on top; auto-promote a freshly running hook session when
            # the previously focused session is already completed or quiet (never stealing from 'waiting' or user-pinned live cloud!)
            cur_active = self.sessions.get(self.active_session_id) if self.active_session_id else None
            cur_waiting = bool(cur_active and cur_active.get("state") == "waiting" and cur_active.get("status") != "completed")
            user_pinned_cur = bool(
                self._user_pinned_sid
                and self._user_pinned_sid == self.active_session_id
                and now < float(self._user_pinned_until or 0)
                and cur_active
                and cur_active.get("status") == "running"
            )
            should_promote = (
                self.active_session_id == sid
                or cur_active is None
                or (
                    not cur_waiting
                    and status == "running"
                    and (
                        cur_active.get("status") == "completed"
                        or (
                            str(source or "").lower() in ("hook", "tool-hook", "mcp")
                            and not user_pinned_cur
                            and (now - float(cur_active.get("updatedAt") or 0)) > 1.5
                        )
                    )
                )
            )
            if should_promote:
                existing["zOrder"] = self._z_counter
                self.active_session_id = sid
        else:
            # Trim oldest completed sessions if more than 6 clouds accumulate (never evict 'waiting'!)
            if len(self.sessions) >= 6:
                completed = sorted(
                    [s for s in self.sessions.values() if s["status"] == "completed"],
                    key=lambda x: x["updatedAt"],
                )
                non_waiting = sorted(
                    [s for s in self.sessions.values() if s.get("state") != "waiting"],
                    key=lambda x: x["updatedAt"],
                )
                drop_target = (
                    completed[0]["id"]
                    if completed
                    else (non_waiting[0]["id"] if non_waiting else sorted(self.sessions.values(), key=lambda x: x["updatedAt"])[0]["id"])
                )
                self.sessions.pop(drop_target, None)
                self._clear_session_tool_tracking_locked(drop_target)
                self._state_hold.pop(drop_target, None)
                self._deferred_transitions.pop(drop_target, None)
                self._recent_error_ts.pop(drop_target, None)
                self._last_synced_sig.pop(drop_target, None)

            default_title = str(title)[:24] if title else (f"会话 {sid[:6]}" if sid != "default" else "当前会话")
            self.sessions[sid] = {
                "id": sid,
                "hostSessionId": eff_host_sid,
                "hostPlatform": inferred_plat,
                "title": default_title,
                "state": state,
                "brief": str(brief or message or "")[:42],
                "message": str(message or ""),
                "status": status,
                "progress": max(0, min(100, float(progress))) if progress is not None else 0,
                "source": str(source or "agent"),
                "packId": str(pack_id) if pack_id else None,
                "inboxId": str(inbox_id) if inbox_id else None,
                "queued": bool(queued) if queued is not None else (status == "queued"),
                "updatedAt": now,
                "zOrder": self._z_counter,
            }
            self.active_session_id = sid

        if str(source or "").lower() in ("hook", "tool-hook", "mcp") and eff_host_sid != "default":
            self._host_focused_session_id = eff_host_sid

        return dict(self.sessions[sid])

    def set_state(
        self,
        state,
        message=None,
        progress=None,
        intensity=None,
        source="agent",
        silent=False,
        session_id=None,
        title=None,
        brief=None,
        status=None,
        pack_id=None,
        inbox_id=None,
        queued=None,
        only_if_state=None,
        waiting_tool_id=None,
        resolved_tool_id=None,
        turn_steps=None,
        _keep_pending_tools=False,
        defer_if_busy=False,
        mid_turn=False,
        next_state=None,
        next_delay=None,
        next_brief=None,
        next_message=None,
        intent_kind=None,
        resolved_tool_name=None,
        resolved_tool_args=None,
        finish_sequence=False,
        transcript_path=None,
        new_turn=False,
    ):
        if state not in VALID_STATES:
            raise ValueError(f"Invalid state '{state}'. Valid states: {sorted(VALID_STATES)}")
        # Fast pre-lock tail read for Stop hook reply summary so we never hold _lock during disk I/O
        reply_snippet = _extract_latest_reply_snippet(transcript_path, max_len=24) if (finish_sequence and transcript_path) else ""
        now = time.time()
        src_l = str(source or "agent").strip().lower()
        is_hook_src = src_l in ("hook", "tool-hook")
        parsed_turn_steps = self._parse_optional_int(turn_steps)
        with self._lock:
            track_session = bool(session_id) or (len(self.sessions) > 0)
            sid = str(session_id) if session_id else (self.active_session_id or "default")

            # Explicit new-turn submission (SessionStart / PreInvocation inv==0) ALWAYS restores the bubble
            # even when Windows assigns identical timestamps to Stop and immediate Resend!
            if new_turn and sid != "default":
                if sid in self._deleted_conv_ids:
                    return dict(self.current)
                self._archived_conv_ids.pop(sid, None)
                self._cancelled_ids.discard(sid)
                prev_turn = self._active_turns.get(sid) or {}
                new_seq = int(prev_turn.get("seq") or 0) + 1
                prev_ck, prev_ce = self._is_session_cancel_requested_locked(sid, now=now)
                had_pending_cancel = prev_ck is not None
                self._clear_session_cancel_locked(sid, clear_dismissed=True)
                self._active_turns[sid] = {
                    "seq": new_seq,
                    "startedAt": now,
                    "turnSteps": parsed_turn_steps,
                }
                prev_sup = self._superseded_cancels.get(sid)
                recent_preinv_sup = bool(
                    prev_sup
                    and not prev_sup.get("consumed")
                    and prev_sup.get("newTurnSeq") is None
                    and (now - float(prev_sup.get("clearedAt") or 0)) <= 4.0
                )
                if had_pending_cancel or recent_preinv_sup:
                    self._superseded_cancels[sid] = {
                        "clearedAt": now,
                        "newTurnSeq": new_seq,
                        "consumed": False,
                    }
                else:
                    self._superseded_cancels.pop(sid, None)
            elif is_hook_src:
                # Ignore late in-flight hooks for a conversation already confirmed deleted or archived in Antigravity!
                if sid in self._deleted_conv_ids or sid in self._archived_conv_ids:
                    return dict(self.current)
                # Ignore late old-turn hook events arriving after a turn was cancelled (until an explicit new_turn arrives)!
                last_cancel = self._last_cancelled_turn.get(sid)
                if last_cancel and sid not in self.sessions:
                    c_age = now - float(last_cancel.get("cancelledAt") or 0)
                    c_steps = last_cancel.get("turnSteps")
                    if c_age <= 5.0 and (parsed_turn_steps is None or c_steps is None or parsed_turn_steps <= c_steps):
                        return dict(self.current)
                # Ignore late old-turn Stop/mid-turn hooks if a newer turn with higher turnSteps is already active!
                active_turn = self._active_turns.get(sid)
                if active_turn and parsed_turn_steps is not None and active_turn.get("turnSteps") is not None:
                    if parsed_turn_steps < int(active_turn["turnSteps"]):
                        return dict(self.current)
            if transcript_path and _CONV_UUID_RE.match(sid):
                self._brain_seen_sids.add(sid)

            # Always cancel pending-tool watchdog when PostToolUse reports resolved_tool_id,
            # even if the tool finished fast and the session never entered 'waiting'!
            if resolved_tool_id:
                rtid = str(resolved_tool_id)
                pmap = self._pending_tools.get(sid)
                if pmap:
                    pmap.pop(rtid, None)
                    if not pmap:
                        self._pending_tools.pop(sid, None)

            if only_if_state:
                cur_sess = self.sessions.get(sid)
                cur_st = (cur_sess or {}).get("state")
                if only_if_state == "waiting":
                    wt = self._prune_waiting_tools_locked(sid, now)
                    if resolved_tool_id and wt:
                        rtid = str(resolved_tool_id)
                        if rtid in wt:
                            wt.pop(rtid, None)
                        elif "__anon__" in wt and len(wt) == 1:
                            wt.pop("__anon__", None)
                        else:
                            # A DIFFERENT sibling tool finished while another tool is STILL waiting for approval!
                            return dict(self.current)
                        if wt:
                            # Other waiting tools are still pending user approval -> keep 'waiting' pose!
                            return dict(self.current)
                        self._waiting_tools.pop(sid, None)
                    elif not resolved_tool_id:
                        self._waiting_tools.pop(sid, None)
                if cur_sess is not None:
                    if cur_st != only_if_state:
                        return dict(self.current)
                elif self.current.get("sessionId") != sid or self.current.get("state") != only_if_state:
                    return dict(self.current)
                # When an approved tool (e.g. outside-workspace write_file / edit_file / run_command) resolves 'waiting',
                # immediately display that tool's real work animation (coding / running / debugging) instead of bland thinking!
                if only_if_state == "waiting" and resolved_tool_name:
                    r_state, r_brief, r_msg = classify_tool_call_rich(resolved_tool_name, args=resolved_tool_args)
                    if r_state in ("coding", "debugging", "running", "reading", "searching"):
                        state = r_state
                        brief = r_brief
                        message = f"👍 已获批！{r_msg}"

            # Post-error mid-turn PreInvocation -> automatically promote to 'debugging' (physical rack-kick Bug Hunt!)
            if mid_turn and state == "thinking":
                err_ts = float(self._recent_error_ts.get(sid) or 0)
                ctx_mt = self._session_context.get(sid) or {}
                last_tgt = str(ctx_mt.get("lastTarget") or "").strip()[:14]
                if err_ts > 0 and (now - err_ts) <= 14.0:
                    state = "debugging"
                    brief = f"🛠️ 排查 {last_tgt}" if last_tgt else "🛠️ 排查报错原因"
                    message = f"排查报错：{last_tgt or '定位根因中'}"
                elif last_tgt:
                    brief = f"💡 分析 {last_tgt} 结果"
                    message = f"分析 {last_tgt} 输出，规划下一步"

            # Dwell protection for deferrable mid-turn PreInvocation hooks:
            # Fast tools (write_file/edit_file/read_file/grep_search finish in ~5ms) MUST NOT be flash-wiped in 30ms!
            if defer_if_busy and state != "waiting":
                hold = self._state_hold.get(sid)
                target_prio = STATE_VISUAL_PRIORITY.get(state, 50)
                if hold and now < float(hold.get("until") or 0) and int(hold.get("priority") or 0) > target_prio:
                    dwell_after = STATE_DWELL_SECONDS.get(state, 0.0) if state == "debugging" else 0.0
                    self._deferred_transitions[sid] = [
                        {
                            "readyAt": float(hold["until"]),
                            "state": state,
                            "brief": brief,
                            "message": message,
                            "status": status or "running",
                            "title": title,
                            "source": source,
                            "progress": progress,
                            "silent": True,
                            "dwellSec": dwell_after,
                            "priority": target_prio,
                        }
                    ]
                    if turn_steps is not None and sid in self.sessions:
                        try:
                            self.sessions[sid]["turnSteps"] = int(turn_steps)
                        except Exception:
                            pass
                    return dict(self.current)

            # Smooth 2-stage completion sequence on Stop hook:
            # Optional brief finish of current work-tool showcase -> 'speaking' (2.2s report!) -> 'success' (confetti + green cloud)!
            if finish_sequence and state == "success" and is_hook_src:
                self._clear_session_tool_tracking_locked(sid)
                self._deferred_transitions.pop(sid, None)
                speak_brief = f"📢 汇报: {reply_snippet[:14]}" if reply_snippet else "📢 整理汇报成果"
                speak_msg = f"汇报结果：{reply_snippet}" if reply_snippet else "整理输出本轮任务结果"
                done_brief = brief or (f"✅ {reply_snippet}" if reply_snippet else "✅ 已完成 · 点我收起")
                done_msg = f"已完成：{reply_snippet}" if reply_snippet else (message or "本轮任务已完成，点绿云朵可收起")
                hold = self._state_hold.get(sid)
                extra_wait = 0.0
                if hold and hold.get("state") in ("coding", "debugging", "running", "reading", "searching"):
                    elapsed = now - float(hold.get("startedAt") or now)
                    if elapsed < 2.0:
                        extra_wait = min(1.8, max(0.0, 2.0 - elapsed))
                if extra_wait > 0.15:
                    speak_at = now + extra_wait
                    self._deferred_transitions[sid] = [
                        {
                            "readyAt": speak_at,
                            "state": "speaking",
                            "brief": speak_brief,
                            "message": speak_msg,
                            "status": "running",
                            "title": title,
                            "source": source,
                            "progress": 96,
                            "silent": False,
                            "dwellSec": STATE_DWELL_SECONDS.get("speaking", 2.2),
                            "priority": STATE_VISUAL_PRIORITY["speaking"],
                        },
                        {
                            "readyAt": speak_at + STATE_DWELL_SECONDS.get("speaking", 2.2),
                            "state": "success",
                            "brief": done_brief,
                            "message": done_msg,
                            "status": "completed",
                            "title": title,
                            "source": source,
                            "progress": 100,
                            "silent": False,
                            "dwellSec": 0.0,
                            "priority": STATE_VISUAL_PRIORITY["success"],
                        },
                    ]
                    return dict(self.current)
                # Transition immediately into 'speaking' and queue 'success' right after!
                state = "speaking"
                brief = speak_brief
                message = speak_msg
                status = "running"
                progress = 96
                self._deferred_transitions[sid] = [
                    {
                        "readyAt": now + STATE_DWELL_SECONDS.get("speaking", 2.2),
                        "state": "success",
                        "brief": done_brief,
                        "message": done_msg,
                        "status": "completed",
                        "title": title,
                        "source": source,
                        "progress": 100,
                        "silent": False,
                        "dwellSec": 0.0,
                        "priority": STATE_VISUAL_PRIORITY["success"],
                    }
                ]
            else:
                # Non-deferred authoritative state change clears any stale scheduled sequence for this session
                self._deferred_transitions.pop(sid, None)

            # Schedule follow-up steps for fresh turn start (listening -> thinking [-> intent coding/debugging if model streams code directly])
            if next_state and next_state in VALID_STATES and state != "waiting":
                delay_1 = max(0.5, min(4.0, float(next_delay if next_delay is not None else 1.3)))
                steps_q = [
                    {
                        "readyAt": now + delay_1,
                        "state": next_state,
                        "brief": next_brief or brief,
                        "message": next_message or message,
                        "status": "running",
                        "title": title,
                        "source": source,
                        "progress": None,
                        "silent": True,
                        "dwellSec": 0.0,
                        "priority": STATE_VISUAL_PRIORITY.get(next_state, 50),
                    }
                ]
                ik = str(intent_kind or "").strip().lower()
                ctx_s = self._session_context.setdefault(sid, {})
                if ik:
                    ctx_s["intentKind"] = ik
                if title:
                    if new_turn:
                        ctx_s["lastTarget"] = str(title)[:14]
                    else:
                        ctx_s.setdefault("lastTarget", str(title)[:14])
                if ik == "coding":
                    steps_q.append(
                        {
                            "readyAt": now + delay_1 + 2.0,
                            "state": "coding",
                            "brief": f"⌨️ 编写: {title[:12]}" if title else "⌨️ 编写代码实现",
                            "message": f"编写代码：{title[:18]}" if title else "正在编写代码与脚本",
                            "status": "running",
                            "title": title,
                            "source": source,
                            "progress": None,
                            "silent": False,
                            "dwellSec": STATE_DWELL_SECONDS["coding"],
                            "priority": 55,
                        }
                    )
                elif ik == "debugging":
                    steps_q.append(
                        {
                            "readyAt": now + delay_1 + 2.0,
                            "state": "debugging",
                            "brief": f"🛠️ 排查: {title[:12]}" if title else "🛠️ 定位排查问题",
                            "message": f"定位排查：{title[:18]}" if title else "正在排查定位问题线索",
                            "status": "running",
                            "title": title,
                            "source": source,
                            "progress": None,
                            "silent": False,
                            "dwellSec": STATE_DWELL_SECONDS["debugging"],
                            "priority": 55,
                        }
                    )
                self._deferred_transitions[sid] = steps_q
                if sid in self._dismissed_mtimes:
                    self._dismissed_mtimes.pop(sid, None)
                    self._save_dismissed_mtimes_locked()

            # Update per-session waiting/pending tracking on authoritative state changes
            if state == "waiting" and status != "completed":
                wtid = str(waiting_tool_id) if waiting_tool_id else None
                if not wtid:
                    pmap_cur = self._pending_tools.get(sid)
                    if pmap_cur:
                        wtid = next(reversed(pmap_cur.keys()))
                    else:
                        wtid = "__anon__"
                self._waiting_tools.setdefault(sid, {})[wtid] = now
                self._state_hold.pop(sid, None)
            elif not only_if_state and not _keep_pending_tools and (
                status in ("completed", "error") or state in ("success", "error", "idle", "listening", "thinking")
            ):
                self._clear_session_tool_tracking_locked(sid)

            # Record dwell hold for hook-driven active states (so fast tools stay visible!)
            if is_hook_src and state in STATE_DWELL_SECONDS and status != "completed":
                self._state_hold[sid] = {
                    "state": state,
                    "priority": STATE_VISUAL_PRIORITY.get(state, 50),
                    "startedAt": now,
                    "until": now + STATE_DWELL_SECONDS[state],
                }
            elif src_l == "meta-hook" and state in STATE_DWELL_SECONDS and status != "completed":
                self._state_hold[sid] = {
                    "state": state,
                    "priority": 62,
                    "startedAt": now,
                    "until": now + 2.5,
                }
            elif not is_hook_src or status in ("completed", "error") or state in ("success", "idle", "sleeping", "thinking"):
                if state != "error":
                    self._state_hold.pop(sid, None)

            if state == "error":
                self._recent_error_ts[sid] = now

            self._last_activity_ts = now
            if src_l not in ("hook", "tool-hook", "meta-hook", "momentum", "antigravity-log", "hub"):
                self._last_manual_ts = now

            if track_session:
                self._upsert_session_locked(
                    sid,
                    state,
                    title=title,
                    brief=brief,
                    message=message,
                    status=status,
                    progress=progress,
                    source=source,
                    pack_id=pack_id,
                    inbox_id=inbox_id,
                    queued=queued,
                )
                if is_hook_src and title and sid in self.sessions:
                    clean_hook_title = str(title).strip()
                    if clean_hook_title and clean_hook_title != "新会话":
                        is_explicit_turn = bool(new_turn or (state == "listening" and next_state == "thinking"))
                        if is_explicit_turn or not self.sessions[sid].get("turnSummary"):
                            _apply_turn_summary(self.sessions[sid], clean_hook_title, now, force=is_explicit_turn)
                if turn_steps is not None and sid in self.sessions:
                    try:
                        self.sessions[sid]["turnSteps"] = int(turn_steps)
                    except Exception:
                        pass
                # Urgent approval prompt always promotes this session to front & drives live stage!
                if state == "waiting" and status != "completed":
                    self._z_counter += 1
                    if sid in self.sessions:
                        self.sessions[sid]["zOrder"] = self._z_counter
                    self.active_session_id = sid

            # Update main live character stage if this is the active session (or single-session call)
            if not track_session or self.active_session_id == sid:
                self.current["state"] = state
                self.current["message"] = str(message) if message is not None else None
                if progress is not None:
                    self.current["progress"] = max(0, min(100, float(progress)))
                if intensity is not None:
                    self.current["intensity"] = max(0.2, min(2.0, float(intensity)))
                self.current["source"] = str(source or "agent")
                self.current["sessionId"] = sid
                self.current["updatedAt"] = now

            snapshot = dict(self.current)
            snapshot["silent"] = bool(silent)
            sessions_snap = self._sessions_payload_locked()

        self.broadcast("state", snapshot)
        if track_session:
            self.broadcast("sessions", sessions_snap)
        return snapshot

    def report_tool(
        self,
        tool_name,
        args=None,
        error=None,
        session_id=None,
        title=None,
        source="tool-hook",
        tool_call_id=None,
        outside_workspace=False,
    ):
        sid = str(session_id or "default")
        now = time.time()
        base_tool = _tool_base_name(tool_name)
        is_sb_err = bool(error and _is_sandbox_permission_error(error, tool_name=tool_name, args=args))
        state, brief, speech_msg = classify_tool_call_rich(tool_name, args=args, error=error)
        is_meta_step = base_tool in ("update_steps", "update_focus")
        new_prio = 62 if is_meta_step else STATE_VISUAL_PRIORITY.get(state, 50)
        with self._lock:
            # Ignore late in-flight tool hooks for a conversation already confirmed deleted, archived, or recently cancelled!
            if sid in self._deleted_conv_ids or sid in self._archived_conv_ids:
                return dict(self.current)
            last_cancel = self._last_cancelled_turn.get(sid)
            if last_cancel and sid not in self.sessions and (now - float(last_cancel.get("cancelledAt") or 0)) <= 5.0:
                return dict(self.current)
            if error:
                if not is_sb_err:
                    self._recent_error_ts[sid] = now
                if tool_call_id:
                    tid = str(tool_call_id)
                    pmap = self._pending_tools.get(sid)
                    if pmap:
                        pmap.pop(tid, None)
                        if not pmap:
                            self._pending_tools.pop(sid, None)
                    wt = self._waiting_tools.get(sid)
                    if wt:
                        wt.pop(tid, None)
                        if not wt:
                            self._waiting_tools.pop(sid, None)
            else:
                # Register eligible fast/bounded tools for delayed permission watchdog if PostToolUse stalls
                wait_spec = _compute_pending_tool_wait_spec(tool_name, args=args, outside_workspace=bool(outside_workspace))
                if wait_spec:
                    tid = str(tool_call_id or f"tool_{int(now * 1000)}_{len(self._pending_tools.get(sid, {}))}")
                    self._pending_tools.setdefault(sid, {})[tid] = {
                        "toolName": str(tool_name or ""),
                        "label": wait_spec[1],
                        "startedAt": now,
                        "promoteAfter": wait_spec[0],
                        "promoted": False,
                        "title": title,
                    }
                # Parallel-tool race guard: if a sibling tool in this session is ALREADY waiting for user approval,
                # do NOT let a normal sibling PreToolUse (e.g. update_focus / read_file) clobber the 'waiting' pose!
                wt = self._prune_waiting_tools_locked(sid, now)
                cur_sess = self.sessions.get(sid)
                if wt and cur_sess and cur_sess.get("state") == "waiting" and cur_sess.get("status") != "completed":
                    return dict(self.current)

                # Suppress self-avatar tools so they never overwrite active bubbles
                if base_tool in SILENT_META_TOOLS:
                    return dict(self.current)

                # Parallel-tool visual priority guard:
                # Never let update_steps / update_focus or a simultaneous lower-priority read/search clobber an active coding/debugging/error showcase!
                hold = self._state_hold.get(sid)
                if hold and now < float(hold.get("until") or 0):
                    hold_prio = int(hold.get("priority") or 0)
                    if is_meta_step and hold_prio >= 65:
                        return dict(self.current)
                    if (
                        (now - float(hold.get("startedAt") or 0)) < 1.5
                        and new_prio < hold_prio
                        and hold.get("state") in ("coding", "debugging", "error")
                    ):
                        return dict(self.current)

            # Update per-session work context for crisp mid-turn summaries & active momentum beats
            if not is_sb_err and not is_meta_step and state in ("coding", "debugging", "running", "reading", "searching"):
                ctx_t = self._session_context.setdefault(sid, {})
                ctx_t["lastWorkState"] = state
                clean_tgt = re.sub(r"^[^\w\u4e00-\u9fff]+\s*", "", str(brief or "")).strip()
                clean_tgt = re.sub(r"^(?:编写|修改|改|研读|查看|查找|检索|浏览|验证|测试|校验|运行|清理)\s*", "", clean_tgt).strip()
                if clean_tgt:
                    ctx_t["lastTarget"] = clean_tgt[:14]

        return self.set_state(
            state=state,
            message=speech_msg,
            brief=brief,
            session_id=sid,
            title=title,
            status=("error" if (error and not is_sb_err) else "running"),
            source=("meta-hook" if is_meta_step else source),
            silent=(is_sb_err or is_meta_step),
            _keep_pending_tools=(not error),
        )

    def _resolve_host_sid_locked(self, sid):
        if not sid:
            return None
        s = self.sessions.get(str(sid))
        if s:
            return str(s.get("hostSessionId") or s.get("id") or sid)
        return str(sid)

    def _switch_host_desktop_session(self, sess):
        """Switch or foreground Antigravity Desktop for the clicked bubble's conversation."""
        target_host_sid = str(sess.get("hostSessionId") or sess.get("id") or "").strip()

        if not target_host_sid or target_host_sid in ("default",) or target_host_sid.startswith(("drop-", "avatar-", "scene-", "custom-")):
            return {"hostSwitched": False, "hostSwitchMethod": "synthetic_task"}

        uri_tpl = str(os.environ.get("DESKMATE_ANTIGRAVITY_URI_TEMPLATE") or "").strip()
        if uri_tpl and "{id}" in uri_tpl:
            uri = uri_tpl.replace("{id}", quote(target_host_sid, safe="-_"))
            opened = _open_os_uri(uri)
            return {
                "hostSwitched": bool(opened),
                "hostSwitchMethod": "antigravity_deeplink",
                "deepLinkUri": uri,
                "hostPlatform": "antigravity",
                "targetHostSessionId": target_host_sid,
            }
        focused_win = _bring_host_window_foreground("Antigravity")
        return {
            "hostSwitched": bool(focused_win),
            "hostSwitchMethod": "window_foreground_only",
            "hostPlatform": "antigravity",
            "targetHostSessionId": target_host_sid,
            "resumeCommand": f"/resume {target_host_sid}",
        }

    def focus_session(self, session_id):
        sid = str(session_id)
        switch_target_sess = None
        is_same_session = True
        with self._lock:
            sess = self.sessions.get(sid)
            if not sess:
                return None
            # If the session is already completed, clicking it dismisses its cloud briefing!
            if sess.get("status") == "completed":
                res = self._dismiss_session_locked(sid)
                dismiss_payload = res
            else:
                dismiss_payload = None
                target_host_sid = self._resolve_host_sid_locked(sid)
                prev_active_host_sid = self._resolve_host_sid_locked(self.active_session_id)
                current_host_sid = self._host_focused_session_id or prev_active_host_sid
                distinct_active_host_sids = {
                    self._resolve_host_sid_locked(k)
                    for k, v in self.sessions.items()
                    if v.get("status") != "completed"
                }

                # Requirement 3(1) & 3(2):
                # Only switch the host desktop app when the clicked bubble belongs to a DIFFERENT session,
                # EXCEPT when the session is actively waiting for user permission approval -> ALWAYS jump straight to host!
                is_waiting_approval = sess.get("state") == "waiting"
                is_same_session = (
                    (current_host_sid is not None and target_host_sid == current_host_sid)
                    or (len(distinct_active_host_sids) <= 1 and (current_host_sid is None or target_host_sid == current_host_sid))
                )

                self._z_counter += 1
                sess["zOrder"] = self._z_counter
                self.active_session_id = sid
                now_f = time.time()
                self._user_pinned_sid = sid
                self._user_pinned_until = now_f + 15.0
                self._last_activity_ts = now_f
                if target_host_sid and target_host_sid != "default":
                    self._host_focused_session_id = target_host_sid
                if (not is_same_session) or is_waiting_approval:
                    switch_target_sess = dict(sess)
                self.current["state"] = sess["state"]
                self.current["message"] = sess.get("message") or sess.get("brief") or f"已切换至：{sess['title']}"
                self.current["progress"] = sess.get("progress", 0)
                self.current["sessionId"] = sid
                self.current["updatedAt"] = now_f
                state_snap = dict(self.current)
                state_snap["silent"] = False
                sessions_snap = self._sessions_payload_locked()

        if dismiss_payload is not None:
            self.broadcast("session_dismissed", {"sessionId": dismiss_payload["dismissedId"]})
            self.broadcast("sessions", dismiss_payload["sessionsSnap"])
            self.broadcast("state", dismiss_payload["stateSnap"])
            return {"action": "dismissed", "dismissedId": dismiss_payload["dismissedId"], **dismiss_payload["sessionsSnap"]}

        switch_info = {"hostSwitched": False, "hostSwitchMethod": "same_session_skip"}
        if switch_target_sess is not None:
            switch_info = self._switch_host_desktop_session(switch_target_sess)

        self.broadcast("sessions", sessions_snap)
        self.broadcast("state", state_snap)
        return {
            "action": "focused",
            "sessionId": sid,
            "sameSession": bool(is_same_session),
            "approvalJump": bool(switch_target_sess is not None and switch_target_sess.get("state") == "waiting"),
            **switch_info,
            **sessions_snap,
        }

    def _dismiss_session_locked(self, sid):
        removed = self.sessions.pop(sid, None)
        now = time.time()
        # Remember mtime persistently so watcher NEVER re-shows this completed session across restarts
        self._dismissed_mtimes[sid] = max(removed.get("updatedAt", 0) if removed else 0, now)
        self._save_dismissed_mtimes_locked()
        self._last_synced_sig.pop(sid, None)
        self._state_hold.pop(sid, None)
        self._deferred_transitions.pop(sid, None)
        self._recent_error_ts.pop(sid, None)
        self._session_context.pop(sid, None)
        if not removed:
            return None
        # Focus highest zOrder remaining session, or relax to idle
        if self.sessions:
            top_sess = max(self.sessions.values(), key=lambda s: s["zOrder"])
            self.active_session_id = top_sess["id"]
            self.current["state"] = top_sess["state"]
            self.current["message"] = top_sess.get("brief") or f"继续关注：{top_sess['title']}"
            self.current["sessionId"] = top_sess["id"]
        else:
            self.active_session_id = None
            self.current["state"] = "idle"
            self.current["message"] = f"「{removed['title']}」已验收收起，摸口咖啡~"
            self.current["sessionId"] = "default"
        self.current["updatedAt"] = time.time()
        return {
            "action": "dismissed",
            "dismissedId": sid,
            "stateSnap": dict(self.current),
            "sessionsSnap": self._sessions_payload_locked(),
        }

    def dismiss_session(self, session_id):
        with self._lock:
            res = self._dismiss_session_locked(str(session_id))
        if not res:
            return None
        self.broadcast("session_dismissed", {"sessionId": res["dismissedId"]})
        self.broadcast("sessions", res["sessionsSnap"])
        self.broadcast("state", res["stateSnap"])
        return {"action": "dismissed", "dismissedId": res["dismissedId"], **res["sessionsSnap"]}

    def cancel_session_task(self, session_id, from_hook=False, turn_steps=None):
        """Cancel a queued or active task cloud, purge its pending inbox job, and arm per-session hook pause for active host sessions."""
        sid = str(session_id or "").strip()
        if not sid:
            return None
        now = time.time()
        parsed_turn_steps = self._parse_optional_int(turn_steps)
        confirmed_res = None
        broadcast_confirm_state = None
        with self._lock:
            # Resolve canonical session key first without mutating state yet (so stale late hooks can be safely ignored!)
            resolved_sid = sid
            if resolved_sid not in self.sessions and resolved_sid != "default":
                q_norm = self._norm_cancel_sid(resolved_sid)
                for k in list(self.sessions.keys()):
                    cand = self.sessions.get(k) or {}
                    h_sid = str(cand.get("hostSessionId") or "").strip()
                    if h_sid == resolved_sid or self._norm_cancel_sid(k) == q_norm or (h_sid and self._norm_cancel_sid(h_sid) == q_norm):
                        resolved_sid = k
                        break

            # Stale late-Stop protection: if an explicit new turn has already started after a cancel/resend,
            # ignore the old turn's late fromHook cancel so the brand-new turn's bubble stays intact!
            if from_hook:
                active_turn = self._active_turns.get(resolved_sid) or self._active_turns.get(sid)
                if active_turn and parsed_turn_steps is not None and active_turn.get("turnSteps") is not None:
                    if parsed_turn_steps < int(active_turn["turnSteps"]):
                        sessions_snap = self._sessions_payload_locked()
                        return {
                            "action": "stale_cancel_ignored",
                            "sessionId": resolved_sid,
                            "reason": "older_turn_steps",
                            **sessions_snap,
                        }
                sup = self._superseded_cancels.get(resolved_sid) or self._superseded_cancels.get(sid)
                if (
                    sup
                    and not sup.get("consumed")
                    and (now - float(sup.get("clearedAt") or 0)) <= 8.0
                    and active_turn
                    and int(active_turn.get("seq") or 0) == int(sup.get("newTurnSeq") or -1)
                    and resolved_sid in self.sessions
                ):
                    sup["consumed"] = True
                    sessions_snap = self._sessions_payload_locked()
                    return {
                        "action": "stale_cancel_ignored",
                        "sessionId": resolved_sid,
                        "reason": "superseded_by_new_turn",
                        **sessions_snap,
                    }

            sid = resolved_sid
            removed = self.sessions.pop(sid, None)

            self._clear_session_tool_tracking_locked(sid)
            self._state_hold.pop(sid, None)
            self._deferred_transitions.pop(sid, None)
            self._recent_error_ts.pop(sid, None)
            target_pack_id = removed.get("packId") if removed else None
            target_inbox_id = removed.get("inboxId") if removed else None
            before_inbox = len(self._inbox)
            kept_inbox = []
            purged_items = []
            for it in self._inbox:
                match = (
                    it.get("sessionId") == sid
                    or it.get("targetSessionId") == sid
                    or it.get("packId") == sid
                    or it.get("id") == sid
                    or (target_pack_id and it.get("packId") == target_pack_id)
                    or (target_inbox_id and it.get("id") == target_inbox_id)
                )
                if match:
                    purged_items.append(it)
                else:
                    kept_inbox.append(it)
            self._inbox = kept_inbox
            purged_count = before_inbox - len(kept_inbox)

            if from_hook:
                prev_key, prev_entry = self._is_session_cancel_requested_locked(sid, now=now)
                had_pending_cancel = prev_key is not None
                prev_title = (prev_entry or {}).get("title") if prev_entry else None
                prev_steps = (
                    parsed_turn_steps
                    if parsed_turn_steps is not None
                    else self._parse_optional_int((removed or {}).get("turnSteps") or (prev_entry or {}).get("turnSteps"))
                )
                prev_seq = int((self._active_turns.get(sid) or {}).get("seq") or (prev_entry or {}).get("turnSeq") or 0)
                self._clear_session_cancel_locked(sid, clear_dismissed=False)
                # Use exact `now` (NEVER a +2.0s future timestamp) so immediate Windows resends are never suppressed!
                self._dismissed_mtimes[sid] = max(float(self._dismissed_mtimes.get(sid) or 0), (removed.get("updatedAt", 0) if removed else 0), now)
                if prev_key and prev_key != sid:
                    self._dismissed_mtimes[prev_key] = max(float(self._dismissed_mtimes.get(prev_key) or 0), now)
                if removed and removed.get("hostSessionId"):
                    h_sid = str(removed["hostSessionId"])
                    self._dismissed_mtimes[h_sid] = max(float(self._dismissed_mtimes.get(h_sid) or 0), now)
                self._last_cancelled_turn[sid] = {
                    "cancelledAt": now,
                    "turnSteps": prev_steps,
                    "turnSeq": prev_seq,
                }
                if removed and removed.get("hostSessionId") and str(removed["hostSessionId"]) != sid:
                    self._last_cancelled_turn[str(removed["hostSessionId"])] = dict(self._last_cancelled_turn[sid])
                self._save_dismissed_mtimes_locked()
                self._last_synced_sig.pop(sid, None)
                if not removed and purged_count == 0:
                    title = prev_title or sid[:12]
                    if had_pending_cancel and not self.sessions:
                        self.current["state"] = "idle"
                        self.current["message"] = f"⏸ 「{title}」已暂停，随时可发送新指令继续~"
                        self.current["sessionId"] = "default"
                        self.current["updatedAt"] = now
                        broadcast_confirm_state = dict(self.current)
                    sessions_snap = self._sessions_payload_locked()
                    confirmed_res = {
                        "action": "cancel_confirmed",
                        "sessionId": sid,
                        "title": title,
                        "pauseRequested": False,
                        "purgedInboxCount": 0,
                        **sessions_snap,
                    }

            if confirmed_res is None:
                if not removed and purged_count == 0:
                    return None

                title = (removed.get("title") if removed else None) or (purged_items[0].get("title") if purged_items else sid[:12])
                self._dismissed_mtimes[sid] = max(float(self._dismissed_mtimes.get(sid) or 0), (removed.get("updatedAt", 0) if removed else 0), now)
                if removed and removed.get("hostSessionId"):
                    h_sid = str(removed["hostSessionId"])
                    self._dismissed_mtimes[h_sid] = max(float(self._dismissed_mtimes.get(h_sid) or 0), now)
                self._save_dismissed_mtimes_locked()
                self._last_synced_sig.pop(sid, None)

                is_queued = bool(removed and (removed.get("queued") or removed.get("status") == "queued"))
                if removed and (is_queued or removed.get("source") in ("co-create", "file-drop")):
                    self._cancelled_ids.add(sid)

                host_sid = str((removed.get("hostSessionId") if removed else None) or sid)
                host_plat = str((removed.get("hostPlatform") if removed else None) or self.host_platform or "")
                is_synthetic_unstarted = _is_synthetic_session_id(host_sid)
                pause_requested = bool(
                    (not from_hook)
                    and removed
                    and (not is_queued)
                    and removed.get("status") == "running"
                    and (not is_synthetic_unstarted)
                )
                cur_seq = int((self._active_turns.get(sid) or {}).get("seq") or 0)
                if pause_requested:
                    self._cancel_requested[sid] = {
                        "requestedAt": now,
                        "title": title,
                        "hostSessionId": host_sid,
                        "hostPlatform": host_plat,
                        "turnSteps": removed.get("turnSteps"),
                        "turnSeq": cur_seq,
                    }
                    self._last_cancelled_turn[sid] = {
                        "cancelledAt": now,
                        "turnSteps": self._parse_optional_int(removed.get("turnSteps")),
                        "turnSeq": cur_seq,
                    }
                    if host_sid and host_sid != sid:
                        self._last_cancelled_turn[host_sid] = dict(self._last_cancelled_turn[sid])

                if self.sessions:
                    top_sess = max(self.sessions.values(), key=lambda s: s["zOrder"])
                    self.active_session_id = top_sess["id"]
                    self.current["state"] = top_sess["state"]
                    if pause_requested:
                        self.current["message"] = f"⏸ 已发出暂停指令「{title}」，继续关注：{top_sess['title']}"
                    else:
                        self.current["message"] = f"⛔ 已取消「{title}」，继续关注：{top_sess['title']}"
                    self.current["sessionId"] = top_sess["id"]
                else:
                    self.active_session_id = None
                    self.current["state"] = "idle"
                    if pause_requested:
                        self.current["message"] = f"⏸ 已向「{title}」发送暂停指令，将在当前步骤收尾时暂停~"
                    else:
                        self.current["message"] = f"⛔ 已取消任务「{title}」，随时待命~"
                    self.current["sessionId"] = "default"
                self.current["updatedAt"] = now

                state_snap = dict(self.current)
                sessions_snap = self._sessions_payload_locked()
                cancel_evt = {
                    "sessionId": sid,
                    "hostSessionId": host_sid,
                    "hostPlatform": host_plat,
                    "packId": target_pack_id or (purged_items[0].get("packId") if purged_items else sid),
                    "title": title,
                    "purgedInboxCount": purged_count,
                    "pauseRequested": pause_requested,
                }

        if confirmed_res is not None:
            if broadcast_confirm_state is not None:
                self.broadcast("state", broadcast_confirm_state)
            return confirmed_res

        self.broadcast("task_cancelled", cancel_evt)
        self.broadcast("session_dismissed", {"sessionId": sid, "reason": "paused" if pause_requested else "cancelled"})
        self.broadcast("sessions", sessions_snap)
        self.broadcast("state", state_snap)
        # If this cancelled cloud belonged to an ephemeral co-create conversation, delete it from Antigravity too!
        self._schedule_cleanup_ephemeral_conversation(
            pack_id=target_pack_id,
            conv_id=sid,
            reason="cancelled",
            immediate=True,
        )
        return {"action": "cancelled", **cancel_evt, **sessions_snap}

    def cancel_all_queued_tasks(self):
        """Cancel all queued/unstarted task clouds and clear their pending inbox items."""
        now = time.time()
        cancelled = []
        with self._lock:
            queued_ids = [
                sid for sid, s in list(self.sessions.items())
                if s.get("status") == "queued" or s.get("queued")
            ]
            pack_ids = set()
            for sid in queued_ids:
                removed = self.sessions.pop(sid, None)
                if removed:
                    self._dismissed_mtimes[sid] = max(removed.get("updatedAt", 0), now)
                    self._last_synced_sig.pop(sid, None)
                    self._cancelled_ids.add(sid)
                    if removed.get("packId"):
                        pack_ids.add(removed["packId"])
                    cancelled.append({"sessionId": sid, "packId": removed.get("packId") or sid, "title": removed.get("title") or sid})
            if queued_ids:
                self._save_dismissed_mtimes_locked()

            kept_inbox = []
            purged_inbox = 0
            for it in self._inbox:
                if (
                    not it.get("autoStarted")
                    or it.get("sessionId") in queued_ids
                    or it.get("packId") in pack_ids
                ):
                    purged_inbox += 1
                    if it.get("sessionId") and not any(c["sessionId"] == it["sessionId"] for c in cancelled):
                        cancelled.append({"sessionId": it["sessionId"], "packId": it.get("packId") or it["sessionId"], "title": it.get("title") or "排队任务"})
                else:
                    kept_inbox.append(it)
            self._inbox = kept_inbox

            if cancelled or purged_inbox:
                if self.sessions:
                    top_sess = max(self.sessions.values(), key=lambda s: s["zOrder"])
                    self.active_session_id = top_sess["id"]
                    self.current["state"] = top_sess["state"]
                    self.current["message"] = f"⛔ 已清空 {len(cancelled)} 个排队任务"
                    self.current["sessionId"] = top_sess["id"]
                else:
                    self.active_session_id = None
                    self.current["state"] = "idle"
                    self.current["message"] = f"⛔ 已清空 {len(cancelled)} 个排队任务，清爽~"
                    self.current["sessionId"] = "default"
                self.current["updatedAt"] = now

            state_snap = dict(self.current)
            sessions_snap = self._sessions_payload_locked()

        for c in cancelled:
            self.broadcast("task_cancelled", c)
            self.broadcast("session_dismissed", {"sessionId": c["sessionId"], "reason": "cancelled"})
        if cancelled or purged_inbox:
            self.broadcast("sessions", sessions_snap)
            self.broadcast("state", state_snap)
        return {"cancelled": cancelled, "count": len(cancelled), "purgedInboxCount": purged_inbox, **sessions_snap}

    def spawn_demo_sessions(self):
        """Compatibility alias: sync REAL local conversations instead of showing fake mock clouds!"""
        return self.sync_real_sessions(force=True)

    def handle_file_drop(self, files=None, text=None, mode="new", session_id=None):
        """
        Handle files or text dropped/pasted onto the floating desktop avatar in Antigravity.
        mode: 'new' (start new standalone Antigravity session) | 'continue' (continue inside active session)
        """
        self._load_persisted_bridge(force=True)

        files = files or []
        analyzed = [analyze_local_file(f) for f in files] if files else []
        now = time.time()

        if analyzed:
            first = analyzed[0]
            label = first["name"] if len(analyzed) == 1 else f"{first['name']} 等{len(analyzed)}个文件"
            brief = f"📖 {first['summary']}"
            prompt = (
                "请阅读并分析以下用户拖入 DeskMate 的文件，提炼核心结构、关键逻辑和潜在问题：\n"
                + "\n".join(f"- {a['path']} ({a['summary']})" for a in analyzed)
            )
        else:
            snippet = str(text or "").strip().replace("\n", " ")
            label = snippet[:14] + ("…" if len(snippet) > 14 else "") or "剪贴板内容"
            brief = f"📖 分析: {snippet[:26]}"
            prompt = f"请阅读并分析以下用户投喂给 DeskMate 的内容：\n{text}"

        created_conv_id = None
        launched_agent = None
        if mode == "new":
            created_conv_id = self._try_create_antigravity_conversation(f"分析: {label}", prompt, tags=["deskmate", "file-drop"])
            if created_conv_id:
                launched_agent = "antigravity"

        is_auto = bool(launched_agent)
        existing_real_sess = None
        target_host_sid = None
        if mode == "new":
            target_sid = created_conv_id or f"drop-{int(now * 1000) % 100000}"
        else:
            with self._lock:
                cand_sid = str(session_id or self.active_session_id or "").strip()
                cand_sess = self.sessions.get(cand_sid) if cand_sid else None
                if cand_sess and (cand_sess.get("queued") or _is_synthetic_session_id(cand_sess.get("hostSessionId") or cand_sid)):
                    # Prefer the highest-zOrder real non-queued session over a synthetic placeholder cloud
                    real_cands = [
                        s for s in self.sessions.values()
                        if (not s.get("queued")) and (not _is_synthetic_session_id(s.get("hostSessionId") or s.get("id")))
                    ]
                    if real_cands:
                        cand_sess = max(real_cands, key=lambda s: int(s.get("zOrder") or 0))
                        cand_sid = cand_sess["id"]
                if cand_sess:
                    existing_real_sess = dict(cand_sess)
                    target_sid = cand_sess["id"]
                    target_host_sid = str(cand_sess.get("hostSessionId") or cand_sess["id"]).strip()
                else:
                    target_sid = cand_sid or "default"
                    target_host_sid = None if _is_synthetic_session_id(target_sid) else target_sid

        item = {
            "id": f"inbox-{int(now * 1000)}",
            "mode": mode,
            "source": "file-drop",
            "sessionId": target_sid,
            "targetSessionId": target_host_sid,
            "title": f"研读: {label}",
            "files": analyzed,
            "text": text,
            "prompt": prompt,
            "createdConversationId": created_conv_id,
            "hostPlatform": "antigravity",
            "launchedAgent": launched_agent,
            "autoStarted": is_auto,
            "deepLinkOpened": False,
            "deepLinkUri": None,
            "deliveryMode": "auto_launched" if is_auto else "hook_or_inbox",
            "launchError": None if is_auto else self._last_launch_error,
            "createdAt": now,
        }
        if not is_auto:
            with self._lock:
                self._inbox.append(item)
                if len(self._inbox) > 30:
                    self._inbox = self._inbox[-30:]

        if is_auto:
            msg = f"🚀 已开启 Antigravity 新会话，正在研读 {label}~"
        elif mode == "new":
            msg = f"📥 {label} 已排队待处理，发任意消息即可自动接管~"
        else:
            msg = f"➕ 已投喂 {label}！在当前对话发消息即可自动研读~"

        is_queued_cloud = (not is_auto) and (mode == "new")
        # For 'continue' into an existing real session, preserve its real title & source so its bubble stays authentic!
        preserve_real = (mode == "continue") and (existing_real_sess is not None)
        self.set_state(
            state="reading",
            message=msg,
            session_id=target_sid,
            title=None if preserve_real else f"研读 {label}",
            brief="📥 排队中 · 右键可取消" if is_queued_cloud else brief,
            status="queued" if is_queued_cloud else "running",
            source=(existing_real_sess.get("source") or "hook") if preserve_real else "file-drop",
            inbox_id=None if is_auto else item["id"],
            queued=is_queued_cloud,
        )
        self.broadcast("inbox", item)
        return item

    def _try_create_antigravity_conversation(self, title, prompt_text, tags=None, project_id=None):
        self._load_persisted_bridge(force=True)
        with self._lock:
            addr = self._ls_bridge.get("address")
            csrf = self._ls_bridge.get("csrf")
            sidecar_url = self._sidecar_url

        tag_list = list(tags) if tags else ["deskmate", "co-create"]
        # Priority 1: Direct Antigravity ConversationService HTTP+JSON RPC
        # Intentionally OMIT projectId by default so Antigravity opens a normal standalone conversation
        # (`outside-of-project`) rather than attaching it under `deskmate/bridge` or an arbitrary project!
        if addr and csrf:
            body = {
                "title": title,
                "tags": tag_list,
                "prompt": [{"text": prompt_text}],
            }
            if project_id:
                body["projectId"] = str(project_id)
            try:
                req = urllib.request.Request(
                    f"http://{addr}/product.v1.ConversationService/CreateConversation",
                    data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                    headers={
                        "Content-Type": "application/json",
                        "Connect-Protocol-Version": "1",
                        "x-antigravity-csrf-token": csrf,
                    },
                    method="POST",
                )
                with _LOCAL_OPENER.open(req, timeout=15.0) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    conv_id = (data.get("conversation") or {}).get("id")
                    if conv_id:
                        self._bridge_alive = True
                        self._last_launch_error = None
                        return conv_id
                    self._last_launch_error = "empty_conversation_id"
            except urllib.error.HTTPError as exc:
                if exc.code in (401, 403):
                    self._bridge_alive = False
                self._last_launch_error = f"http_{exc.code}"
            except Exception as exc:
                self._bridge_alive = False
                self._last_launch_error = f"{type(exc).__name__}"
        else:
            self._bridge_alive = False
            self._last_launch_error = "bridge_missing"

        # Priority 2: Official Antigravity Plugin Sidecar (`deskmate/bridge`) dispatcher
        # Automatically runs alongside Antigravity across every restart with fresh `agentapi` + LS env!
        if sidecar_url:
            try:
                sc_payload = {
                    "title": title,
                    "prompt": prompt_text,
                    "tags": tag_list,
                }
                if project_id:
                    sc_payload["projectId"] = str(project_id)
                req = urllib.request.Request(
                    f"{sidecar_url.rstrip('/')}/launch",
                    data=json.dumps(sc_payload, ensure_ascii=False).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with _LOCAL_OPENER.open(req, timeout=28.0) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    if data.get("ok"):
                        self._sidecar_alive = True
                        self._last_launch_error = None
                        return data.get("conversationId") or f"ag-sidecar-{int(time.time() * 1000) % 100000}"
                    self._last_launch_error = f"sidecar:{data.get('error') or 'launch_failed'}"
            except Exception as exc:
                self._sidecar_alive = False
                self._last_launch_error = f"sidecar_{type(exc).__name__}"
        return None

    def _inbox_item_matches_claimer_locked(self, item, claimer_sid):
        """Return True iff `claimer_sid` is authorized to auto-claim `item` (prevents cross-session file-drop theft!)."""
        mode = str(item.get("mode") or "").strip().lower()
        raw_target = str(item.get("targetSessionId") or item.get("sessionId") or "").strip()
        # Targeted 'continue' drop for a real session MUST ONLY be claimed by that exact session!
        if mode == "continue" and not _is_synthetic_session_id(raw_target):
            if not claimer_sid:
                return False
            c_norm = self._norm_cancel_sid(claimer_sid)
            cand_ids = {raw_target, self._norm_cancel_sid(raw_target)}
            raw_sid = str(item.get("sessionId") or "").strip()
            if raw_sid:
                cand_ids.add(raw_sid)
                cand_ids.add(self._norm_cancel_sid(raw_sid))
            for k in (raw_target, raw_sid):
                s_obj = self.sessions.get(k) if k else None
                if isinstance(s_obj, dict) and s_obj.get("hostSessionId"):
                    hs = str(s_obj["hostSessionId"]).strip()
                    cand_ids.add(hs)
                    cand_ids.add(self._norm_cancel_sid(hs))
            return (claimer_sid in cand_ids) or (c_norm in cand_ids)
        return True

    def pop_inbox(self, clear=False, claim=False, session_id=None):
        claimed_sids = []
        sessions_snap = None
        ephem_dirty = False
        claimer_sid = str(session_id or "").strip()
        if claimer_sid in ("", "default"):
            claimer_sid = ""
        with self._lock:
            if claim:
                matched_items = []
                remaining_items = []
                for it in self._inbox:
                    if self._inbox_item_matches_claimer_locked(it, claimer_sid):
                        matched_items.append(it)
                    else:
                        remaining_items.append(it)
                items = matched_items
            else:
                items = list(self._inbox)
                remaining_items = []

            if clear:
                if claimer_sid:
                    for it in items:
                        pk = it.get("packId")
                        if pk and pk in self._ephemeral_active and not self._ephemeral_active[pk].get("conversationId"):
                            self._ephemeral_active[pk]["conversationId"] = claimer_sid
                            ephem_dirty = True
                if claim:
                    c_norm = self._norm_cancel_sid(claimer_sid) if claimer_sid else ""
                    for it in items:
                        if it.get("autoStarted"):
                            continue
                        # NEVER dismiss a real session's bubble on 'continue' file-drop claim!
                        if str(it.get("mode") or "").strip().lower() == "continue":
                            continue
                        sid = str(it.get("sessionId") or "").strip()
                        if not sid or sid not in self.sessions:
                            continue
                        sess = self.sessions[sid]
                        h_sid = str(sess.get("hostSessionId") or "").strip()
                        if claimer_sid and (
                            sid == claimer_sid
                            or h_sid == claimer_sid
                            or self._norm_cancel_sid(sid) == c_norm
                            or (h_sid and self._norm_cancel_sid(h_sid) == c_norm)
                        ):
                            continue
                        if (sess.get("status") == "queued" or sess.get("queued")) and _is_synthetic_session_id(h_sid or sid):
                            self.sessions.pop(sid, None)
                            self._dismissed_mtimes[sid] = time.time()
                            claimed_sids.append(sid)
                    if claimed_sids:
                        self._save_dismissed_mtimes_locked()
                        if self.active_session_id in claimed_sids:
                            if self.sessions:
                                top_sess = max(self.sessions.values(), key=lambda s: s["zOrder"])
                                self.active_session_id = top_sess["id"]
                            else:
                                self.active_session_id = None
                        sessions_snap = self._sessions_payload_locked()
                if ephem_dirty:
                    self._save_ephemeral_convs_locked()
                self._inbox = remaining_items if claim else []
        for sid in claimed_sids:
            self.broadcast("session_dismissed", {"sessionId": sid, "reason": "claimed"})
        if sessions_snap is not None:
            self.broadcast("sessions", sessions_snap)
        return items

    def set_message(self, text, duration=5.5, source="agent"):
        payload = {
            "text": str(text),
            "duration": float(duration),
            "source": str(source or "agent"),
            "updatedAt": time.time(),
        }
        with self._lock:
            self.current["message"] = payload["text"]
            self.current["updatedAt"] = payload["updatedAt"]
        self.broadcast("message", payload)
        return payload

    def trigger_reaction(self, reaction, source="agent"):
        r_str = str(reaction or "").strip()
        if r_str not in VALID_REACTIONS and not r_str.startswith("scene_prop:"):
            raise ValueError(f"Invalid reaction '{r_str}'. Valid reactions: {sorted(VALID_REACTIONS)} or 'scene_prop:<propId>'")
        payload = {
            "reaction": r_str,
            "source": str(source or "agent"),
            "updatedAt": time.time(),
        }
        self.broadcast("reaction", payload)
        return payload

    def get_snapshot(self):
        with self._lock:
            snap = dict(self.current)
            snap["sessionCount"] = len(self.sessions)
            snap["activeSessionId"] = self.active_session_id
            return snap


def make_handler(hub: AvatarStateHub, web_root: Path):
    _SAFE_NULL_ORIGIN_READ_PATHS = {
        "/api/health",
        "/api/state",
        "/api/config",
        "/api/sessions",
        "/api/packs",
    }
    _SAFE_NULL_ORIGIN_POST_PATHS = {
        "/api/window/show",
    }
    _LARGE_BODY_PATHS = {"/api/packs/import", "/api/upload-reference"}

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        timeout = 15

        def log_message(self, fmt, *args):
            if os.environ.get("AGENT_AVATAR_VERBOSE"):
                sys.stderr.write(f"[DeskMateHub] {self.address_string()} - {fmt % args}\n")

        def _check_request_origin(self, path: str, mutating: bool = False) -> bool:
            if not _is_loopback_host(self.headers.get("Host", "")):
                return False
            origin = (self.headers.get("Origin") or "").strip()
            if not origin:
                return True
            if _is_loopback_origin(origin):
                return True
            if origin.lower() == "null":
                if mutating:
                    return path in _SAFE_NULL_ORIGIN_POST_PATHS
                return path in _SAFE_NULL_ORIGIN_READ_PATHS or path in _SAFE_NULL_ORIGIN_POST_PATHS
            return False

        def _send_cors(self, path: str = ""):
            origin = (self.headers.get("Origin") or "").strip()
            if _is_loopback_origin(origin):
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
            elif origin.lower() == "null" and (path in _SAFE_NULL_ORIGIN_READ_PATHS or path in _SAFE_NULL_ORIGIN_POST_PATHS):
                self.send_header("Access-Control-Allow-Origin", "null")
                self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")

        def _send_json(self, code, data, path: str = ""):
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self._send_cors(path)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                pass
            self.close_connection = True

        def _read_json_body(self, max_bytes=6 * 1024 * 1024):
            try:
                length = int(self.headers.get("Content-Length", "0") or "0")
            except ValueError:
                raise ValueError("Invalid Content-Length header")
            if length <= 0:
                return {}
            if length > max_bytes:
                raise OverflowError(f"Request body exceeds {max_bytes // (1024 * 1024)} MB limit")
            raw = self.rfile.read(length)
            parsed = json.loads(raw.decode("utf-8"))
            if not isinstance(parsed, dict):
                raise ValueError("JSON body must be an object")
            return parsed

        def do_OPTIONS(self):
            path = urlparse(self.path).path
            if not self._check_request_origin(path, mutating=False):
                self._send_json(403, {"ok": False, "error": "Forbidden origin"}, path)
                return
            self.send_response(204)
            self._send_cors(path)
            self.send_header("Content-Length", "0")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True

        def do_GET(self):
            parsed = urlparse(self.path)
            path = parsed.path
            if not self._check_request_origin(path, mutating=False):
                self._send_json(403, {"ok": False, "error": "Forbidden host or origin"}, path)
                return

            if path == "/api/health":
                if "probe=1" in (parsed.query or ""):
                    hub._probe_sidecar_alive()
                else:
                    hub._schedule_sidecar_probe_async(ttl=4.0)
                self._send_json(200, {
                    "ok": True,
                    "service": "deskmate-hub",
                    "hostPlatform": hub.host_platform,
                    "bridgeReady": bool((hub._ls_bridge.get("address") and hub._ls_bridge.get("csrf")) or hub._sidecar_url),
                    "bridgeAlive": bool(hub._bridge_alive),
                    "sidecarAlive": bool(hub._sidecar_alive),
                    "lastLaunchError": hub._last_launch_error,
                    "pendingInboxCount": len(hub._inbox),
                    "ephemeralActiveCount": len(hub._ephemeral_active),
                    "state": hub.get_snapshot()["state"],
                    "sessionCount": len(hub.sessions),
                    "validStates": sorted(VALID_STATES),
                    "validReactions": sorted(VALID_REACTIONS),
                    "validCharacters": sorted(VALID_CHARACTERS),
                    "validScenes": sorted(VALID_SCENES),
                    "appMode": hub.get_config().get("appMode", "work"),
                    "validAppModes": sorted(VALID_APP_MODES),
                    "validSnakeSkins": sorted(VALID_SNAKE_SKINS),
                    "validSnakeScenes": sorted(VALID_SNAKE_SCENES),
                    "validSnakeDifficulties": sorted(VALID_SNAKE_DIFFICULTIES),
                }, path)
                return

            if path == "/api/config":
                self._send_json(200, {"ok": True, "config": hub.get_config()}, path)
                return

            if path == "/api/packs":
                rescan = "rescan=1" in (parsed.query or "")
                self._send_json(200, {"ok": True, "packs": hub.list_packs(rescan=rescan)}, path)
                return

            if path == "/api/protocol":
                self._send_json(200, {"ok": True, "protocol": PACK_PROTOCOL_DOC}, path)
                return

            if path.startswith("/api/packs/") and path.endswith("/export"):
                pid = unquote(path[len("/api/packs/") : -len("/export")].strip("/"))
                try:
                    fname, zbytes = hub.export_pack_zip(pid)
                except ValueError as exc:
                    self._send_json(400, {"ok": False, "error": str(exc)}, path)
                    return
                self.send_response(200)
                self._send_cors(path)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Disposition", f'attachment; filename="{fname}"')
                self.send_header("Content-Length", str(len(zbytes)))
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "close")
                self.end_headers()
                try:
                    self.wfile.write(zbytes)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                    pass
                self.close_connection = True
                return

            if path.startswith("/api/packs/") and "/assets/" in path:
                rest = path[len("/api/packs/"):]
                pid, fname = rest.split("/assets/", 1)
                target = hub.resolve_pack_asset(unquote(pid), unquote(fname))
                if not target:
                    self._send_json(404, {"error": "Pack asset not found"}, path)
                    return
                ctype, _ = mimetypes.guess_type(str(target))
                try:
                    data = target.read_bytes()
                except OSError:
                    self._send_json(404, {"error": "Pack asset unreadable"}, path)
                    return
                self.send_response(200)
                self._send_cors(path)
                self.send_header("Content-Type", ctype or "application/octet-stream")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "close")
                self.end_headers()
                try:
                    self.wfile.write(data)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                    pass
                self.close_connection = True
                return

            if path == "/api/state":
                self._send_json(200, hub.get_snapshot(), path)
                return

            if path == "/api/sessions":
                self._send_json(200, {"ok": True, **hub.get_sessions_snapshot()}, path)
                return

            if path == "/api/sessions/cancel_check":
                q = parsed.query or ""
                qs = parse_qs(q)
                req_sid = (qs.get("sessionId") or [None])[0]
                consume = "consume=1" in q
                ev_name = (qs.get("event") or [None])[0]
                t_steps = (qs.get("turnSteps") or [None])[0]
                inv_num = (qs.get("invocationNum") or [None])[0]
                res = hub.is_session_cancel_requested(
                    req_sid,
                    consume=consume,
                    event_name=ev_name,
                    turn_steps=t_steps,
                    invocation_num=inv_num,
                )
                self._send_json(200, {"ok": True, **res}, path)
                return

            if path == "/api/inbox":
                q = parsed.query or ""
                qs = parse_qs(q)
                clear = "clear=1" in q
                claim = "claim=1" in q
                req_sid = (qs.get("sessionId") or [None])[0]
                self._send_json(200, {"ok": True, "items": hub.pop_inbox(clear=clear, claim=claim, session_id=req_sid)}, path)
                return

            if path == "/api/events":
                try:
                    self.connection.settimeout(None)
                except Exception:
                    pass
                self.send_response(200)
                self._send_cors(path)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "keep-alive")
                self.end_headers()

                q = hub.subscribe()
                try:
                    packs_snap = {"packs": hub.list_packs(rescan=False)}
                    self.wfile.write(f"event: packs\ndata: {json.dumps(packs_snap, ensure_ascii=False)}\n\n".encode("utf-8"))
                    cfg_snap = hub.get_config()
                    self.wfile.write(f"event: config\ndata: {json.dumps(cfg_snap, ensure_ascii=False)}\n\n".encode("utf-8"))
                    init_snap = hub.get_snapshot()
                    init_snap["silent"] = True
                    self.wfile.write(f"event: state\ndata: {json.dumps(init_snap, ensure_ascii=False)}\n\n".encode("utf-8"))
                    sess_snap = hub.get_sessions_snapshot()
                    self.wfile.write(f"event: sessions\ndata: {json.dumps(sess_snap, ensure_ascii=False)}\n\n".encode("utf-8"))
                    self.wfile.flush()

                    while True:
                        try:
                            frame = q.get(timeout=15)
                            if frame is None:
                                break
                            self.wfile.write(frame)
                            self.wfile.flush()
                        except queue.Empty:
                            self.wfile.write(b": ping\n\n")
                            self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                    pass
                finally:
                    hub.unsubscribe(q)
                return

            if path == "/widget":
                self.send_response(302)
                self.send_header("Location", "/index.html?compact=1")
                self.send_header("Content-Length", "0")
                self.send_header("Connection", "close")
                self.end_headers()
                self.close_connection = True
                return

            rel = "index.html" if path in ("/", "") else unquote(path.lstrip("/"))
            target = (web_root / rel).resolve()
            try:
                target.relative_to(web_root.resolve())
            except ValueError:
                self._send_json(403, {"error": "Forbidden"}, path)
                return

            if not target.is_file():
                self._send_json(404, {"error": f"Not found: {rel}"}, path)
                return

            ctype, _ = mimetypes.guess_type(str(target))
            if not ctype:
                ctype = "application/octet-stream"
            if ctype.startswith("text/") or ctype == "application/javascript":
                ctype += "; charset=utf-8"

            try:
                data = target.read_bytes()
            except OSError:
                self._send_json(404, {"error": "File unreadable"}, path)
                return
            self.send_response(200)
            self._send_cors(path)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
            self.send_header("Pragma", "no-cache")
            self.send_header("Connection", "close")
            self.end_headers()
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                pass
            self.close_connection = True

        def do_POST(self):
            parsed = urlparse(self.path)
            path = parsed.path
            if not self._check_request_origin(path, mutating=True):
                self._send_json(403, {"ok": False, "error": "Forbidden host or origin"}, path)
                return

            max_bytes = _MAX_LARGE_BODY_BYTES if path in _LARGE_BODY_PATHS else 6 * 1024 * 1024
            try:
                body = self._read_json_body(max_bytes=max_bytes)
            except OverflowError as exc:
                self._send_json(413, {"ok": False, "error": str(exc)}, path)
                return
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": f"Invalid JSON: {exc}"}, path)
                return

            # Capture optional Antigravity LS bridge credentials forwarded by hooks
            if body.get("lsAddress") or body.get("lsCsrf"):
                hub.register_ls_bridge(body.get("lsAddress"), body.get("lsCsrf"), body.get("projectId"))

            try:
                if path == "/api/state":
                    state = body.get("state")
                    if not state:
                        self._send_json(400, {"ok": False, "error": "Missing required field: 'state'"})
                        return
                    snap = hub.set_state(
                        state=state,
                        message=body.get("message"),
                        progress=body.get("progress"),
                        intensity=body.get("intensity"),
                        source=body.get("source", "agent"),
                        silent=body.get("silent", False),
                        session_id=body.get("sessionId"),
                        title=body.get("title"),
                        brief=body.get("brief"),
                        status=body.get("status"),
                        only_if_state=body.get("onlyIfState"),
                        waiting_tool_id=body.get("waitingToolId"),
                        resolved_tool_id=body.get("resolvedToolId"),
                        turn_steps=body.get("turnSteps"),
                        defer_if_busy=bool(body.get("deferIfBusy")),
                        mid_turn=bool(body.get("midTurn")),
                        next_state=body.get("nextState"),
                        next_delay=body.get("nextDelay"),
                        next_brief=body.get("nextBrief"),
                        next_message=body.get("nextMessage"),
                        intent_kind=body.get("intentKind"),
                        resolved_tool_name=body.get("resolvedToolName"),
                        resolved_tool_args=body.get("resolvedToolArgs"),
                        finish_sequence=bool(body.get("finishSequence")),
                        transcript_path=body.get("transcriptPath"),
                        new_turn=bool(body.get("newTurn")),
                    )
                    self._send_json(200, {"ok": True, "data": snap})
                    return

                if path == "/api/tool":
                    snap = hub.report_tool(
                        tool_name=body.get("toolName") or body.get("tool"),
                        args=body.get("args"),
                        error=body.get("error"),
                        session_id=body.get("sessionId"),
                        title=body.get("title"),
                        source=body.get("source", "tool-hook"),
                        tool_call_id=body.get("toolCallId"),
                        outside_workspace=bool(body.get("outsideWorkspace")),
                    )
                    self._send_json(200, {"ok": True, "data": snap})
                    return

                if path == "/api/sessions/focus":
                    sid = body.get("sessionId")
                    res = hub.focus_session(sid)
                    if not res:
                        self._send_json(404, {"ok": False, "error": f"Session not found: {sid}"})
                        return
                    self._send_json(200, {"ok": True, **res})
                    return

                if path == "/api/sessions/dismiss":
                    sid = body.get("sessionId")
                    res = hub.dismiss_session(sid)
                    if not res:
                        self._send_json(404, {"ok": False, "error": f"Session not found: {sid}"})
                        return
                    self._send_json(200, {"ok": True, **res})
                    return

                if path == "/api/sessions/cancel":
                    sid = body.get("sessionId")
                    res = hub.cancel_session_task(
                        sid,
                        from_hook=bool(body.get("fromHook")),
                        turn_steps=body.get("turnSteps"),
                    )
                    if not res:
                        self._send_json(404, {"ok": False, "error": f"Session or queued task not found: {sid}"})
                        return
                    self._send_json(200, {"ok": True, **res})
                    return

                if path == "/api/sessions/cancel_clear":
                    sid = body.get("sessionId")
                    res = hub.clear_session_cancel(sid)
                    self._send_json(200, {"ok": True, **res})
                    return

                if path == "/api/sessions/cancel_queued":
                    res = hub.cancel_all_queued_tasks()
                    self._send_json(200, {"ok": True, **res})
                    return

                if path in ("/api/sessions/sync", "/api/sessions/demo"):
                    res = hub.sync_real_sessions(force=True)
                    self._send_json(200, {"ok": True, **res})
                    return

                if path == "/api/sessions/clear_completed":
                    res = hub.clear_completed_sessions()
                    self._send_json(200, {"ok": True, **res})
                    return

                if path == "/api/config":
                    cfg = hub.update_config(body)
                    self._send_json(200, {"ok": True, "config": cfg})
                    return

                if path in ("/api/packs", "/api/packs/install"):
                    activate = body.get("activate", True)
                    manifest = body.get("manifest") if isinstance(body.get("manifest"), dict) else body
                    res = hub.install_pack(manifest, activate=bool(activate))
                    self._send_json(200, {"ok": True, **res})
                    return

                if path == "/api/packs/delete":
                    pid = body.get("packId") or body.get("id")
                    res = hub.delete_pack(pid)
                    self._send_json(200, {"ok": True, **res})
                    return

                if path == "/api/packs/import":
                    res = hub.import_pack_zip(
                        data_b64=body.get("dataBase64") or body.get("dataUrl"),
                        activate=bool(body.get("activate", True)),
                    )
                    self._send_json(200, {"ok": True, **res})
                    return

                if path == "/api/packs/animate":
                    anim_id = body.get("animationId") or body.get("id")
                    if not anim_id:
                        self._send_json(400, {"ok": False, "error": "Missing 'animationId'"})
                        return
                    res = hub.trigger_custom_animation(anim_id, pack_id=body.get("packId"))
                    self._send_json(200, {"ok": True, "animation": res})
                    return

                if path == "/api/bridge":
                    hub.register_ls_bridge(
                        body.get("address") or body.get("lsAddress"),
                        body.get("csrf") or body.get("lsCsrf"),
                        body.get("projectId"),
                        sidecar_url=body.get("sidecarUrl"),
                    )
                    self._send_json(200, {"ok": True})
                    return

                if path == "/api/co-create":
                    item = hub.launch_co_create_session(
                        idea=body.get("idea"),
                        want_character=body.get("wantCharacter", True),
                        want_scene=body.get("wantScene", False),
                        want_animations=body.get("wantAnimations", True),
                        reference_avatar_path=body.get("referenceAvatarPath"),
                        reference_scene_path=body.get("referenceScenePath"),
                        overwrite_pack_id=body.get("overwritePackId"),
                    )
                    self._send_json(200, {"ok": True, "item": item})
                    return

                if path == "/api/upload-reference":
                    saved = hub.save_uploaded_reference(
                        kind=body.get("kind", "avatar"),
                        data_url=body.get("dataUrl"),
                        filename=body.get("filename"),
                    )
                    is_scene = saved["kind"] == "scene"
                    item = hub.launch_co_create_session(
                        idea=body.get("idea"),
                        want_character=not is_scene,
                        want_scene=is_scene,
                        want_animations=bool(body.get("wantAnimations", not is_scene)),
                        reference_avatar_path=None if is_scene else saved["path"],
                        reference_scene_path=saved["path"] if is_scene else None,
                        overwrite_pack_id=body.get("overwritePackId"),
                    )
                    self._send_json(200, {"ok": True, "saved": saved, "item": item})
                    return

                if path == "/api/snapshot":
                    info = hub.save_snapshot(body.get("dataUrl"))
                    self._send_json(200, {"ok": True, **info})
                    return

                if path == "/api/drop":
                    item = hub.handle_file_drop(
                        files=body.get("files") or [],
                        text=body.get("text"),
                        mode=body.get("mode", "new"),
                        session_id=body.get("sessionId"),
                    )
                    self._send_json(200, {"ok": True, "item": item})
                    return

                if path == "/api/message":
                    text = body.get("text") or body.get("message")
                    if not text:
                        self._send_json(400, {"ok": False, "error": "Missing required field: 'text'"})
                        return
                    res = hub.set_message(
                        text=text,
                        duration=body.get("duration", 5.5),
                        source=body.get("source", "agent"),
                    )
                    self._send_json(200, {"ok": True, "data": res})
                    return

                if path == "/api/reaction":
                    reaction = body.get("reaction")
                    if not reaction:
                        self._send_json(400, {"ok": False, "error": "Missing required field: 'reaction'"})
                        return
                    res = hub.trigger_reaction(
                        reaction=reaction,
                        source=body.get("source", "agent"),
                    )
                    self._send_json(200, {"ok": True, "data": res})
                    return

                if path == "/api/window/orb_avatar":
                    self._send_json(200, {"ok": True})
                    return

                self._send_json(404, {"ok": False, "error": f"Unknown endpoint: {path}"})
            except ValueError as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
            except Exception as exc:
                self._send_json(500, {"ok": False, "error": str(exc)})

    return Handler


def resolve_web_root(explicit_dir=None):
    if explicit_dir:
        return Path(explicit_dir).resolve()
    here = Path(__file__).resolve().parent
    for candidate in (here.parent / "web", here.parent):
        if (candidate / "index.html").is_file():
            return candidate.resolve()
    return here.parent.resolve()


def main():
    parser = argparse.ArgumentParser(description="DeskMate Local State Hub (HTTP + SSE)")
    parser.add_argument("--host", default=os.environ.get("DESKMATE_HOST") or os.environ.get("AGENT_AVATAR_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("DESKMATE_PORT") or os.environ.get("AGENT_AVATAR_PORT", "17890")))
    parser.add_argument("--web-dir", default=None, help="Directory containing index.html")
    args = parser.parse_args()

    web_root = resolve_web_root(args.web_dir)
    hub = AvatarStateHub()
    server = ExclusiveThreadingHTTPServer((args.host, args.port), make_handler(hub, web_root))
    server.daemon_threads = True

    print(f"[DeskMate Hub] Serving UI from: {web_root}", flush=True)
    print(f"[DeskMate Hub] Studio URL : http://{args.host}:{args.port}/", flush=True)
    print(f"[DeskMate Hub] Widget URL : http://{args.host}:{args.port}/widget", flush=True)
    print(f"[DeskMate Hub] State API  : POST http://{args.host}:{args.port}/api/state", flush=True)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
