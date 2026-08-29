# Douyin Caption Extractor Skill

A Codex Skill and Python CLI for extracting visible captions with OCR or transcribing speech from local media and user-authorized Douyin links. It writes one `.txt` and one `.srt` file per video.

This project is not affiliated with Douyin or ByteDance. Use it only for media you own or are authorized to process, and comply with applicable platform terms and copyright law.

## Features

- Local video and audio input
- Douyin single-video links and collection ranges
- Burned-in subtitle OCR
- Speech recognition with faster-whisper
- TXT and SRT output
- CPU, NVIDIA CUDA, and Windows DirectML OCR selection
- Resume and continue-on-error options for batches
- Optional user-supplied Netscape cookies file

## Requirements

- Python 3.10+
- FFmpeg available on `PATH`

## Install

```powershell
git clone https://github.com/3138000540zxq-cell/douyin-caption-extractor-skill.git
cd douyin-caption-extractor-skill
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Windows DirectML OCR:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-ocr-directml.txt
```

## Usage

Local video OCR:

```powershell
.\.venv\Scripts\python.exe transcribe_douyin.py input.mp4 -o output_text --mode ocr --ocr-device auto
```

Authorized Douyin share link:

```powershell
.\.venv\Scripts\python.exe transcribe_douyin.py "<share-url>" -o output_text --mode ocr --ocr-device auto
```

Collection range:

```powershell
.\.venv\Scripts\python.exe transcribe_douyin.py "<collection-url>" -o output_text --mode ocr --ocr-device auto --playlist-items 1-20 --skip-existing --continue-on-error
```

Speech transcription:

```powershell
.\.venv\Scripts\python.exe transcribe_douyin.py input.mp4 -o output_text --mode asr -m small --device cpu --compute-type int8
```

When a public link requires authentication, export cookies yourself in Netscape format and pass the file explicitly:

```powershell
.\.venv\Scripts\python.exe transcribe_douyin.py "<share-url>" --mode ocr --cookies "path\to\cookies.txt"
```

Cookie files, generated transcripts, logs, and media are ignored by Git. Never share a cookies file.

## Install As A Codex Skill

Clone this repository into your Codex skills directory:

```powershell
git clone https://github.com/3138000540zxq-cell/douyin-caption-extractor-skill.git "$env:USERPROFILE\.codex\skills\douyin-caption-extractor"
```

Invoke it explicitly as `$douyin-caption-extractor`, or let Codex select it for subtitle-extraction requests.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

## Privacy And Security

- No cookies, login state, downloaded media, generated subtitles, or processing logs are included in this repository.
- Browser-cookie access is optional and should be used only with explicit user authorization.
- Temporary signed media URLs should not be pasted into logs, issues, or bug reports.
- Platform behavior can change; URL extraction may stop working even when local-media processing continues to work.

## License

MIT. Third-party dependencies and downloaded models retain their own licenses.
