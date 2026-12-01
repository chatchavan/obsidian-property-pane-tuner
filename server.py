#!/usr/bin/env python3
"""Obsidian property pane tuner: a localhost server that writes the Properties layout
snippet into an Obsidian vault. Standard library only.

    python3 server.py [--open] [--port 8791]

The page (index.html) builds the CSS; this server keeps the remembered vault list,
reports a vault's state, and writes/enables/removes `.obsidian/snippets/properties-layout.css`.
The snippet name and its settings header stay "properties-layout" / "properties-css-tuner"
so snippets written by earlier versions keep loading.
"""
import argparse
import datetime as dt
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONFIG_FILE = HERE / "config.json"        # personal defaults (git-ignored), see config.example.json
STATE_FILE = HERE / "state.json"          # remembered vault list (git-ignored)
BACKUP_DIR = HERE / "backups"             # appearance.json backups (git-ignored)
OBSIDIAN_JSON = Path.home() / "Library/Application Support/obsidian/obsidian.json"
CLI_CANDIDATES = [
    "/Applications/Obsidian.app/Contents/MacOS/obsidian-cli",
    "/usr/local/bin/obsidian",
]
SNIPPET = "properties-layout"
HEADER_RE = re.compile(r"/\*\s*properties-css-tuner settings:\s*(\{.*?\})\s*\*/", re.S)
DEFAULT_PORT = 8791


# ---------- helpers ----------

def read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def atomic_write(path: Path, text: str):
    if not text:
        raise ValueError("refusing to write empty content")
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def obsidian_registry():
    data = read_json(OBSIDIAN_JSON, {})
    return data.get("cli", False), {
        os.path.normpath(v["path"]): bool(v.get("open")) for v in data.get("vaults", {}).values()
    }


def cli_path():
    return next((p for p in CLI_CANDIDATES if os.path.exists(p)), None)


def run_eval(vault: Path, js_body: str):
    """Run JS in the vault's open window via the Obsidian CLI. `js_body` runs inside an
    async function after a guard that the window really is this vault."""
    cli = cli_path()
    if not cli:
        return False, "Obsidian CLI not found"
    guard = f"if(app.vault.adapter.basePath!=={json.dumps(str(vault))})return 'WRONG-VAULT';"
    code = "(async()=>{" + guard + js_body + "})()"
    if "\n" in code:
        raise ValueError("eval code must be one line")
    try:
        r = subprocess.run([cli, f"vault={vault.name}", "eval", f"code={code}"],
                           capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)
    out = (r.stdout + r.stderr).strip()
    ok = r.returncode == 0 and "WRONG-VAULT" not in out and "Error" not in out and "not found" not in out
    return ok, out


def vault_path(raw: str) -> Path:
    p = Path(os.path.expanduser(raw or "")).resolve()
    if not (p / ".obsidian").is_dir():
        raise ValueError(f"Not a vault (no .obsidian folder): {p}")
    return p


def snippet_file(vault: Path) -> Path:
    return vault / ".obsidian" / "snippets" / f"{SNIPPET}.css"


def enabled_in_appearance(vault: Path) -> bool:
    ap = read_json(vault / ".obsidian" / "appearance.json", {})
    return SNIPPET in ap.get("enabledCssSnippets", [])


def set_enabled_in_appearance(vault: Path, enabled: bool):
    path = vault / ".obsidian" / "appearance.json"
    ap = read_json(path, None)
    if ap is None:
        ap = {}
    else:
        BACKUP_DIR.mkdir(exist_ok=True)
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        shutil.copy2(path, BACKUP_DIR / f"{vault.name}-appearance-{stamp}.json")
    lst = [s for s in ap.get("enabledCssSnippets", []) if s != SNIPPET]
    if enabled:
        lst.append(SNIPPET)
    ap["enabledCssSnippets"] = lst
    atomic_write(path, json.dumps(ap, indent=2, ensure_ascii=False))


def vault_state(vault: Path):
    cli_on, reg = obsidian_registry()
    is_open = reg.get(os.path.normpath(str(vault)), False)
    sf = snippet_file(vault)
    settings = None
    if sf.exists():
        m = HEADER_RE.search(sf.read_text(encoding="utf-8")[:4000])
        if m:
            try:
                settings = json.loads(m.group(1))
            except ValueError:
                pass
    app_cfg = read_json(vault / ".obsidian" / "app.json", {})
    core = read_json(vault / ".obsidian" / "core-plugins.json", None)
    backlink_core = (core.get("backlink", False) if isinstance(core, dict)
                     else ("backlink" in core if isinstance(core, list) else True))
    return {
        "path": str(vault), "name": vault.name, "registered": os.path.normpath(str(vault)) in reg,
        "open": is_open, "cliOn": cli_on and cli_path() is not None,
        "snippetExists": sf.exists(), "snippetEnabled": enabled_in_appearance(vault),
        "settings": settings,
        "propertiesInDocument": app_cfg.get("propertiesInDocument", "visible"),
        "backlinkCore": backlink_core,
        "backlinkInDocument": read_json(vault / ".obsidian" / "backlink.json", {}).get("backlinkInDocument", False),
    }


def obsidian_asar():
    """The newest Obsidian app code: updates land in Application Support as
    obsidian-<version>.asar; otherwise the copy inside the app bundle."""
    def ver(p):
        m = re.search(r"obsidian-([\d.]+)\.asar$", p.name)
        return tuple(int(x) for x in m.group(1).split(".")) if m else ()
    updates = sorted(OBSIDIAN_JSON.parent.glob("obsidian-*.asar"), key=ver)
    if updates:
        return updates[-1], ".".join(map(str, ver(updates[-1])))
    bundled = Path("/Applications/Obsidian.app/Contents/Resources/obsidian.asar")
    return (bundled, "bundled") if bundled.exists() else (None, None)


_app_css_cache = {}


def obsidian_app_css():
    """Read app.css out of Obsidian's asar archive (header: pickled JSON index;
    file offsets count from the end of the header)."""
    import struct
    path, version = obsidian_asar()
    if not path:
        return None, None
    key = (str(path), path.stat().st_mtime)
    if key not in _app_css_cache:
        with open(path, "rb") as f:
            _, header_size = struct.unpack("<II", f.read(8))
            header = f.read(header_size)
            json_len = struct.unpack("<I", header[4:8])[0]
            entry = json.loads(header[8:8 + json_len])["files"]["app.css"]
            f.seek(8 + header_size + int(entry["offset"]))
            _app_css_cache.clear()
            _app_css_cache[key] = f.read(entry["size"]).decode("utf-8")
    return _app_css_cache[key], version


def vault_css(vault: Path):
    """The vault's other enabled snippets (not ours), for the preview."""
    ap = read_json(vault / ".obsidian" / "appearance.json", {})
    parts = []
    for name in ap.get("enabledCssSnippets", []):
        f = vault / ".obsidian" / "snippets" / f"{name}.css"
        if name != SNIPPET and f.exists():
            parts.append(f"/* snippet: {name} */\n" + f.read_text(encoding="utf-8", errors="replace"))
    theme = ap.get("cssTheme") or ""
    app_cfg = read_json(vault / ".obsidian" / "app.json", {})
    return {"css": "\n".join(parts), "cssTheme": theme,
            "readableLineLength": app_cfg.get("readableLineLength", True)}


def enable(vault: Path, st):
    """Make sure the snippet is enabled. Returns a message for the user."""
    if st["open"]:
        if st["cliOn"]:
            ok, out = run_eval(vault,
                "await app.customCss.readSnippets?.();"
                f"app.customCss.setCssEnabledStatus('{SNIPPET}',true);"
                "app.customCss.requestLoadSnippets?.();return 'ok';")
            if ok:
                return "Applied and enabled in the open vault."
            return f"Written, but enabling through the Obsidian CLI failed ({out}). Enable it in Settings → Appearance → CSS snippets."
        return "Written. Enable “properties-layout” once in Settings → Appearance → CSS snippets (the Obsidian CLI is off)."
    set_enabled_in_appearance(vault, True)
    return "Written and enabled; it takes effect the next time this vault opens."


# ---------- HTTP ----------

class Handler(BaseHTTPRequestHandler):
    server_version = "PropertiesCssTuner/1"

    def log_message(self, fmt, *args):
        if "/api/state" not in (args[0] if args else ""):
            sys.stderr.write("%s\n" % (fmt % args))

    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _host_ok(self):
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("localhost", "127.0.0.1")

    def do_GET(self):
        if not self._host_ok():
            return self._send(403, {"error": "bad host"})
        path, _, query = self.path.partition("?")
        if path in ("/", "/index.html"):
            return self._send(200, (HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
        if path == "/api/ping":
            return self._send(200, {"app": "properties-css-tuner"})
        if path == "/api/vaults":
            return self._send(200, list_vaults())
        if path == "/api/registered":
            return self._send(200, registered_not_listed())
        if path == "/api/preview-base":
            try:
                css, version = obsidian_app_css()
            except (OSError, KeyError, ValueError) as e:
                css, version = None, f"error: {e}"
            template = read_json(HERE / "preview-template.json", None)
            return self._send(200, {"appCss": css, "obsidianVersion": version, "template": template})
        if path in ("/api/state", "/api/vault-css"):
            from urllib.parse import parse_qs
            raw = parse_qs(query).get("path", [""])[0]
            try:
                v = vault_path(raw)
                return self._send(200, vault_state(v) if path == "/api/state" else vault_css(v))
            except ValueError as e:
                return self._send(400, {"error": str(e)})
        self._send(404, {"error": "not found"})

    def do_POST(self):
        # The custom header forces a CORS preflight, which this server never answers,
        # so other web pages cannot post here.
        if not self._host_ok() or self.headers.get("X-Tuner") != "1":
            return self._send(403, {"error": "forbidden"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return self._send(400, {"error": "bad json"})
        path = self.path
        try:
            if path == "/api/stop":
                self._send(200, {"ok": True})
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return
            if path == "/api/add-paths":
                raw = body.get("paths") or []
                for r in raw:
                    vault_path(r)                              # raises for a non-vault
                added = [norm(r) for r in raw]
                paths = remembered_paths()
                paths += [p for p in added if p not in paths]
                save_paths(paths)
                return self._send(200, {"ok": True, "paths": added})
            if path == "/api/remove-path":
                target = norm(body.get("path") or "")
                paths = remembered_paths()
                if target not in paths:
                    return self._send(400, {"error": "not in the list"})
                save_paths([p for p in paths if p != target])   # the vault itself is untouched
                return self._send(200, {"ok": True})
            vault = vault_path(body.get("path"))
            if path == "/api/apply":
                css = body.get("css") or ""
                if "properties-css-tuner settings:" not in css:
                    return self._send(400, {"error": "css lacks the settings header"})
                sf = snippet_file(vault)
                sf.parent.mkdir(exist_ok=True)
                backup = None
                if body.get("backup") and sf.exists():      # copying into another vault: keep its old settings
                    BACKUP_DIR.mkdir(exist_ok=True)
                    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
                    backup = BACKUP_DIR / f"{vault.name}-{SNIPPET}-{stamp}.css"
                    shutil.copy2(sf, backup)
                atomic_write(sf, css)
                st = vault_state(vault)
                if st["snippetEnabled"] and st["open"]:
                    msg = "Applied."   # Obsidian reloads an enabled snippet when the file changes
                    st2 = vault_state(vault)
                else:
                    msg = enable(vault, st)
                    st2 = vault_state(vault)
                    if msg.startswith("Applied and enabled"):
                        st2["snippetEnabled"] = True  # Obsidian writes appearance.json a moment later
                if backup:
                    msg += f" The previous snippet was saved as backups/{backup.name}."
                return self._send(200, {"ok": True, "message": msg, "state": st2})
            if path == "/api/remove":
                st = vault_state(vault)
                if st["open"] and st["cliOn"]:
                    run_eval(vault, f"app.customCss.setCssEnabledStatus('{SNIPPET}',false);return 'ok';")
                elif not st["open"] and st["snippetEnabled"]:
                    set_enabled_in_appearance(vault, False)
                sf = snippet_file(vault)
                if sf.exists():
                    sf.unlink()
                msg = "Snippet removed."
                if st["open"] and not st["cliOn"]:
                    msg += " Obsidian may keep showing it until you reload the vault."
                return self._send(200, {"ok": True, "message": msg, "state": vault_state(vault)})
        except ValueError as e:
            return self._send(400, {"error": str(e)})
        except OSError as e:
            return self._send(500, {"error": str(e)})
        self._send(404, {"error": "not found"})


def norm(p: str) -> str:
    return os.path.normpath(os.path.expanduser(p))


def remembered_paths():
    """The drop-down list. state.json once it exists; before that, the vaults in
    config.json (plus paths added by older versions under "custom")."""
    state = read_json(STATE_FILE, {})
    if isinstance(state.get("vaults"), list):
        paths = state["vaults"]
    else:
        paths = read_json(CONFIG_FILE, {}).get("vaults", []) + state.get("custom", [])
    out = []
    for p in paths:
        if isinstance(p, str) and norm(p) not in out:
            out.append(norm(p))
    return out


def save_paths(paths):
    state = read_json(STATE_FILE, {})
    state.pop("custom", None)
    state["vaults"] = paths
    atomic_write(STATE_FILE, json.dumps(state, indent=2, ensure_ascii=False) + "\n")


def list_vaults():
    _, reg = obsidian_registry()
    return [{"path": p, "name": os.path.basename(p), "open": reg.get(p, False),
             "missing": not os.path.isdir(os.path.join(p, ".obsidian"))} for p in remembered_paths()]


def registered_not_listed():
    _, reg = obsidian_registry()
    have = set(remembered_paths())
    return [{"path": p, "name": os.path.basename(p), "open": o} for p, o in sorted(reg.items())
            if p not in have and os.path.isdir(os.path.join(p, ".obsidian"))]


def already_running(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=1) as r:
            return json.load(r).get("app") == "properties-css-tuner"
    except Exception:
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--open", action="store_true", help="open the page in the browser")
    args = ap.parse_args()
    if already_running(args.port):
        print(f"Already running: http://localhost:{args.port}/")
        if args.open:
            webbrowser.open(f"http://localhost:{args.port}/")
        return
    try:
        httpd = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    except OSError:
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    url = f"http://localhost:{httpd.server_address[1]}/"
    print(f"Properties CSS tuner: {url}  (Ctrl+C or the Stop button to quit)")
    if args.open:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    print("Stopped.")


if __name__ == "__main__":
    main()
