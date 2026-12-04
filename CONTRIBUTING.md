# Contributing to yt-downloader

**English | [Bahasa Indonesia](docs/index.md)** — the in-depth docs are in
Indonesian ([Diátaxis](https://diataxis.fr/) layout under `docs/`); this guide
is the English entry point for contributors.

Thanks for your interest in improving **yt-downloader** — a Windows-focused
YouTube downloader (single videos & playlists → MP4 or audio) with a CLI
menu and an HTML GUI (pywebview), plus a CustomTkinter fallback GUI in
`legacy/`.

## Project layout

See [`docs/reference/struktur-file.md`](docs/reference/struktur-file.md) for
the full file map (runtime artifacts vs. source). Short version:

- `yt_download.py` — core: download logic, prerequisites, CLI menu
- `yt_gui.py` — HTML GUI backend (pywebview/WebView2), serves `ui/`
- `legacy/` — CustomTkinter fallback GUI + its launcher (kept for emergencies)
- `tests/` — headless smoke tests (Python) and jsdom UI tests (JS)

## Development setup

Requirements: **Python 3.9+** (developed on 3.13, Windows).

```sh
git clone https://github.com/annayanami19/yt-downloader.git
cd yt-downloader
python -m pip install -r requirements.txt   # runtime deps
python -m pip install -e ".[dev]"           # + ruff & pytest
```

`yt-dlp` and portable ffmpeg do **not** need manual setup — the app installs
them itself on first run (menu `1` / the *Install Prerequisites* button).

## Running the app

- GUI (recommended): `YT-DOWNLOAD-GUI.bat`
- CLI menu: `YT-DOWNLOAD.bat` (or `python yt_download.py <URL>`)
- Legacy fallback GUI: `legacy\YT-DOWNLOAD-GUI-LEGACY.bat`

## Tests

Backend smoke tests run **headless** (network and files are mocked — no real
downloads, nothing touches your `history.json`/`downloads/`):

```sh
python tests/test_backend_smoke.py     # from the repo root; exit 0 = pass
```

See [`tests/README.md`](tests/README.md) for the full testing approach,
including the jsdom-based UI tests (`tests/ui_functional.test.js`, needs
Node.js — not wired into CI yet).

## Lint & style

The project uses **ruff** (configured in `pyproject.toml`, line length 100,
target py39):

```sh
ruff check .
ruff format --diff   # preview only — the codebase is not ruff-formatted yet
```

Please don't reformat unrelated code in a functional PR — keep diffs focused.

## Commit & PR conventions

- Commits follow **Conventional Commits** with Indonesian subjects, e.g.
  `fix(v3.1): ...`, `feat(v3.0): ...`, `chore: ...`, `docs: ...`.
- Open a PR against `main`; keep one logical change per PR.
- CI must pass (ruff + backend smoke test on Windows).
- Update `CHANGELOG.md` under `## [Unreleased]` for user-visible changes.

## Reporting bugs

Use the **bug report template** (Issues → New issue). Always include the
last lines of `log/download.log` around the failure — that's where the real
error message lives.

## Security

Never commit or share `cookies.txt` (it contains your YouTube login session).
See [`SECURITY.md`](SECURITY.md) for reporting vulnerabilities.

## License

By contributing, you agree that your contributions are licensed under the
[MIT License](LICENSE).
