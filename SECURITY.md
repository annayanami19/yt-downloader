# Security Policy

## Supported versions

Only the latest release line receives security fixes:

| Version | Supported |
|---|---|
| 3.1.x   | ✅        |
| < 3.1   | ❌        |

## Reporting a vulnerability

Please report privately — **do not** open a public issue for security
problems:

1. Preferred: GitHub **Private vulnerability reporting**
   (Security tab → Report a vulnerability) on
   `annayanami19/yt-downloader`.
2. Alternative: email `annayanami19@gmail.com` with subject
   `[yt-downloader] security`.

You'll get a response as soon as possible, and a fix will be released as a
patch version once verified.

## Security-relevant design notes

- **`cookies.txt` holds your YouTube login session.** It is stored locally
  in the project root, gitignored, and never sent anywhere by the app
  (only to YouTube itself, when you choose the cookies option). Never commit
  it, paste its contents into issues, or share it — anyone with these
  cookies can act as your YouTube account.
- The app shells out to `pip` (yt-dlp, customtkinter) and downloads a
  portable **ffmpeg** build the first time prerequisites are installed.
  These use fixed, well-known distribution URLs (PyPI, gyan.dev) — audit
  `yt_download.py` if you want to verify before running.
- Download history/log only store titles and URLs — no credentials.
