#!/usr/bin/env python3
"""
DeskMate Cross-Platform Antigravity Host & Arbitrary Install-Path Auto-Discovery Engine (Windows, Linux, macOS)
Zero third-party dependencies — Python 3 standard library only.

Solves two critical real-world deployment challenges:
  1. Different users install Antigravity / Python in completely different drives or directories
     (e.g. D:\\Apps\\Antigravity, /opt/antigravity, Flatpak, Snap, AppImage, custom $ANTIGRAVITY_CONFIG_DIR).
  2. Zero-config initialization: automatically discovers Antigravity paths, caches them cleanly into
     `~/.deskmate/paths.json`, and initializes `~/.deskmate/config.json` with sensible defaults
     so users NEVER need to manually edit configuration files after installing DeskMate.
"""

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

IS_WIN = sys.platform == "win32"
IS_LINUX = sys.platform.startswith("linux")
IS_MAC = sys.platform == "darwin"

DESKMATE_HOME = Path(os.environ.get("DESKMATE_HOME") or (Path.home() / ".deskmate"))
PATHS_FILE = DESKMATE_HOME / "paths.json"
CONFIG_FILE = Path(os.environ.get("DESKMATE_CONFIG") or (DESKMATE_HOME / "config.json"))
HOST_FILE = DESKMATE_HOME / "host.json"

DEFAULT_DESKMATE_CONFIG = {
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
    "modules": {
        "workStates": True,
        "sessionClouds": True,
        "physicalGags": True,
        "fileDrop": True,
        "pomodoro": True,
        "stickyNote": True,
        "sfx": True,
    },
}


def _dedup_paths(paths):
    out = []
    seen = set()
    for p in paths:
        if not p:
            continue
        try:
            rp = Path(p).expanduser()
            key = str(rp.resolve()).lower() if IS_WIN else str(rp.resolve())
        except Exception:
            rp = Path(p)
            key = str(rp).lower() if IS_WIN else str(rp)
        if key not in seen:
            seen.add(key)
            out.append(rp)
    return out


def _extract_exe_from_command(cmd_str):
    """Extract the executable path from a Windows registry command or Linux Exec= string."""
    s = str(cmd_str or "").strip()
    if not s:
        return None
    # Strip trailing icon index like `,0` from DisplayIcon
    if re.search(r",\s*-?\d+$", s):
        s = re.sub(r",\s*-?\d+$", "", s).strip()
    if s.startswith('"'):
        m = re.match(r'^"([^"]+)"', s)
        if m:
            return m.group(1).strip()
    if IS_WIN:
        # Match unquoted paths containing spaces (e.g. C:\Program Files\Antigravity\Antigravity.exe) first!
        m = re.match(r"^([A-Za-z]:\\[^\"']+?\.exe)(?=\s|$)", s, flags=re.I)
        if m:
            return m.group(1).strip()
        parts = s.split()
        return parts[0].strip('"') if parts else None
    try:
        parts = shlex.split(s)
        for tok in parts:
            if tok in ("env", "/usr/bin/env") or "=" in tok:
                continue
            return tok
    except Exception:
        parts = s.split()
        return parts[0].strip('"') if parts else None
    return None


def _winreg_read_protocol_exe(scheme):
    """Query HKCU/HKCR `<scheme>\\shell\\open\\command` for arbitrary-drive app install path."""
    if not IS_WIN:
        return None
    try:
        import winreg
    except Exception:
        return None
    roots = [
        (winreg.HKEY_CURRENT_USER, rf"Software\Classes\{scheme}\shell\open\command"),
        (winreg.HKEY_CLASSES_ROOT, rf"{scheme}\shell\open\command"),
    ]
    for root, subkey in roots:
        try:
            with winreg.OpenKey(root, subkey) as k:
                val, _ = winreg.QueryValueEx(k, None)
                exe = _extract_exe_from_command(val)
                if exe and Path(exe).is_file():
                    return Path(exe).resolve()
        except Exception:
            continue
    return None


def _winreg_scan_uninstall_dirs(keywords):
    """Scan HKCU & HKLM Uninstall keys (32/64-bit) for apps matching keywords on ANY drive."""
    if not IS_WIN:
        return []
    try:
        import winreg
    except Exception:
        return []
    kws = [k.lower() for k in keywords]
    found_dirs = []
    locations = [
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    for root, base in locations:
        try:
            with winreg.OpenKey(root, base) as parent:
                count = winreg.QueryInfoKey(parent)[0]
                for i in range(count):
                    try:
                        subname = winreg.EnumKey(parent, i)
                        with winreg.OpenKey(parent, subname) as sub:
                            try:
                                dname = str(winreg.QueryValueEx(sub, "DisplayName")[0] or "").lower()
                            except Exception:
                                dname = subname.lower()
                            if not any(kw in dname for kw in kws):
                                continue
                            for field in ("InstallLocation", "DisplayIcon"):
                                try:
                                    raw_v = str(winreg.QueryValueEx(sub, field)[0] or "").strip()
                                except Exception:
                                    continue
                                if not raw_v:
                                    continue
                                if field == "DisplayIcon":
                                    exe = _extract_exe_from_command(raw_v)
                                    if exe and Path(exe).exists():
                                        p = Path(exe)
                                        found_dirs.append(p.parent if p.is_file() else p)
                                else:
                                    p = Path(raw_v.strip('"'))
                                    if p.is_dir():
                                        found_dirs.append(p)
                    except Exception:
                        continue
        except Exception:
            continue
    return _dedup_paths(found_dirs)


def _linux_scan_desktop_entries(keywords, mime_scheme=None):
    """Scan XDG .desktop files (native, /opt, Flatpak, Snap, local) to locate arbitrary install paths."""
    if not IS_LINUX:
        return []
    kws = [k.lower() for k in keywords]
    home = Path.home()
    search_dirs = [
        home / ".local" / "share" / "applications",
        Path("/usr/local/share/applications"),
        Path("/usr/share/applications"),
        Path("/var/lib/flatpak/exports/share/applications"),
        home / ".local" / "share" / "flatpak" / "exports" / "share" / "applications",
        Path("/var/lib/snapd/desktop/applications"),
    ]
    for extra in str(os.environ.get("XDG_DATA_DIRS") or "").split(":"):
        if extra.strip():
            search_dirs.append(Path(extra.strip()) / "applications")

    found_exes = []
    for sdir in _dedup_paths(search_dirs):
        if not sdir.is_dir():
            continue
        try:
            for df in sdir.glob("*.desktop"):
                try:
                    fname_l = df.name.lower()
                    txt = df.read_text(encoding="utf-8", errors="ignore")
                    txt_l = txt.lower()
                    matched = any(kw in fname_l for kw in kws)
                    if not matched and mime_scheme and f"x-scheme-handler/{mime_scheme.lower()}" in txt_l:
                        matched = True
                    if not matched:
                        m_name = re.search(r"^Name\s*=\s*(.+)$", txt, flags=re.M)
                        if m_name and any(kw in m_name.group(1).lower() for kw in kws):
                            matched = True
                    if not matched:
                        continue
                    m_exec = re.search(r"^Exec\s*=\s*(.+)$", txt, flags=re.M)
                    if not m_exec:
                        continue
                    exe = _extract_exe_from_command(m_exec.group(1))
                    if not exe:
                        continue
                    resolved = shutil.which(exe) or exe
                    p = Path(resolved).expanduser()
                    if p.is_file():
                        found_exes.append(p.resolve())
                except Exception:
                    continue
        except Exception:
            continue
    return _dedup_paths(found_exes)


def _linux_scan_user_proc_exes(keywords):
    """Inspect current user's own /proc/<pid>/exe symlinks to locate portable AppImage/custom-path installs."""
    if not IS_LINUX or not hasattr(os, "getuid"):
        return []
    kws = [k.lower() for k in keywords]
    my_uid = os.getuid()
    proc_root = Path("/proc")
    if not proc_root.is_dir():
        return []
    found = []
    try:
        for entry in proc_root.iterdir():
            if not entry.name.isdigit():
                continue
            try:
                if entry.stat().st_uid != my_uid:
                    continue
                exe_link = os.readlink(entry / "exe")
                low = exe_link.lower()
                if any(kw in low for kw in kws) and "deskmate" not in low:
                    p = Path(exe_link)
                    if p.is_file():
                        found.append(p.resolve())
            except Exception:
                continue
    except Exception:
        pass
    return _dedup_paths(found)


def _search_binary_inside_dir(base_dir: Path, bin_names, max_depth=3):
    """Fast bounded search for a bundled helper binary inside an application install directory."""
    if not base_dir or not base_dir.is_dir():
        return None
    name_set = {n.lower() for n in bin_names}
    # Priority quick checks before walking
    for rel in (
        "resources",
        "resources/bin",
        "resources/app.asar.unpacked",
        "bin",
        "Contents/Resources",
        ".",
    ):
        cand_dir = base_dir / rel
        if cand_dir.is_dir():
            for bn in bin_names:
                fp = cand_dir / bn
                if fp.is_file():
                    return fp.resolve()
    # Bounded depth walk (fast, never scans huge node_modules trees deeply)
    queue = [(base_dir, 0)]
    while queue:
        cur, depth = queue.pop(0)
        if depth > max_depth:
            continue
        try:
            for item in cur.iterdir():
                try:
                    if item.is_file() and item.name.lower() in name_set:
                        return item.resolve()
                    if item.is_dir() and depth < max_depth:
                        low = item.name.lower()
                        if low in ("resources", "bin", "app.asar.unpacked", "native", "cli", "contents"):
                            queue.append((item, depth + 1))
                except Exception:
                    continue
        except Exception:
            continue
    return None


def discover_python():
    """Find a real working Python 3.8+ executable across arbitrary drives/installers (skipping MS Store stub)."""
    candidates = []
    if not getattr(sys, "frozen", False) and sys.executable and Path(sys.executable).is_file():
        if "windowsapps" not in str(sys.executable).lower():
            candidates.append(Path(sys.executable))

    if IS_WIN:
        # 1. Official Windows Python Launcher `py -3` checks HKCU/HKLM registry across ALL drives!
        py_launcher = shutil.which("py")
        if py_launcher:
            try:
                res = subprocess.run(
                    [py_launcher, "-3", "-c", "import sys; print(sys.executable)"],
                    capture_output=True,
                    text=True,
                    timeout=3.0,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                if res.returncode == 0 and res.stdout.strip():
                    p = Path(res.stdout.strip().splitlines()[-1])
                    if p.is_file() and "windowsapps" not in str(p).lower():
                        candidates.append(p)
            except Exception:
                pass
        # 2. PATH lookups skipping WindowsApps stub
        for cmd in ("python", "python3"):
            w = shutil.which(cmd)
            if w and "windowsapps" not in w.lower():
                candidates.append(Path(w))
        # 3. Registry PythonCore & ContinuumAnalytics across ANY drive (C:\, D:\, E:\, ...)
        try:
            import winreg
            for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                for base in (r"Software\Python\PythonCore", r"Software\Python\ContinuumAnalytics"):
                    try:
                        with winreg.OpenKey(root, base) as pk:
                            for i in range(winreg.QueryInfoKey(pk)[0]):
                                ver_key = winreg.EnumKey(pk, i)
                                try:
                                    with winreg.OpenKey(pk, rf"{ver_key}\InstallPath") as ipk:
                                        try:
                                            ep = str(winreg.QueryValueEx(ipk, "ExecutablePath")[0] or "")
                                            if ep and Path(ep).is_file():
                                                candidates.append(Path(ep))
                                        except Exception:
                                            pass
                                        try:
                                            ip = str(winreg.QueryValueEx(ipk, None)[0] or "")
                                            if ip and (Path(ip) / "python.exe").is_file():
                                                candidates.append(Path(ip) / "python.exe")
                                        except Exception:
                                            pass
                                except Exception:
                                    continue
                    except Exception:
                        continue
        except Exception:
            pass
        # 4. Conda / pyenv / Scoop / LocalAppData common locations
        for env_k in ("CONDA_PREFIX", "VIRTUAL_ENV"):
            if os.environ.get(env_k):
                candidates.append(Path(os.environ[env_k]) / "python.exe")
        home = Path.home()
        local_app = Path(os.environ.get("LOCALAPPDATA") or (home / "AppData" / "Local"))
        for p in (
            home / "anaconda3" / "python.exe",
            home / "miniconda3" / "python.exe",
            home / "scoop" / "shims" / "python.exe",
        ):
            candidates.append(p)
        py_prog = local_app / "Programs" / "Python"
        if py_prog.is_dir():
            for d in sorted(py_prog.glob("Python3*"), reverse=True):
                candidates.append(d / "python.exe")
    else:
        for env_k in ("VIRTUAL_ENV", "CONDA_PREFIX"):
            if os.environ.get(env_k):
                candidates.append(Path(os.environ[env_k]) / "bin" / "python3")
        for cmd in ("python3", "python"):
            w = shutil.which(cmd)
            if w:
                candidates.append(Path(w))
        for p in (
            Path.home() / ".pyenv" / "shims" / "python3",
            Path("/usr/bin/python3"),
            Path("/usr/local/bin/python3"),
            Path("/opt/homebrew/bin/python3"),
            Path("/opt/conda/bin/python3"),
            Path.home() / "anaconda3" / "bin" / "python3",
            Path.home() / "miniconda3" / "bin" / "python3",
        ):
            candidates.append(p)

    for cand in _dedup_paths(candidates):
        if not cand.is_file():
            continue
        if IS_WIN and "windowsapps" in str(cand).lower():
            continue
        try:
            kwargs = {"capture_output": True, "text": True, "timeout": 2.5}
            if IS_WIN:
                kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            r = subprocess.run([str(cand), "-c", "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)"], **kwargs)
            if r.returncode == 0:
                return str(cand.resolve())
        except Exception:
            continue
    return "python" if IS_WIN else "python3"


def discover_antigravity_host():
    """Dynamically locate Antigravity config/plugin dir, brain dir, desktop exe, and agentapi/agy binary."""
    home = Path.home()
    config_dir = Path(
        os.environ.get("ANTIGRAVITY_CONFIG_DIR")
        or os.environ.get("GEMINI_CONFIG_DIR")
        or (home / ".gemini" / "config")
    ).expanduser()
    plugin_dir = config_dir / "plugins" / "deskmate"

    brain_candidates = []
    if os.environ.get("ANTIGRAVITY_DATA_DIR"):
        brain_candidates.append(Path(os.environ["ANTIGRAVITY_DATA_DIR"]).expanduser() / "brain")
    brain_candidates.append(home / ".gemini" / "antigravity" / "brain")
    if config_dir.parent != (home / ".gemini"):
        brain_candidates.append(config_dir.parent / "antigravity" / "brain")
    brain_dirs = [str(p) for p in _dedup_paths(brain_candidates)]

    install_dirs = []
    app_exe = None
    agentapi_bin = None
    agy_bin = shutil.which("agy")

    env_agentapi = os.environ.get("ANTIGRAVITY_AGENTAPI_EXE")
    if env_agentapi and Path(env_agentapi).is_file():
        agentapi_bin = str(Path(env_agentapi).resolve())
    elif shutil.which("agentapi"):
        agentapi_bin = str(Path(shutil.which("agentapi")).resolve())

    if IS_WIN:
        exe = _winreg_read_protocol_exe("antigravity")
        if exe:
            app_exe = str(exe)
            install_dirs.append(exe.parent)
        install_dirs.extend(_winreg_scan_uninstall_dirs(["antigravity"]))
        local_app = Path(os.environ.get("LOCALAPPDATA") or (home / "AppData" / "Local"))
        install_dirs.extend([
            local_app / "Programs" / "Antigravity",
            local_app / "Antigravity",
        ])
    elif IS_LINUX:
        for exe in _linux_scan_desktop_entries(["antigravity"], mime_scheme="antigravity") + _linux_scan_user_proc_exes(["antigravity"]):
            if not app_exe:
                app_exe = str(exe)
            install_dirs.append(exe.parent)
            if exe.parent.parent.is_dir():
                install_dirs.append(exe.parent.parent)
        install_dirs.extend([
            Path("/opt/antigravity"),
            Path("/opt/Antigravity"),
            Path("/usr/lib/antigravity"),
            Path("/usr/share/antigravity"),
            home / ".local" / "share" / "antigravity",
        ])
    elif IS_MAC:
        install_dirs.extend([
            Path("/Applications/Antigravity.app"),
            home / "Applications" / "Antigravity.app",
        ])

    install_dirs = [d for d in _dedup_paths(install_dirs) if d.is_dir()]
    if not agentapi_bin:
        names = ("agentapi.exe", "agy.exe") if IS_WIN else ("agentapi", "agy")
        for d in install_dirs:
            found = _search_binary_inside_dir(d, names, max_depth=3)
            if found:
                agentapi_bin = str(found)
                break

    return {
        "configDir": str(config_dir),
        "pluginDir": str(plugin_dir),
        "brainDirs": brain_dirs,
        "appExe": app_exe,
        "installDirs": [str(d) for d in install_dirs[:8]],
        "agentapiBinary": agentapi_bin,
        "agyBinary": agy_bin,
    }


def discover_all_hosts():
    return {
        "version": 1,
        "os": "windows" if IS_WIN else ("linux" if IS_LINUX else ("macos" if IS_MAC else sys.platform)),
        "updatedAt": time.time(),
        "python": discover_python(),
        "antigravity": discover_antigravity_host(),
    }


def migrate_legacy_deskbuddy_home(deskmate_home: Path):
    """One-time non-destructive migration of user packs, config & caches from legacy ~/.deskbuddy -> ~/.deskmate."""
    try:
        if os.environ.get("DESKMATE_HOME") or os.environ.get("DESKMATE_CONFIG"):
            return
        legacy_home = Path.home() / ".deskbuddy"
        if not legacy_home.is_dir() or legacy_home.resolve() == deskmate_home.resolve():
            return
        deskmate_home.mkdir(parents=True, exist_ok=True)
        for fname in ("config.json", "dismissed_sessions.json"):
            src = legacy_home / fname
            dst = deskmate_home / fname
            if src.is_file() and not dst.is_file():
                shutil.copy2(src, dst)
        for dname in ("packs", "orb_cache", "uploads"):
            src_d = legacy_home / dname
            dst_d = deskmate_home / dname
            if src_d.is_dir():
                dst_d.mkdir(parents=True, exist_ok=True)
                for item in src_d.iterdir():
                    target = dst_d / item.name
                    if target.exists():
                        continue
                    if item.is_dir():
                        shutil.copytree(item, target)
                    elif item.is_file():
                        shutil.copy2(item, target)
    except Exception:
        pass


def ensure_deskmate_initialized(platform=None, force_refresh=False):
    """
    Zero-config initialization:
      1. Seamlessly migrate legacy ~/.deskbuddy user packs/config into ~/.deskmate if present.
      2. Ensure ~/.deskmate/config.json exists with full clean defaults (never overwrites user tweaks!).
      3. Ensure ~/.deskmate/paths.json caches dynamically discovered host install locations.
      4. Optionally record ~/.deskmate/host.json when platform is specified.
    """
    deskmate_home = Path(os.environ.get("DESKMATE_HOME") or (Path.home() / ".deskmate"))
    migrate_legacy_deskbuddy_home(deskmate_home)
    paths_file = deskmate_home / "paths.json"
    config_file = Path(os.environ.get("DESKMATE_CONFIG") or (deskmate_home / "config.json"))
    host_file = deskmate_home / "host.json"

    deskmate_home.mkdir(parents=True, exist_ok=True)
    config_file.parent.mkdir(parents=True, exist_ok=True)

    def _atomic_write(p: Path, text: str):
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(f".{p.name}.{os.getpid()}.tmp")
        try:
            tmp.write_text(text, encoding="utf-8")
            os.replace(tmp, p)
        finally:
            try:
                if tmp.exists():
                    tmp.unlink(missing_ok=True)
            except Exception:
                pass

    # 1. Initialize config.json if absent (or backfill missing default keys safely)
    #    If config.json is corrupted, report an explicit error and NEVER overwrite or destroy the original file!
    if not config_file.is_file():
        _atomic_write(config_file, json.dumps(DEFAULT_DESKMATE_CONFIG, ensure_ascii=False, indent=2) + "\n")
    else:
        try:
            existing = json.loads(config_file.read_text(encoding="utf-8-sig"))
        except Exception as exc:
            raise ValueError(
                f"[DeskMate] Corrupted config.json at '{config_file}' ({exc}). "
                f"Original file has been preserved untouched; please fix or remove it and retry."
            ) from exc
        if not isinstance(existing, dict):
            raise ValueError(
                f"[DeskMate] Invalid config.json at '{config_file}': root JSON value must be an object. "
                f"Original file has been preserved untouched."
            )
        changed = False
        for k, v in DEFAULT_DESKMATE_CONFIG.items():
            if k not in existing:
                existing[k] = v
                changed = True
        if existing.get("unifiedCustomArms") is not True:
            existing["unifiedCustomArms"] = True
            changed = True
        if changed:
            _atomic_write(config_file, json.dumps(existing, ensure_ascii=False, indent=2) + "\n")

    # 2. Record host.json if requested
    if platform == "antigravity":
        _atomic_write(host_file, json.dumps({"platform": "antigravity"}, ensure_ascii=False, indent=2) + "\n")

    # 3. Discover & cache host paths in paths.json
    cached = None
    if not force_refresh and paths_file.is_file():
        try:
            cached = json.loads(paths_file.read_text(encoding="utf-8-sig"))
        except Exception:
            cached = None
    if isinstance(cached, dict) and (time.time() - float(cached.get("updatedAt") or 0) < 3600):
        return cached

    info = discover_all_hosts()
    try:
        _atomic_write(paths_file, json.dumps(info, ensure_ascii=False, indent=2) + "\n")
    except Exception:
        pass
    return info


def main():
    parser = argparse.ArgumentParser(description="DeskMate Cross-Platform Host Auto-Discovery & Zero-Config Init")
    parser.add_argument("--init", action="store_true", help="Initialize ~/.deskmate config & discovered paths cache")
    parser.add_argument("--platform", default="antigravity", help="Host platform (antigravity)")
    parser.add_argument("--refresh", action="store_true", help="Force fresh host path scan")
    parser.add_argument("--json", action="store_true", help="Output discovered paths as JSON")
    args = parser.parse_args()

    try:
        if args.init:
            info = ensure_deskmate_initialized(platform=args.platform, force_refresh=True)
        else:
            info = discover_all_hosts() if args.refresh else ensure_deskmate_initialized(force_refresh=False)
    except ValueError as exc:
        sys.stderr.write(f"{exc}\n")
        sys.stderr.flush()
        sys.exit(1)

    # ensure_ascii=True prevents PowerShell 5.1 CP936/CP1252 mojibake on non-ASCII Windows usernames!
    print(json.dumps(info, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
