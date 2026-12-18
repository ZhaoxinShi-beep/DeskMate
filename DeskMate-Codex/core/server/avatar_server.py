#!/usr/bin/env python3
"""
DeskMate-Codex Local State Hub (HTTP REST + SSE Real-Time Broadcast Server)
Zero external dependencies — uses Python 3 standard library only.

Features:
  - Multi-session management for ChatGPT Desktop & OpenAI Codex (rollout JSONL, SQLite threads, live desktop logs)
  - Automatic tool-call -> avatar state classifier (POST /api/tool)
  - Drag-and-drop / clipboard file intake & direct Codex engine / codex:// deep-link launcher (POST /api/drop, GET /api/inbox)
  - deskmate.pack/v3 Soft Chibi customization, geometric QA gate, zip sharing & ephemeral thread cleanup
"""

import argparse
import base64
import hashlib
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
import tempfile
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
import zipfile
import zlib
from collections import OrderedDict
from functools import lru_cache
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

_UUID_RE = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")
_CODEX_EPHEMERAL_CACHE = {}
_ROLLOUT_PROMPTS = OrderedDict()
_ROLLOUT_PROMPTS_LOCK = threading.Lock()
_ALLOWED_PACK_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
_MAX_PACK_ASSET_BYTES = 16 * 1024 * 1024
_PACK_SHARE_EXTS = _ALLOWED_PACK_IMAGE_EXTS | {".json"}
_MAX_PACK_ARCHIVE_BYTES = 24 * 1024 * 1024
_MAX_PACK_UNPACKED_BYTES = 32 * 1024 * 1024
_MAX_PACK_MEMBERS = 24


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
        candidates.append(Path.home() / ".deskmate" / "runtime" / "bin" / "discover_hosts.py")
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


def _get_codex_homes():
    homes = []
    if os.environ.get("CODEX_HOME"):
        homes.append(Path(os.environ["CODEX_HOME"]).expanduser())
    cached = _load_discovered_paths(refresh=False)
    cached_home = (cached.get("codex") or {}).get("codexHome") if isinstance(cached, dict) else None
    if cached_home:
        homes.append(Path(cached_home).expanduser())
    homes.append(Path.home() / ".codex")
    out = []
    seen = set()
    for h in homes:
        try:
            key = str(h.resolve())
        except Exception:
            key = str(h)
        if key not in seen:
            seen.add(key)
            out.append(h)
    return out


def _codex_supports_ephemeral(codex_bin):
    """Detect whether the local/bundled codex binary supports `codex exec --ephemeral` (cached)."""
    if not codex_bin:
        return False
    if codex_bin in _CODEX_EPHEMERAL_CACHE:
        return _CODEX_EPHEMERAL_CACHE[codex_bin]
    import subprocess

    supported = False
    try:
        kwargs = {"capture_output": True, "text": True, "encoding": "utf-8", "errors": "replace", "timeout": 3.0}
        if sys.platform == "win32":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        res = subprocess.run([codex_bin, "exec", "--help"], **kwargs)
        combined = (res.stdout or "") + "\n" + (res.stderr or "")
        supported = "--ephemeral" in combined
    except Exception:
        supported = False
    _CODEX_EPHEMERAL_CACHE[codex_bin] = supported
    return supported


def _find_bundled_codex_binary():
    """Locate ChatGPT Desktop's own bundled Codex engine across ANY drive/folder (Win Registry/MSIX + Linux XDG/proc)."""
    import shutil

    env_path = str(os.environ.get("CODEX_CLI_PATH") or "").strip()
    if env_path and Path(env_path).is_file():
        return str(Path(env_path).resolve())

    # 1. Check cached discovery (~/.deskmate/paths.json) first (fast O(1))
    cached = _load_discovered_paths(refresh=False)
    cached_bin = (cached.get("codex") or {}).get("codexBinary") if isinstance(cached, dict) else None
    if cached_bin and Path(cached_bin).is_file():
        return str(Path(cached_bin).resolve())

    # 2. Live arbitrary-path discovery via discover_hosts.py (Windows Registry / MSIX / Linux .desktop / /proc)
    fresh = _load_discovered_paths(refresh=True)
    fresh_bin = (fresh.get("codex") or {}).get("codexBinary") if isinstance(fresh, dict) else None
    if fresh_bin and Path(fresh_bin).is_file():
        return str(Path(fresh_bin).resolve())

    # 3. Direct PATH fallback
    which_bin = shutil.which("codex")
    return which_bin or None


def _open_os_uri(uri):
    """Open a registered desktop deep-link URI (e.g. codex://threads/...) on Windows, Linux, or macOS."""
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


_CHATGPT_DRIVER_MOD = None


def _load_chatgpt_desktop_driver():
    """Lazily load DeskMate's Windows ChatGPT Desktop UIA/SendInput composer helper."""
    global _CHATGPT_DRIVER_MOD
    if _CHATGPT_DRIVER_MOD is not None:
        return _CHATGPT_DRIVER_MOD
    try:
        import importlib.util
        here = Path(__file__).resolve().parent
        candidates = [
            here.parent / "bin" / "chatgpt_desktop_driver.py",
        ]
        if getattr(sys, "frozen", False):
            meipass = getattr(sys, "_MEIPASS", None)
            if meipass:
                candidates.append(Path(meipass) / "bin" / "chatgpt_desktop_driver.py")
            candidates.append(Path(sys.executable).resolve().parent / "chatgpt_desktop_driver.py")
        candidates.append(Path.home() / ".deskmate" / "runtime" / "bin" / "chatgpt_desktop_driver.py")
        script = next((p for p in candidates if p.is_file()), None)
        if script:
            spec = importlib.util.spec_from_file_location("deskmate_chatgpt_desktop_driver", str(script))
            if spec and spec.loader:
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                _CHATGPT_DRIVER_MOD = mod
                return mod
    except Exception:
        pass
    return None


def _bring_host_window_foreground(app_hint="ChatGPT"):
    """Bring the ChatGPT Desktop / Codex window to the foreground cleanly."""
    if os.environ.get("DESKMATE_NO_URI_LAUNCH") == "1":
        return False
    hint_l = str(app_hint or "").strip().lower()
    if not hint_l:
        return False
    try:
        if sys.platform == "win32":
            if hint_l in ("chatgpt", "codex"):
                drv = _load_chatgpt_desktop_driver()
                if drv is not None:
                    hwnd, pid, _rect = drv.find_chatgpt_window()
                    if hwnd and drv.activate_chatgpt_window(hwnd, pid=pid, wait_sec=0.45):
                        return True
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
        "shoulderSpanFrac": [0.26, 0.74],
        "shoulderYFrac": 0.65,
        "armLengthScale": 1.0,
        "armWidthScale": 0.94,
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
        "shoulderSpanFrac": [0.25, 0.75],
        "shoulderYFrac": 0.66,
        "armLengthScale": 0.88,
        "armWidthScale": 0.96,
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
        "shoulderSpanFrac": [0.24, 0.76],
        "shoulderYFrac": 0.68,
        "armLengthScale": 0.76,
        "armWidthScale": 0.92,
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

AVATAR_REVIEW_RULE = (
    "普通角色包必须完整包含 default.png、happy.png、error.png 三套必做表情立绘（happy/error 须基于 default 保持同造型、同服装与同构图仅换表情）。"
    "用 view_image 逐张审查全部角色成品（包括 default / happy / error 每张表情或每张姿势）：须为纯正日系二次元 2D 动漫迷你 Q 版平涂赛璐璐画风"
    "（干净平滑二次元线稿 + 清爽平涂赛璐璐 + 大头小身，头部明显宽于无臂躯干，窄肩纤巧、绝无宽肩壮硕/胸部前凸/"
    "桶状毛绒胸，绝非儿童绘本/水彩/彩铅/细碎毛发笔触或半写实厚重阴影，五官自然、三张图造型一致、无残余手臂或肢体畸变）。"
    "任一项不合格就重绘再审。对每张通过的文件分别计算 SHA-256，在 avatar.aestheticReview 中以小写摘要为键，值填写 "
    '{"cuteAnime":true,"balancedProportions":true,"observation":"说明该图的二次元平涂画风、头宽与小身子比例依据"}。'
    "安装拒绝时按原因修正并重新送审。"
)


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
                "torsoWidthToHeadWidth": "0.45x ~ 0.78x head width (petite, slender, clearly narrower than the head — wide-eared/fluffy-haired chibis at 0.40x~0.50x are also cute & valid, do NOT redraw if already adorable; NEVER broad-shouldered or barrel-chested)",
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
        "overview": "All user-uploaded reference images MUST be re-generated into DeskMate's pure Japanese 2D Anime Chibi flat cel-shaded illustration style (纯正日系二次元 Q 版动漫平涂赛璐璐风 — NOT children's picture-book or furry watercolor!) using ChatGPT Desktop's built-in `imagegen` skill and built-in `image_gen` tool ONLY (NEVER call external image APIs, external image models, `scripts/image_gen.py` CLI fallback, or request `OPENAI_API_KEY`). Under deskmate.pack/v3, DeskMate renders UNIFIED cel-shaded Soft-Chibi articulated arms automatically (rigMode='unified_chibi') — DO NOT generate separate arm_left.png / arm_right.png cutouts! ALWAYS inspect generated PNGs via `view_image` AND pass the generated PNG absolute path directly to `deskmate_install_pack`.",
        "imageGenerationPolicy": {
            "mode": "builtin_image_gen_only",
            "skill": "imagegen",
            "tool": "image_gen",
            "forbidden": [
                "External OpenAI Images API / HTTP image APIs",
                "CLI fallback scripts (`scripts/image_gen.py`, `generate_cartoon.py`, `OPENAI_API_KEY`)",
                "Third-party or external image generation models",
            ],
            "workflow": [
                "1. Load local reference image with built-in `view_image(path=...)` so it enters conversation context.",
                "2. Follow the built-in `imagegen` system skill and call the built-in `image_gen` tool directly (request transparent background for avatar busts).",
                "3. Visually inspect the generated PNG saved under `$CODEX_HOME/generated_images/...` with `view_image`.",
                "4. Pass that generated PNG's local absolute path directly inside `manifest` to `deskmate_install_pack(manifest, activate=true)` — DeskMate Hub automatically copies the image into `~/.deskmate/packs/<id>/` and writes `pack.json`.",
            ],
        },
        "sharedArtDirection": {
            "style": "Pure Japanese 2D Anime Chibi / kawaii flat cel-shaded anime character illustration (纯正日系二次元 Q 版动漫平涂赛璐璐画风 — crisp clean anime lineart, luminous anime eyes, flat cel colors; NEVER Western children's picture-book, watercolor, crayon, or fluffy plush-toy shading!)",
            "proportions": "Delicate 2 to 2.5 head-tall Japanese 2D anime mini-chibi proportions (BIG cute head = 52%~58% of visible height; SLENDER petite armless torso clearly NARROWER than the head at 0.45~0.78x head width — 0.40~0.68x when hair/ears are wide is completely cute & acceptable!), soft rounded cheeks, clean stylized anime hair/ears, big luminous anime eyes with crisp dual catchlights, tiny dainty nose/mouth, soft peachy-pink blush (#FDA4AF), flat clean 2D mini upper body with dainty narrow shoulders",
            "linework": "Crisp, clean, uniform smooth 2D anime vector-like dark-cocoa / plum-charcoal outlines (#3A2B28 ~ #2F2530), consistent medium stroke weight, ZERO sketchy/chalky/pencil/storybook textured strokes",
            "shading": "Clean pure flat 2D anime base colors with minimal crisp 2-tone cel shading and glossy anime highlights (ZERO watercolor/pastel paper grain, ZERO realistic animal fur strands, ZERO semi-realistic 3D furry shading or sculpted chest volume)",
            "antiUglyGuardrails": [
                "NO children's picture-book / storybook illustration style, NO watercolor/crayon/colored-pencil texture, NO realistic fuzzy animal fur strands or stuffed-plush shading (even animal characters MUST be rendered as clean flat cel-shaded Japanese 2D anime chibi!)",
                "NO broad shoulders, NO wide/bulky/muscular/barrel-shaped torso, NO puffed or protruding chest/belly (especially for animals/koalas/bears — keep a dainty slim 2D mini-body clearly narrower than the head!)",
                "NO photorealistic skin pores, wrinkles, nasolabial folds, deep eyebags, greasy highlights, or uncanny realistic eyes/teeth",
                "NO stiff tall adult proportions, NO deadpan passport stare, NO muddy gray/black shadows",
                "NO text, watermarks, badges with garbled letters, extra limbs, or raw uploaded photo reuse",
            ],
        },
        "avatarStylization": {
            "aestheticReview": AVATAR_REVIEW_RULE,
            "mustInclude": [
                "Track A (Default & Recommended rigMode='unified_chibi'): MUST generate all 3 required expressions — default.png (neutral happy smile), happy.png (joyful/petted laughing eyes + rosy blush), and error.png (flustered/sweat-drop/dizzy error face) — each a 512x640 STRICTLY ARMLESS petite Japanese 2D Anime Chibi upper-body bust (clean crisp anime lineart, flat cel shading, big cute head + delicate neck + slender narrow rounded shoulders + slim flat-shaded 2D mini torso flush to bottom edge, torso width clearly narrower than head at 0.45~0.78x head width). Generate happy.png and error.png by editing/referencing the approved default.png so hair, outfit, scale, and framing stay 100% identical with ONLY facial expression changed!",
                "Accurate structured outfit metadata sampled from the generated bust: outfit.sleeveStyle ('jacket'|'hoodie'|'sweater'|'shirt'|'short_sleeve'|'fur'|'robot'|'plaid'), outfit.primaryColor, outfit.sleeveColor, outfit.cuffColor, outfit.handColor, outfit.handStyle ('human'|'paw'|'mitten'|'robot'), and outfit.outlineColor (matched to torso outline!)",
                "Clean pure transparent or uniform pure solid white (#FFFFFF) background",
                "Track B (Optional ONLY for huge capes/cloaks/winged blobs): rigMode='pose_sheet' with 4-6 baked-arm poses (poses.idle, working, thinking, happy, error, sleeping)",
            ],
            "mustExclude": [
                "ANY arms, sleeves hanging downward, crossed arms, elbows, hands, or held objects inside default.png / happy.png / error.png when rigMode='unified_chibi' (strict armless mannequin/bust cut prevents 4-arms bug!)",
                "Children's picture-book / storybook style, watercolor/crayon/pencil grain, realistic fuzzy fur strands, semi-realistic 3D shading, broad/wide shoulders (>= 0.88x head width), puffed/protruding chest, or barrel-chested furry torso",
                "Separate arm_left.png / arm_right.png raster cutouts (deprecated in v3; DeskMate's unified Soft-Chibi arm rig handles all 12 states & 13 physical gags seamlessly!)",
                "Generating ONLY a severed floating head without upper torso/outfit",
                "Uncanny realistic faces, stick-thin torso (< 0.36x head width), foreground desk/keyboard/chair/monitor, text, watermarks, or reusing the raw uploaded photo",
            ],
            "mandatorySteps": [
                "1. Call deskmate_get_pack_protocol to confirm deskmate.pack/v3 unified_chibi rules and rigArchetypes.",
                "2. Call built-in `view_image` on referenceAvatarPath so the reference image enters conversation context, extract structured appearance traits (hair, glasses/accessories, expression, outfit type & exact colors), and select rig.archetype ('chibi_human' | 'plush_animal' | 'compact_mascot') + outfit.sleeveStyle + outfit.handStyle.",
                "3. Use ChatGPT Desktop's built-in `imagegen` skill and built-in `image_gen` tool ONLY (NEVER call external image APIs or CLI fallback scripts) to generate ALL 3 REQUIRED pure Japanese 2D Anime Chibi 4:5 portrait STRICTLY ARMLESS mini upper-body busts with transparent background: first generate and approve `default` (explicitly specify: pure Japanese 2D anime chibi, clean crisp vector-like anime lineart, flat 2-tone cel shading, luminous anime eyes, big cute head, slender narrow shoulders clearly narrower than head at 0.45~0.78x head width, flat clean 2D torso without protruding chest, NO children's picture-book/watercolor/fuzzy-fur texture, no sleeves/arms/hands, waist flush at bottom), then generate `happy` (joyful laughing/sparkly eyes + rosy blush) and `error` (flustered sweat-drop/dizzy face) by referencing/editing the approved `default` image so hair, outfit, proportions, and framing remain 100% identical with ONLY the facial expression changed! Do NOT generate separate arm PNGs!",
                "4. MANDATORY VISUAL QA GATE: Call `view_image` on ALL 3 generated PNGs (`default`, `happy`, `error` under `$CODEX_HOME/generated_images/...`) to verify: (a) pure clean flat-shaded Japanese 2D anime chibi style and 100% outfit/hair/framing consistency across all 3 expressions (NO picture-book/watercolor/fuzzy-fur/semi-realistic shading); (b) ZERO arms/hands protruding from the torso sides; (c) head is clearly WIDER than the slender narrow-shouldered torso (~0.45~0.78x head width; 0.40~0.50x is also totally cute & fine for wide ears/fluffy hair — do NOT redraw just because torso is 45%~54%!) and flush to bottom; (d) exact hex colors for sleeveColor, cuffColor, handColor, outlineColor. Compute SHA-256 for EACH of the 3 PNGs and fill all 3 into `avatar.aestheticReview`. Regenerate any flawed expression once cleanly!",
                "5. Pass ALL 3 generated PNGs' local absolute paths in `avatar.expressions` (`{\"default\": \"...\", \"happy\": \"...\", \"error\": \"...\"}`) inside a valid deskmate.pack/v3 manifest (rigMode='unified_chibi', bodyMode='upper_body', armsBaked=false, rig.archetype, complete outfit colors/sleeveStyle/handStyle/outlineColor, aestheticReview for all 3 hashes, + 2 customAnimations) and call `deskmate_install_pack(manifest, activate=true)` (the Hub copies all 3 PNGs as default.png/happy.png/error.png into `~/.deskmate/packs/<id>/` and writes `pack.json` automatically). Check returned qaReport.warnings; if rejected or flagged, regenerate once cleanly!",
                "6. IN-PLACE REFINEMENT RULE: If the user asks to refine, adjust, change clothes/colors, or redraw any expression of this character in follow-up turns of the SAME conversation, ALWAYS reuse the EXACT SAME `manifest.id` (never create a new duplicate id like `-v2`) so DeskMate overwrites the existing pack in place with instant cache-busted reload! On partial single-expression tweaks (e.g. only redrawing `happy`), reusing the same `id` automatically preserves untouched expressions and their verified SHA-256 reviews.",
            ],
        },
        "sceneStylization": {
            "mustInclude": [
                "Cozy Japanese 2D anime cel-shaded room/environment backdrop (960x580, 16:10) with clean smooth #3A2B28 outlines inspired by reference image's layout, palette, lighting, and decor",
                "Hero architectural details (windows, skyline, shelves, lamps, plants) concentrated in the upper 72% (y: 0..420)",
                "Calm, uncluttered lower 28% (y > 420) behind where DeskMate's foreground desk sits",
            ],
            "mustExclude": [
                "ANY characters, people, pets, or silhouettes in the background",
                "ANY foreground computer desk, keyboard, mouse, swivel chair, or close-up monitor",
                "Text, watermarks, photorealistic photography, muddy harsh shadows, or directly reusing the raw uploaded photo",
            ],
            "mandatorySteps": [
                "1. Call built-in `view_image` on referenceScenePath so the reference enters conversation context, and extract structured spatial traits: theme, architectural layout, palette, lighting, and cozy props.",
                "2. Use ChatGPT Desktop's built-in `imagegen` skill and built-in `image_gen` tool ONLY (NEVER call external image APIs or CLI fallback scripts) to generate a 16:10 landscape Soft Chibi cartoon room background with explicit mustInclude/mustExclude constraints.",
                "3. Visual QA Gate: Call `view_image` on the generated PNG to verify cleanliness, warmth, and zero characters/foreground desks.",
                "4. Pass the generated PNG's local absolute path directly in `scene.background` inside a valid deskmate.pack/v3 manifest (kind='scene', NO avatar field) and call `deskmate_install_pack(manifest, activate=true)`.",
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


@lru_cache(maxsize=128)
def _review_image_data(path, mtime_ns, ctime_ns, size):
    return hashlib.sha256(path.read_bytes()).hexdigest(), _inspect_image_metrics(path)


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
        if raw[:6] in (b"GIF87a", b"GIF89a") and len(raw) >= 10:
            info["format"] = "gif"
            info["width"], info["height"] = struct.unpack("<HH", raw[6:10])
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
    if any(k in low for k in ("install.ps1", "install.sh", "configure_codex.py")):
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

    # 12. Clean toolSummary if provided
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

    # 5. Code / document writing & editing -> coding (apply_patch, write_file, edit_file, etc.)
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


def _rollout_user_prompt(obj):
    if not isinstance(obj, dict):
        return ""
    payload = obj.get("payload") or obj.get("message") or obj
    if not isinstance(payload, dict):
        return ""
    if obj.get("type") == "event_msg" and payload.get("type") == "user_message":
        return payload.get("message") or payload.get("text") or ("查看图片" if payload.get("images") or payload.get("local_images") else "")
    if (payload.get("role") or obj.get("type")) not in ("user", "human"):
        return ""
    content = payload.get("content")
    if isinstance(content, str):
        content = [{"type": "text", "text": content}]
    texts = []
    has_image = False
    for block in content or ():
        if not isinstance(block, dict):
            continue
        if block.get("type") in ("input_image", "image"):
            has_image = True
        if block.get("type") not in ("input_text", "text"):
            continue
        text = str(block.get("text") or block.get("input_text") or "").strip()
        if text and not text.startswith(("# AGENTS.md instructions for ", "<environment_context>", "<subagent_notification>", "<turn_aborted>")):
            texts.append(text)
    return "\n".join(texts) or ("查看图片" if has_image else "")


def _latest_rollout_prompt(path):
    """Index complete user records across turns, including prompts older than the tool-output tail."""
    with _ROLLOUT_PROMPTS_LOCK, path.open("rb") as stream:
        stat = os.fstat(stream.fileno())
        cached = _ROLLOUT_PROMPTS.get(path)
        offset, summary, submitted = 0, None, 0
        if cached and cached[0] == stat.st_ino and cached[1] <= stat.st_size:
            _, size, mtime, offset, summary, submitted = cached
            if size == stat.st_size:
                if mtime == stat.st_mtime_ns:
                    return summary, submitted
                offset, summary, submitted = 0, None, 0
        stream.seek(offset)
        for line in stream:
            if b'"user"' in line or b'"user_message"' in line or b'"human"' in line:
                try:
                    record = json.loads(line)
                    text = _rollout_user_prompt(record)
                    if text:
                        summary = summarize_user_intent(text)[0]
                        submitted = _parse_iso_utc_ts(record.get("timestamp")) or 0
                except (ValueError, UnicodeError):
                    pass
            if line.endswith(b"\n"):
                offset = stream.tell()
        _ROLLOUT_PROMPTS[path] = (stat.st_ino, stat.st_size, stat.st_mtime_ns, offset, summary, submitted)
        _ROLLOUT_PROMPTS.move_to_end(path)
        if len(_ROLLOUT_PROMPTS) > 32:
            _ROLLOUT_PROMPTS.popitem(last=False)
        return summary, submitted


def _apply_turn_summary(session, summary, submitted):
    """Keep slow polling results and step updates from replacing a newer submitted prompt."""
    if not summary or submitted < session.get("turnSummaryAt", 0):
        return False
    changed = session.get("turnSummary") != summary
    session.update(turnSummary=summary, turnSummaryAt=submitted)
    return changed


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
    #    if still pending well past its wait threshold, host is awaiting user Run/Allow confirmation!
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


def _extract_latest_reply_snippet(transcript_path_str, max_len=24):
    """Fast tail-read of a Codex rollout transcript to grab a clean one-line reply summary for Stop."""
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
            payload = obj.get("payload") if isinstance(obj.get("payload"), dict) else {}
            if obj.get("type") == "event_msg" and payload.get("type") in ("task_complete", "agent_message"):
                cand = payload.get("last_agent_message") or payload.get("message") or ""
                if cand:
                    return _clean_markdown_snippet(cand, max_len=max_len)
    except Exception:
        pass
    return ""


def _rollout_turn_ended(path):
    for line in reversed(_read_tail_lines(path)):
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if record.get("type") == "event_msg":
            event = (record.get("payload") or {}).get("type")
            if event in ("task_complete", "turn_complete", "turn_aborted"):
                return True
            if event in ("task_started", "turn_started", "user_message"):
                return False
    return False


def _archive_codex_thread(thread_id, home):
    """Use the host archive operation so its rollout and thread index move together."""
    import subprocess

    binary = _find_bundled_codex_binary()
    if not binary:
        raise RuntimeError("Codex CLI unavailable")
    with subprocess.Popen([binary, "app-server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, encoding="utf-8", env=dict(os.environ, CODEX_HOME=str(home)),
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proc:
        timer = threading.Timer(20, proc.kill)
        timer.start()
        try:
            def send(message):
                proc.stdin.write(json.dumps(message) + "\n")
                proc.stdin.flush()

            def request(i, method, params):
                send(dict(id=i, method=method, params=params))
                for line in proc.stdout:
                    msg = json.loads(line)
                    if msg.get("id") == i:
                        if "result" not in msg:
                            raise RuntimeError(f"{method}: {msg.get('error')}")
                        return
                raise RuntimeError(f"No reply to {method}")

            request(1, "initialize", {"clientInfo": {"name": "deskmate", "version": "1"}})
            send({"method": "initialized"})
            request(2, "thread/archive", {"threadId": thread_id})
        finally:
            timer.cancel()
            proc.kill()


@lru_cache(maxsize=256)
def _rollout_lineage(path):
    # session_meta can exceed the normal transcript preview, and session_id
    # can be shared across a whole agent tree. Only use explicit parent links.
    with Path(path).open("rb") as stream:
        record = json.loads(stream.readline())
    meta = record.get("payload") or {}
    if record.get("type") != "session_meta":
        return None, False
    source = meta.get("source")
    agent = source.get("subagent") if isinstance(source, dict) else None
    spawn = agent.get("thread_spawn") if isinstance(agent, dict) else None
    parent = meta.get("parent_thread_id") or (spawn.get("parent_thread_id") if isinstance(spawn, dict) else None)
    return parent, meta.get("thread_source") == "guardian_review" or agent == {"other": "guardian"}


def _codex_thread_parents():
    import sqlite3

    parents = {}
    for home in _get_codex_homes():
        path = home / "state_5.sqlite"
        if not path.is_file():
            continue
        try:
            with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.25)) as db:
                tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if "thread_spawn_edges" in tables:
                    parents.update(db.execute("SELECT child_thread_id, parent_thread_id FROM thread_spawn_edges"))
                cols = {row[1] for row in db.execute("PRAGMA table_info(threads)")}
                if "attached_thread_parent_id" in cols:
                    parents.update(db.execute("SELECT id, attached_thread_parent_id FROM threads WHERE attached_thread_parent_id IS NOT NULL"))
                if {"id", "rollout_path", "thread_source", "updated_at"} <= cols:
                    for sid, rollout in db.execute(
                        "SELECT id, rollout_path FROM threads WHERE thread_source IN ('subagent','guardian_review') AND updated_at >= ?",
                        (int(time.time()) - 86400,),
                    ):
                        if rollout and sid not in parents:
                            try:
                                parent, _ = _rollout_lineage(Path(rollout))
                            except (OSError, ValueError):
                                continue
                            if parent:
                                parents[sid] = parent
        except sqlite3.Error:
            continue
    return parents


def parse_codex_transcript(path: Path, source_tag: str = "codex"):
    """Parse real OpenAI Codex / ChatGPT Desktop (~/.codex/sessions) JSONL."""
    try:
        st = path.stat()
    except OSError:
        return None
    mtime = st.st_mtime
    # Edited submissions use rollout-<date>-<thread_uuid>_<rollout_uuid>.jsonl.
    m_uuid = _UUID_RE.search(path.stem.split("_", 1)[0])
    real_thread_id = m_uuid.group(0) if m_uuid else None
    sid = real_thread_id or f"{source_tag}-{path.stem[:16]}"
    title = None
    last_tool = None
    last_tool_args = {}
    last_assistant = None
    last_role = None

    cwd_hint = None
    detected_pack_id = None
    try:
        parent, internal_review = _rollout_lineage(path)
        if internal_review:
            return None
    except (ValueError, OSError):
        parent = None
    for ln in _read_head_lines(path, max_lines=30):
        try:
            obj = json.loads(ln)
        except Exception:
            continue
        outer_tp = str(obj.get("type") or "").lower()
        payload = obj.get("payload") if isinstance(obj.get("payload"), dict) else {}
        if outer_tp == "session_meta":
            # Skip ChatGPT Desktop's internal Guardian auto-review subagent rollouts
            if str(payload.get("thread_source") or "").lower() == "guardian_review":
                return None
            src_meta = payload.get("source")
            if isinstance(src_meta, dict) and src_meta.get("subagent") == {"other": "guardian"}:
                return None
            meta_id = str(payload.get("id") or obj.get("id") or "").strip()
            if meta_id and not real_thread_id:
                real_thread_id = meta_id
                sid = meta_id
            if payload.get("cwd") and not cwd_hint:
                try:
                    cwd_hint = Path(str(payload["cwd"])).name[:14]
                except Exception:
                    pass
        if not real_thread_id and isinstance(obj.get("sessionId"), str) and obj["sessionId"].strip():
            real_thread_id = obj["sessionId"].strip()
            sid = real_thread_id
        if outer_tp == "event_msg" and str(payload.get("type") or "").lower() == "user_message":
            raw_u = str(payload.get("message") or payload.get("text") or "")
            if not detected_pack_id:
                m_pk = re.search(r"packId\s*:\s*([a-zA-Z0-9_-]+)", raw_u)
                if m_pk:
                    detected_pack_id = m_pk.group(1)
            cand = _clean_markdown_snippet(raw_u, max_len=15)
            if cand:
                title = cand
                break
        # Codex response_item / Claude user message extraction
        if not isinstance(obj, dict):
            continue
        raw_msg = obj.get("message")
        msg = raw_msg if isinstance(raw_msg, dict) else (payload if payload else obj)
        role = msg.get("role") or obj.get("type")
        if role in ("user", "human"):
            content = msg.get("content")
            if isinstance(content, list):
                txt = " ".join(str(b.get("text") or b.get("input_text") or "") for b in content if isinstance(b, dict))
            else:
                txt = str(content or "")
            if not detected_pack_id:
                m_pk = re.search(r"packId\s*:\s*([a-zA-Z0-9_-]+)", txt)
                if m_pk:
                    detected_pack_id = m_pk.group(1)
            cand = _clean_markdown_snippet(txt, max_len=15)
            if cand:
                title = cand
                break

    pending_calls = {}
    approvals_reviewer = None
    waiting_approval_label = None
    was_aborted = False
    last_terminal_event = False
    last_work_at = 0
    turn_id = None
    call_seq = 0

    for ln in _read_tail_lines(path, max_bytes=65536):
        try:
            obj = json.loads(ln)
        except Exception:
            continue
        if not isinstance(obj, dict):
            continue
        payload = obj.get("payload") if isinstance(obj.get("payload"), dict) else obj
        msg = obj.get("message") if isinstance(obj.get("message"), dict) else payload
        outer_tp = str(obj.get("type") or "").lower()
        sub_tp = str(payload.get("type") or "").lower()
        tp = sub_tp or outer_tp
        role = str(msg.get("role") or "").lower()
        if tp in ("function_call", "custom_tool_call", "tool_use", "local_shell_call", "reasoning", "agent_reasoning") or msg.get("phase") == "commentary":
            last_work_at = _parse_iso_utc_ts(obj.get("timestamp")) or last_work_at

        if outer_tp == "turn_context":
            turn_id = payload.get("turn_id") or turn_id
            rev = str(payload.get("approvals_reviewer") or "").strip().lower()
            if rev:
                approvals_reviewer = rev
            continue

        if outer_tp == "event_msg":
            if sub_tp == "task_started":
                turn_id = payload.get("turn_id")
            if sub_tp in ("task_complete", "turn_complete", "turn_aborted") and turn_id and payload.get("turn_id") not in (None, turn_id):
                continue
            if sub_tp == "thread_settings_applied":
                ts_obj = payload.get("thread_settings") if isinstance(payload.get("thread_settings"), dict) else {}
                rev = str(ts_obj.get("approvals_reviewer") or "").strip().lower()
                if rev:
                    approvals_reviewer = rev
                continue
            if sub_tp in ("user_message", "task_started", "agent_reasoning"):
                if sub_tp in ("task_started", "user_message"):
                    last_terminal_event = False
                    pending_calls.clear()
                    last_tool = last_assistant = None
                last_role = "user"
                waiting_approval_label = None
                was_aborted = False
                continue
            if sub_tp in ("task_complete", "turn_aborted", "turn_complete"):
                last_terminal_event = True
                pending_calls.clear()
                waiting_approval_label = None
                was_aborted = (sub_tp == "turn_aborted")
                cand = _clean_markdown_snippet(payload.get("last_agent_message") or payload.get("message") or "", max_len=24)
                if cand:
                    last_assistant = cand
                last_role = "assistant"
                continue
            if sub_tp == "agent_message":
                cand = _clean_markdown_snippet(payload.get("message") or payload.get("text") or "", max_len=24)
                if cand:
                    last_assistant = cand
                last_role = "user" if payload.get("phase") == "commentary" else "assistant"
                waiting_approval_label = None
                continue
            if sub_tp == "item_completed":
                it = payload.get("item") if isinstance(payload.get("item"), dict) else {}
                it_tp = str(it.get("type") or "").lower()
                if it_tp == "agentmessage":
                    blks = it.get("content") if isinstance(it.get("content"), list) else []
                    txts = [str(b.get("text") or "") for b in blks if isinstance(b, dict) and b.get("text")]
                    if txts:
                        last_assistant = _clean_markdown_snippet(" ".join(txts), max_len=24)
                    if str(it.get("phase") or "").lower() == "final_answer":
                        last_role = "assistant"
                    waiting_approval_label = None
                elif it_tp in ("commandexecution", "filechange", "mcptoolcall"):
                    waiting_approval_label = None
                continue
            if any(k in sub_tp for k in ("approval", "permission", "elicitation", "request_user_input")):
                if any(k in sub_tp for k in ("resolved", "response", "completed", "decision", "answered")):
                    waiting_approval_label = None
                else:
                    if "patch" in sub_tp or "file" in sub_tp:
                        waiting_approval_label = "申请修改文件"
                    elif "user_input" in sub_tp or "elicitation" in sub_tp:
                        waiting_approval_label = "有问题等你确认"
                    else:
                        waiting_approval_label = "申请执行命令"
                    last_role = "waiting"
                continue

        if tp in ("function_call_output", "custom_tool_call_output", "local_shell_call_output", "tool_result"):
            cid = str(payload.get("call_id") or payload.get("tool_use_id") or obj.get("call_id") or "")
            if cid and cid in pending_calls:
                pending_calls.pop(cid, None)
            elif pending_calls:
                pending_calls.pop(next(iter(pending_calls)), None)
            waiting_approval_label = None
            if not pending_calls:
                last_role = "user"
            continue

        if tp in ("function_call", "custom_tool_call", "tool_use", "local_shell_call"):
            last_tool = payload.get("name") or obj.get("name") or ("shell" if tp == "local_shell_call" else None)
            raw_input = payload.get("arguments") or payload.get("input") or payload.get("action") or {}
            raw_str = raw_input if isinstance(raw_input, str) else json.dumps(raw_input, ensure_ascii=False)
            raw_a = raw_input
            if isinstance(raw_a, str):
                try:
                    raw_a = json.loads(raw_a)
                except Exception:
                    raw_a = {"command": raw_a}
            last_tool_args = raw_a if isinstance(raw_a, dict) else {}
            call_seq += 1
            cid = str(payload.get("call_id") or payload.get("id") or f"call_{call_seq}")
            pending_calls[cid] = {
                "name": str(last_tool or ""),
                "args": last_tool_args,
                "raw": raw_str,
            }
            last_role = "tool"
        elif role == "assistant":
            content = msg.get("content")
            if isinstance(content, list):
                found_tool = False
                texts = []
                for blk in content:
                    if not isinstance(blk, dict):
                        continue
                    if blk.get("type") in ("tool_use", "function_call"):
                        last_tool = blk.get("name")
                        last_tool_args = blk.get("input") if isinstance(blk.get("input"), dict) else {}
                        call_seq += 1
                        cid = str(blk.get("id") or blk.get("call_id") or f"call_{call_seq}")
                        pending_calls[cid] = {
                            "name": str(last_tool or ""),
                            "args": last_tool_args,
                            "raw": json.dumps(last_tool_args, ensure_ascii=False),
                        }
                        last_role = "tool"
                        found_tool = True
                    elif blk.get("text") or blk.get("output_text"):
                        texts.append(str(blk.get("text") or blk.get("output_text") or ""))
                if not found_tool and texts:
                    last_assistant = _clean_markdown_snippet(" ".join(texts), max_len=24)
                    last_role = "user" if msg.get("phase") == "commentary" else "assistant"
            elif isinstance(content, str) and content.strip():
                last_assistant = _clean_markdown_snippet(content, max_len=24)
                last_role = "user" if msg.get("phase") == "commentary" else "assistant"
        elif role == "user" and _rollout_user_prompt(obj):
            last_terminal_event = False
            was_aborted = False
            pending_calls.clear()
            last_tool = last_assistant = None
            last_role = "user"
            waiting_approval_label = None

    turn_summary, submitted = _latest_rollout_prompt(path)
    title = turn_summary or title or cwd_hint or f"{source_tag.upper()} {path.stem[:6]}"

    age = time.time() - mtime
    pending_approval_label = waiting_approval_label
    if not pending_approval_label and pending_calls:
        for pc in pending_calls.values():
            pname = str(pc.get("name") or "").lower()
            pargs = pc.get("args") if isinstance(pc.get("args"), dict) else {}
            praw = str(pc.get("raw") or "")
            if pname in ("request_user_input", "ask_question", "ask_user_question"):
                pending_approval_label = "有问题等你确认"
                break
            sb_perm = str(pargs.get("sandbox_permissions") or "").strip().lower()
            if sb_perm == "require_escalated" or _is_truthy_val(pargs.get("with_escalated_permissions")):
                # When reviewer is user -> immediate waiting; under auto_review -> wait 3.0s in case Guardian auto-approves
                if approvals_reviewer != "auto_review" or age >= 3.0:
                    pending_approval_label = "申请提权执行命令"
                    break

    if pending_approval_label and age < 600:
        state = "waiting"
        status = "running"
        brief = f"🔔 {pending_approval_label} · 待批准"
        message_text = f"【{title}】老大~ {pending_approval_label}，等你点批准哦！"
    elif (pending_calls or last_role == "tool") and last_tool and age < 150:
        state, brief, message_text = classify_tool_call_rich(last_tool, args=last_tool_args)
        status = "running"
    elif last_role == "user" and age < 150:
        state, brief, status = "thinking", f"💡 思考: {title}", "running"
        message_text = f"正在思考：{title}~"
    elif was_aborted:
        state = "idle"
        status = "completed"
        brief = "⛔ 已停止"
        message_text = "本轮任务已停止~"
    else:
        state = "success"
        status = "completed"
        brief = f"✅ {last_assistant}" if last_assistant else "✅ 本轮已完成"
        message_text = f"搞定啦！{last_assistant}" if last_assistant else "本轮任务已完成~"

    out_item = {
        "id": sid,
        "hostSessionId": real_thread_id or sid,
        "hostPlatform": "codex",
        "title": title,
        "state": state,
        "brief": brief[:42],
        "message": message_text[:80],
        "status": status,
        "progress": 100 if status == "completed" else 0,
        "source": f"{source_tag}-log",
        "updatedAt": mtime,
        "_mtime": mtime,
        "_aborted": bool(was_aborted),
        "_lastWorkAt": last_work_at,
        "_terminalTurn": last_role == "assistant" and last_terminal_event,
        "turnId": turn_id,
    }
    if detected_pack_id:
        out_item["packId"] = detected_pack_id
    _apply_turn_summary(out_item, turn_summary, submitted)
    if parent:
        out_item["parentSessionId"] = parent
    return out_item


def _get_codex_log_dirs():
    """Return all candidate ChatGPT Desktop / Codex desktop log directories across Windows, Linux, and macOS."""
    dirs = []
    if os.environ.get("DESKMATE_CODEX_LOG_DIR"):
        dirs.append(Path(os.environ["DESKMATE_CODEX_LOG_DIR"]).expanduser())
    cached = _load_discovered_paths(refresh=False)
    for ld in ((cached.get("codex") or {}).get("logDirs") or []):
        dirs.append(Path(ld).expanduser())
    home = Path.home()
    if sys.platform == "win32":
        local_app = Path(os.environ.get("LOCALAPPDATA") or (home / "AppData" / "Local"))
        roaming_app = Path(os.environ.get("APPDATA") or (home / "AppData" / "Roaming"))
        pkg_root = local_app / "Packages"
        if pkg_root.is_dir():
            try:
                for p in pkg_root.glob("OpenAI*"):
                    for sub in (
                        p / "LocalCache" / "Local" / "Codex" / "Logs",
                        p / "LocalCache" / "Local" / "codex" / "Logs",
                        p / "LocalCache" / "Roaming" / "Codex" / "logs",
                    ):
                        if sub.is_dir():
                            dirs.append(sub)
            except Exception:
                pass
        dirs.extend([
            local_app / "Codex" / "Logs",
            roaming_app / "Codex" / "logs",
            roaming_app / "ChatGPT" / "logs",
        ])
    elif sys.platform == "darwin":
        dirs.extend([
            home / "Library" / "Logs" / "Codex",
            home / "Library" / "Logs" / "ChatGPT",
        ])
    else:
        dirs.extend([
            home / ".config" / "Codex" / "logs",
            home / ".local" / "share" / "Codex" / "logs",
            home / ".config" / "ChatGPT" / "logs",
        ])
    out = []
    seen = set()
    for d in dirs:
        try:
            key = str(d.resolve()).lower() if sys.platform == "win32" else str(d.resolve())
        except Exception:
            key = str(d)
        if key not in seen and d.is_dir():
            seen.add(key)
            out.append(d)
    return out


def _parse_iso_utc_ts(iso_str):
    try:
        s = str(iso_str or "").strip()
        if not s:
            return None
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        return datetime.datetime.fromisoformat(s).timestamp()
    except Exception:
        return None


def _decode_jwt_iat(token_str):
    try:
        parts = str(token_str or "").split(".")
        if len(parts) < 2:
            return None
        b64 = parts[1] + "=" * ((4 - len(parts[1]) % 4) % 4)
        payload = json.loads(base64.urlsafe_b64decode(b64).decode("utf-8", errors="ignore"))
        iat = payload.get("iat")
        if iat:
            return float(iat)
    except Exception:
        pass
    return None


_HOST_WATCHER_MOD = None
_HOST_PRESENCE_CACHE = {"ts": 0.0, "data": None}
_CODEX_LOG_PID_RE = re.compile(r"codex-desktop-[0-9a-fA-F-]+-(\d+)-")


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
        candidates.append(Path.home() / ".deskmate" / "runtime" / "bin" / "host_watcher.py")
        script = next((p for p in candidates if p.is_file()), None)
        if script:
            spec = importlib.util.spec_from_file_location("deskmate_codex_host_watcher_srv", str(script))
            if spec and spec.loader:
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                _HOST_WATCHER_MOD = mod
                return mod
    except Exception:
        pass
    return None


def _get_live_host_presence(ttl=1.2):
    """Fast zero-subprocess snapshot of whether ChatGPT Desktop / Codex is currently running."""
    if os.environ.get("DESKMATE_SKIP_HOST_LIVENESS") == "1":
        return {"enforced": False, "codexPids": None, "codexAlive": True}
    now = time.time()
    cached = _HOST_PRESENCE_CACHE.get("data")
    if cached is not None and (now - _HOST_PRESENCE_CACHE.get("ts", 0.0) < ttl):
        return cached
    hw = _load_host_watcher_helper()
    if not hw or not hasattr(hw, "list_host_pids") or not getattr(hw, "IS_SUPPORTED_PLATFORM", True):
        return {"enforced": False, "codexPids": None, "codexAlive": True}
    try:
        pids = hw.list_host_pids()
        codex_pids = set(pids.get("codex") or set())
        data = {
            "enforced": True,
            "codexPids": codex_pids,
            "codexAlive": bool(codex_pids),
        }
        _HOST_PRESENCE_CACHE["ts"] = now
        _HOST_PRESENCE_CACHE["data"] = data
        return data
    except Exception:
        return {"enforced": False, "codexPids": None, "codexAlive": True}


def _is_ephemeral_prompt_text(text):
    s = str(text or "")
    return (
        "【DeskMate 标准化图生卡通任务】" in s
        or "[DeskMate 自动共创任务]" in s
        or "【DeskBuddy 标准化图生卡通任务】" in s
        or "[DeskBuddy 自动共创任务]" in s
        or (("deskmate.pack/v3" in s or "deskbuddy.pack/v3" in s) and ("default.png" in s or "scene.png" in s))
    )


def discover_chatgpt_desktop_sessions(max_age_sec=1800, limit=5, min_ts=None, live_codex_pids=None):
    """
    Discover STRICTLY LIVE ChatGPT Desktop (OpenAI.Codex) sessions across BOTH modes:
      A. ChatGPT Chat Mode (`home-composer-mode = chat`): tracked live via the CURRENTLY RUNNING
         `codex-desktop-*.log` (ignoring exited previous instances and ignoring read-only history
         navigation `ownerRoutePath=/c/<old_uuid>`) + fresh active `chatgpt-conversation-resume-tokens-v1`.
      B. Local Codex Agent Threads: tracked live via `~/.codex/state_5.sqlite` + `thread_history_1.sqlite`,
         strictly excluding historical completed threads that finished before `min_ts`.
    """
    import sqlite3

    # If caller explicitly checked running host PIDs and ChatGPT Desktop is NOT running -> 0 sessions!
    if live_codex_pids is not None and len(live_codex_pids) == 0:
        return []

    now = time.time()
    sessions_map = {}  # id -> dict

    codex_homes = _get_codex_homes()
    local_to_server_cid = {}
    known_titles = {}
    prompt_history = {}

    # 1. Read ~/.codex/.codex-global-state.sqlite (prompt titles, bindings, and STRICTLY fresh resume tokens)
    for chome in codex_homes:
        gdb = chome / ".codex-global-state.sqlite"
        if not gdb.is_file():
            continue
        try:
            conn = sqlite3.connect(f"{gdb.resolve().as_uri()}?mode=ro", uri=True, timeout=0.25)
        except Exception:
            try:
                conn = sqlite3.connect(str(gdb), timeout=0.25)
                conn.execute("PRAGMA query_only = ON")
            except Exception:
                continue
        try:
            cur = conn.cursor()
            rows = cur.execute(
                "SELECT key, value FROM settings WHERE "
                "key IN ('prompt-history', 'client-thread-bindings-v1', 'chatgpt-conversation-resume-tokens-v1', 'chatgpt-sidebar-state-v2', 'chatgpt-sidebar-state-v1')"
            ).fetchall()
            for key, raw_val in rows:
                if not raw_val:
                    continue
                try:
                    val = json.loads(raw_val)
                except Exception:
                    continue
                if key == "client-thread-bindings-v1" and isinstance(val, dict):
                    for k, v in val.items():
                        if isinstance(k, str) and isinstance(v, str) and v:
                            local_to_server_cid[k] = v
                elif key == "prompt-history" and isinstance(val, dict):
                    for bucket, entries in val.items():
                        if bucket not in ("chatgpt-global", "global") and isinstance(entries, list):
                            prompt_history[bucket] = entries
                elif key in ("chatgpt-sidebar-state-v2", "chatgpt-sidebar-state-v1") and isinstance(val, dict):
                    for acct_val in val.values():
                        if not isinstance(acct_val, dict):
                            continue
                        for p in (acct_val.get("pinnedConversations") or []):
                            conv = (p.get("conversation") or {}) if isinstance(p, dict) else {}
                            cid = str(conv.get("id") or "").strip()
                            ttl = str(conv.get("title") or "").strip()
                            if cid and ttl:
                                known_titles[cid] = ttl
                elif key == "chatgpt-conversation-resume-tokens-v1" and isinstance(val, dict):
                    for rk, rv in val.items():
                        if not isinstance(rv, dict):
                            continue
                        cid = None
                        try:
                            rk_arr = json.loads(rk)
                            if isinstance(rk_arr, list) and len(rk_arr) >= 2:
                                cid = str(rk_arr[1]).strip()
                        except Exception:
                            m_id = _UUID_RE.search(str(rk))
                            if m_id:
                                cid = m_id.group(0)
                        if not cid:
                            continue
                        ts = _decode_jwt_iat(rv.get("token"))
                        if not ts and rv.get("expiresAtMs"):
                            ts = float(rv["expiresAtMs"]) / 1000.0 - 14400.0
                        if not ts:
                            ts = gdb.stat().st_mtime
                        age = max(0.0, now - ts)
                        # Resume tokens persist for 4 hours in SQLite!
                        # ONLY treat as live if freshly created (<= 55s) OR created AFTER DeskMate boot (min_ts).
                        if age > max_age_sec:
                            continue
                        if min_ts is not None:
                            if ts < (min_ts - 1.0) and age > 55.0:
                                continue
                        elif age > 55.0:
                            continue
                        is_running = age <= 55.0
                        sid = f"chatgpt:{cid}"
                        prev = sessions_map.get(sid)
                        if not prev or ts >= prev["_mtime"]:
                            sessions_map[sid] = {
                                "id": sid,
                                "hostSessionId": cid,
                                "hostPlatform": "codex",
                                "title": known_titles.get(cid) or "ChatGPT 对话",
                                "state": "thinking" if is_running else "success",
                                "brief": "💬 ChatGPT 思考回复中..." if is_running else "✅ ChatGPT 对话已完成",
                                "message": "ChatGPT 正在生成回复..." if is_running else "ChatGPT 本轮回复已完成",
                                "status": "running" if is_running else "completed",
                                "progress": 52 if is_running else 100,
                                "updatedAt": ts,
                                "_mtime": ts,
                                "_confirmedLive": bool(is_running),
                                "source": "chatgpt-desktop",
                            }
        except Exception:
            pass
        finally:
            try:
                conn.close()
            except Exception:
                pass

    # 2. Tail ONLY the currently LIVE ChatGPT Desktop log(s) for active turn start/completion & archive/delete events
    #    (Never read exited previous instance logs, and NEVER treat bare read-only `ownerRoutePath=/c/<old>` as active!)
    local_route_re = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z)\b.*ownerRoutePath=/c/(local-chatgpt(?:%3A|:)[0-9a-fA-F-]+)")
    refetch_start_re = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z)\b.*chatgpt_conversation_refetch_started\b.*conversationId=([0-9a-fA-F-]+)")
    refetch_done_re = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z)\b.*chatgpt_conversation_refetch_completed\b.*asyncStatus=(\S+).*conversationId=([0-9a-fA-F-]+)")
    local_sess_re = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z)\b.*sessionId=(local-chatgpt:[0-9a-fA-F-]+)")
    archive_log_re = re.compile(
        r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z)\b.*(?:Archive requested|Delete requested|method=thread/(?:archive|delete)|conversation_(?:archived|deleted)).*(?:conversationId|threadId)=([0-9a-zA-Z:_-]+)"
    )

    log_events = {}  # cid -> {"ts": float, "status": str, "state": str, "brief": str, "confirmed": bool}
    archived_log_ts = {}  # cid -> latest archive/delete timestamp
    for ldir in _get_codex_log_dirs():
        try:
            recent_logs = []
            for lf in ldir.rglob("codex-desktop-*.log"):
                try:
                    st = lf.stat()
                    if st.st_size <= 0 or (now - st.st_mtime > max_age_sec):
                        continue
                    # If live ChatGPT PIDs are known, skip logs belonging to dead/previous ChatGPT instances!
                    if live_codex_pids:
                        m_pid = _CODEX_LOG_PID_RE.search(lf.name)
                        if m_pid and int(m_pid.group(1)) not in live_codex_pids:
                            continue
                    recent_logs.append((st.st_mtime, lf))
                except Exception:
                    continue
            recent_logs.sort(key=lambda x: x[0], reverse=True)
            for _, lf in recent_logs[:3]:
                try:
                    fsize = lf.stat().st_size
                    with lf.open("rb") as fp:
                        if fsize > 160 * 1024:
                            fp.seek(fsize - 160 * 1024)
                        tail_txt = fp.read().decode("utf-8", errors="ignore")
                except Exception:
                    continue
                # Skip any log file whose ChatGPT Desktop instance has already exited!
                last_chunk = tail_txt[-2048:]
                if ("IAB_LIFECYCLE removed browser session window" in last_chunk) or ("App server utility exited" in last_chunk):
                    continue
                for line in tail_txt.splitlines():
                    if (
                        "Archive requested" in line
                        or "Delete requested" in line
                        or "method=thread/archive" in line
                        or "method=thread/delete" in line
                        or "conversation_archived" in line
                        or "conversation_deleted" in line
                    ):
                        m_ar = archive_log_re.match(line)
                        if m_ar:
                            ts_ar = _parse_iso_utc_ts(m_ar.group(1))
                            cid_ar = m_ar.group(2).strip()
                            if ts_ar and cid_ar:
                                cid_ar = local_to_server_cid.get(cid_ar, cid_ar)
                                if ts_ar > archived_log_ts.get(cid_ar, 0.0):
                                    archived_log_ts[cid_ar] = ts_ar
                        continue
                    if (
                        "local-chatgpt" not in line
                        and "chatgpt_conversation_refetch_" not in line
                    ):
                        continue
                    m = refetch_done_re.match(line)
                    if m:
                        if "reason=" in line and not any(r in line for r in ("reason=explicit_update", "reason=stream", "reason=turn")):
                            continue
                        ts = _parse_iso_utc_ts(m.group(1))
                        async_st = m.group(2).lower()
                        cid = m.group(3)
                        if ts and (now - ts <= max_age_sec):
                            if min_ts is not None and ts < (min_ts - 1.0) and cid not in log_events:
                                continue
                            still_running = async_st not in ("null", "none", "completed", "done", "finished")
                            prev = log_events.get(cid)
                            if not prev or ts >= prev["ts"]:
                                log_events[cid] = {
                                    "ts": ts,
                                    "status": "running" if still_running else "completed",
                                    "state": "thinking" if still_running else "success",
                                    "brief": "💬 ChatGPT 正在生成..." if still_running else "✅ ChatGPT 回复完成",
                                    "confirmed": bool(still_running),
                                }
                        continue
                    m = refetch_start_re.match(line)
                    if m:
                        if "reason=" in line and not any(r in line for r in ("reason=explicit_update", "reason=stream", "reason=turn")):
                            continue
                        ts = _parse_iso_utc_ts(m.group(1))
                        cid = m.group(2)
                        if ts and (now - ts <= max_age_sec):
                            is_live = (now - ts) <= 60.0
                            if min_ts is not None and ts < (min_ts - 1.0) and not is_live:
                                continue
                            prev = log_events.get(cid)
                            if not prev or ts >= prev["ts"]:
                                log_events[cid] = {
                                    "ts": ts,
                                    "status": "running" if is_live else "completed",
                                    "state": "thinking" if is_live else "success",
                                    "brief": "💬 ChatGPT 思考回复中..." if is_live else "✅ ChatGPT 回复完成",
                                    "confirmed": bool(is_live),
                                }
                        continue
                    m = local_route_re.match(line) or local_sess_re.match(line)
                    if m:
                        ts = _parse_iso_utc_ts(m.group(1))
                        raw_cid = m.group(2).replace("%3A", ":").replace("%3a", ":")
                        cid = local_to_server_cid.get(raw_cid, raw_cid)
                        if ts and (now - ts <= max_age_sec):
                            is_live = (now - ts) <= 45.0
                            if min_ts is not None and ts < (min_ts - 1.0) and not is_live:
                                continue
                            prev = log_events.get(cid)
                            if not prev or ts > prev["ts"]:
                                log_events[cid] = {
                                    "ts": ts,
                                    "status": "running" if is_live else "completed",
                                    "state": "thinking" if is_live else "success",
                                    "brief": "💬 ChatGPT 新会话已开启" if is_live else "✅ ChatGPT 对话已完成",
                                    "confirmed": bool(is_live),
                                }
        except Exception:
            pass

    for cid, ev in log_events.items():
        if cid.startswith("local-chatgpt:") and cid in local_to_server_cid:
            continue
        ar_ts = archived_log_ts.get(cid, 0.0)
        if ar_ts and ev["ts"] <= ar_ts + 2.0:
            sessions_map.pop(f"chatgpt:{cid}", None)
            continue
        sid = f"chatgpt:{cid}"
        prev = sessions_map.get(sid)
        ts = ev["ts"]
        if not prev or ts >= prev["_mtime"]:
            sessions_map[sid] = {
                "id": sid,
                "hostSessionId": cid,
                "hostPlatform": "codex",
                "title": known_titles.get(cid) or "ChatGPT 对话",
                "state": ev["state"],
                "brief": ev["brief"],
                "message": ev["brief"],
                "status": ev["status"],
                "progress": 58 if ev["status"] == "running" else 100,
                "updatedAt": ts,
                "_mtime": ts,
                "_confirmedLive": bool(ev.get("confirmed")),
                "source": "chatgpt-desktop",
            }

    # Also drop any resume-token session whose conversationId was just archived/deleted in desktop logs
    for cid_ar, ar_ts in archived_log_ts.items():
        s_key = f"chatgpt:{cid_ar}"
        s_val = sessions_map.get(s_key)
        if s_val and float(s_val.get("_mtime") or 0.0) <= ar_ts + 2.0:
            sessions_map.pop(s_key, None)

    # 3. Also inspect ~/.codex/state_5.sqlite + thread_history_1.sqlite for STRICTLY LIVE local Codex threads
    for chome in codex_homes:
        sdb = chome / "state_5.sqlite"
        if not sdb.is_file():
            continue
        turn_status_map = {}
        hdb = chome / "thread_history_1.sqlite"
        if hdb.is_file():
            try:
                try:
                    hconn = sqlite3.connect(f"{hdb.resolve().as_uri()}?mode=ro", uri=True, timeout=0.25)
                except Exception:
                    hconn = sqlite3.connect(str(hdb), timeout=0.25)
                    hconn.execute("PRAGMA query_only = ON")
                try:
                    for tid, st_val, started_at, completed_at, turn_id in hconn.execute(
                        "SELECT thread_id, status, started_at, completed_at, turn_id FROM thread_turns ORDER BY started_at DESC, rollout_ordinal DESC LIMIT 80"
                    ).fetchall():
                        if tid and tid not in turn_status_map:
                            turn_status_map[str(tid)] = (str(st_val or "").lower(), started_at, completed_at, turn_id)
                finally:
                    hconn.close()
            except Exception:
                pass
        try:
            try:
                sconn = sqlite3.connect(f"{sdb.resolve().as_uri()}?mode=ro", uri=True, timeout=0.25)
            except Exception:
                sconn = sqlite3.connect(str(sdb), timeout=0.25)
                sconn.execute("PRAGMA query_only = ON")
            try:
                cutoff = int(now - max_age_sec)
                columns = {col[1] for col in sconn.execute("PRAGMA table_info(threads)")}
                path_column = "rollout_path" if "rollout_path" in columns else "NULL"
                visible = "AND COALESCE(thread_source,'') != 'guardian_review'" if "thread_source" in columns else ""
                rows = sconn.execute(
                    f"SELECT id, title, updated_at, archived, {path_column} FROM threads WHERE archived = 0 {visible} AND updated_at >= ? ORDER BY updated_at DESC LIMIT ?",
                    (cutoff, max(limit, 8)),
                ).fetchall()
                for tid, raw_title, updated_at, _arch, rollout_path in rows:
                    tid_s = str(tid or "").strip()
                    if not tid_s:
                        continue
                    raw_t = str(raw_title or "")
                    if "## My request:" in raw_t:
                        raw_t = raw_t.split("## My request:", 1)[1]
                    elif "## User request:" in raw_t:
                        raw_t = raw_t.split("## User request:", 1)[1]
                    elif raw_t.lstrip().startswith("## "):
                        non_hdr = [ln.strip() for ln in raw_t.splitlines() if ln.strip() and not ln.strip().startswith("#")]
                        if non_hdr:
                            raw_t = non_hdr[-1]
                    title_clean = re.sub(r"\s+", " ", raw_t).strip()
                    if _is_ephemeral_prompt_text(title_clean):
                        continue
                    if title_clean.lower() == "guardian review":
                        continue
                    ts = float(updated_at or now)
                    # An edited branch may be indexed under its rollout UUID in thread_history.
                    suffix = Path(rollout_path or "").stem.rpartition("_")[2]
                    t_info = turn_status_map.get(suffix) if _UUID_RE.fullmatch(suffix) else None
                    t_info = t_info or turn_status_map.get(tid_s)
                    is_running = False
                    is_waiting_turn = False
                    confirmed_running = False
                    if t_info:
                        st_l, _sa, ca, _turn = t_info
                        if any(k in st_l for k in ("waiting", "approval", "permission", "requires_action", "awaiting")):
                            is_running = True
                            is_waiting_turn = True
                            confirmed_running = True
                        elif st_l in ("running", "in_progress", "inprogress", "pending", "queued") or (ca is None and now - ts <= 90.0):
                            is_running = True
                            confirmed_running = True
                    elif now - ts <= 35.0:
                        is_running = True
                    # Never emit historical completed Codex threads that finished before DeskMate started!
                    if not is_running:
                        if min_ts is None or ts < (min_ts - 1.0):
                            continue
                    # Use canonical raw thread UUID so hooks, rollout JSONL & SQLite share ONE single bubble!
                    sid = tid_s
                    if sid not in sessions_map or ts >= sessions_map[sid]["_mtime"]:
                        short_t = (title_clean[:16] if title_clean else f"Codex {tid_s[:6]}")
                        sessions_map[sid] = {
                            "id": sid,
                            "hostSessionId": tid_s,
                            "hostPlatform": "codex",
                            "title": short_t,
                            "state": "waiting" if is_waiting_turn else ("coding" if is_running else "success"),
                            "brief": "🔔 待你批准 · 点我跳转" if is_waiting_turn else ("⚙️ Codex 任务执行中..." if is_running else "✅ Codex 会话已完成"),
                            "message": f"【{short_t}】老大~ 需要你点一下批准哦！" if is_waiting_turn else (title_clean[:38] or "Codex 桌面任务"),
                            "status": "running" if is_running else "completed",
                            "progress": 60 if is_running else 100,
                            "updatedAt": ts,
                            "_mtime": ts,
                            "_confirmedLive": bool(confirmed_running),
                            "_turnStartedAt": float(t_info[1] or 0) if t_info else 0,
                            "turnId": t_info[3] if t_info else None,
                            "_rolloutPath": rollout_path,
                            "source": "codex",
                        }
            finally:
                sconn.close()
        except Exception:
            pass

    # The desktop stores prompt history per composer. Bind by conversation ID;
    # recency in a global history cannot identify the authoring conversation.
    for local, server_id in local_to_server_cid.items():
        if local in prompt_history:
            prompt_history.setdefault(server_id, prompt_history[local])
    for item in sessions_map.values():
        entries = prompt_history.get(item["hostSessionId"]) or prompt_history.get(item["id"]) or []
        for entry in reversed(entries):
            if isinstance(entry, dict) and entry.get("markdown"):
                _apply_turn_summary(item, summarize_user_intent(entry["markdown"])[0], 0)
                break
    items = sorted(sessions_map.values(), key=lambda x: x["_mtime"], reverse=True)
    return items[:limit]


def _detect_archived_or_deleted_codex_sessions(tracked_entries, live_real_ids, live_codex_pids=None):
    """
    Fast, zero-delay check for whether any session currently shown as a DeskMate bubble
    has been manually archived or deleted inside ChatGPT Desktop.
    Checks 3 authoritative sources in parallel (read-only):
      1. ~/.codex/state_5.sqlite (`threads.archived != 0` or deleted row)
      2. ~/.codex/archived_sessions/ (rollout moved out of sessions/)
      3. Live `codex-desktop-*.log` tail (`Archive requested`, `method=thread/archive`, `Delete requested`, `method=thread/delete`)
    Returns set of `sid`s to immediately remove from DeskMate.
    """
    if not tracked_entries:
        return set()
    import sqlite3

    now = time.time()
    removed_sids = set()
    # Map host_sid -> list of tracked (sid, source, updated_at)
    by_host = {}
    uuid_hosts = set()
    for sid, host_sid, src, upd_ts in tracked_entries:
        h = str(host_sid or sid or "").strip()
        if not h or h == "default":
            continue
        by_host.setdefault(h, []).append((sid, src, float(upd_ts or 0.0)))
        if _UUID_RE.fullmatch(h):
            uuid_hosts.add(h)

    if not by_host:
        return set()

    codex_homes = _get_codex_homes()

    # 1. Check ~/.codex/state_5.sqlite for archived = 1 (or deleted Codex thread rows)
    if uuid_hosts:
        found_in_db = set()
        archived_in_db = set()
        db_checked = False
        placeholders = ",".join("?" for _ in uuid_hosts)
        uuid_list = list(uuid_hosts)
        for chome in codex_homes:
            sdb = chome / "state_5.sqlite"
            if not sdb.is_file():
                continue
            conn = None
            try:
                try:
                    conn = sqlite3.connect(f"{sdb.resolve().as_uri()}?mode=ro", uri=True, timeout=0.25)
                except Exception:
                    conn = sqlite3.connect(str(sdb), timeout=0.25)
                    conn.execute("PRAGMA query_only = ON")
                db_checked = True
                rows = conn.execute(
                    f"SELECT id, archived FROM threads WHERE id IN ({placeholders})",
                    uuid_list,
                ).fetchall()
                for tid, arch_flag in rows:
                    tid_s = str(tid or "").strip()
                    if tid_s:
                        found_in_db.add(tid_s)
                        if arch_flag and int(arch_flag) != 0:
                            archived_in_db.add(tid_s)
            except Exception:
                pass
            finally:
                if conn is not None:
                    try:
                        conn.close()
                    except Exception:
                        pass

        for h_id in archived_in_db:
            for sid, _src, _u in by_host.get(h_id, []):
                removed_sids.add(sid)
        # If a previously discovered codex/codex-log thread vanished from BOTH state_5.sqlite AND sessions/ -> deleted!
        if db_checked:
            for h_id in uuid_hosts - found_in_db:
                for sid, src, upd_ts in by_host.get(h_id, []):
                    if src in ("codex", "codex-log") and sid not in live_real_ids and (now - upd_ts) >= 3.0:
                        removed_sids.add(sid)

    # 2. Check ~/.codex/archived_sessions/ filenames (single fast listdir per home!)
    remaining_hosts = [h for h, items in by_host.items() if any(s not in removed_sids for s, _, _ in items)]
    if remaining_hosts:
        for chome in codex_homes:
            adir = chome / "archived_sessions"
            if not adir.is_dir():
                continue
            try:
                names = os.listdir(str(adir))
            except Exception:
                continue
            if not names:
                continue
            joined_names = "\n".join(names)
            for h_id in remaining_hosts:
                if h_id in joined_names:
                    for sid, _src, _u in by_host.get(h_id, []):
                        removed_sids.add(sid)

    # 3. Check live ChatGPT Desktop logs for instant Archive/Delete events (catches BOTH Codex & Chat-mode threads!)
    remaining_hosts = [h for h, items in by_host.items() if any(s not in removed_sids for s, _, _ in items)]
    if remaining_hosts:
        archive_re = re.compile(
            r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z)\b.*(?:Archive requested|Delete requested|method=thread/(?:archive|delete)|conversation_(?:archived|deleted)).*(?:conversationId|threadId)=([0-9a-zA-Z:_-]+)"
        )
        rem_set = set(remaining_hosts)
        for ldir in _get_codex_log_dirs():
            try:
                recent_logs = []
                for lf in ldir.rglob("codex-desktop-*.log"):
                    try:
                        st = lf.stat()
                        if st.st_size <= 0 or (now - st.st_mtime > 1800):
                            continue
                        if live_codex_pids:
                            m_pid = _CODEX_LOG_PID_RE.search(lf.name)
                            if m_pid and int(m_pid.group(1)) not in live_codex_pids:
                                continue
                        recent_logs.append((st.st_mtime, lf))
                    except Exception:
                        continue
                recent_logs.sort(key=lambda x: x[0], reverse=True)
                for _, lf in recent_logs[:2]:
                    try:
                        fsize = lf.stat().st_size
                        with lf.open("rb") as fp:
                            if fsize > 96 * 1024:
                                fp.seek(fsize - 96 * 1024)
                            tail_txt = fp.read().decode("utf-8", errors="ignore")
                    except Exception:
                        continue
                    for line in tail_txt.splitlines():
                        if (
                            "Archive requested" not in line
                            and "Delete requested" not in line
                            and "method=thread/archive" not in line
                            and "method=thread/delete" not in line
                            and "conversation_archived" not in line
                            and "conversation_deleted" not in line
                        ):
                            continue
                        m = archive_re.match(line)
                        if not m:
                            continue
                        cid = m.group(2).strip()
                        if cid in rem_set:
                            ts_ev = _parse_iso_utc_ts(m.group(1)) or now
                            for sid, _src, upd_ts in by_host.get(cid, []):
                                # Archive happened during or after the session's active window
                                if ts_ev >= (upd_ts - 5.0) or (now - ts_ev) <= 120.0:
                                    removed_sids.add(sid)
            except Exception:
                pass

    return removed_sids


def discover_real_local_sessions(
    max_age_sec=1800,
    limit=6,
    min_ts=None,
    include_codex=True,
    live_codex_pids=None,
):
    """Discover real, currently live local conversations from ChatGPT Desktop / OpenAI Codex ONLY."""
    now = time.time()
    candidates = []

    if include_codex:
        codex_roots = [h / "sessions" for h in _get_codex_homes()]
        seen_codex = set()
        for codex_dir in codex_roots:
            try:
                res_dir = codex_dir.resolve()
            except Exception:
                res_dir = codex_dir
            if res_dir in seen_codex or not codex_dir.is_dir():
                continue
            seen_codex.add(res_dir)
            try:
                for jf in codex_dir.rglob("*.jsonl"):
                    mt = jf.stat().st_mtime
                    if now - mt <= max_age_sec:
                        candidates.append((mt, "codex", jf))
            except Exception:
                pass

    merged = {}
    try:
        desktop_items = discover_chatgpt_desktop_sessions(
            max_age_sec=max_age_sec, limit=max(limit, 6), min_ts=min_ts, live_codex_pids=live_codex_pids
        ) if include_codex else []
    except Exception:
        desktop_items = []
    active_files = {item["id"]: Path(item["_rolloutPath"]).name for item in desktop_items if item.get("_rolloutPath")}
    selected = {}
    for candidate in candidates:
        _, _, fpath = candidate
        match = _UUID_RE.search(fpath.stem.split("_", 1)[0])
        sid = match[0] if match else fpath
        if active_files.get(sid, fpath.name) != fpath.name:
            continue
        # Without a SQLite pointer the filename's creation timestamp identifies the
        # latest generation, even if the previous writer flushes an abort later.
        if sid not in selected or fpath.stem > selected[sid][2].stem:
            selected[sid] = candidate
    for _, kind, fpath in sorted(selected.values(), key=lambda x: x[0], reverse=True):
        try:
            parsed = parse_codex_transcript(fpath, kind)
        except OSError:
            continue  # The desktop can replace or archive a rollout during discovery.
        if parsed and active_files.get(parsed["id"], fpath.name) == fpath.name:
            merged.setdefault(parsed["id"], parsed)
            if len(merged) >= max(limit, 8):
                break

    # Merge live ChatGPT Desktop Chat-mode sessions & Codex SQLite threads (deduped cleanly!)
    if include_codex:
        try:
            for item in desktop_items:
                sid = item["id"]
                existing_m = merged.get(sid)
                if existing_m is None:
                    merged[sid] = item
                else:
                    if existing_m.get("turnId") and item.get("turnId") and existing_m["turnId"] != item["turnId"]:
                        # Each source can briefly lag when the desktop switches rollouts.
                        if item.get("_turnStartedAt", 0) > existing_m["_mtime"]:
                            merged[sid] = item
                        continue
                    existing_m["turnId"] = existing_m.get("turnId") or item.get("turnId")
                    existing_m["_turnStartedAt"] = item.get("_turnStartedAt", 0)
                    if not existing_m.get("turnSummary"):
                        _apply_turn_summary(existing_m, item.get("turnSummary"), item.get("turnSummaryAt", 0))
                    if item.get("title") and not str(item["title"]).startswith("Codex "):
                        existing_m["title"] = item["title"]
                    if item.get("_confirmedLive"):
                        existing_m["_confirmedLive"] = True
                    if item.get("state") == "waiting":
                        existing_m["state"] = "waiting"
                        existing_m["status"] = "running"
                        existing_m["brief"] = item["brief"]
                        existing_m["message"] = item["message"]
                    elif item.get("_confirmedLive") and item.get("status") == "running" and existing_m["status"] == "completed" and not existing_m.get("_terminalTurn"):
                        existing_m.update(status="running", state="thinking", brief="💡 正在处理本轮任务", message="正在处理本轮任务", progress=0)
                    elif item.get("status") == "completed" and existing_m.get("state") != "waiting" and not existing_m.get("_aborted") and item.get("_mtime", 0) >= existing_m.get("_mtime", 0) and not (
                        item.get("_turnStartedAt") and int(existing_m.get("turnSummaryAt", 0)) > item["_turnStartedAt"]
                    ):
                        existing_m["status"] = "completed"
                        existing_m["state"] = "success"
                        existing_m["progress"] = 100
                    elif item.get("_mtime", 0) > existing_m.get("_mtime", 0) and existing_m.get("state") != "waiting":
                        existing_m["_mtime"] = item["_mtime"]
                        existing_m["updatedAt"] = item["updatedAt"]
        except Exception:
            pass

    results = sorted(merged.values(), key=lambda x: x.get("_mtime", x.get("updatedAt", 0)), reverse=True)
    return results[:limit]


class AvatarStateHub:
    def __init__(self):
        self._lock = threading.Lock()
        self._subscribers = set()
        self._z_counter = 1
        self._inbox = []
        self._last_claimed_inbox = (0.0, [])
        self._claimed_inbox_ids = set()
        self._claimed_pack_ids = {}  # packId -> real host session id
        self._archived_session_ids = {}  # sid/host_sid -> archived_ts (blocks trailing abort hooks from resurrecting bubble!)
        self.sessions = {}
        self.active_session_id = None
        self._host_focused_session_id = None
        self._pending_tools = {}  # sid -> {tool_call_id: {toolName, label, startedAt, promoteAfter, promoted, title}}
        self._waiting_tools = {}  # sid -> {tool_call_id: startedAt} (tracks active approval tool IDs against parallel races)
        self._cancel_requested = {}  # sid -> {requestedAt, title, hostSessionId, hostPlatform, turnSteps} (per-session hook pause)
        self._state_hold = {}  # sid -> {"state": str, "priority": int, "startedAt": float, "until": float}
        self._deferred_transitions = {}  # sid -> list of scheduled transition dicts
        self._recent_error_ts = {}  # sid -> float (last error ts for error -> debugging handoff)
        self._session_context = {}  # sid -> {"lastWorkState", "lastTarget", "intentKind", "beatStep", "lastBeatAt"}
        self._last_activity_ts = time.time()
        self._last_manual_ts = 0.0
        self._user_pinned_sid = None
        self._user_pinned_until = 0.0
        self._started_at = time.time()
        self._host_started_at = {"codex": self._started_at}
        self._prev_host_alive = {"codex": None}
        self._dismissed_mtimes = {}  # Remember dismissed completed/cancelled sessions until new activity arrives
        self._cancelled_ids = set()  # Synthetic queued/co-create session IDs explicitly cancelled by user
        self._last_synced_sig = {}
        self._thread_parents = {}
        self._family_stops = {}
        self._retired_turns = OrderedDict()
        self._hidden_children = {}
        self._family_resumed_at = {}
        self._dismissed_completed = set()
        self._legacy_dismissals = set()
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
        self._dismissed_sessions_path = self._config_path.parent / "dismissed_sessions_codex.json"
        self._host_path = self._config_path.parent / "host_codex.json"
        self._ephemeral_convs_path = self._config_path.parent / "ephemeral_convs_codex.json"
        self._uploads_dir = self._config_path.parent / "uploads"
        self._packs_dir = Path(
            os.environ.get("DESKMATE_PACKS_DIR", str(self._config_path.parent / "packs"))
        )
        self._pack_ops = threading.RLock()
        self._ephemeral_active = {}
        self._archive_jobs = {}
        self._archive_worker_running = False
        self._ephemeral_cleaned = set()
        self._load_ephemeral_convs()
        self._load_dismissed_mtimes()
        self.host_platform = self._detect_host_platform()
        self._legacy_avatars = self._load_legacy_avatars()
        self.packs = self._scan_packs()
        self._packs_sig = self._compute_packs_sig(self.packs)
        self.config = self._load_config()
        self.current = {
            "state": "idle",
            "message": "DeskMate 已就绪！打开 ChatGPT / Codex 干活或拖文件给我试试~",
            "progress": 0,
            "intensity": 1.0,
            "source": "hub",
            "sessionId": "default",
            "updatedAt": time.time(),
        }
        # Warm zero-config path discovery & real multi-session clouds asynchronously!
        if os.environ.get("DESKMATE_NO_AUTODISCOVER") != "1":
            if not (self._config_path.parent / "paths.json").is_file():
                threading.Thread(target=_load_discovered_paths, kwargs={"refresh": False}, daemon=True).start()
        if os.environ.get("AGENT_AVATAR_NO_WATCHER") != "1" and os.environ.get("DESKMATE_NO_WATCHER") != "1":
            threading.Thread(target=self._real_session_watcher_loop, daemon=True).start()

    def _is_valid_character_id(self, ch):
        return (ch in VALID_CHARACTERS) or (str(ch).startswith("pack:") and len(str(ch)) > 5)

    def _is_valid_scene_id(self, sc):
        return (sc in VALID_SCENES) or (str(sc).startswith("pack:") and len(str(sc)) > 5)

    def _load_config(self):
        cfg = dict(DEFAULT_CONFIG)
        cfg["modules"] = dict(DEFAULT_MODULES)
        try:
            if self._config_path.is_file():
                raw = json.loads(self._config_path.read_text(encoding="utf-8-sig"))
                if not isinstance(raw, dict):
                    raise ValueError("Expected a JSON object")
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
        except (ValueError, UnicodeError):
            # Keep the exact original bytes before allowing a later preference change.
            backup = self._config_path.with_name(f"{self._config_path.name}.corrupt.{time.time_ns()}.bak")
            shutil.copyfile(self._config_path, backup)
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

    def _save_config_locked(self, config=None):
        _atomic_write_text(self._config_path, json.dumps(self.config if config is None else config, ensure_ascii=False, indent=2))

    def _detect_host_platform(self):
        """Pin DeskMate-Codex exclusively to ChatGPT Desktop / OpenAI Codex."""
        return "codex"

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
            candidate = self.config.copy()
            if "character" in patch:
                ch = str(patch["character"])
                if not self._is_valid_character_id(ch):
                    raise ValueError(f"Invalid character '{ch}'. Valid: {sorted(VALID_CHARACTERS)} or pack:<id>")
                candidate["character"] = ch
            if "scene" in patch:
                sc = str(patch["scene"])
                if not self._is_valid_scene_id(sc):
                    raise ValueError(f"Invalid scene '{sc}'. Valid: {sorted(VALID_SCENES)} or pack:<id>")
                candidate["scene"] = sc
            if "customAvatar" in patch:
                val = patch["customAvatar"]
                candidate["customAvatar"] = str(val) if val else None
            if "customScene" in patch:
                val = patch["customScene"]
                candidate["customScene"] = str(val) if val else None
            if "stickyNote" in patch:
                candidate["stickyNote"] = str(patch["stickyNote"] or "")[:80]
            if "dnd" in patch:
                candidate["dnd"] = bool(patch["dnd"])
            # Always keep unified Soft-Chibi arm rig permanently enforced
            candidate["unifiedCustomArms"] = True
            if "sound" in patch:
                candidate["sound"] = bool(patch["sound"])
            if "onboardingCompleted" in patch:
                candidate["onboardingCompleted"] = bool(patch["onboardingCompleted"])
            if "opacity" in patch:
                candidate["opacity"] = round(max(0.35, min(1.0, float(patch["opacity"]))), 2)
            if "appMode" in patch:
                mode = str(patch["appMode"]).strip().lower()
                if mode not in VALID_APP_MODES:
                    raise ValueError(f"Invalid appMode '{mode}'. Valid: {sorted(VALID_APP_MODES)}")
                candidate["appMode"] = mode
            if "snakeSkin" in patch:
                sk = str(patch["snakeSkin"]).strip().lower()
                if sk not in VALID_SNAKE_SKINS:
                    raise ValueError(f"Invalid snakeSkin '{sk}'. Valid: {sorted(VALID_SNAKE_SKINS)}")
                candidate["snakeSkin"] = sk
            if "snakeScene" in patch:
                ssc = str(patch["snakeScene"]).strip().lower()
                if ssc not in VALID_SNAKE_SCENES:
                    raise ValueError(f"Invalid snakeScene '{ssc}'. Valid: {sorted(VALID_SNAKE_SCENES)}")
                candidate["snakeScene"] = ssc
            if "snakeDifficulty" in patch:
                sdf = str(patch["snakeDifficulty"]).strip().lower()
                if sdf not in VALID_SNAKE_DIFFICULTIES:
                    raise ValueError(f"Invalid snakeDifficulty '{sdf}'. Valid: {sorted(VALID_SNAKE_DIFFICULTIES)}")
                candidate["snakeDifficulty"] = sdf
            if "snakeBgmVol" in patch:
                candidate["snakeBgmVol"] = round(max(0.0, min(1.0, float(patch["snakeBgmVol"]))), 2)
            if "snakeSfxVol" in patch:
                candidate["snakeSfxVol"] = round(max(0.0, min(1.0, float(patch["snakeSfxVol"]))), 2)
            if "snakeMasterVol" in patch:
                candidate["snakeMasterVol"] = round(max(0.0, min(1.0, float(patch["snakeMasterVol"]))), 2)
            if "snakeMuted" in patch:
                candidate["snakeMuted"] = bool(patch["snakeMuted"])
            if "snakeHighScores" in patch and isinstance(patch["snakeHighScores"], dict):
                cur_hs = dict(candidate.get("snakeHighScores") or {})
                for df_key, rec in patch["snakeHighScores"].items():
                    if df_key in VALID_SNAKE_DIFFICULTIES and isinstance(rec, dict):
                        cur_hs[df_key] = {
                            "score": max(0, int(rec.get("score", 0))),
                            "length": max(0, int(rec.get("length", 0))),
                            "catches": max(0, int(rec.get("catches", 0))),
                        }
                candidate["snakeHighScores"] = cur_hs
            if "modules" in patch and isinstance(patch["modules"], dict):
                mods = dict(candidate.get("modules") or DEFAULT_MODULES)
                for mk in DEFAULT_MODULES:
                    if mk in patch["modules"]:
                        mods[mk] = bool(patch["modules"][mk])
                candidate["modules"] = mods
                if "sfx" in patch["modules"]:
                    candidate["sound"] = bool(mods["sfx"])
            self._save_config_locked(candidate)
            self.config = candidate
            snap = dict(candidate)
            snap["modules"] = dict(candidate.get("modules") or DEFAULT_MODULES)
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

        ver_ts = 0
        try:
            ver_ts = int(round(float(raw.get("updatedAt") or 0) * 1000))
        except (TypeError, ValueError):
            ver_ts = 0

        def asset_url(val):
            if not val or not isinstance(val, str):
                return None
            if val.startswith("data:") or val.startswith("http://") or val.startswith("https://") or val.startswith("/api/"):
                return val
            clean = Path(val).name
            return f"/api/packs/{pid}/assets/{clean}?v={ver_ts}" if ver_ts > 0 else f"/api/packs/{pid}/assets/{clean}"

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

    def _review_avatar(self, avatar, folder):
        names = []
        for key in ("expressions", "poses"):
            mapping = avatar.get(key) or {}
            if not isinstance(mapping, dict):
                raise ValueError(f"Invalid avatar.{key}")
            names.extend(mapping.values())
        if avatar.get("image"):
            names.append(avatar["image"])
        if not names:
            raise ValueError("角色审查需要成品立绘")
        reviews = avatar.get("aestheticReview")
        metrics = {}
        for name in names:
            if not isinstance(name, str) or not name or Path(name).name != name or ":" in name:
                raise ValueError("角色审查需要本地成品 PNG")
            if name in metrics:
                continue
            path = folder / name
            if not path.is_file() or path.stat().st_size > _MAX_PACK_ASSET_BYTES:
                raise ValueError(f"角色素材缺失或过大：{name}")
            st = path.stat()
            digest, m = _review_image_data(path, st.st_mtime_ns, st.st_ctime_ns, st.st_size)
            verdict = reviews.get(digest) if isinstance(reviews, dict) else None
            if (not isinstance(verdict, dict) or verdict.get("cuteAnime") is not True
                    or verdict.get("balancedProportions") is not True
                    or not isinstance(verdict.get("observation"), str) or not verdict["observation"].strip()):
                raise ValueError(f"{name} 未通过成品审美审查。{AVATAR_REVIEW_RULE}")
            if (m["format"] != "png" or m["cleanBg"] is not True or not m["headWidthFrac"]
                    or min(m["width"], m["height"]) < 128 or not 0.60 <= m["width"] / m["height"] <= 1.05):
                raise ValueError(f"{name} 需要背景干净、主体可测量的竖版 RGB/RGBA PNG 立绘")
            ratio = m["torsoToHeadRatio"]
            is_pose = avatar.get("rigMode") == "pose_sheet" and name in (avatar.get("poses") or {}).values()
            if not is_pose and (ratio is None or not 0.36 <= ratio <= 0.96):
                raise ValueError(f"{name} 躯干与头宽比例异常（{ratio}），清秀迷你 Q 版无臂躯干须明显窄于头部（推荐 0.45～0.78 倍头宽，大耳朵/蓬松发型可至 0.40 倍，严禁宽肩或前凸桶状胸腔），请重绘")
            metrics[name] = m
        return metrics

    def _legacy_signature(self, folder):
        # A legacy exemption applies only while the original pack files are unchanged.
        return [[p.name, p.stat().st_size, p.stat().st_mtime_ns, p.stat().st_ctime_ns]
                for p in sorted(folder.iterdir()) if p.is_file()]

    def _load_legacy_avatars(self):
        index = self._config_path.parent / "legacy_avatar_files.json"
        try:
            if index.exists():
                data = json.loads(index.read_text(encoding="utf-8"))
                return data if isinstance(data, dict) else {}
            known = {}
            for path in self._packs_dir.glob("*/pack.json"):
                try:
                    raw = json.loads(path.read_text(encoding="utf-8-sig"))
                    avatar = raw.get("avatar")
                    if isinstance(avatar, dict) and "aestheticReview" not in avatar:
                        known[path.parent.name] = self._legacy_signature(path.parent)
                except (OSError, ValueError, AttributeError):
                    continue
            _atomic_write_text(index, json.dumps(known))
            return known
        except (OSError, ValueError):
            return {}

    def _scan_packs(self):
        packs = {}
        try:
            if self._packs_dir.is_dir():
                for sub in sorted(self._packs_dir.iterdir()):
                    manifest = sub / "pack.json"
                    if sub.is_dir() and manifest.is_file():
                        try:
                            raw = json.loads(manifest.read_text(encoding="utf-8-sig"))
                            if isinstance(raw.get("avatar"), dict):
                                legacy = self._legacy_avatars.get(sub.name)
                                if not legacy or legacy != self._legacy_signature(sub):
                                    self._review_avatar(raw["avatar"], sub)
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

    def install_pack(self, manifest, activate=True, *, _archive_files=None):
        if not isinstance(manifest, dict):
            raise ValueError("Pack manifest must be a JSON object")
        pid = re.sub(r"[^a-zA-Z0-9_-]", "-", str(manifest.get("id") or manifest.get("name") or f"pack-{int(time.time())}")).strip("-")[:40]
        if not pid:
            pid = f"pack-{int(time.time())}"
        target = self._packs_dir / pid
        self._packs_dir.mkdir(parents=True, exist_ok=True)
        with self._pack_ops, tempfile.TemporaryDirectory(dir=self._packs_dir) as tmp:
            stage = Path(tmp) / "new"
            if _archive_files is None and target.is_dir():
                shutil.copytree(target, stage)
            else:
                stage.mkdir()
            for name, contents in (_archive_files or {}).items():
                if name != "pack.json":
                    (stage / name).write_bytes(contents)
            return self._install_staged_pack(manifest, activate, target, stage, _archive_files is not None)

    def _install_staged_pack(self, manifest, activate, target, pack_dir, from_archive):
        pid = target.name
        overwrote_existing = False
        prior_manifest = {}
        prior_manifest_path = pack_dir / "pack.json"
        if not from_archive and prior_manifest_path.is_file():
            try:
                loaded_prior = json.loads(prior_manifest_path.read_text(encoding="utf-8-sig"))
                if isinstance(loaded_prior, dict):
                    prior_manifest = loaded_prior
                    overwrote_existing = True
            except Exception:
                prior_manifest = {}

        # Persist raw manifest (copying any local absolute image paths into pack_dir cleanly!)
        saved_manifest = json.loads(json.dumps(manifest))
        saved_manifest["id"] = pid
        if overwrote_existing:
            if not saved_manifest.get("name") and prior_manifest.get("name"):
                saved_manifest["name"] = prior_manifest["name"]
            if not saved_manifest.get("icon") and prior_manifest.get("icon"):
                saved_manifest["icon"] = prior_manifest["icon"]
            if not saved_manifest.get("customAnimations") and isinstance(prior_manifest.get("customAnimations"), list):
                saved_manifest["customAnimations"] = json.loads(json.dumps(prior_manifest["customAnimations"]))
            prior_av = prior_manifest.get("avatar") if isinstance(prior_manifest.get("avatar"), dict) else None
            if prior_av and isinstance(saved_manifest.get("avatar"), dict):
                cur_av = saved_manifest["avatar"]
                cur_rig_mode = str(cur_av.get("rigMode") or "").strip().lower()
                # Preserve unchanged expression files on partial same-id refinement (e.g. tweaking only happy.png)
                if cur_rig_mode != "pose_sheet" and not cur_av.get("poses"):
                    prior_exprs = prior_av.get("expressions") if isinstance(prior_av.get("expressions"), dict) else {}
                    cur_exprs = cur_av.get("expressions") if isinstance(cur_av.get("expressions"), dict) else {}
                    if prior_exprs:
                        merged_exprs = {}
                        for k, v in prior_exprs.items():
                            if isinstance(v, str) and v and (
                                v.startswith(("data:", "http://", "https://", "/api/"))
                                or (pack_dir / Path(v).name).is_file()
                            ):
                                merged_exprs[k] = Path(v).name if not v.startswith(("data:", "http://", "https://", "/api/")) else v
                        merged_exprs.update({k: v for k, v in cur_exprs.items() if v})
                        if merged_exprs:
                            cur_av["expressions"] = merged_exprs
                # Preserve verified SHA-256 reviews for untouched files (any modified file gets a new SHA-256 and still requires fresh review!)
                if isinstance(prior_av.get("aestheticReview"), dict):
                    merged_reviews = dict(prior_av["aestheticReview"])
                    if isinstance(cur_av.get("aestheticReview"), dict):
                        merged_reviews.update(cur_av["aestheticReview"])
                    if merged_reviews:
                        cur_av["aestheticReview"] = merged_reviews
                if isinstance(prior_av.get("outfit"), dict):
                    merged_outfit = dict(prior_av["outfit"])
                    if isinstance(cur_av.get("outfit"), dict):
                        merged_outfit.update({k: v for k, v in cur_av["outfit"].items() if v not in (None, "")})
                    cur_av["outfit"] = merged_outfit
                if isinstance(prior_av.get("rig"), dict) and not cur_av.get("rig"):
                    cur_av["rig"] = json.loads(json.dumps(prior_av["rig"]))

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
        prior_ts = 0.0
        try:
            prior_ts = float(prior_manifest.get("updatedAt") or 0.0)
        except (TypeError, ValueError):
            prior_ts = 0.0
        saved_manifest["updatedAt"] = max(time.time(), prior_ts + 0.002)

        def localize_file(val, fallback_name):
            if not val or not isinstance(val, str):
                return val
            s = val.strip()
            if s.startswith("data:") or s.startswith("http://") or s.startswith("https://") or s.startswith("/api/"):
                return s
            if from_archive:
                name = Path(s.replace("\\", "/")).name
                if Path(name).suffix.lower() not in _ALLOWED_PACK_IMAGE_EXTS or not (pack_dir / name).is_file():
                    raise ValueError(f"Missing image in pack archive: {name}")
                return name
            if s.lower().startswith("file:///"):
                s = urllib.parse.unquote(s[8:])
                if os.name != "nt" and not s.startswith("/"):
                    s = "/" + s
            p = Path(os.path.expandvars(s)).expanduser()
            if p.is_absolute() and p.is_file():
                ext = p.suffix.lower()
                if ext not in _ALLOWED_PACK_IMAGE_EXTS:
                    raise ValueError(f"Unsupported pack asset extension: '{p.suffix}'")
                if p.stat().st_size > _MAX_PACK_ASSET_BYTES:
                    raise ValueError(f"Pack asset '{p.name}' exceeds 16 MB limit")
                if p.resolve().parent == target.resolve():
                    return p.name
                fb = Path(fallback_name)
                if fb.name != fallback_name or ":" in fallback_name:
                    raise ValueError("Invalid pack asset name")
                dest_name = f"{fb.stem}{ext}" if fb.stem else (p.name or fallback_name)
                dest = pack_dir / dest_name
                if dest.resolve() != p.resolve():
                    dest.write_bytes(p.read_bytes())
                return dest_name
            return Path(s).name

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
            if not from_archive and not is_pose_sheet and body_mode_in != "head_only":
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
                        "请基于 default.png 保持同造型同构图补齐缺失表情，并用 view_image 逐张审查后在 avatar.aestheticReview 补全 SHA-256 记录再重新安装。"
                    )
            portrait_metrics = self._review_avatar(av, pack_dir)
            # Prune stale aestheticReview hashes from previous iterations so pack.json stays tidy
            if isinstance(av.get("aestheticReview"), dict):
                active_digests = set()
                for pname in portrait_metrics:
                    ppath = pack_dir / pname
                    if ppath.is_file():
                        st_p = ppath.stat()
                        d_p, _ = _review_image_data(ppath, st_p.st_mtime_ns, st_p.st_ctime_ns, st_p.st_size)
                        active_digests.add(d_p)
                if active_digests:
                    av["aestheticReview"] = {k: v for k, v in av["aestheticReview"].items() if k in active_digests}
            qa_metrics["reviewedPortraits"] = list(portrait_metrics)
            expr_map = av.get("expressions") if isinstance(av.get("expressions"), dict) else {}
            hero_name = expr_map.get("default") or av.get("image") or next(iter(expr_map.values()), None)
            if hero_name and isinstance(hero_name, str) and not hero_name.startswith(("data:", "http://", "https://", "/api/")):
                m = portrait_metrics[hero_name]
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
                        if ratio is not None and ratio > 0.88:
                            qa_warnings.append(
                                f"Torso/shoulder width ratio ({ratio}x head width) looks too wide/bulky — cute mini-chibi armless torso should be clearly narrower than the head (~0.45-0.78x) with slim shoulders, no protruding chest, and NO baked arms!"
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

        try:
            norm = self._normalize_pack(pid, saved_manifest)
        except (TypeError, OverflowError, AttributeError) as exc:
            raise ValueError("Invalid pack manifest fields") from exc
        if not norm or not (norm.get("avatar") or norm.get("scene") or norm.get("customAnimations")):
            raise ValueError("Normalized pack manifest is invalid")
        ephemeral_conv_id = None
        _atomic_write_text(pack_dir / "pack.json", json.dumps(saved_manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        config_snap = None
        with self._lock:
            previous = pack_dir.parent / "previous"
            old_config = self.config.copy()
            if target.exists():
                target.rename(previous)
            try:
                pack_dir.rename(target)
                if activate and (norm.get("avatar") or norm.get("scene")):
                    if norm.get("avatar"):
                        self.config["character"] = f"pack:{pid}"
                    if norm.get("scene"):
                        self.config["scene"] = f"pack:{pid}"
                    self._save_config_locked()
                    config_snap = self.config.copy()
            except Exception:
                self.config = old_config
                if target.exists():
                    target.rename(pack_dir)
                if previous.exists():
                    previous.rename(target)
                raise
            self.packs[pid] = norm
            self._packs_sig = self._compute_packs_sig(self.packs)
            packs_list = list(self.packs.values())
            ephem_info = self._ephemeral_active.get(pid)
            if ephem_info:
                ephemeral_conv_id = ephem_info.get("conversationId")

        self.broadcast("packs", {"packs": packs_list})
        self.broadcast("pack_installed", {"pack": norm})

        # Default activate=True: newly generated avatar/scene takes effect immediately!
        if config_snap:
            self.broadcast("config", config_snap)

        # Clean up any ephemeral Codex conversation created solely for generating this pack!
        cleaned_conv_id = self._schedule_cleanup_ephemeral_conversation(
            pack_id=pid,
            conv_id=ephemeral_conv_id,
            reason="completed",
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
                f"🎉 专属卡通「{norm['name']}」已直接生效，会话结束后将自动归档~",
                duration=5.0,
                source="co-create",
            )

        return {
            "packId": pid,
            "overwroteExisting": overwrote_existing,
            "reuseIdTip": (
                f"同会话迭代原地覆盖规则：后续若用户在本会话继续优化/微调/重绘该角色或场景，"
                f"请务必继续复用 id='{pid}' 调用 deskmate_install_pack 原地覆盖更新，严禁新建冗余 ID"
                f"（仅当用户明确要求保留旧版并另建新角色/新场景时才更换 id）。"
            ),
            "pack": norm,
            "packDir": str(target.resolve()),
            "packs": packs_list,
            "ephemeralConversationCleaned": None,
            "ephemeralArchiveScheduled": cleaned_conv_id,
            "qaReport": {
                "passed": len(qa_warnings) == 0,
                "warnings": qa_warnings,
                "metrics": qa_metrics,
            },
        }

    def export_pack_zip(self, pack_id):
        with self._pack_ops:
            return self._export_pack_zip(pack_id)

    def _export_pack_zip(self, pack_id):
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

        files = sorted(f for f in target_dir.iterdir() if f.is_file() and f.suffix.lower() in _PACK_SHARE_EXTS)
        if len(files) > _MAX_PACK_MEMBERS:
            raise ValueError("Too many files in pack archive")
        sizes = [f.stat().st_size for f in files]
        if any(size > _MAX_PACK_ASSET_BYTES for size in sizes) or sum(sizes) > _MAX_PACK_UNPACKED_BYTES:
            raise ValueError("Pack exceeds the sharing limit (16 MB per file, 32 MB total)")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for f in files:
                zf.write(f, arcname=f.name)
        if buf.tell() > _MAX_PACK_ARCHIVE_BYTES:
            raise ValueError("Pack archive exceeds 24 MB limit")
        return f"{pid}.deskmate.zip", buf.getvalue()

    def import_pack_zip(self, data_b64, activate=True):
        """Safely import a .deskmate.zip custom pack archive with zip-slip & extension validation."""
        if not data_b64 or not isinstance(data_b64, str):
            raise ValueError("Missing 'dataBase64' field")
        payload = data_b64.split(",", 1)[1] if "," in data_b64[:80] else data_b64
        raw_zip = base64.b64decode(payload)
        if len(raw_zip) > _MAX_PACK_ARCHIVE_BYTES:
            raise ValueError("Pack archive exceeds 24 MB limit")

        extracted = {}
        total_uncompressed = 0
        try:
            with zipfile.ZipFile(io.BytesIO(raw_zip), "r") as zf:
                infos = [zi for zi in zf.infolist() if not zi.is_dir()]
                if len(infos) > _MAX_PACK_MEMBERS:
                    raise ValueError("Too many files in pack archive")
                for zi in infos:
                    if zi.file_size > _MAX_PACK_ASSET_BYTES:
                        raise ValueError(f"File '{zi.filename}' exceeds 16 MB limit")
                    parts = [p for p in Path(zi.filename.replace("\\", "/")).parts if p not in ("", ".")]
                    if not parts or any(p == ".." for p in parts):
                        continue
                    fname = parts[-1]
                    ext = Path(fname).suffix.lower()
                    if ext not in _PACK_SHARE_EXTS:
                        continue
                    with zf.open(zi, "r") as member:
                        chunk = member.read(_MAX_PACK_ASSET_BYTES + 1)
                    if len(chunk) > _MAX_PACK_ASSET_BYTES:
                        raise ValueError(f"File '{fname}' exceeds 16 MB unpacked limit")
                    total_uncompressed += len(chunk)
                    if total_uncompressed > _MAX_PACK_UNPACKED_BYTES:
                        raise ValueError("Archive uncompressed size exceeds 32 MB limit")
                    extracted[fname] = chunk
        except zipfile.BadZipFile:
            raise ValueError("Invalid or corrupted .zip archive")

        if "pack.json" not in extracted:
            raise ValueError("Archive does not contain a valid pack.json")
        manifest = json.loads(extracted["pack.json"].decode("utf-8-sig"))
        if not isinstance(manifest, dict):
            raise ValueError("Invalid pack.json manifest")

        pid = re.sub(r"[^a-zA-Z0-9_-]", "-", str(manifest.get("id") or manifest.get("name") or f"import-{int(time.time()) % 100000}")).strip("-")[:40]
        if not pid or pid in VALID_CHARACTERS or pid in VALID_SCENES:
            pid = f"import-{int(time.time()) % 100000}"
        manifest["id"] = pid
        return self.install_pack(manifest, activate=bool(activate), _archive_files=extracted)

    def delete_pack(self, pack_id):
        with self._pack_ops:
            return self._delete_pack(pack_id)

    def _delete_pack(self, pack_id):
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

    def _auto_launch_cli_agent(self, prompt_text, target_platform="codex", ephemeral=False):
        """Zero-copy-paste ChatGPT Desktop / bundled Codex engine launcher."""
        import subprocess

        if os.environ.get("DESKMATE_NO_CLI_SPAWN") == "1":
            return None

        popen_kwargs = {
            "stdin": subprocess.DEVNULL,
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
        }
        if sys.platform == "win32":
            popen_kwargs["creationflags"] = (
                getattr(subprocess, "DETACHED_PROCESS", 0)
                | getattr(subprocess, "CREATE_NO_WINDOW", 0)
            )
        else:
            popen_kwargs["start_new_session"] = True
            popen_kwargs["close_fds"] = True

        codex_bin = _find_bundled_codex_binary()
        if codex_bin:
            try:
                cmd = [codex_bin, "exec"]
                if ephemeral and _codex_supports_ephemeral(codex_bin):
                    cmd.append("--ephemeral")
                cmd.append(prompt_text)
                subprocess.Popen(cmd, **popen_kwargs)
                return "codex-ephemeral" if "--ephemeral" in cmd else "codex"
            except Exception:
                pass

        return None

    def _build_codex_new_thread_uri(self, short_prompt, workspace_path=None):
        """Build official ChatGPT Desktop `codex://threads/new?prompt=...` deep link (safe URL length & encoding)."""
        txt = str(short_prompt or "").strip()
        enc_prompt = quote(txt, safe="")
        # Keep total URI well under Windows ShellExecute ~2048-char limit
        while len(enc_prompt) > 1650 and len(txt) > 40:
            txt = txt[:-20].rstrip() + "…"
            enc_prompt = quote(txt, safe="")
        params = [f"prompt={enc_prompt}"]
        if workspace_path:
            params.append(f"path={quote(str(workspace_path).strip(), safe='')}")
        return "codex://threads/new?" + "&".join(params)

    def _launch_chatgpt_desktop_deeplink(self, short_prompt, workspace_path=None, bring_foreground=True):
        """Open ChatGPT Desktop directly to a new Agent conversation with pre-filled prompt."""
        uri = self._build_codex_new_thread_uri(short_prompt, workspace_path=workspace_path)
        opened = _open_os_uri(uri)
        if not opened and sys.platform == "win32" and os.environ.get("DESKMATE_NO_URI_LAUNCH") != "1":
            try:
                import subprocess
                cached = _load_discovered_paths(refresh=False)
                app_exe = (cached.get("codex") or {}).get("appExe") if isinstance(cached, dict) else None
                if not app_exe or not Path(app_exe).is_file():
                    fresh = _load_discovered_paths(refresh=True)
                    app_exe = (fresh.get("codex") or {}).get("appExe") if isinstance(fresh, dict) else None
                if app_exe and Path(app_exe).is_file():
                    subprocess.Popen(
                        [str(app_exe), "--single-argument", uri],
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
                    )
                    opened = True
            except Exception as exc:
                self._last_launch_error = str(exc)
        if opened and bring_foreground:
            try:
                threading.Timer(
                    0.18,
                    lambda: _bring_host_window_foreground("ChatGPT") or _bring_host_window_foreground("Codex"),
                ).start()
            except Exception:
                pass
        return opened, uri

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
        host_plat = "codex"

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
        slug = ow_clean or f"{slug_prefix}-{uuid.uuid4().hex[:12]}"
        pack_dir = (self._packs_dir / slug).resolve()
        overwrite_note = f"- overwriteMode: TRUE（必须使用固定 id `{slug}` 覆盖原定制包！）\n" if ow_clean else ""
        hub_host = os.environ.get("DESKMATE_HOST") or os.environ.get("AGENT_AVATAR_HOST") or "127.0.0.1"
        hub_port = os.environ.get("DESKMATE_CODEX_PORT") or os.environ.get("DESKMATE_PORT") or os.environ.get("AGENT_AVATAR_PORT") or "17891"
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
                    f"【核心画风与严格构图蓝图 — 纯正日系二次元 Q 版动漫平涂赛璐璐风（Japanese 2D Anime Chibi · v3 统一手臂架构）】：\n"
                    f"✅ 必须严格满足：\n"
                    f"  1. **必须完整生成 3 套无臂二次元 Q 版上半身表情立绘（缺一不可：`default.png` + `happy.png` + `error.png`）**：每张均为 `512x640` (4:5 竖版)，纯透明底或干净纯白底 (`#FFFFFF`)；**严禁再单独生成 `arm_left.png` / `arm_right.png`**（DeskMate v3 内置统一 Soft-Chibi 赛璐璐骨骼手臂，自动贴合体型与配色，彻底杜绝怪异手臂姿势！）。\n"
                    f"     - `default.png`：日常元气微笑表情；\n"
                    f"     - `happy.png`：开心庆祝 / 被摸头时的弯弯笑眼或星光大笑 + 粉红腮红表情（**必须基于已确认的 `default.png` 参考编辑，保持发型、服装、大头小身比例与构图机位 100% 一致，仅切换面部表情！**）；\n"
                    f"     - `error.png`：报错慌张 / 委屈汗滴 / 眩晕眼表情（**同样基于已确认的 `default.png` 参考编辑，保持发型、服装、大头小身比例与构图机位 100% 一致，仅切换面部表情！**）。\n"
                    f"  2. **严格无臂人台裁切（Strict Armless Bust Cut）**：画面仅包含「完整头部 + 脖颈 + 纤巧圆润收肩 + 中央上半身服装躯干至底部腰际」。**双肩两侧绝对不能画出垂下的手臂、袖管、手肘、小手或任何手持道具**！腰际自然齐平底部边缘（`y: 94%~100%`）。\n"
                    f"  3. **纯正二次元画风 + 清秀迷你 Q 版黄金比例（大头小身，严禁宽肩大胸！）**：**纯正日系二次元 2D 动漫 Q 版（Japanese 2D Anime Chibi）** 2~2.5 头身清秀迷你插画，**头部偏大且明显宽于身体**（头部占可见高度 `52%~58%`，头顶留白 `6%~10%`，下巴位于 `y=58%~62%`），**无臂躯干肩宽收窄至 `0.45~0.78×` 头宽**（大耳朵/蓬松卷发角色落在 `0.40~0.50×` 也非常可爱清秀，**无需为此重绘**），呈现清秀纤巧的小窄肩和平直干净的 2D 二次元迷你身躯；通透清澈的二次元双高光大眼、极简精致鼻嘴、柔和粉橘腮红 (`#FDA4AF`)、干净均匀的矢量感深可可棕二次元线稿 (`#3A2B28`) 与纯净扁平 2 阶二次元赛璐璐上色。\n"
                    f"  4. **完整 `outfit` 配色元数据**：根据成品图精确填写 `outfit.sleeveStyle`（`jacket`/`hoodie`/`sweater`/`shirt`/`short_sleeve`/`fur`/`robot`/`plaid`）、`sleeveColor`、`cuffColor`、`handColor`、`handStyle`（`human`/`paw`/`mitten`/`robot`）与 `outlineColor`。\n"
                    f"   （仅当角色穿超大斗篷/翅膀等完全无法拆臂时，才改用轨道 B `rigMode: \"pose_sheet\"` 生成自带双臂的 `poses.idle / working / thinking / happy / error`。）\n"
                    f"❌ 严禁出现（红线）：\n"
                    f"  - 严禁在 `default.png` 中画出任何手臂/袖子/手部（否则会与统一动态手臂重叠产生四只手！）；\n"
                    f"  - **严禁儿童绘本风（NO children's picture-book）、水彩/彩铅/蜡笔纸面颗粒、毛绒公仔细碎毛发笔触与半写实 3D 厚涂阴影**（即使是考拉/小猫等动物角色，也必须画成干净平涂的纯正日系二次元动漫 Q 版！）；\n"
                    f"  - **严禁画成宽肩壮硕、胸部向前突出、圆桶状毛绒大胸脯/大肚腩**（躯干必须明显比头窄、轻巧清秀！）；\n"
                    f"  - 严禁写实人脸纹理、皱纹/法令纹/油腻反光/恐怖谷五官、孤立无躯干浮空头、前景书桌/键盘/椅子/文字水印或复用原图。\n\n"
                    f"【强制执行步骤（必须使用内置 `$imagegen` 技能与内置 `image_gen` 工具，严禁调用外部生图模型或外部 API！）】：\n"
                    f"1. **读取协议（MCP 优先，支持本地 HTTP 等价回退）**：优先调用 `deskmate_get_pack_protocol`；若当前会话未挂载 DeskMate MCP 工具，严禁中断任务，直接请求本地 `GET {hub_url}/api/protocol` 获取完全一致的 `deskmate.pack/v3`、`rigArchetypes` 与 `imageToCartoonRules`。\n"
                    f"2. **加载参考图进入上下文**：先调用内置 `view_image` 读取本地参考图 `{reference_avatar_path}`（让图片进入当前对话上下文），提取外貌与服装特征，归类 `rig.archetype`（`chibi_human` / `plush_animal` / `compact_mascot`）及 `outfit.sleeveStyle` / `handStyle`。\n"
                    f"3. **仅使用内置 `$imagegen` 技能与内置 `image_gen` 工具必做生成全套 3 张二次元表情立绘**：遵循 ChatGPT Desktop 内置 `imagegen` 系统技能（`ALL_TOOLS` 中的内置 `image_gen` 工具，无需 `OPENAI_API_KEY`），在 `image_gen` 的 Prompt 中务必明确写入 **`pure Japanese 2D anime chibi character, clean crisp vector-like anime lineart, flat 2-tone cel shading, luminous anime eyes, big cute head, slender narrow-shouldered mini upper body clearly narrower than head, strictly armless bust, transparent background, NO children's picture-book style, NO watercolor or crayon texture, NO realistic fur strands, NO broad shoulders or protruding chest`**，先生成透明底 4:5 竖版 `default` 立绘，再以该 `default` 成品为参考仅改面部表情生成 `happy`（开心笑眼/大笑+腮红）与 `error`（报错慌张/汗滴/委屈眩晕）两张立绘（**三张缺一不可，后端会校验**）。**严禁调用外部图像生成模型、外部 OpenAI Images API 或 `scripts/image_gen.py` CLI 回退！不要生成独立手臂贴图！**\n"
                    f"4. **强制视觉自检门禁**：调用 `view_image` 亲自查看 `$CODEX_HOME/generated_images/...` 中全部 3 张成品图（`default` / `happy` / `error`）——确认是**纯正清秀的日系二次元 2D 动漫平涂 Q 版（绝非儿童绘本/水彩/毛绒细碎笔触）**、三张图的发型/服装/位置高度一致、**双肩干净绝对无垂臂无手部**、**头部明显宽于纤巧窄肩小身子（躯干宽 `0.45~0.78×` 头宽，大耳朵/蓬松卷发 `0.40~0.50×` 亦完全合格无需重绘，绝无宽肩或胸部前凸桶状感）**、背景干净无裁切，并为 3 张图分别计算 SHA-256 写入 `avatar.aestheticReview`，从图上核准 `sleeveColor` / `cuffColor` / `handColor` / `outlineColor`；若任一张误画出双臂、肩宽胸凸或画风偏绘本/毛绒/半写实，立即用内置 `image_gen` 重绘！\n"
                    f"5. **直接安装并热加载（无需手动写入 `{pack_dir}`）**：组装合法 `deskmate.pack/v3` manifest（`id: \"{slug}\"`, `kind: \"character\"`, `avatar.rigMode: \"unified_chibi\"`, `avatar.bodyMode: \"upper_body\"`, `avatar.armsBaked: false`, `avatar.expressions: {{\"default\": \"<default绝对路径>\", \"happy\": \"<happy绝对路径>\", \"error\": \"<error绝对路径>\"}}`, `avatar.aestheticReview` 包含 3 张图的 SHA-256 审查对象, `avatar.rig: {{\"archetype\": ...}}`, 完整 `outfit` 配色与 `sleeveStyle`/`handStyle`/`outlineColor` + 2 个 `customAnimations`，不含 `scene` 与 `arms` 字段），直接调用 `deskmate_install_pack(manifest, activate=true)`（若未挂载 MCP 工具，直接发送 `POST {hub_url}/api/packs`）——本地 Hub 会自动把 3 张成品 PNG 分别复制为 `default.png` / `happy.png` / `error.png` 到 `{pack_dir}`、自动写入 `pack.json`、执行 QA 门禁并秒级热加载！\n"
                    f"6. 检查返回值中的 `qaReport.warnings`：若提示疑似包含残余手臂或严重比例异常，立即用内置 `image_gen` 优化重绘并重新安装一次；通过后用一句简短确认结束本轮。\n"
                    f"7. **同会话迭代原地覆盖规则**：如果用户后续在**同一个会话**中继续要求修改、优化或重绘这个角色（如改发型/服装/比例或单独微调某张表情），**务必继续复用同一个 `id: \"{slug}\"` 原地覆盖安装（严禁新建 `-v2` 或其他新 ID 产生重复角色！）**；仅微调单张表情时，复用同一 `id` 会自动保留未改动的其余表情与历史审查记录，无需重复重绘未改动表情。"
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
                    f"【生图核心正/负面约束（务必逐条写进生图 Prompt！）】：\n"
                    f"✅ 必须包含（MUST INCLUDE）：\n"
                    f"  - `960x580` (16:10 横屏) 日系二次元 2D 动漫治愈风房间背景，干净柔和深可可棕描边（`#3A2B28`）+ 温暖清透平涂赛璐璐光影；\n"
                    f"  - 上方 72% (`y: 0~420`) 集中呈现核心窗景、墙面、书架、灯光与氛围摆件；下方 28% (`y > 420`) 保持简洁柔和留白（会被前景书桌遮挡）。\n"
                    f"❌ 严禁包含（STRICTLY EXCLUDE）：\n"
                    f"  - 严禁出现任何人物、动物角色或剪影；\n"
                    f"  - 严禁画前景电脑桌、键盘、鼠标、椅子或近景显示器；\n"
                    f"  - 严禁文字、水印、写实照片质感，严禁直接复用原始照片。\n\n"
                    f"【强制执行步骤（必须使用内置 `$imagegen` 技能与内置 `image_gen` 工具，严禁调用外部生图模型或外部 API！）】：\n"
                    f"1. **读取协议（MCP 优先，支持本地 HTTP 等价回退）**：优先调用 `deskmate_get_pack_protocol`；若未挂载 MCP 工具，直接请求 `GET {hub_url}/api/protocol` 获取 `deskmate.pack/v3` 与 `imageToCartoonRules.sceneStylization`。\n"
                    f"2. **加载参考图进入上下文**：先调用内置 `view_image` 查看本地参考图 `{reference_scene_path}`，提取空间主题、布局、主色调与灯光氛围。\n"
                    f"3. **仅使用内置 `$imagegen` 技能与内置 `image_gen` 工具重绘**：调用 ChatGPT Desktop 内置 `image_gen` 工具生成 16:10 横屏无人治愈系卡通场景（**严禁调用外部生成模型、外部 OpenAI Images API 或 CLI 脚本回退！**），并用 `view_image` 亲自查看 `$CODEX_HOME/generated_images/...` 中的成品确认干净温暖无穿帮。\n"
                    f"4. 组装合法 `deskmate.pack/v3` manifest（`id: \"{slug}\"`, `kind: \"scene\"`, `scene.background` 直接填生成的本地 PNG 绝对路径，匹配 `scene.ambientEffect` 与 `scene.boardTheme`，不要包含 `avatar` 字段）。\n"
                    f"5. 直接调用 `deskmate_install_pack(manifest, activate=true)`（若未挂载 MCP 工具，直接 `POST {hub_url}/api/packs`，无需手动写 `{pack_dir}`，Hub 会自动复制图片、写入 `pack.json` 并秒级热加载）！安装成功后用一句简短确认结束本轮；若用户后续在同一会话中继续微调或重绘该场景，**务必继续复用同一个 `id: \"{slug}\"` 原地覆盖更新，严禁新建冗余场景 ID**。"
                )
            else:
                task_title = "覆盖重绘软萌套装" if ow_clean else "参考图转软萌卡通套装"
                idea_clean = task_title
                prompt = (
                    f"【DeskMate 标准化图生卡通任务 · deskmate.pack/v3 · 模式: BUNDLE】\n"
                    f"本任务无自由文本 Prompt，请严格按 `deskmate.pack/v3` 纯正日系二次元 Q 版动漫平涂赛璐璐风与统一无臂骨骼规范执行，直接完成自检并热加载生效！\n\n"
                    f"【输入参考图（严禁直接复用原图）】：\n"
                    f"- referenceAvatarPath: `{reference_avatar_path}`\n"
                    f"- referenceScenePath: `{reference_scene_path}`\n"
                    f"- targetPackId: `{slug}`\n"
                    f"- targetPackDir: `{pack_dir}`\n"
                    f"- localHubUrl: `{hub_url}`（若本会话未挂载 MCP 工具，直接用等价 HTTP 接口，严禁因缺少 MCP 工具而中止任务！）\n"
                    f"{overwrite_note}\n"
                    f"【强制执行步骤（必须使用内置 `$imagegen` 技能与内置 `image_gen` 工具，严禁调用外部生图模型或外部 API！）】：\n"
                    f"1. 优先调用 `deskmate_get_pack_protocol`（若未挂载 MCP 工具，直接 `GET {hub_url}/api/protocol`）读取 `deskmate.pack/v3` 与 `rigArchetypes`。\n"
                    f"2. 先调用内置 `view_image` 分别查看头像与场景参考图提取特征，再**仅使用 ChatGPT Desktop 内置 `$imagegen` 技能与内置 `image_gen` 工具**（严禁调用外部生成模型、外部 OpenAI Images API 或 CLI 脚本回退）分别重绘：\n"
                    f"   - 形象图（**必做全套 3 张：`default` + `happy` + `error`，缺一不可**）：4:5 竖版透明底纯正日系二次元 2D 动漫 Q 版严格无臂清秀迷你上半身立绘（干净矢量感二次元线稿 + 平涂赛璐璐、大头小身、仅头+脖颈+纤巧窄肩+平直干净中央迷你躯干至底部，绝对无手臂无手部、躯干明显窄于头部约 `0.45~0.78×` 头宽、严禁儿童绘本/水彩/毛绒笔触、严禁宽肩或前凸桶状胸、`#3A2B28` 柔和描边；`happy` 开心笑眼与 `error` 报错慌张基于 `default` 保持同造型同构图仅换表情；不要生成独立手臂 PNG，由 DeskMate v3 `rigMode: \"unified_chibi\"` 统一驱动并填写完整 `outfit` 配色与 `sleeveStyle`/`handStyle`/`outlineColor`）；\n"
                    f"   - 场景图：16:10 横屏无人且无前景电脑桌的治愈系卡通场景背景。\n"
                    f"3. 调用 `view_image` 亲自查看自检全部成品图，将生成图的绝对路径直接填入合法的 `deskmate.pack/v3` manifest（`id: \"{slug}\"`, `kind: \"bundle\"`），直接调用 `deskmate_install_pack(manifest, activate=true)`（若未挂载 MCP 工具，直接 `POST {hub_url}/api/packs`）自动复制素材、写入 `pack.json` 并检查返回的 `qaReport` 热加载生效！若用户后续在同一会话中继续微调或重绘此角色/场景，**务必继续复用同一个 `id: \"{slug}\"` 原地覆盖更新，严禁新建冗余 ID**。"
                )
        else:
            idea_clean = str(idea or "").strip() or "一套 DeskMate Soft Chibi 软萌卡通定制包"
            task_title = f"定制桌伴: {idea_clean[:12]}"
            parts = []
            if want_character:
                parts.append("必做生成全套 3 张 4:5 竖版透明底纯正日系二次元 2D 动漫 Q 版平涂赛璐璐严格无臂清秀迷你上半身表情立绘 PNG（default + happy + error 缺一不可，happy/error 基于 default 保持同造型同构图仅换表情；大头小身、无臂躯干窄于头宽约 0.45~0.78×、严禁儿童绘本/水彩/毛绒笔触、严禁宽肩胸凸），使用 rigMode='unified_chibi' 并填写完整 outfit 配色与 sleeveStyle/handStyle/outlineColor")
            if want_scene:
                parts.append("生成 16:10 横屏日系二次元 2D 动漫无人房间背景 PNG（上方 72% 主景，下方留给书桌）")
            if want_animations:
                parts.append("设计 2 个声明式 `customAnimations` JSON 互动动作")
            prompt = (
                f"【DeskMate 标准化定制任务 · deskmate.pack/v3】\n"
                f"目标主题：{idea_clean}\n"
                f"目标包 ID：`{slug}`（安装器将自动本地化素材并写入 `{pack_dir}`）\n"
                f"本地 Hub：`{hub_url}`（未挂载 MCP 时直接用等价 HTTP 接口，严禁中止任务）\n"
                f"定制清单：\n- " + "\n- ".join(parts) + "\n\n"
                f"请严格执行（**必须仅使用 ChatGPT Desktop 内置 `$imagegen` 技能与内置 `image_gen` 工具，严禁调用外部生图模型或外部 API！**）：\n"
                f"1. 优先调用 `deskmate_get_pack_protocol`（若未挂载 MCP 工具，直接 `GET {hub_url}/api/protocol`）确认 `deskmate.pack/v3` 与纯正日系二次元 Q 版统一无臂骨骼规范。\n"
                f"2. 使用 ChatGPT Desktop 内置 `$imagegen` 技能与内置 `image_gen` 工具生成对应纯正日系二次元 2D 动漫平涂赛璐璐素材（Prompt 务必明确 `pure Japanese 2D anime chibi, clean anime lineart, flat cel shading, big head, slender narrow-shouldered mini upper body, NO children's picture-book/watercolor/fur texture`），调用 `view_image` 亲自查看自检。\n"
                f"3. 将生成图的本地绝对路径直接填入合法的 `deskmate.pack/v3` manifest（`id: \"{slug}\"`），调用 `deskmate_install_pack(manifest, activate=true)`（若未挂载 MCP 工具，直接 `POST {hub_url}/api/packs`）自动复制素材并热加载生效！若用户后续在同一会话中继续优化此角色/背景，**务必继续复用同一个 `id: \"{slug}\"` 原地覆盖更新，严禁新建冗余 ID**。"
            )

        if is_ref_avatar or (not is_image_to_cartoon and want_character):
            prompt += "\n" + AVATAR_REVIEW_RULE
        task_token = uuid.uuid4().hex
        if is_image_to_cartoon:
            prompt += f"\nDeskMate task {task_token}"

        # ChatGPT Desktop first: queue full v3 task into inbox BEFORE opening codex://threads/new?prompt=...
        # so zero race condition can occur between deep link activation and inbox polling!
        # (Do NOT silently spawn headless `codex exec` CLI unless explicitly opted in via DESKMATE_USE_CLI_EXEC=1!)
        launched_agent = None
        if os.environ.get("DESKMATE_USE_CLI_EXEC") == "1":
            launched_agent = self._auto_launch_cli_agent(prompt, target_platform="codex", ephemeral=is_image_to_cartoon)

        is_auto = bool(launched_agent)
        if is_image_to_cartoon:
            # Track ephemeral ChatGPT Desktop / Codex image-to-cartoon thread for automatic post-install cleanup!
            with self._lock:
                self._ephemeral_active[slug] = {
                    "platform": "codex",
                    "conversationId": None,
                    "taskToken": task_token,
                    "cliEphemeral": launched_agent == "codex-ephemeral",
                    "packId": slug,
                    "title": task_title,
                    "createdAt": time.time(),
                }
                self._save_ephemeral_convs_locked()

        item = {
            "id": f"cocreate-{int(time.time() * 1000)}",
            "mode": "image-to-cartoon" if is_image_to_cartoon else "co-create",
            "sessionId": slug,
            "title": task_title,
            "idea": idea_clean,
            "packId": slug,
            "packDir": str(pack_dir),
            "referenceAvatarPath": reference_avatar_path,
            "referenceScenePath": reference_scene_path,
            "prompt": prompt,
            "createdConversationId": None,
            "hostPlatform": "codex",
            "launchedAgent": launched_agent,
            "autoStarted": is_auto,
            "deepLinkOpened": False,
            "deepLinkUri": None,
            "queued": not is_auto,
            "deliveryMode": "auto_launched" if is_auto else "hook_or_clipboard",
            "needsSidecarEnable": False,
            "launchError": None,
            "createdAt": time.time(),
        }
        if not is_auto:
            with self._lock:
                self._inbox.append(item)
                if len(self._inbox) > 30:
                    self._inbox = self._inbox[-30:]

        deeplink_uri = None
        launched_via_deeplink = False
        auto_sent_desktop = False
        submit_detail = None
        if not launched_agent:
            if is_ref_avatar and not is_ref_scene:
                short_dl_prompt = (
                    f"请立即调用 deskmate 的 avatar_poll_inbox(clear=true) 读取我的「{task_title}」任务"
                    f"（packId: {slug}，参考图: {reference_avatar_path}），先用 view_image 查看参考图，仅使用内置 $imagegen 技能与内置 image_gen 工具（禁止调用外部生图模型或外部 API），严格按 deskmate.pack/v3 软萌无臂半身立绘规范生成并调用 deskmate_install_pack 热加载到桌伴！"
                )
            elif is_ref_scene and not is_ref_avatar:
                short_dl_prompt = (
                    f"请立即调用 deskmate 的 avatar_poll_inbox(clear=true) 读取我的「{task_title}」任务"
                    f"（packId: {slug}，参考图: {reference_scene_path}），先用 view_image 查看参考图，仅使用内置 $imagegen 技能与内置 image_gen 工具（禁止调用外部生图模型或外部 API），严格按 deskmate.pack/v3 无人卡通场景规范生成并调用 deskmate_install_pack 热加载到桌伴！"
                )
            else:
                short_dl_prompt = (
                    f"请立即调用 deskmate 的 avatar_poll_inbox(clear=true) 读取我的「{task_title}」任务"
                    f"（packId: {slug}），仅使用内置 $imagegen 技能与内置 image_gen 工具（禁止调用外部生图模型或外部 API），严格按 deskmate.pack/v3 规范生成并调用 deskmate_install_pack 热加载到桌伴！"
                )
            if is_image_to_cartoon:
                short_dl_prompt = short_dl_prompt.replace(f"packId: {slug}", f"packId: {slug}, DeskMate task {task_token}", 1)
            drv = _load_chatgpt_desktop_driver()
            opened, deeplink_uri = self._launch_chatgpt_desktop_deeplink(
                short_dl_prompt,
                bring_foreground=(drv is None),
            )
            if opened:
                launched_via_deeplink = True
                if drv is not None:
                    try:
                        res_sub = drv.submit_new_thread_prompt(marker=slug, prompt_text=short_dl_prompt, timeout_sec=3.8)
                        submit_detail = res_sub
                        if isinstance(res_sub, dict) and res_sub.get("submitted"):
                            auto_sent_desktop = True
                    except Exception as exc:
                        self._last_launch_error = str(exc)

        if auto_sent_desktop:
            is_auto = True
            launched_agent = "chatgpt-desktop"
            item["launchedAgent"] = launched_agent
            item["autoStarted"] = True
            item["needsInboxDelivery"] = True
            item["queued"] = False

        item["deepLinkOpened"] = launched_via_deeplink
        item["deepLinkUri"] = deeplink_uri
        item["submitResult"] = submit_detail
        item["deliveryMode"] = (
            "desktop_auto_sent" if auto_sent_desktop else (
                "auto_launched" if is_auto else (
                    "codex_deeplink" if launched_via_deeplink else "hook_or_clipboard"
                )
            )
        )
        item["launchError"] = None if (is_auto or launched_via_deeplink) else self._last_launch_error

        with self._lock:
            already_claimed = item["id"] in self._claimed_inbox_ids

        expected_lbl = "ChatGPT Desktop"
        if already_claimed:
            # Real ChatGPT Desktop session ALREADY claimed this inbox item while submit_new_thread_prompt verified!
            # Do NOT create a zombie synthetic placeholder cloud that would outlive the real session!
            pass
        elif is_auto:
            msg = f"🚀 已直接启动 {expected_lbl} 新会话进行图生卡通重绘！完成后将自动热加载生效并清理临时会话..."
            self.set_state(
                state="thinking",
                message=msg,
                session_id=slug,
                title=task_title[:16],
                brief=f"🚀 {expected_lbl} 新会话生图中...",
                status="running",
                source="co-create",
                pack_id=slug,
                inbox_id=item["id"] if item.get("needsInboxDelivery") else None,
                queued=False,
            )
        elif launched_via_deeplink:
            msg = f"🚀 已直接拉起 ChatGPT Desktop 新会话并填好「{task_title}」指令（按回车即可自动生成并热加载）~"
            self.set_state(
                state="thinking",
                message=msg,
                session_id=slug,
                title=task_title[:16],
                brief="🚀 已拉起 ChatGPT 新会话",
                status="running",
                source="co-create",
                pack_id=slug,
                inbox_id=item["id"],
                queued=True,
            )
        else:
            msg = f"📥 定制任务已就绪！在 {expected_lbl} 发送任意消息即可自动触发生成，或点击卡片内「复制指令」粘贴发送~"
            self.set_state(
                state="thinking",
                message=msg,
                session_id=slug,
                title=task_title[:16],
                brief=f"📥 待 {expected_lbl} 触发 · 可复制",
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
                    fts = float(ts["at"] if isinstance(ts, dict) else ts)
                    if fts >= cutoff:
                        cleaned[str(sid)] = fts
                        if not isinstance(ts, dict):
                            self._legacy_dismissals.add(sid)
                        elif ts.get("reason") == "completed":
                            self._dismissed_completed.add(sid)
                        elif ts.get("reason") == "stopped":
                            self._family_stops[sid] = fts
                        elif ts.get("parent"):
                            self._hidden_children[sid] = ts["parent"]
                            if ts.get("resumedAt"):
                                self._family_resumed_at[ts["parent"]] = ts["resumedAt"]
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
            self._dismissed_sessions_path.parent.mkdir(parents=True, exist_ok=True)
            records = {}
            for sid, ts in pruned.items():
                root = self._hidden_children.get(sid)
                if root:
                    records[sid] = {"at": ts, "parent": root, "resumedAt": self._family_resumed_at.get(root)}
                elif sid in self._family_stops:
                    records[sid] = {"at": ts, "reason": "stopped"}
                elif sid in self._dismissed_completed:
                    records[sid] = {"at": ts, "reason": "completed"}
                else:
                    records[sid] = ts if sid in self._legacy_dismissals else {"at": ts}
            _atomic_write_text(self._dismissed_sessions_path, json.dumps(records, ensure_ascii=False, indent=2))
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
                    self._dismissed_completed.add(sid)
                    self._clear_session_tool_tracking_locked(sid)
                    self._deferred_transitions.pop(sid, None)
                    self._state_hold.pop(sid, None)
                    self._last_synced_sig.pop(sid, None)
                    cleared.append(sid)
            if done_ids:
                self._save_dismissed_mtimes_locked()
                self._follow_remaining_work_locked(f"已一键清理 {len(cleared)} 个已完成会话，清爽~")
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
                    self._start_due_archives()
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
                if self._hidden_work_locked(sid) or self._is_session_cancel_requested_locked(sid, now=now)[0] is not None:
                    self._deferred_transitions.pop(sid, None)
                    continue
                cur_sess = self.sessions.get(sid)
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

            # Auto-retire orphaned synthetic co-create/file-drop placeholder clouds so they NEVER spin forever
            stale_synth_events = []
            for s_sid, s_obj in list(self.sessions.items()):
                if s_obj.get("status") != "running" or s_obj.get("queued"):
                    continue
                is_synth = (
                    s_obj.get("source") in ("co-create", "file-drop")
                    or str(s_sid).startswith(("avatar-", "scene-", "custom-", "drop-"))
                )
                if not is_synth:
                    continue
                s_age = now - float(s_obj.get("updatedAt") or now)
                s_pk = str(s_obj.get("packId") or "")
                ephem_gone = bool(
                    s_pk
                    and s_obj.get("source") == "co-create"
                    and s_age >= 6.0
                    and (s_pk not in self._ephemeral_active)
                    and (s_pk not in self.packs)
                )
                if (s_age >= 45.0 and s_pk not in self._ephemeral_active) or ephem_gone:
                    self.sessions.pop(s_sid, None)
                    self._dismissed_mtimes[s_sid] = now
                    self._state_hold.pop(s_sid, None)
                    self._deferred_transitions.pop(s_sid, None)
                    stale_synth_events.append({
                        "sessionId": s_sid,
                        "packId": s_pk or s_sid,
                        "title": s_obj.get("title") or "定制任务",
                        "reason": "failed",
                        "message": "⚠️ 本次定制任务未继续响应，已自动停止动画~",
                    })
            if stale_synth_events:
                self._save_dismissed_mtimes_locked()
                if self.active_session_id and self.active_session_id not in self.sessions:
                    if self.sessions:
                        top_s = max(self.sessions.values(), key=lambda x: x["zOrder"])
                        self.active_session_id = top_s["id"]
                        self.current["state"] = top_s["state"]
                        self.current["sessionId"] = top_s["id"]
                    else:
                        self.active_session_id = None
                        self.current["state"] = "idle"
                        self.current["message"] = "⚠️ 定制任务已结束，恢复待命~"
                        self.current["sessionId"] = "default"
                    self.current["updatedAt"] = now
                emitted.append((dict(self.current), self._sessions_payload_locked()))

            # Active Work Momentum Engine: keep running sessions lively & expressive instead of freezing in 'thinking'!
            # Only triggers on REAL active sessions (NEVER synthetic co-create/file-drop placeholder clouds!)
            # when the focused running session has sat idle in thinking (>=3.8s) or one state (>=6.8s)
            # with NO pending deferred queue, NO active tool hold, and NOT waiting for user approval.
            momentum_snap = None
            momentum_sess_snap = None
            active_sid = self.active_session_id
            active_sess = self.sessions.get(active_sid) if active_sid else None
            active_is_synth = bool(
                active_sess
                and (
                    active_sess.get("source") in ("co-create", "file-drop")
                    or str(active_sid or "").startswith(("avatar-", "scene-", "custom-", "drop-"))
                )
            )
            if (
                active_sess
                and not active_is_synth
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
                if cur_state == "error" and (now - cur_upd) >= 6.0 and manual_age >= 6.0:
                    self.current["state"] = "idle"
                    self.current["message"] = "已停止当前动画，随时待命~"
                    self.current["source"] = "hub"
                    self.current["updatedAt"] = now
                    idle_snap = dict(self.current)
                    idle_snap["silent"] = True
                elif relax_sec > 0 and cur_state == "success" and (now - cur_upd) >= relax_sec and manual_age >= max(relax_sec, 25.0):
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

        for ev_st in stale_synth_events:
            self.broadcast("task_cancelled", ev_st)
            self.broadcast("session_dismissed", {"sessionId": ev_st["sessionId"], "reason": "failed"})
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

    def _stale_turn_locked(self, sid, turn_id, new_prompt=False):
        if not turn_id:
            return False
        current = (self.sessions.get(sid) or {}).get("turnId")
        return ((sid, turn_id) in self._retired_turns or
                (not new_prompt and current is not None and current != turn_id))

    def _retire_turn_locked(self, sid, turn_id):
        if turn_id:
            self._retired_turns[sid, turn_id] = True
            if len(self._retired_turns) > 512:
                self._retired_turns.popitem(last=False)

    def _hidden_work_locked(self, sid, submitted=0):
        sid = self._norm_cancel_sid(sid)
        if sid in self._family_stops:
            if submitted <= self._family_stops[sid]:
                return True
            self._family_stops.pop(sid)
            self._family_resumed_at[sid] = submitted
        root = self._hidden_children.get(sid)
        if root and root not in self._family_stops and submitted and submitted >= self._family_resumed_at.get(root, float("inf")):
            self._hidden_children.pop(sid)
            root = None
        if root:
            return True
        seen = {sid}
        parent = self._thread_parents.get(sid)
        while parent and parent not in seen:
            seen.add(parent)
            if parent in self._family_stops or parent in self._hidden_children:
                self._hidden_children[sid] = self._hidden_children.get(parent, parent)
                return True
            parent = self._thread_parents.get(parent)
        return False

    def _remove_hidden_children_locked(self):
        removed = []
        for sid in list(self.sessions):
            if self._norm_cancel_sid(sid) in self._family_stops or not self._hidden_work_locked(sid):
                continue
            self.sessions.pop(sid)
            self._dismissed_mtimes[sid] = time.time()
            self._clear_session_tool_tracking_locked(sid)
            self._deferred_transitions.pop(sid, None)
            self._state_hold.pop(sid, None)
            self._recent_error_ts.pop(sid, None)
            self._session_context.pop(sid, None)
            self._last_synced_sig.pop(sid, None)
            removed.append(sid)
        return removed

    def _follow_remaining_work_locked(self, idle_message):
        active = self.sessions.get(self.active_session_id)
        if not active or active.get("status") != "running" or active.get("queued"):
            active = max((s for s in self.sessions.values() if s.get("status") == "running" and not s.get("queued")),
                         key=lambda s: (s.get("state") == "waiting", s["zOrder"]), default=None)
        self.active_session_id = active["id"] if active else None
        self.current.update(
            state=active["state"] if active else "idle", sessionId=self.active_session_id or "default",
            message=(active.get("message") or active.get("brief")) if active else idle_message,
            progress=active.get("progress", 0) if active else 0, source=active.get("source") if active else "hub",
            updatedAt=time.time(),
        )

    def _norm_cancel_sid(self, sid):
        raw = str(sid or "").strip()
        if raw.startswith("chatgpt:"):
            return raw[len("chatgpt:"):]
        return raw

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
                pref = f"chatgpt:{rid}"
                if pref in self._dismissed_mtimes:
                    self._dismissed_mtimes.pop(pref, None)
                    dismissed_changed = True
            if dismissed_changed:
                self._save_dismissed_mtimes_locked()
        return bool(removed_keys)

    def is_session_cancel_requested(
        self,
        session_id,
        consume=False,
        event_name=None,
        turn_steps=None,
        invocation_num=None,
        turn_id=None,
    ):
        sid = str(session_id or "").strip()
        if not sid or sid == "default":
            return {"cancel": False}
        now = time.time()
        ev_l = str(event_name or "").strip().lower()
        with self._lock:
            key, entry = self._is_session_cancel_requested_locked(sid, now=now)
            if not key or not entry:
                return {"cancel": False}
            if turn_id and entry.get("turnId") and turn_id != entry["turnId"]:
                return {"cancel": False}

            # Distinguish a continuation within the cancelled turn from a brand-new turn
            # from a brand-new user prompt (so future user messages are NEVER deadlocked!).
            if ev_l == "preinvocation":
                saved_steps = entry.get("turnSteps")
                parsed_steps = None
                if turn_steps is not None and str(turn_steps).strip() != "":
                    try:
                        parsed_steps = int(turn_steps)
                    except Exception:
                        parsed_steps = None
                parsed_inv = None
                if invocation_num is not None and str(invocation_num).strip() != "":
                    try:
                        parsed_inv = int(invocation_num)
                    except Exception:
                        parsed_inv = None

                is_same_turn = False
                if parsed_inv is not None:
                    is_same_turn = parsed_inv >= 1
                elif saved_steps is not None and parsed_steps is not None:
                    is_same_turn = parsed_steps <= int(saved_steps)

                if not is_same_turn:
                    self._clear_session_cancel_locked(sid, clear_dismissed=True)
                    return {"cancel": False, "cleared": True}

            res = {
                "cancel": True,
                "requestedAt": entry["requestedAt"],
                "sessionId": key,
                "hostSessionId": entry.get("hostSessionId") or key,
                "title": entry.get("title") or "",
                "reason": "⏸ 已从 DeskMate 取消并暂停当前任务，随时可发送新指令继续。",
            }
            if consume:
                h_sid = str(entry.get("hostSessionId") or "").strip()
                self._clear_session_cancel_locked(sid, clear_dismissed=False)
                grace = float(entry.get("requestedAt") or now)
                self._dismissed_mtimes[key] = max(float(self._dismissed_mtimes.get(key) or 0), grace)
                self._dismissed_mtimes[sid] = max(float(self._dismissed_mtimes.get(sid) or 0), grace)
                if h_sid:
                    self._dismissed_mtimes[h_sid] = max(float(self._dismissed_mtimes.get(h_sid) or 0), grace)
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
                if self._hidden_work_locked(sid) or self._is_session_cancel_requested_locked(sid, now=now)[0] is not None:
                    self._clear_session_tool_tracking_locked(sid)
                    continue
                sess = self.sessions.get(sid)
                if sess and sess.get("status") in ("completed", "error"):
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
        with self._pack_ops:
            self._rescan_changed_packs()

    def _rescan_changed_packs(self):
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
                    self._archive_jobs = raw.get("pendingArchives") or {}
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
                "pendingArchives": self._archive_jobs,
                "cleaned": cleaned_list,
            }
            _atomic_write_text(self._ephemeral_convs_path,
                json.dumps(payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    def _resolve_ephemeral_pack_locked(self, sid, pack_id=None, text_hint=None):
        """Find the active ephemeral co-create packId associated with a real or synthetic session ID."""
        if not self._ephemeral_active:
            return None
        cand_pk = str(pack_id or "").strip()
        if cand_pk and cand_pk in self._ephemeral_active:
            return cand_pk
        sid_s = str(sid or "").strip()
        if sid_s and sid_s in self._ephemeral_active:
            return sid_s
        sess = self.sessions.get(sid_s) if sid_s else None
        if sess:
            s_pk = str(sess.get("packId") or "").strip()
            if s_pk and s_pk in self._ephemeral_active:
                return s_pk
        if sid_s:
            for pk, info in self._ephemeral_active.items():
                if str((info or {}).get("conversationId") or "").strip() == sid_s:
                    return pk
            for pk, mapped_sid in self._claimed_pack_ids.items():
                if str(mapped_sid or "").strip() == sid_s and pk in self._ephemeral_active:
                    return pk
        hint = " ".join(
            str(x or "")
            for x in (
                text_hint,
                (sess or {}).get("title"),
                (sess or {}).get("message"),
                (sess or {}).get("brief"),
            )
        )
        if hint:
            m_pk = re.search(r"packId\s*:\s*([a-zA-Z0-9_-]+)", hint)
            if m_pk and m_pk.group(1) in self._ephemeral_active:
                return m_pk.group(1)
            for pk in self._ephemeral_active.keys():
                if pk and re.search(r"(?<![\w-])" + re.escape(pk) + r"(?![\w-])", hint):
                    return pk
        return None

    def _finalize_unproduced_co_create_locked(self, sid, pack_id, now, reason_msg=None):
        """When a co-create session terminates WITHOUT installing pack_id into self.packs,
        stop all animations cleanly, evict any lingering synthetic cloud, and return events to broadcast."""
        pk = str(pack_id or "").strip()
        if pk not in self._ephemeral_active:
            return None
        info = self._ephemeral_active.pop(pk, None)
        if info is not None:
            self._queue_archive_locked(pk, info, "failed")
            self._save_ephemeral_convs_locked()
        self._claimed_pack_ids.pop(pk, None)

        dismissed_synth = None
        if pk in self.sessions and pk != sid:
            self.sessions.pop(pk, None)
            self._dismissed_mtimes[pk] = now
            self._state_hold.pop(pk, None)
            self._deferred_transitions.pop(pk, None)
            self._clear_session_tool_tracking_locked(pk)
            dismissed_synth = pk

        if sid:
            self._state_hold.pop(sid, None)
            self._deferred_transitions.pop(sid, None)
            self._clear_session_tool_tracking_locked(sid)
            if sid == pk and sid in self.sessions:
                self.sessions.pop(sid, None)
                self._dismissed_mtimes[sid] = now
                dismissed_synth = sid

        self._save_dismissed_mtimes_locked()
        title = (info or {}).get("title") or "定制任务"
        fail_msg = reason_msg or "⚠️ 定制生成未完成（生图工具不可用或已终止），已停止动画~"

        # Update the real session cloud (if present) to error status and schedule rapid return to idle
        if sid and sid in self.sessions:
            s_obj = self.sessions[sid]
            s_obj["state"] = "error"
            s_obj["status"] = "error"
            s_obj["queued"] = False
            s_obj["brief"] = "⚠️ 生成未完成 · 已停止"
            s_obj["message"] = fail_msg
            s_obj["updatedAt"] = now

        if self.active_session_id == pk and pk not in self.sessions:
            if sid and sid in self.sessions:
                self.active_session_id = sid
            elif self.sessions:
                top_s = max(self.sessions.values(), key=lambda x: x["zOrder"])
                self.active_session_id = top_s["id"]
            else:
                self.active_session_id = None

        has_other_running = any(
            (k != sid and s.get("status") == "running" and not s.get("queued"))
            for k, s in self.sessions.items()
        )
        if not has_other_running:
            self.current["state"] = "error"
            self.current["message"] = fail_msg
            self.current["source"] = "co-create"
            self.current["sessionId"] = sid if (sid and sid in self.sessions) else "default"
            self.current["updatedAt"] = now
            # Relax cleanly from error -> idle after 3.5s so character NEVER keeps looping animation!
            target_relax_sid = sid if (sid and sid in self.sessions) else None
            if target_relax_sid:
                self._deferred_transitions[target_relax_sid] = [
                    {
                        "readyAt": now + 3.5,
                        "state": "idle",
                        "brief": "⚠️ 生成未完成 · 点我收起",
                        "message": "定制生成已停止，随时可重试~",
                        "status": "error",
                        "title": (self.sessions[target_relax_sid].get("title") or title),
                        "source": "co-create",
                        "progress": 0,
                        "silent": True,
                        "dwellSec": 0.0,
                        "priority": 10,
                    }
                ]

        return {
            "cancelEvt": {
                "sessionId": sid or pk,
                "packId": pk,
                "title": title,
                "reason": "failed",
                "message": fail_msg,
            },
            "dismissedSynth": dismissed_synth,
            "stateSnap": dict(self.current),
            "sessionsSnap": self._sessions_payload_locked(),
        }

    def _find_archive_target(self, job):
        """Require a root rollout whose first actual user prompt belongs to this launch."""
        cid, pk = job.get("conversationId"), job["packId"]
        token = job.get("taskToken")
        for home in _get_codex_homes():
            for folder in ("sessions", "archived_sessions"):
                root = home / folder
                pattern = f"*{cid}.jsonl" if not token and cid and _UUID_RE.fullmatch(str(cid)) else "*.jsonl"
                for path in root.rglob(pattern):
                    try:
                        if path.stat().st_mtime < job["createdAt"] - 20:
                            continue
                        with path.open("rb") as stream:
                            meta = json.loads(stream.readline())
                            payload = meta.get("payload") or {}
                            tid = payload.get("id", "")
                            if (meta.get("type") != "session_meta" or not _UUID_RE.fullmatch(tid)
                                    or (pattern != "*.jsonl" and cid != tid)
                                    or payload.get("parent_thread_id")
                                    or (isinstance(payload.get("source"), dict) and "subagent" in payload["source"])):
                                continue
                            started = _parse_iso_utc_ts(meta.get("timestamp")) or 0
                            if started and started < job["createdAt"] - 20:
                                continue
                            for line in stream:
                                prompt = _rollout_user_prompt(json.loads(line)).strip()
                                if not prompt or prompt.startswith(("# AGENTS.md instructions for ", "<environment_context>")):
                                    continue
                                if (prompt.startswith(("请立即调用 deskmate 的 avatar_poll_inbox", "【DeskMate 标准化图生卡通任务"))
                                        and re.search(r"(?<![\w-])" + re.escape(pk) + r"(?![\w-])", prompt)
                                        and (not token or f"DeskMate task {token}" in prompt)):
                                    return tid, path, home, folder == "archived_sessions"
                                break
                    except (ValueError, OSError, TypeError, AttributeError):
                        continue
        return None

    def _queue_archive_locked(self, pk, info, reason):
        key = info.get("taskToken") or f"{pk}-{info.get('createdAt', 0)}"
        if info.get("cliEphemeral"):
            return
        self._archive_jobs[key] = dict(info, packId=pk, createdAt=info.get("createdAt", time.time()),
                                       reason=reason, nextAttempt=time.time() + 2)

    def _start_due_archives(self):
        with self._lock:
            if self._archive_worker_running:
                return
            jobs = [(key, dict(job)) for key, job in self._archive_jobs.items()
                    if job.get("nextAttempt", 0) <= time.time()]
            if not jobs:
                return
            self._archive_worker_running = True

        def run():
            try:
                for key, job in jobs:
                    archived = False
                    try:
                        target = self._find_archive_target(job)
                        if target:
                            tid, path, home, archived = target
                            if not archived and _rollout_turn_ended(path):
                                _archive_codex_thread(tid, home)
                                archived = True
                    except (ValueError, RuntimeError, OSError) as exc:
                        job["lastError"] = str(exc)[:300]
                    with self._lock:
                        if archived:
                            self._archive_jobs.pop(key, None)
                            self._ephemeral_cleaned.add(tid)
                        else:
                            attempts = job.get("attempts", 0) + 1
                            job.update(attempts=attempts, nextAttempt=time.time() + min(3600, 2 ** min(12, attempts)))
                            self._archive_jobs[key] = job
                        self._save_ephemeral_convs_locked()
                    if archived:
                        self.broadcast("ephemeral_session_cleaned", dict(conversationId=tid, packId=job["packId"],
                                                                        reason=job["reason"], platform="codex"))
            finally:
                with self._lock:
                    self._archive_worker_running = False

        threading.Thread(target=run, daemon=True).start()

    def _schedule_cleanup_ephemeral_conversation(self, pack_id=None, conv_id=None, reason="completed"):
        """
        Clean up an ephemeral ChatGPT Desktop / Codex conversation created exclusively for
        DeskMate image-to-cartoon.
        Safety guarantee: NEVER deletes a user's regular conversation — only tracked entries in `_ephemeral_active`
        AND verified that the thread's FIRST user message is the DeskMate task prompt!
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

            self._queue_archive_locked(matched_pack_id, matched_info, reason)
            marker_id = target_conv_id or matched_pack_id
            if matched_pack_id:
                self._dismissed_mtimes[matched_pack_id] = now + 3600.0
                self._last_synced_sig.pop(matched_pack_id, None)
            self._save_dismissed_mtimes_locked()
            self._save_ephemeral_convs_locked()

            # Remove the ephemeral co-create cloud from DeskMate stage immediately!
            if self.sessions.pop(matched_pack_id, None) is not None:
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
            self.broadcast("session_dismissed", {"sessionId": matched_pack_id, "reason": reason})
            self.broadcast("sessions", sessions_snap)
            self.broadcast("state", state_snap)

        return None if matched_info.get("cliEphemeral") else marker_id

    def sync_real_sessions(self, force=False, include_dismissed=False):
        """Pull STRICTLY LIVE sessions from currently running ChatGPT Desktop / OpenAI Codex."""
        presence = _get_live_host_presence()
        codex_alive = bool(presence["codexAlive"]) if presence["enforced"] else True
        codex_pids = presence["codexPids"] if presence["enforced"] else None

        now_sync = time.time()
        if presence["enforced"]:
            if self._prev_host_alive.get("codex") is False and codex_alive:
                self._host_started_at["codex"] = now_sync
            self._prev_host_alive["codex"] = codex_alive

        codex_floor = max(self._started_at, self._host_started_at.get("codex", self._started_at))

        real_items = discover_real_local_sessions(
            max_age_sec=3600,
            limit=6,
            min_ts=codex_floor,
            include_codex=codex_alive,
            live_codex_pids=codex_pids,
        )
        parents = _codex_thread_parents() if self._family_stops else {}
        parents.update({it["id"]: it["parentSessionId"] for it in real_items if it.get("parentSessionId")})

        live_real_ids = {it["id"] for it in real_items}
        confirmed_running = {it["id"] for it in real_items if it.get("_confirmedLive") and it.get("status") == "running"}
        archived_sids = set()
        if codex_alive:
            with self._lock:
                tracked_entries = [
                    (
                        k,
                        str(s.get("hostSessionId") or (k[8:] if str(k).startswith("chatgpt:") else k)),
                        str(s.get("source") or ""),
                        float(s.get("updatedAt") or 0.0),
                    )
                    for k, s in self.sessions.items()
                    if not str(k or "").startswith(("avatar-", "scene-", "custom-", "drop-"))
                    and k != "default"
                    and not s.get("queued")
                ]
            if tracked_entries:
                archived_sids = _detect_archived_or_deleted_codex_sessions(
                    tracked_entries,
                    live_real_ids=live_real_ids,
                    live_codex_pids=codex_pids,
                )

        changed = False
        dismissed_dirty = False
        active_state_snap = None
        co_create_fail_evts = []
        dismissed_synth_ids = []
        archived_dismiss_ids = []
        now = time.time()
        with self._lock:
            # 1b. Immediately retire ANY session (running, waiting, completed, or error) archived/deleted in ChatGPT Desktop!
            self._thread_parents.update(parents)
            # A fresh parent turn can arrive in the same poll as its new children.
            for it in real_items:
                if self._norm_cancel_sid(it["id"]) in self._family_stops:
                    self._hidden_work_locked(it["id"], max(it.get("turnSummaryAt") or 0, it.get("_turnStartedAt") or 0))
            retired = self._remove_hidden_children_locked()
            if retired:
                dismissed_dirty = True
                if self.active_session_id in retired:
                    self._follow_remaining_work_locked("已停止，恢复待命~")
                    active_state_snap = dict(self.current)
                changed = True
            for arch_sid in archived_sids:
                arch_obj = self.sessions.get(arch_sid)
                if not arch_obj:
                    continue
                arch_host_sid = str(arch_obj.get("hostSessionId") or arch_sid)
                ephem_pk_arch = self._resolve_ephemeral_pack_locked(arch_sid)
                if ephem_pk_arch:
                    fres = self._finalize_unproduced_co_create_locked(arch_sid, ephem_pk_arch, now)
                    if fres:
                        co_create_fail_evts.append(fres["cancelEvt"])
                        if fres.get("dismissedSynth"):
                            dismissed_synth_ids.append(fres["dismissedSynth"])
                self.sessions.pop(arch_sid, None)
                self._archived_session_ids[arch_sid] = now
                self._archived_session_ids[arch_host_sid] = now
                self._dismissed_mtimes[arch_sid] = now + 5.0
                self._dismissed_mtimes[arch_host_sid] = now + 5.0
                self._clear_session_tool_tracking_locked(arch_sid)
                self._state_hold.pop(arch_sid, None)
                self._deferred_transitions.pop(arch_sid, None)
                self._last_synced_sig.pop(arch_sid, None)
                self._session_context.pop(arch_sid, None)
                dismissed_dirty = True
                archived_dismiss_ids.append(arch_sid)
                if self.active_session_id == arch_sid:
                    self.active_session_id = None
                changed = True
            # 1. Immediately prune bubbles belonging to ChatGPT Desktop / Codex if it exited
            if presence["enforced"] and not codex_alive:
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

            # 2. Prevent stale transcript-inferred "running" bubbles from staying stuck running forever
            for ex_sid, ex_obj in list(self.sessions.items()):
                if ex_obj.get("status") == "running" and ex_obj.get("source") in ("chatgpt-desktop", "codex", "codex-log"):
                    stale_limit = 600.0 if ex_obj.get("state") == "waiting" else 120.0
                    if ex_sid not in confirmed_running and (now - float(ex_obj.get("updatedAt") or 0)) > stale_limit:
                        ephem_pk_stale = self._resolve_ephemeral_pack_locked(ex_sid)
                        if ephem_pk_stale:
                            fres = self._finalize_unproduced_co_create_locked(ex_sid, ephem_pk_stale, now)
                            if fres:
                                co_create_fail_evts.append(fres["cancelEvt"])
                                if fres.get("dismissedSynth"):
                                    dismissed_synth_ids.append(fres["dismissedSynth"])
                                active_state_snap = fres["stateSnap"]
                                changed = True
                                continue
                        ex_obj["status"] = "completed"
                        ex_obj["state"] = "success"
                        ex_obj["progress"] = 100
                        ex_obj["brief"] = "✅ 本轮已完成"
                        ex_obj["updatedAt"] = now
                        self._clear_session_tool_tracking_locked(ex_sid)
                        self._state_hold.pop(ex_sid, None)
                        if self.active_session_id == ex_sid:
                            self.current["state"] = "success"
                            self.current["message"] = "本轮任务已完成~"
                            self.current["progress"] = 100
                            self.current["updatedAt"] = now
                            active_state_snap = dict(self.current)
                            active_state_snap["silent"] = True
                        changed = True

            # 3. Strict anti-history gate for ChatGPT Desktop / Codex
            for item in real_items:
                sid = item["id"]
                mtime = item.get("_mtime", item["updatedAt"])

                if sid in self._ephemeral_cleaned:
                    continue

                submitted = max(item.get("turnSummaryAt") or 0, item.get("_turnStartedAt") or 0)
                if self._hidden_work_locked(sid, submitted):
                    continue
                cancel_key, cancel_entry = self._is_session_cancel_requested_locked(sid, now=now)
                if cancel_key is not None:
                    if submitted <= cancel_entry["requestedAt"]:
                        continue
                    self._clear_session_cancel_locked(sid)

                dismissed_mt = self._dismissed_mtimes.get(sid)
                if not include_dismissed and dismissed_mt is not None:
                    new_turn = submitted > dismissed_mt if submitted else mtime > dismissed_mt + 1.0
                    recoverable = sid in self._dismissed_completed or sid in self._legacy_dismissals
                    resumed_work = (recoverable and item["status"] == "running" and item.get("_confirmedLive")
                                    and item.get("_lastWorkAt", 0) > dismissed_mt and not item.get("_aborted"))
                    if not (new_turn or resumed_work):
                        continue
                    self._dismissed_completed.discard(sid)
                    self._legacy_dismissals.discard(sid)
                    self._dismissed_mtimes.pop(sid, None)
                    dismissed_dirty = True
                elif include_dismissed and dismissed_mt is not None:
                    self._dismissed_mtimes.pop(sid, None)
                    dismissed_dirty = True

                if sid not in self.sessions:
                    if item.get("status") != "running":
                        if mtime < (codex_floor - 1.0):
                            continue
                    elif not item.get("_confirmedLive") and mtime < (codex_floor - 15.0):
                        continue

                existing = self.sessions.get(sid)
                if existing and _apply_turn_summary(existing, item.get("turnSummary"), item.get("turnSummaryAt", 0)):
                    # Publish new user input even while a tool animation has a dwell hold.
                    changed = True
                if existing and item.get("turnId") and submitted >= existing.get("turnSummaryAt", 0):
                    existing["turnId"] = item["turnId"]
                sig = (item["state"], item["brief"], item["status"], item["title"])
                if not force and self._last_synced_sig.get(sid) == sig and sid in self.sessions:
                    continue

                is_urgent_override = (item.get("state") == "waiting") or (item.get("brief") in ("⛔ 已取消", "⛔ 已停止")) or bool(item.get("_aborted"))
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

                # Bind detected co-create packId onto real session & evict synthetic placeholder cloud!
                ephem_pk = self._resolve_ephemeral_pack_locked(
                    sid,
                    pack_id=item.get("packId"),
                    text_hint=f"{item.get('title', '')} {item.get('message', '')} {item.get('brief', '')}",
                )
                if ephem_pk:
                    ep_info = self._ephemeral_active.get(ephem_pk)
                    if ep_info is not None and not ep_info.get("conversationId"):
                        ep_info["conversationId"] = sid
                        self._save_ephemeral_convs_locked()
                    self._claimed_pack_ids[ephem_pk] = sid
                    if ephem_pk in self.sessions and ephem_pk != sid:
                        self.sessions.pop(ephem_pk, None)
                        self._dismissed_mtimes[ephem_pk] = now
                        dismissed_dirty = True
                        dismissed_synth_ids.append(ephem_pk)
                        if self.active_session_id == ephem_pk:
                            self.active_session_id = sid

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
                    pack_id=ephem_pk or item.get("packId"),
                    host_session_id=item.get("hostSessionId") or sid,
                    host_platform="codex",
                )
                if existing is None:
                    _apply_turn_summary(self.sessions[sid], item.get("turnSummary"), item.get("turnSummaryAt", 0))
                    self.sessions[sid]["turnId"] = item.get("turnId")
                changed = True

                # If an ephemeral co-create session finished WITHOUT installing its pack, stop animations immediately!
                if ephem_pk and item.get("status") in ("completed", "error"):
                    fres = self._finalize_unproduced_co_create_locked(sid, ephem_pk, now)
                    if fres:
                        co_create_fail_evts.append(fres["cancelEvt"])
                        if fres.get("dismissedSynth"):
                            dismissed_synth_ids.append(fres["dismissedSynth"])
                        active_state_snap = fres["stateSnap"]
                        continue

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

            if self.active_session_id is None and self.sessions and changed:
                self._follow_remaining_work_locked("已恢复待命~")
                active_state_snap = dict(self.current, silent=True)
            elif not self.sessions and changed:
                self.current["state"] = "idle"
                self.current["message"] = "会话已归档，恢复待命~" if archived_dismiss_ids else "已恢复待命，摸口咖啡~"
                self.current["progress"] = 0
                self.current["sessionId"] = "default"
                self.current["updatedAt"] = now
                active_state_snap = dict(self.current)
                active_state_snap["silent"] = True

            if dismissed_dirty:
                self._save_dismissed_mtimes_locked()
            sessions_snap = self._sessions_payload_locked()

        for asid in archived_dismiss_ids:
            self.broadcast("session_dismissed", {"sessionId": asid, "reason": "archived"})
        for dsid in dismissed_synth_ids:
            self.broadcast("session_dismissed", {"sessionId": dsid, "reason": "claimed"})
        for fevt in co_create_fail_evts:
            self.broadcast("task_cancelled", fevt)
        if changed or force:
            self.broadcast("sessions", sessions_snap)
            if active_state_snap:
                self.broadcast("state", active_state_snap)
        return sessions_snap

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

        inferred_plat = host_platform or "codex"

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
            if status == "running" or (self.sessions.get(self.active_session_id) or {}).get("status") != "running":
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
        turn_id=None,
        parent_id=None,
    ):
        if state not in VALID_STATES:
            raise ValueError(f"Invalid state '{state}'. Valid states: {sorted(VALID_STATES)}")
        # Fast pre-lock tail read for Stop hook reply summary so we never hold _lock during disk I/O
        reply_snippet = _extract_latest_reply_snippet(transcript_path, max_len=24) if (finish_sequence and transcript_path) else ""
        now = time.time()
        src_l = str(source or "agent").strip().lower()
        is_hook_src = src_l in ("hook", "tool-hook")
        co_create_fail_res = None
        with self._lock:
            track_session = bool(session_id) or (len(self.sessions) > 0)
            sid = str(session_id) if session_id else (self.active_session_id or "default")

            # Ignore trailing hooks fired during turn_aborted on a session the user just archived in ChatGPT Desktop!
            if parent_id and parent_id != sid:
                self._thread_parents[self._norm_cancel_sid(sid)] = self._norm_cancel_sid(parent_id)
            submitted = now if is_hook_src and state == "listening" and next_state == "thinking" else 0
            if self._stale_turn_locked(sid, turn_id, new_prompt=bool(submitted)):
                return dict(self.current)
            # UserPromptSubmit is a new-turn signal even when Windows gives two
            # consecutive events the same wall-clock timestamp.
            family_sid = self._norm_cancel_sid(sid)
            if submitted and family_sid in self._family_stops:
                _, stopped = self._is_session_cancel_requested_locked(sid, now=now)
                if turn_id and stopped and stopped.get("turnId") == turn_id:
                    return dict(self.current)
                self._family_stops.pop(family_sid)
                self._family_resumed_at[family_sid] = submitted
            if self._hidden_work_locked(sid, submitted):
                return dict(self.current)
            arch_ts = self._archived_session_ids.get(sid)
            if arch_ts is not None:
                if state == "listening" and is_hook_src:
                    # User explicitly unarchived & sent a brand new prompt on this thread
                    self._archived_session_ids.pop(sid, None)
                elif is_hook_src and (now - float(arch_ts)) <= 30.0:
                    return dict(self.current)
                elif (now - float(arch_ts)) > 30.0:
                    self._archived_session_ids.pop(sid, None)

            # If a Stop / completion / error hook fires for an ephemeral co-create session that did NOT
            # install its custom pack, terminate cleanly (error -> 3.5s -> idle) instead of playing confetti or looping!
            if (finish_sequence or status in ("completed", "error") or state in ("success", "error")) and src_l not in ("co-create",):
                ephem_pk_end = self._resolve_ephemeral_pack_locked(
                    sid,
                    pack_id=pack_id,
                    text_hint=f"{title or ''} {message or ''} {reply_snippet or ''}",
                )
                if ephem_pk_end:
                    if track_session and sid not in self.sessions:
                        self._upsert_session_locked(
                            sid,
                            "error",
                            title=title,
                            brief="⚠️ 生成未完成 · 已停止",
                            message="⚠️ 定制生成未完成（生图工具不可用或已终止）",
                            status="error",
                            source=source,
                            pack_id=ephem_pk_end,
                        )
                    co_create_fail_res = self._finalize_unproduced_co_create_locked(
                        sid,
                        ephem_pk_end,
                        now,
                        reason_msg=(f"⚠️ 定制未完成：{reply_snippet}" if reply_snippet else None),
                    )
                    if co_create_fail_res is not None:
                        snapshot = dict(co_create_fail_res["stateSnap"])
                        sessions_snap = co_create_fail_res["sessionsSnap"]

        if co_create_fail_res is not None:
            if co_create_fail_res.get("dismissedSynth"):
                self.broadcast("session_dismissed", {"sessionId": co_create_fail_res["dismissedSynth"], "reason": "failed"})
            self.broadcast("task_cancelled", co_create_fail_res["cancelEvt"])
            self.broadcast("state", snapshot)
            self.broadcast("sessions", sessions_snap)
            return snapshot

        with self._lock:
            track_session = bool(session_id) or (len(self.sessions) > 0)
            sid = str(session_id) if session_id else (self.active_session_id or "default")

            # Always cancel pending-tool watchdog when PostToolUse reports resolved_tool_id,
            if self._hidden_work_locked(sid) or self._stale_turn_locked(sid, turn_id, new_prompt=bool(submitted)):
                return dict(self.current)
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
                    ctx_s["lastTarget"] = str(title)[:14]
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
            if src_l not in ("hook", "tool-hook", "meta-hook", "momentum", "codex-log", "codex", "chatgpt-desktop", "hub"):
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
                if is_hook_src and state == "listening" and next_state == "thinking":
                    self._clear_session_cancel_locked(sid)
                    old_turn = self.sessions[sid].get("turnId")
                    if old_turn != turn_id:
                        self._retire_turn_locked(sid, old_turn)
                    self.sessions[sid]["turnId"] = turn_id
                    _apply_turn_summary(self.sessions[sid], title, now)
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
        parent_id=None,
        turn_id=None,
    ):
        sid = str(session_id or "default")
        now = time.time()
        base_tool = _tool_base_name(tool_name)
        is_sb_err = bool(error and _is_sandbox_permission_error(error, tool_name=tool_name, args=args))
        state, brief, speech_msg = classify_tool_call_rich(tool_name, args=args, error=error)
        is_meta_step = base_tool in ("update_steps", "update_focus")
        new_prio = 62 if is_meta_step else STATE_VISUAL_PRIORITY.get(state, 50)
        with self._lock:
            arch_ts = self._archived_session_ids.get(sid)
            if parent_id and parent_id != sid:
                self._thread_parents[self._norm_cancel_sid(sid)] = self._norm_cancel_sid(parent_id)
            if self._hidden_work_locked(sid) or self._stale_turn_locked(sid, turn_id):
                return dict(self.current)
            if arch_ts is not None and (now - float(arch_ts)) <= 30.0:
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
            turn_id=turn_id,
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
        """Switch ChatGPT Desktop / Codex to the clicked bubble's conversation via codex:// deep link."""
        target_host_sid = str(sess.get("hostSessionId") or sess.get("id") or "").strip()
        src = str(sess.get("source") or "").lower()

        if not target_host_sid or target_host_sid in ("default",) or target_host_sid.startswith(("drop-", "avatar-", "scene-", "custom-")):
            return {"hostSwitched": False, "hostSwitchMethod": "synthetic_task"}

        is_chat_mode = str(sess.get("id") or "").startswith("chatgpt:") or src == "chatgpt-desktop"
        if is_chat_mode and not target_host_sid.startswith("local-chatgpt:"):
            uri = f"codex://c/{quote(target_host_sid, safe='-_')}"
        else:
            uri = f"codex://threads/{quote(target_host_sid, safe='-_')}"
        opened = _open_os_uri(uri)
        if opened:
            try:
                threading.Timer(
                    0.18,
                    lambda: _bring_host_window_foreground("ChatGPT") or _bring_host_window_foreground("Codex"),
                ).start()
            except Exception:
                pass
        else:
            opened = _bring_host_window_foreground("ChatGPT") or _bring_host_window_foreground("Codex")
        return {
            "hostSwitched": bool(opened),
            "hostSwitchMethod": "codex_deeplink",
            "deepLinkUri": uri,
            "hostPlatform": "codex",
            "targetHostSessionId": target_host_sid,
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

    def _dismiss_session_locked(self, sid, turn_id=None):
        session = self.sessions.get(sid)
        if not session or session["status"] != "completed" or (turn_id and session.get("turnId") and session["turnId"] != turn_id):
            return None
        removed = self.sessions.pop(sid)
        now = time.time()
        self._dismissed_completed.add(sid)
        # Remember mtime persistently so watcher NEVER re-shows this completed session across restarts
        self._dismissed_mtimes[sid] = max(removed.get("updatedAt", 0) if removed else 0, now)
        self._save_dismissed_mtimes_locked()
        self._last_synced_sig.pop(sid, None)
        self._state_hold.pop(sid, None)
        self._deferred_transitions.pop(sid, None)
        self._recent_error_ts.pop(sid, None)
        self._session_context.pop(sid, None)
        self._clear_session_tool_tracking_locked(sid)
        self._follow_remaining_work_locked(f"「{removed['title']}」已验收收起，摸口咖啡~")
        return {
            "action": "dismissed",
            "dismissedId": sid,
            "stateSnap": dict(self.current),
            "sessionsSnap": self._sessions_payload_locked(),
        }

    def dismiss_session(self, session_id, turn_id=None):
        with self._lock:
            session = self.sessions.get(str(session_id))
            if session and (session["status"] != "completed" or (turn_id and session.get("turnId") and session["turnId"] != turn_id)):
                return {"action": "unchanged", **self._sessions_payload_locked()}
            res = self._dismiss_session_locked(str(session_id), turn_id)
        if not res:
            return None
        self.broadcast("session_dismissed", {"sessionId": res["dismissedId"]})
        self.broadcast("sessions", res["sessionsSnap"])
        self.broadcast("state", res["stateSnap"])
        return {"action": "dismissed", "dismissedId": res["dismissedId"], **res["sessionsSnap"]}

    def cancel_session_task(self, session_id, from_hook=False, turn_id=None, requested_at=None):
        """Cancel a queued or active task cloud, purge its pending inbox job, and arm per-session hook pause for active host sessions."""
        sid = str(session_id or "").strip()
        if not sid:
            return None
        now = time.time()
        confirmed_res = None
        broadcast_confirm_state = None
        parents = _codex_thread_parents()
        with self._lock:
            if from_hook:
                _, request = self._is_session_cancel_requested_locked(sid, now=now)
                current = self.sessions.get(sid) or self.sessions.get(f"chatgpt:{sid}") or request or {}
                if ((requested_at is not None and requested_at != (request or {}).get("requestedAt"))
                        or (turn_id and current.get("turnId") and turn_id != current["turnId"])):
                    return {"action": "stale_stop_ignored", "sessionId": sid, **self._sessions_payload_locked()}
            requested_pack = sid if sid in self._ephemeral_active and not from_hook else None
            if requested_pack:
                bound = (self._ephemeral_active[sid].get("conversationId") or self._claimed_pack_ids.get(sid))
                if bound and (bound in self.sessions or sid not in self.sessions):
                    sid = bound
            removed = self.sessions.pop(sid, None)
            if removed is None and sid != "default":
                # Also allow hooks sending bare hostSessionId to match prefixed session keys (e.g. chatgpt:<id>)
                q_norm = self._norm_cancel_sid(sid)
                for k in list(self.sessions.keys()):
                    cand = self.sessions.get(k) or {}
                    h_sid = str(cand.get("hostSessionId") or "").strip()
                    if h_sid == sid or cand.get("packId") == sid or self._norm_cancel_sid(k) == q_norm or (h_sid and self._norm_cancel_sid(h_sid) == q_norm):
                        removed = self.sessions.pop(k, None)
                        sid = k
                        break
            if not removed and requested_pack and sid != requested_pack:
                # The hook claimed this job before the transcript watcher published its first cloud.
                removed = {"id": sid, "hostSessionId": sid, "packId": requested_pack,
                           "title": requested_pack, "status": "running"}

            self._clear_session_tool_tracking_locked(sid)
            self._state_hold.pop(sid, None)
            self._deferred_transitions.pop(sid, None)
            self._recent_error_ts.pop(sid, None)
            self._thread_parents.update(parents)
            if removed or from_hook:
                self._retire_turn_locked(sid, (removed or {}).get("turnId") or turn_id)
                self._dismissed_completed.discard(sid)
                root = self._norm_cancel_sid((removed or {}).get("hostSessionId") or sid)
                self._family_stops.setdefault(root, now)
                # Remember children also when they are temporarily absent from the six visible clouds.
                for child in self._thread_parents:
                    self._hidden_work_locked(child)
            retired = self._remove_hidden_children_locked()
            target_pack_id = removed.get("packId") if removed else None
            target_inbox_id = removed.get("inboxId") if removed else None
            before_inbox = len(self._inbox)
            kept_inbox = []
            purged_items = []
            for it in self._inbox:
                match = (
                    it.get("sessionId") == sid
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
                self._clear_session_cancel_locked(sid, clear_dismissed=False)
                grace = float((prev_entry or {}).get("requestedAt") or now)
                self._dismissed_mtimes[sid] = max(float(self._dismissed_mtimes.get(sid) or 0), (removed.get("updatedAt", 0) if removed else 0), grace)
                if prev_key and prev_key != sid:
                    self._dismissed_mtimes[prev_key] = max(float(self._dismissed_mtimes.get(prev_key) or 0), grace)
                if removed and removed.get("hostSessionId"):
                    h_sid = str(removed["hostSessionId"])
                    self._dismissed_mtimes[h_sid] = max(float(self._dismissed_mtimes.get(h_sid) or 0), grace)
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
                    if retired:
                        self._follow_remaining_work_locked("已停止，恢复待命~")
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
                eff_pack_id = target_pack_id or (purged_items[0].get("packId") if purged_items else None)
                mapped_real_sid = None
                if eff_pack_id:
                    ep_entry = self._ephemeral_active.get(eff_pack_id)
                    if isinstance(ep_entry, dict) and ep_entry.get("conversationId"):
                        mapped_real_sid = str(ep_entry["conversationId"])
                    elif eff_pack_id in self._claimed_pack_ids:
                        mapped_real_sid = str(self._claimed_pack_ids[eff_pack_id])
                if mapped_real_sid and host_sid.startswith(("drop-", "avatar-", "scene-", "custom-")):
                    host_sid = mapped_real_sid

                is_synthetic_unstarted = (
                    host_sid == "default"
                    or host_sid.startswith(("drop-", "avatar-", "scene-", "custom-"))
                )
                was_running_non_queued = bool(
                    (not from_hook)
                    and removed
                    and (not is_queued)
                    and removed.get("status") == "running"
                )
                pause_requested = bool(was_running_non_queued and (not is_synthetic_unstarted))
                should_instant_stop = bool(was_running_non_queued and not is_synthetic_unstarted)
                need_switch_before_stop = bool(
                    should_instant_stop
                    and (not is_synthetic_unstarted)
                    and self._host_focused_session_id
                    and self._host_focused_session_id != host_sid
                )
                if pause_requested:
                    self._cancel_requested[sid] = {
                        "requestedAt": now,
                        "turnId": removed.get("turnId"),
                        "title": title,
                        "hostSessionId": host_sid,
                        "hostPlatform": host_plat,
                        "turnSteps": removed.get("turnSteps"),
                    }
                    if host_sid and host_sid != sid:
                        self._cancel_requested[host_sid] = dict(self._cancel_requested[sid])

                self._follow_remaining_work_locked(f"⛔ 已停止「{title}」，随时待命~")

                state_snap = dict(self.current)
                sessions_snap = self._sessions_payload_locked()
                cancel_evt = {
                    "sessionId": sid,
                    "hostSessionId": host_sid,
                    "hostPlatform": host_plat,
                    "packId": eff_pack_id or sid,
                    "title": title,
                    "purgedInboxCount": purged_count,
                    "pauseRequested": pause_requested,
                }

        if confirmed_res is not None:
            if broadcast_confirm_state is not None:
                self.broadcast("state", broadcast_confirm_state)
            if retired:
                self.broadcast("sessions", sessions_snap)
            return confirmed_res

        # Broadcast instant visual pop FIRST so DeskMate UI reacts in 0ms!
        self.broadcast("task_cancelled", cancel_evt)
        self.broadcast("session_dismissed", {"sessionId": sid, "reason": "paused" if pause_requested else "cancelled"})
        self.broadcast("sessions", sessions_snap)
        self.broadcast("state", state_snap)

        # Immediately trigger ChatGPT Desktop's live Stop button via UIA ("即点即停")!
        instant_stopped = False
        stop_detail = None
        if should_instant_stop:
            drv = _load_chatgpt_desktop_driver()
            if drv is not None:
                try:
                    stop_detail = drv.stop_active_turn(
                        target_thread_id=None if is_synthetic_unstarted else host_sid,
                        need_switch=need_switch_before_stop,
                        timeout_sec=1.2,
                    )
                    instant_stopped = bool(isinstance(stop_detail, dict) and stop_detail.get("stopped"))
                except Exception as exc:
                    stop_detail = {"stopped": False, "method": "error", "detail": str(exc)}

        # If this cancelled cloud belonged to an ephemeral co-create conversation, delete it from Codex too!
        self._schedule_cleanup_ephemeral_conversation(
            pack_id=target_pack_id,
            conv_id=host_sid if not is_synthetic_unstarted else sid,
            reason="cancelled",
        )
        return {
            "action": "cancelled",
            "instantStopped": instant_stopped,
            "stopDetail": stop_detail,
            **cancel_evt,
            **sessions_snap,
        }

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
        Handle files or text dropped/pasted onto the floating desktop avatar in ChatGPT Desktop / Codex.
        mode: 'new' (start new session) | 'continue' (continue inside active session)
        """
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

        launched_agent = None
        deeplink_uri = None
        launched_via_deeplink = False
        auto_sent_desktop = False
        pasted_desktop = False
        submit_detail = None

        if mode == "new" and os.environ.get("DESKMATE_USE_CLI_EXEC") == "1":
            launched_agent = self._auto_launch_cli_agent(prompt, target_platform="codex")

        is_auto = bool(launched_agent)
        drop_id = uuid.uuid4().hex
        target_sid = f"drop-{drop_id}"
        if mode == "continue":
            with self._lock:
                candidates = [session_id, self._host_focused_session_id, self.active_session_id]
                candidates.extend(s["id"] for s in sorted(self.sessions.values(), key=lambda s: s["zOrder"], reverse=True))
                target_sid = "default"
                for candidate in candidates:
                    if not candidate or candidate == "default":
                        continue
                    sess = self.sessions.get(candidate) or self.sessions.get(f"chatgpt:{candidate}") or {}
                    if sess.get("queued") or sess.get("status") == "queued" or sess.get("packId") == candidate:
                        continue
                    if str(candidate).startswith(("drop-", "avatar-", "scene-", "custom-")):
                        continue
                    target_sid = sess.get("id") or candidate
                    break

        item = {
            "id": f"inbox-{drop_id}",
            "mode": mode,
            "source": "file-drop",
            "sessionId": target_sid,
            "targetSessionId": target_sid if mode == "continue" else None,
            "title": f"研读: {label}",
            "files": analyzed,
            "text": text,
            "prompt": prompt,
            "createdConversationId": None,
            "hostPlatform": "codex",
            "launchedAgent": launched_agent,
            "autoStarted": is_auto,
            "needsInboxDelivery": not is_auto,
            "deepLinkOpened": False,
            "deepLinkUri": None,
            "deliveryMode": "auto_launched" if is_auto else "hook_or_inbox",
            "launchError": None,
            "createdAt": now,
        }
        # Always queue BEFORE triggering ChatGPT Desktop so zero race exists with hook / MCP inbox polling!
        if not is_auto:
            with self._lock:
                self._inbox.append(item)
                if len(self._inbox) > 30:
                    self._inbox = self._inbox[-30:]

        file_hint = f"（路径: {analyzed[0]['path']}）" if (analyzed and analyzed[0].get("path")) else ""
        if mode == "new":
            if not launched_agent:
                short_dl_prompt = (
                    f"请立即调用 deskmate 的 avatar_poll_inbox(clear=true) 读取我刚刚拖入桌伴的「{label}」{file_hint}，"
                    f"提炼核心结构、关键逻辑和潜在问题！"
                )
                drv = _load_chatgpt_desktop_driver()
                opened, deeplink_uri = self._launch_chatgpt_desktop_deeplink(
                    short_dl_prompt,
                    bring_foreground=(drv is None),
                )
                if opened:
                    launched_via_deeplink = True
                    if drv is not None:
                        try:
                            res_sub = drv.submit_new_thread_prompt(marker=label, prompt_text=short_dl_prompt, timeout_sec=3.8)
                            submit_detail = res_sub
                            if isinstance(res_sub, dict) and res_sub.get("submitted"):
                                auto_sent_desktop = True
                        except Exception as exc:
                            self._last_launch_error = str(exc)
        elif mode == "continue":
            if analyzed:
                short_cont_prompt = (
                    f"请立即调用 deskmate 的 avatar_poll_inbox(clear=true) 读取我刚刚拖入桌伴的「{label}」{file_hint}，"
                    f"在当前会话继续帮我提炼核心结构、关键逻辑和潜在问题！"
                )
            else:
                short_cont_prompt = (
                    f"请立即调用 deskmate 的 avatar_poll_inbox(clear=true) 读取我刚刚投喂给桌伴的「{label}」，"
                    f"在当前会话继续帮我分析！"
                )
            # Only navigate to a specific thread URI if caller explicitly chose a different real session than current focus
            with self._lock:
                focused_sid = self._host_focused_session_id
                explicit_sid = self._resolve_host_sid_locked(target_sid)
                chat_mode = target_sid.startswith("chatgpt:")
            if (
                explicit_sid
                and focused_sid
                and explicit_sid != focused_sid
                and explicit_sid != "default"
                and not str(explicit_sid).startswith(("drop-", "avatar-", "scene-", "custom-"))
            ):
                route = "c" if chat_mode and not str(explicit_sid).startswith("local-chatgpt:") else "threads"
                deeplink_uri = f"codex://{route}/{quote(str(explicit_sid), safe='-_')}"
                if _open_os_uri(deeplink_uri):
                    launched_via_deeplink = True
                    time.sleep(0.35)

            drv = _load_chatgpt_desktop_driver()
            if drv is not None:
                try:
                    res_inj = drv.inject_and_submit_current_thread(
                        prompt_text=short_cont_prompt,
                        marker=label,
                        auto_submit=True,
                    )
                    submit_detail = res_inj
                    if isinstance(res_inj, dict):
                        if res_inj.get("submitted"):
                            auto_sent_desktop = True
                            pasted_desktop = True
                        elif res_inj.get("pasted"):
                            pasted_desktop = True
                except Exception as exc:
                    self._last_launch_error = str(exc)
            if not auto_sent_desktop and not pasted_desktop:
                # Graceful fallback: at least bring ChatGPT Desktop to foreground
                _bring_host_window_foreground("ChatGPT") or _bring_host_window_foreground("Codex")

        if auto_sent_desktop:
            is_auto = True
            launched_agent = "chatgpt-desktop"
            item["launchedAgent"] = launched_agent
            item["autoStarted"] = True
            item["needsInboxDelivery"] = True

        item["deepLinkOpened"] = bool(launched_via_deeplink or pasted_desktop)
        item["deepLinkUri"] = deeplink_uri
        item["submitResult"] = submit_detail
        item["deliveryMode"] = (
            "desktop_auto_sent" if auto_sent_desktop else (
                "auto_launched" if is_auto else (
                    "desktop_pasted" if pasted_desktop else (
                        "codex_deeplink" if launched_via_deeplink else "hook_or_inbox"
                    )
                )
            )
        )
        item["launchError"] = None if (is_auto or launched_via_deeplink or pasted_desktop) else self._last_launch_error

        if is_auto and mode == "new":
            msg = f"🚀 已自动开启 ChatGPT Desktop 新会话并发送，正在研读 {label}~"
        elif is_auto and mode == "continue":
            msg = f"🚀 已在当前 ChatGPT 会话自动发送「{label}」，开始继续研读~"
        elif pasted_desktop and mode == "continue":
            msg = f"➕ 已将「{label}」分析指令填入当前 ChatGPT 输入框，按回车即可开始~"
        elif launched_via_deeplink and mode == "new":
            msg = f"🚀 已拉起 ChatGPT 新会话并填好「{label}」指令，按回车即可开始~"
        elif launched_via_deeplink and mode == "continue":
            msg = f"➕ 已切回当前会话并投喂 {label}，发消息即可开始~"
        elif mode == "continue":
            msg = f"➕ 已投喂 {label}！在当前对话发消息即可自动研读~"
        else:
            msg = f"⏳ {label} 已存入收件箱（右键云朵可取消）~"

        with self._lock:
            drop_already_claimed = item["id"] in self._claimed_inbox_ids
            continuing_live = mode == "continue" and target_sid in self.sessions

        is_queued_cloud = (not is_auto) and (not launched_via_deeplink) and (not pasted_desktop) and (mode == "new")
        if continuing_live and not drop_already_claimed:
            self.set_message(msg, source="file-drop")
        elif not drop_already_claimed:
            self.set_state(
                state="reading",
                message=msg,
                session_id=target_sid,
                title=f"研读 {label}",
                brief=(
                    f"🚀 ChatGPT 研读 {label[:10]}" if is_auto else (
                        "🚀 已填入 ChatGPT 输入框" if (launched_via_deeplink or pasted_desktop) else (
                            "📥 排队中 · 右键可取消" if is_queued_cloud else brief
                        )
                    )
                ),
                status="queued" if is_queued_cloud else "running",
                source="file-drop",
                inbox_id=None if (is_auto and not item.get("needsInboxDelivery")) else item["id"],
                queued=is_queued_cloud,
            )
        self.broadcast("inbox", item)
        return item

    def pop_inbox(self, clear=False, claim=False, session_id=None):
        claimed_sids = []
        sessions_snap = None
        ephem_dirty = False
        claimer_sid = str(session_id or "").strip()
        if claimer_sid in ("", "default"):
            claimer_sid = ""

        def _evict_synthetic_clouds_locked(target_items, now_ts):
            nonlocal sessions_snap
            for it in target_items:
                it_id = it.get("id")
                if it_id:
                    self._claimed_inbox_ids.add(it_id)
                    if len(self._claimed_inbox_ids) > 120:
                        self._claimed_inbox_ids = set(list(self._claimed_inbox_ids)[-80:])
                if it.get("autoStarted") and not it.get("needsInboxDelivery"):
                    continue
                if it.get("mode") == "continue":
                    # Continue targets the user's existing session. Only new jobs create a placeholder.
                    continue
                for cand_sid in (it.get("sessionId"), it.get("packId")):
                    if not cand_sid or cand_sid not in self.sessions:
                        continue
                    sess = self.sessions[cand_sid]
                    is_synth = (
                        sess.get("status") == "queued"
                        or sess.get("queued")
                        or it.get("needsInboxDelivery")
                        or sess.get("source") in ("co-create", "file-drop")
                        or str(cand_sid).startswith(("avatar-", "scene-", "custom-", "drop-"))
                    )
                    if is_synth:
                        self.sessions.pop(cand_sid, None)
                        self._dismissed_mtimes[cand_sid] = now_ts
                        self._state_hold.pop(cand_sid, None)
                        self._deferred_transitions.pop(cand_sid, None)
                        if cand_sid not in claimed_sids:
                            claimed_sids.append(cand_sid)
            if claimed_sids:
                self._save_dismissed_mtimes_locked()
                if self.active_session_id in claimed_sids:
                    if self.sessions:
                        top_sess = max(self.sessions.values(), key=lambda s: s["zOrder"])
                        self.active_session_id = top_sess["id"]
                    else:
                        self.active_session_id = None
                sessions_snap = self._sessions_payload_locked()

        with self._lock:
            items = list(self._inbox)
            now_ts = time.time()
            if claim:
                # A hook in another chat can fire between the drop and the target's submission.
                items = [it for it in items if it.get("mode") != "continue" or (
                    claimer_sid and (it.get("sessionId") in (None, "", "default")
                    or self._norm_cancel_sid(it["sessionId"]) == self._norm_cancel_sid(claimer_sid)))]
                if not items:
                    return []
            # If UserPromptSubmit hook just claimed the inbox <30s ago and MCP avatar_poll_inbox now polls it,
            # replay those claimed items once so the agent NEVER gets an empty list!
            if not items and not claim:
                claimed_ts, claimed_items = self._last_claimed_inbox
                if claimed_items and (now_ts - float(claimed_ts or 0.0)) <= 30.0:
                    items = [dict(x, alreadyInjectedByHook=True) for x in claimed_items]
                    if clear:
                        _evict_synthetic_clouds_locked(claimed_items, now_ts)
                        self._last_claimed_inbox = (0.0, [])
                    for sid in claimed_sids:
                        # broadcast after lock below
                        pass
                else:
                    return []
            elif clear:
                if claimer_sid:
                    for it in items:
                        pk = it.get("packId")
                        if pk:
                            self._claimed_pack_ids[pk] = claimer_sid
                        if pk and pk in self._ephemeral_active and not self._ephemeral_active[pk].get("conversationId"):
                            self._ephemeral_active[pk]["conversationId"] = claimer_sid
                            ephem_dirty = True
                # Evict synthetic placeholder clouds BOTH when claimed by hook AND when polled via MCP clear=true!
                _evict_synthetic_clouds_locked(items, now_ts)
                if claim and items:
                    self._last_claimed_inbox = (now_ts, [dict(x) for x in items])
                elif not claim:
                    self._last_claimed_inbox = (0.0, [])
                if ephem_dirty:
                    self._save_ephemeral_convs_locked()
                claimed_ids = {it["id"] for it in items}
                self._inbox = [it for it in self._inbox if it["id"] not in claimed_ids]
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
                self._send_json(200, {
                    "ok": True,
                    "service": "deskmate-codex-hub",
                    "hostPlatform": hub.host_platform,
                    "lastLaunchError": hub._last_launch_error,
                    "pendingInboxCount": len(hub._inbox),
                    "ephemeralActiveCount": len(hub._ephemeral_active),
                    "pendingArchiveCount": len(hub._archive_jobs),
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
                if self._is_foreign_agent_request(path):
                    self._send_json(200, {"ok": True, "cancel": False, "ignored": True}, path)
                    return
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
                    turn_id=(qs.get("turnId") or [None])[0],
                )
                self._send_json(200, {"ok": True, **res}, path)
                return

            if path == "/api/inbox":
                if self._is_foreign_agent_request(path):
                    self._send_json(200, {"ok": True, "items": [], "ignored": True}, path)
                    return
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

            if path == "/favicon.ico" and not target.is_file():
                target = web_root.parent / "assets" / "avatar.ico"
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

        def _is_foreign_agent_request(self, path, body=None):
            """Strict host-platform isolation guard: ignore events originating from other IDE agents (e.g. Antigravity)."""
            allowed_plats = {"codex", "chatgpt", "chatgpt-desktop"}
            foreign_tokens = ("antigravity", "agy", "sidecar", "claude", "cursor", "windsurf")
            hdr_plat = str(self.headers.get("X-DeskMate-Platform") or "").strip().lower()
            body_plat = ""
            source = ""
            if isinstance(body, dict):
                body_plat = str(body.get("platform") or body.get("hostPlatform") or "").strip().lower()
                source = str(body.get("source") or "").strip().lower()
            req_plat = hdr_plat or body_plat
            if req_plat and req_plat not in allowed_plats:
                return True
            if source and any(tok in source for tok in foreign_tokens):
                return True
            # Automated hook reporters MUST authenticate with X-DeskMate-Platform / platform == codex|chatgpt
            if path in ("/api/state", "/api/tool", "/api/sessions/cancel", "/api/sessions/cancel_clear"):
                is_hook_call = source in ("hook", "tool-hook") or (isinstance(body, dict) and bool(body.get("fromHook")))
                if is_hook_call and req_plat not in allowed_plats:
                    return True
            return False

        def do_POST(self):
            parsed = urlparse(self.path)
            path = parsed.path
            if not self._check_request_origin(path, mutating=True):
                self._send_json(403, {"ok": False, "error": "Forbidden host or origin"}, path)
                return

            max_bytes = 24 * 1024 * 1024 if path in _LARGE_BODY_PATHS else 6 * 1024 * 1024
            if path == "/api/packs/import":
                max_bytes = 36 * 1024 * 1024
            try:
                body = self._read_json_body(max_bytes=max_bytes)
            except OverflowError as exc:
                self._send_json(413, {"ok": False, "error": str(exc)}, path)
                return
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": f"Invalid JSON: {exc}"}, path)
                return

            if self._is_foreign_agent_request(path, body):
                self._send_json(
                    200,
                    {"ok": True, "ignored": True, "reason": "foreign_host_platform", "expectedPlatform": "codex"},
                    path,
                )
                return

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
                        turn_id=body.get("turnId"),
                        parent_id=body.get("parentSessionId"),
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
                        turn_id=body.get("turnId"),
                        parent_id=body.get("parentSessionId"),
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
                    res = hub.dismiss_session(sid, turn_id=body.get("turnId"))
                    if not res:
                        self._send_json(404, {"ok": False, "error": f"Session not found: {sid}"})
                        return
                    self._send_json(200, {"ok": True, **res})
                    return

                if path == "/api/sessions/cancel":
                    sid = body.get("sessionId")
                    res = hub.cancel_session_task(sid, from_hook=bool(body.get("fromHook")), turn_id=body.get("turnId"), requested_at=body.get("requestedAt"))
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
    parser.add_argument("--port", type=int, default=int(os.environ.get("DESKMATE_CODEX_PORT") or os.environ.get("DESKMATE_PORT") or os.environ.get("AGENT_AVATAR_PORT", "17891")))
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
