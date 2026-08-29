# Troubleshooting

Use this guide only after a normal run fails. Keep retries bounded and preserve existing output with `--skip-existing`.

## Diagnose The Layer

Classify the failure before changing anything:

1. Input or short-link parsing.
2. Douyin metadata or playlist enumeration.
3. Authentication/cookies.
4. Media stream or FFmpeg.
5. OCR/ASR runtime.
6. Output verification.

Do not describe a platform-permission or shell-start failure as a Douyin failure.

## Fresh Cookies

If yt-dlp says fresh cookies are required:

1. Confirm the user authorizes use of a specific Netscape-format cookies file.
2. Retry the same item with `--cookies <path>` and `--skip-existing`.
3. Do not print or commit the file contents.

Prefer a user-exported Netscape file over direct browser access. Browser-cookie access requires separate explicit authorization.

## Browser Cookie Failures

- `cookie database locked`: the browser is probably open. Ask the user to close it; do not terminate it without explicit authorization.
- `Failed to decrypt with DPAPI`: stop the browser-cookie route and use an explicitly provided Netscape cookies file.
- A cookies file that still produces `Fresh cookies` is stale or does not carry a usable session. Ask for a fresh export instead of retrying repeatedly.

## FFmpeg EOF Or Stream Failure

The resolver may return multiple stream candidates. The CLI retries alternate candidates automatically. If all fail:

1. Re-resolve and retry the same item once.
2. If it still fails, record the item and continue only when `--continue-on-error` was requested.
3. Do not expand the playlist range while unresolved failures remain unreported.

## Encoding Errors On Windows

Set UTF-8 before rerunning the same range:

```powershell
$env:PYTHONIOENCODING = "utf-8"
```

This is especially important for titles containing emoji or uncommon Unicode characters.

## No Audio Stream

ASR requires an audio stream. If `ffprobe` reports none, use OCR when visible subtitles exist or obtain an authorized media file containing audio. OCR output is not a substitute for voice or prosody analysis.

## OCR Provider

Use `--ocr-device auto` first. On Windows, `DmlExecutionProvider` indicates DirectML is available. Provider log lines alone are not errors; verify the process exit code and output files.

CUDA requires a compatible NVIDIA driver, CUDA/cuDNN runtime, and an ONNX Runtime build that exposes `CUDAExecutionProvider`. A missing provider should be reported as a runtime configuration issue, not silently claimed as GPU execution.

## Stop Conditions

For one item, stop after the normal run plus one targeted retry unless the user supplies new state such as fresh cookies or a replacement media file. Report:

- completed and failed items;
- the blocking layer;
- output and log paths;
- the smallest next action needed.
