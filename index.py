#!/usr/bin/env python3
"""Wasmer / cloud entry point for serving the active template directly."""

import os
import sys
import threading
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import importlib.util

_script_path = BASE_DIR / "venphish-v2.py"
_spec = importlib.util.spec_from_file_location("venphish_v2", _script_path)
vp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(vp)


def _get_port() -> int:
    for env_key in ("PORT", "WASMER_PORT", "APP_PORT"):
        val = os.environ.get(env_key, "").strip()
        if val.isdigit():
            p = int(val)
            if 1 <= p <= 65535:
                return p
    return vp.DEFAULT_PORT


def run_server() -> None:
    vp.load_sessions()
    vp.load_visits()
    vp.load_stats()

    tpl_key = os.environ.get("TEMPLATE", "google").strip().lower()
    available = vp.available_templates()
    if tpl_key not in available:
        tpl_key = "google" if "google" in available else (available[0] if available else "google")

    tdir = vp.TEMPLATE_ROOT / tpl_key
    if not (tdir / "index.html").is_file():
        raise FileNotFoundError(f"Template index.html not found for '{tpl_key}' in {vp.TEMPLATE_ROOT}")

    meta = vp.TEMPLATES.get(tpl_key, {})
    redirect_url = os.environ.get("REDIRECT_URL") or meta.get("redirect", "https://www.google.com")
    port = _get_port()
    host = os.environ.get("HOST", "0.0.0.0").strip() or "0.0.0.0"

    handler = type(
        "WasmerHandler",
        (vp.Handler,),
        {
            "template_dir": tdir,
            "template_key": tpl_key,
            "redirect_url": redirect_url,
        },
    )

    httpd = vp.Server((host, port), handler)
    print(f"[index.py] Serving template='{tpl_key}' on http://{host}:{port}/", flush=True)

    try:
        httpd.serve_forever()
    finally:
        httpd.server_close()


# WSGI / ASGI compatibility if a runner imports `app`
def application(environ, start_response):
    tpl_key = os.environ.get("TEMPLATE", "google").strip().lower()
    tdir = vp.TEMPLATE_ROOT / tpl_key
    index_file = tdir / "index.html"
    if not index_file.is_file():
        start_response("404 Not Found", [("Content-Type", "text/plain; charset=utf-8")])
        return [b"Template not found"]
    body = index_file.read_bytes()
    start_response(
        "200 OK",
        [
            ("Content-Type", "text/html; charset=utf-8"),
            ("Content-Length", str(len(body))),
            ("Cache-Control", "no-store"),
        ],
    )
    return [body]


app = application


if __name__ == "__main__":
    run_server()