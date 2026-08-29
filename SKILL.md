---
name: douyin-caption-extractor
description: Extract visible subtitles with OCR or transcribe speech from local media, Douyin single-video links, and Douyin collections into TXT and SRT files. Use for authorized subtitle extraction, not for bypassing access controls or collecting unrelated account data.
metadata:
  short-description: Extract Douyin subtitles to TXT and SRT
---

# Douyin Caption Extractor

Extract subtitles from local media or user-provided Douyin links. Resolve every path relative to this `SKILL.md` unless the user names another project directory.

## Choose The Mode

- Use `--mode ocr` when the video already displays subtitles. This is the preferred mode for short-form videos with burned-in Chinese captions.
- Use `--mode asr` for speech transcription when visible captions are absent or incomplete.
- Use local media when available. It is more stable and does not require network access or account state.

## Authorization Boundary

Before accessing a URL, confirm that the user requested that exact link or collection. Before reading a cookies file or browser login state, state the precise file/browser and obtain explicit authorization for that access.

- Never print cookie values, signed media URLs, private messages, favorites, profile data, or unrelated browser content.
- Never commit cookies, downloaded media, generated transcripts, or logs containing temporary media URLs.
- Do not close a browser or terminate its processes unless the user explicitly authorizes that action.
- Process only content the user owns or is authorized to use. Do not present the tool as an access-control bypass.

## Setup

Require Python 3.10+ and FFmpeg on `PATH`.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

For DirectML OCR on Windows:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-ocr-directml.txt
```

## Run

Local video OCR:

```powershell
.\.venv\Scripts\python.exe transcribe_douyin.py "input.mp4" -o output_text --mode ocr --ocr-device auto
```

Single authorized Douyin link:

```powershell
.\.venv\Scripts\python.exe transcribe_douyin.py "<share-url>" -o output_text --mode ocr --ocr-device auto
```

Collection batch:

```powershell
.\.venv\Scripts\python.exe transcribe_douyin.py "<collection-url>" -o output_text --mode ocr --ocr-device auto --playlist-items 1-20 --skip-existing --continue-on-error
```

Use `--cookies <netscape-cookies-file>` only after the user authorizes that exact file. Treat `--cookies-from-browser` as higher risk because it reads browser login state.

## Verify Results

For every actual item found, verify:

- one non-empty `.txt` file;
- one non-empty `.srt` file;
- SRT segment count based on timestamp lines containing `-->`;
- failures and the exact log path;
- whether a short collection batch indicates a natural endpoint or a resolver failure.

For batches, use ranges of about 20 items and wait for verification before expanding the range. Prefer `--skip-existing` for retries.

## Failure Handling

Read [references/troubleshooting.md](references/troubleshooting.md) when URL resolution, cookies, FFmpeg, encoding, OCR providers, or media streams fail. Stop after the documented bounded retries and report the blocking layer clearly.
