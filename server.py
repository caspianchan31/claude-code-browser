#!/usr/bin/env python3
"""claude-code-browser

Browse all your local repos and launch Claude Code in any of them.
Single-file zero-dependency dashboard.

Usage:
    python3 server.py [--root DIR] [--port N]

Env:
    CCB_ROOT  default root dir to scan (default: cwd)
    CCB_PORT  default port (default: 8765)
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import os
import platform
import shutil
import socketserver
import subprocess
import sys
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler
from pathlib import Path

# ---------------------------------------------------------------------------
# Config

ROOT: Path = Path.cwd()
PORT: int = 8765

DOC_PRIORITY = [
    "README.md", "readme.md", "Readme.md",
    "CLAUDE.md",
    "AGENTS.md", "AGENT.md",
    "ROADMAP.md",
    "CHANGELOG.md",
]

# ---------------------------------------------------------------------------
# Scan

def _resolve(p: Path) -> Path | None:
    try:
        return p.resolve(strict=True)
    except (OSError, RuntimeError):
        return None


def _list_md(target: Path) -> list[str]:
    """Top-level *.md files in target dir, ordered by DOC_PRIORITY then alpha."""
    try:
        names = [e.name for e in target.iterdir()
                 if e.is_file() and e.name.lower().endswith(".md")
                 and not e.name.startswith(".")]
    except OSError:
        return []
    pri = {n: i for i, n in enumerate(DOC_PRIORITY)}
    return sorted(names, key=lambda n: (pri.get(n, 999), n.lower()))


def scan() -> list[dict]:
    """Walk ROOT, return one entry per child dir (real or symlink).

    Each entry: {name, real_path (str), mtime (float), md (list[str])}
    """
    out = []
    try:
        children = sorted(ROOT.iterdir(), key=lambda p: p.name.lower())
    except OSError:
        return out
    for child in children:
        if child.name.startswith("."):
            continue
        real = _resolve(child)
        if real is None or not real.is_dir():
            continue
        try:
            mtime = real.stat().st_mtime
        except OSError:
            mtime = 0.0
        out.append({
            "name": child.name,
            "real_path": str(real),
            "mtime": mtime,
            "md": _list_md(real),
        })
    return out


def allowed_targets() -> dict[str, Path]:
    """Map of project name -> real path. Recomputed each request (security boundary)."""
    return {e["name"]: Path(e["real_path"]) for e in scan()}


def safe_md_path(project: str, filename: str) -> Path | None:
    """Resolve project + filename to a readable .md path, or None if rejected."""
    if not filename.lower().endswith(".md"):
        return None
    if "/" in filename or "\\" in filename or filename.startswith("."):
        return None
    targets = allowed_targets()
    base = targets.get(project)
    if base is None:
        return None
    candidate = (base / filename).resolve()
    try:
        candidate.relative_to(base.resolve())
    except ValueError:
        return None
    if not candidate.is_file():
        return None
    return candidate


def safe_asset_path(project: str, relpath: str) -> Path | None:
    """Resolve project + relative asset path for Markdown images, or None if rejected."""
    if not relpath or "\\" in relpath:
        return None
    parsed = urllib.parse.urlparse(relpath)
    if parsed.scheme or parsed.netloc or parsed.path.startswith("/"):
        return None
    parts = Path(parsed.path).parts
    if not parts or any(part in ("", ".", "..") or part.startswith(".") for part in parts):
        return None
    targets = allowed_targets()
    base = targets.get(project)
    if base is None:
        return None
    candidate = (base / parsed.path).resolve()
    try:
        candidate.relative_to(base.resolve())
    except ValueError:
        return None
    if not candidate.is_file():
        return None
    return candidate


# ---------------------------------------------------------------------------
# Spawn

def _claude_bin() -> str:
    found = shutil.which("claude")
    if found:
        return found
    fallback = Path.home() / ".local" / "bin" / "claude"
    return str(fallback) if fallback.exists() else "claude"


def open_in_file_manager(path: Path) -> tuple[bool, str]:
    system = platform.system()
    try:
        if system == "Darwin":
            subprocess.run(["open", "-R", str(path)], check=True)
        elif system == "Linux":
            subprocess.run(["xdg-open", str(path)], check=True)
        elif system == "Windows":
            subprocess.run(["explorer", "/select,", str(path)], check=True)
        else:
            return False, f"unsupported platform: {system}"
        return True, ""
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        return False, str(e)


def spawn_claude_terminal(cwd: Path) -> tuple[bool, str]:
    system = platform.system()
    claude = _claude_bin()
    cwd_q = str(cwd).replace('"', '\\"')
    try:
        if system == "Darwin":
            script = (
                'tell application "Terminal" to activate\n'
                f'tell application "Terminal" to do script "cd \\"{cwd_q}\\" && {claude}"'
            )
            subprocess.run(["osascript", "-e", script], check=True)
        elif system == "Linux":
            term = (shutil.which("x-terminal-emulator")
                    or shutil.which("gnome-terminal")
                    or shutil.which("konsole")
                    or shutil.which("xterm"))
            if not term:
                return False, "no terminal emulator found (tried x-terminal-emulator, gnome-terminal, konsole, xterm)"
            subprocess.Popen([term, "-e", f'bash -c "cd \\"{cwd_q}\\" && {claude}; exec bash"'])
        elif system == "Windows":
            subprocess.Popen(
                ["cmd", "/c", "start", "cmd", "/k", f'cd /d "{cwd}" && {claude}'],
                shell=False,
            )
        else:
            return False, f"unsupported platform: {system}"
        return True, ""
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        return False, str(e)


# ---------------------------------------------------------------------------
# HTML

PAGE_HOME = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>claude-code-browser</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  :root {
    --bg: #fafaf7; --fg: #1f1f1f; --muted: #777; --line: #e5e3dc;
    --card: #fff; --accent: #b85c38;
  }
  @media (prefers-color-scheme: dark) {
    :root { --bg: #1a1a1a; --fg: #ececec; --muted: #888; --line: #2e2e2e; --card: #232323; }
  }
  * { box-sizing: border-box; }
  body { margin: 0; background: var(--bg); color: var(--fg);
    font: 14px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif; }
  header { padding: 24px 32px 12px; border-bottom: 1px solid var(--line);
    display: flex; align-items: baseline; justify-content: space-between; flex-wrap: wrap; gap: 12px; }
  h1 { margin: 0; font-size: 18px; font-weight: 600; }
  h1 a { color: inherit; text-decoration: none; }
  .meta { color: var(--muted); font-size: 12px; }
  .meta a { color: var(--accent); text-decoration: none; margin-left: 12px; }
  main { padding: 24px 32px; }
  .grid { display: grid; gap: 12px;
    grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); }
  .card { background: var(--card); border: 1px solid var(--line); border-radius: 8px;
    padding: 14px 16px; display: flex; flex-direction: column; gap: 8px; }
  .card h2 { margin: 0; font-size: 15px; font-weight: 600; word-break: break-all; }
  .card .docs { font-size: 11px; color: var(--muted); display: flex; flex-wrap: wrap; gap: 6px; }
  .card .docs span { background: var(--bg); padding: 2px 6px; border-radius: 3px; }
  .card .actions { display: flex; gap: 6px; margin-top: auto; padding-top: 6px; flex-wrap: wrap; }
  .card button, .card a.btn {
    font: inherit; font-size: 12px; padding: 5px 10px; border: 1px solid var(--line);
    background: transparent; color: var(--fg); border-radius: 4px; cursor: pointer;
    text-decoration: none; }
  .card button:hover, .card a.btn:hover { border-color: var(--accent); color: var(--accent); }
  .card .path { font-size: 11px; color: var(--muted); word-break: break-all; font-family: ui-monospace, Menlo, monospace; }
  .empty { color: var(--muted); padding: 40px 0; text-align: center; }
  .toast { position: fixed; bottom: 20px; left: 50%; transform: translateX(-50%);
    background: var(--fg); color: var(--bg); padding: 8px 16px; border-radius: 4px;
    font-size: 13px; opacity: 0; transition: opacity 0.2s; pointer-events: none; }
  .toast.show { opacity: 0.95; }
</style>
</head>
<body>
<header>
  <h1><a href="/">claude-code-browser</a></h1>
  <div class="meta">
    root: <code>__ROOT__</code>
    <a href="/docs">docs →</a>
  </div>
</header>
<main>
  <div id="grid" class="grid"></div>
  <div id="empty" class="empty" style="display:none">
    No subdirectories found in <code>__ROOT__</code>.<br>
    Start the server from a folder containing your repos, or pass <code>--root /path/to/your/code</code>.
  </div>
</main>
<div id="toast" class="toast"></div>
<script>
const data = __DATA__;
const grid = document.getElementById('grid');
const empty = document.getElementById('empty');
const toast = document.getElementById('toast');

function showToast(msg, ok=true) {
  toast.textContent = msg;
  toast.style.background = ok ? '' : '#c0392b';
  toast.classList.add('show');
  setTimeout(() => toast.classList.remove('show'), 2000);
}

async function post(url, body) {
  const r = await fetch(url, { method: 'POST', headers: {'content-type':'application/json'}, body: JSON.stringify(body) });
  const j = await r.json().catch(() => ({}));
  if (!r.ok || j.ok === false) {
    showToast(j.error || ('failed: ' + r.status), false);
    return false;
  }
  return true;
}

if (!data.length) {
  empty.style.display = 'block';
} else {
  for (const p of data) {
    const card = document.createElement('div');
    card.className = 'card';
    const docs = (p.md || []).map(m => `<span>${m}</span>`).join('');
    card.innerHTML = `
      <h2>${p.name}</h2>
      <div class="path">${p.real_path}</div>
      <div class="docs">${docs || '<span style="opacity:0.5">no .md</span>'}</div>
      <div class="actions">
        <button data-act="claude">▸ Claude</button>
        <button data-act="finder">Finder</button>
        <a class="btn" href="/docs#${encodeURIComponent(p.name)}">README</a>
      </div>`;
    card.querySelector('[data-act=claude]').onclick = async () => {
      if (await post('/api/claude', { project: p.name })) showToast('opened ' + p.name);
    };
    card.querySelector('[data-act=finder]').onclick = async () => {
      if (await post('/api/open', { project: p.name })) showToast('revealed in file manager');
    };
    grid.appendChild(card);
  }
}
</script>
</body>
</html>
"""

PAGE_DOCS = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>docs · claude-code-browser</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" media="(prefers-color-scheme: light)" href="https://cdn.jsdelivr.net/gh/highlightjs/cdn-release@11.9.0/build/styles/github.min.css">
<link rel="stylesheet" media="(prefers-color-scheme: dark)" href="https://cdn.jsdelivr.net/gh/highlightjs/cdn-release@11.9.0/build/styles/github-dark.min.css">
<style>
  :root {
    --bg: #fafaf7; --fg: #1f1f1f; --muted: #777; --line: #e5e3dc;
    --card: #fff; --accent: #b85c38; --sidebar-bg: #f3f1ea;
  }
  @media (prefers-color-scheme: dark) {
    :root { --bg: #1a1a1a; --fg: #ececec; --muted: #888; --line: #2e2e2e; --card: #232323; --sidebar-bg: #181818; }
  }
  * { box-sizing: border-box; }
  body { margin: 0; background: var(--bg); color: var(--fg);
    font: 14px/1.6 -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif;
    height: 100vh; display: grid; grid-template-rows: auto 1fr; }
  header { padding: 14px 24px; border-bottom: 1px solid var(--line);
    display: flex; align-items: baseline; gap: 16px; }
  header h1 { margin: 0; font-size: 16px; font-weight: 600; }
  header h1 a { color: inherit; text-decoration: none; }
  header .meta { color: var(--muted); font-size: 12px; }
  header a.back { color: var(--accent); text-decoration: none; font-size: 13px; margin-left: auto; }
  .layout { display: grid; grid-template-columns: 260px 1fr; min-height: 0; }
  aside { background: var(--sidebar-bg); border-right: 1px solid var(--line);
    overflow-y: auto; padding: 12px 0; }
  aside .proj { padding: 7px 16px; cursor: pointer; display: flex; justify-content: space-between;
    align-items: center; gap: 8px; }
  aside .proj:hover { background: var(--bg); }
  aside .proj.active { background: var(--card); border-left: 2px solid var(--accent); padding-left: 14px; }
  aside .proj .name { font-size: 13px; word-break: break-all; }
  aside .proj .badge { font-size: 11px; color: var(--muted); background: var(--bg);
    padding: 1px 6px; border-radius: 8px; flex-shrink: 0; }
  .main { display: grid; grid-template-rows: auto 1fr; min-height: 0; }
  .tabs { border-bottom: 1px solid var(--line); padding: 8px 24px 0;
    display: flex; gap: 2px; overflow-x: auto; flex-shrink: 0; }
  .tabs button { font: inherit; font-size: 12px; padding: 6px 12px; border: 1px solid var(--line);
    border-bottom: none; background: var(--sidebar-bg); color: var(--muted);
    border-radius: 4px 4px 0 0; cursor: pointer; white-space: nowrap; }
  .tabs button.active { background: var(--card); color: var(--fg); }
  .content { padding: 24px 32px; overflow-y: auto; max-width: 880px; }
  .content h1, .content h2, .content h3 { line-height: 1.3; }
  .content h1 { font-size: 22px; margin-top: 0; }
  .content h2 { font-size: 18px; border-bottom: 1px solid var(--line); padding-bottom: 4px; margin-top: 28px; }
  .content h3 { font-size: 15px; margin-top: 24px; }
  .content code { background: var(--sidebar-bg); padding: 2px 5px; border-radius: 3px;
    font-family: ui-monospace, Menlo, monospace; font-size: 0.92em; }
  .content pre { background: var(--sidebar-bg); padding: 12px 16px; border-radius: 5px;
    overflow-x: auto; }
  .content pre code { background: transparent; padding: 0; }
  .content a { color: var(--accent); }
  .content img { max-width: 100%; height: auto; border: 1px solid var(--line); border-radius: 6px; }
  .content blockquote { border-left: 3px solid var(--line); margin: 12px 0; padding: 4px 14px; color: var(--muted); }
  .content table { border-collapse: collapse; }
  .content th, .content td { border: 1px solid var(--line); padding: 6px 12px; }
  .empty { color: var(--muted); padding: 40px; text-align: center; }
</style>
</head>
<body>
<header>
  <h1><a href="/">claude-code-browser</a></h1>
  <div class="meta">root: <code>__ROOT__</code></div>
  <a class="back" href="/">← grid</a>
</header>
<div class="layout">
  <aside id="sidebar"></aside>
  <div class="main">
    <div class="tabs" id="tabs"></div>
    <div class="content" id="content">
      <div class="empty">Select a project from the sidebar.</div>
    </div>
  </div>
</div>
<script src="https://cdn.jsdelivr.net/npm/marked/marked.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/dompurify@3.0.6/dist/purify.min.js"></script>
<script src="https://cdn.jsdelivr.net/gh/highlightjs/cdn-release@11.9.0/build/highlight.min.js"></script>
<script>
const data = __DATA__;
const sidebar = document.getElementById('sidebar');
const tabsEl = document.getElementById('tabs');
const contentEl = document.getElementById('content');

let activeProject = null;
let activeFile = null;

function renderSidebar() {
  sidebar.innerHTML = '';
  for (const p of data) {
    const el = document.createElement('div');
    el.className = 'proj' + (p.name === activeProject ? ' active' : '');
    el.innerHTML = `<span class="name">${p.name}</span><span class="badge">${(p.md||[]).length}</span>`;
    el.onclick = () => selectProject(p.name);
    sidebar.appendChild(el);
  }
}

function selectProject(name) {
  activeProject = name;
  const p = data.find(x => x.name === name);
  if (!p) return;
  activeFile = (p.md && p.md[0]) || null;
  history.replaceState(null, '', '#' + encodeURIComponent(name));
  renderSidebar();
  renderTabs(p);
  loadContent();
}

function renderTabs(p) {
  tabsEl.innerHTML = '';
  for (const f of (p.md || [])) {
    const b = document.createElement('button');
    b.textContent = f;
    if (f === activeFile) b.classList.add('active');
    b.onclick = () => { activeFile = f; renderTabs(p); loadContent(); };
    tabsEl.appendChild(b);
  }
}

async function loadContent() {
  if (!activeProject || !activeFile) {
    contentEl.innerHTML = '<div class="empty">No .md files in this project.</div>';
    return;
  }
  contentEl.innerHTML = '<div class="empty">Loading…</div>';
  const url = '/api/md?project=' + encodeURIComponent(activeProject)
            + '&file=' + encodeURIComponent(activeFile);
  try {
    const r = await fetch(url);
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const text = await r.text();
    const html = DOMPurify.sanitize(marked.parse(text));
    contentEl.innerHTML = html;
    contentEl.querySelectorAll('img').forEach(img => {
      const src = img.getAttribute('src') || '';
      if (new RegExp('^(https?:|data:|blob:|/|#)', 'i').test(src)) return;
      img.src = '/api/asset?project=' + encodeURIComponent(activeProject)
              + '&path=' + encodeURIComponent(src);
    });
    contentEl.querySelectorAll('pre code').forEach(b => hljs.highlightElement(b));
  } catch (e) {
    contentEl.innerHTML = '<div class="empty">Failed to load: ' + e.message + '</div>';
  }
}

renderSidebar();
const initial = decodeURIComponent((location.hash || '').slice(1));
if (initial && data.find(p => p.name === initial)) {
  selectProject(initial);
} else {
  const first = data.find(p => p.md && p.md.length) || data[0];
  if (first) selectProject(first.name);
}
</script>
</body>
</html>
"""

# ---------------------------------------------------------------------------
# Handler

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write("[%s] %s\n" % (self.log_date_time_string(), fmt % args))

    # --- helpers
    def _send_json(self, obj, status=HTTPStatus.OK):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("content-type", "application/json; charset=utf-8")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, html: str):
        body = html.encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("content-type", "text/html; charset=utf-8")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_text(self, text: str, ctype="text/plain; charset=utf-8"):
        body = text.encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("content-type", ctype)
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        n = int(self.headers.get("content-length") or 0)
        if not n:
            return {}
        try:
            return json.loads(self.rfile.read(n).decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return {}

    # --- routes
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path == "/":
            data = json.dumps(scan())
            html = (PAGE_HOME
                    .replace("__ROOT__", str(ROOT))
                    .replace("__DATA__", data))
            return self._send_html(html)

        if path == "/docs":
            data = json.dumps(scan())
            html = (PAGE_DOCS
                    .replace("__ROOT__", str(ROOT))
                    .replace("__DATA__", data))
            return self._send_html(html)

        if path == "/api/scan":
            return self._send_json(scan())

        if path == "/api/md":
            project = (qs.get("project") or [""])[0]
            filename = (qs.get("file") or [""])[0]
            target = safe_md_path(project, filename)
            if target is None:
                return self._send_json({"ok": False, "error": "not allowed"}, HTTPStatus.FORBIDDEN)
            try:
                text = target.read_text(encoding="utf-8", errors="replace")
            except OSError as e:
                return self._send_json({"ok": False, "error": str(e)}, HTTPStatus.INTERNAL_SERVER_ERROR)
            return self._send_text(text, "text/markdown; charset=utf-8")

        if path == "/api/asset":
            project = (qs.get("project") or [""])[0]
            relpath = (qs.get("path") or [""])[0]
            target = safe_asset_path(project, relpath)
            if target is None:
                return self._send_json({"ok": False, "error": "not allowed"}, HTTPStatus.FORBIDDEN)
            try:
                body = target.read_bytes()
            except OSError as e:
                return self._send_json({"ok": False, "error": str(e)}, HTTPStatus.INTERNAL_SERVER_ERROR)
            ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
            self.send_response(HTTPStatus.OK)
            self.send_header("content-type", ctype)
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        return self._send_json({"ok": False, "error": "not found"}, HTTPStatus.NOT_FOUND)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        body = self._read_json()
        project = body.get("project", "")
        targets = allowed_targets()
        target = targets.get(project)
        if target is None:
            return self._send_json({"ok": False, "error": "unknown project"}, HTTPStatus.BAD_REQUEST)

        if path == "/api/open":
            ok, err = open_in_file_manager(target)
            return self._send_json({"ok": ok, "error": err} if not ok else {"ok": True})

        if path == "/api/claude":
            ok, err = spawn_claude_terminal(target)
            return self._send_json({"ok": ok, "error": err} if not ok else {"ok": True})

        return self._send_json({"ok": False, "error": "not found"}, HTTPStatus.NOT_FOUND)


class ReusableServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


# ---------------------------------------------------------------------------
# Main

def main():
    global ROOT, PORT
    parser = argparse.ArgumentParser(description="claude-code-browser")
    parser.add_argument("--root", default=os.environ.get("CCB_ROOT") or str(Path.cwd()),
                        help="Directory to scan for projects (default: cwd or $CCB_ROOT)")
    parser.add_argument("--port", type=int,
                        default=int(os.environ.get("CCB_PORT") or 8765),
                        help="Port to listen on (default: 8765 or $CCB_PORT)")
    args = parser.parse_args()

    root = Path(args.root).expanduser().resolve()
    if not root.is_dir():
        print(f"error: --root {root} is not a directory", file=sys.stderr)
        sys.exit(1)
    ROOT = root
    PORT = args.port

    print(f"claude-code-browser  root={ROOT}  http://localhost:{PORT}")
    with ReusableServer(("127.0.0.1", PORT), Handler) as srv:
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            print("\nbye")


if __name__ == "__main__":
    main()
