# claude-code-browser

> Browse all your local repos and launch Claude Code in any of them. Zero dependencies, single Python file.

A local web dashboard for developers who juggle dozens of repos and use [Claude Code](https://claude.com/claude-code). Point it at the folder where your projects live, get a grid of cards, click `▸ Claude` to spawn a terminal with Claude Code already `cd`'d into that repo. A second page reads every `README.md` / `CLAUDE.md` / `AGENTS.md` in your workspace without leaving the browser.

![screenshot placeholder](screenshots/grid.png)

## Why

If you have one repo, you don't need this — `cd && claude` is fine. If you have 30, the friction of remembering paths and opening terminals adds up. This is a launcher for that case, with the side benefit of being a workspace-wide README reader.

## Install

No install. One file, stdlib only, Python 3.9+.

```sh
curl -O https://raw.githubusercontent.com/caspianchan31/claude-code-browser/main/server.py
python3 server.py --root ~/code
```

Then open <http://localhost:8765>.

Or clone:

```sh
git clone https://github.com/caspianchan31/claude-code-browser.git
cd claude-code-browser
python3 server.py --root ~/code
```

## Usage

```sh
python3 server.py [--root DIR] [--port N]
```

| Flag | Default | Notes |
|---|---|---|
| `--root` | `cwd` | Directory to scan. One card per immediate subdirectory. Symlinks are followed. |
| `--port` | `8765` | Listens on `127.0.0.1` only. |

Env vars `CCB_ROOT` and `CCB_PORT` work too.

### What you see

- **`/`** — grid of project cards with three buttons each: `▸ Claude` (spawns a terminal in that repo with `claude` running), `Finder` (reveals in your OS file manager), `README` (jumps to the docs page).
- **`/docs`** — sidebar of all projects (with a badge counting `.md` files), tab bar across the top for that project's markdown files, content pane on the right. Click a tab, render via `marked.js` + `DOMPurify` + `highlight.js` (loaded from CDN).

Markdown files shown are the **top-level** `*.md` files in each project, ordered: `README.md` → `CLAUDE.md` → `AGENTS.md` → `ROADMAP.md` → `CHANGELOG.md` → alphabetical.

## Platform support

| Action | macOS | Linux | Windows |
|---|---|---|---|
| Browse / read markdown | ✅ | ✅ | ✅ |
| Reveal in file manager | `open -R` | `xdg-open` | `explorer /select,` |
| Spawn Claude in terminal | `osascript` → Terminal.app | tries `x-terminal-emulator` / `gnome-terminal` / `konsole` / `xterm` | `cmd /k` |

The browser/markdown half is fully cross-platform. Terminal spawning is best-effort — file an issue if your setup isn't covered.

## Security model

- Listens on `127.0.0.1` only — never exposed to the network.
- The `/api/md` endpoint only serves `.md` files inside one of the resolved project directories. Filenames containing `/`, `\`, or starting with `.` are rejected. The resolved path is checked to live under the project root before reading.
- `claude` binary is resolved via `shutil.which("claude")` with a fallback to `~/.local/bin/claude`.

## Non-goals

This tool deliberately does **not** do:

- Token / cost / usage monitoring (use [sniffly](https://github.com/chiphuyen/sniffly), [codeburn](https://github.com/getagentseal/codeburn), or [cc-lens](https://github.com/Arindam200/cc-lens) for that)
- Embedded terminal in the browser
- Git status, branch info, commit history
- Recursive markdown discovery (only top-level `*.md` per project)
- Editing markdown — this is a viewer

If you want any of these, say so in an issue. Some may land in v0.2; some never will.

## License

MIT — see [LICENSE](LICENSE).
