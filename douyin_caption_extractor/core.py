from __future__ import annotations

import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence


SUPPORTED_MEDIA_EXTENSIONS = {
    ".mp4",
    ".mov",
    ".mkv",
    ".avi",
    ".flv",
    ".webm",
    ".m4v",
    ".mp3",
    ".m4a",
    ".wav",
    ".aac",
}


@dataclass(frozen=True)
class TranscriptSegment:
    start: float
    end: float
    text: str


@dataclass(frozen=True)
class TranscriptResult:
    source: Path
    txt_path: Path
    srt_path: Path
    segment_count: int


def format_srt_timestamp(seconds: float) -> str:
    total_ms = max(0, int(round(seconds * 1000)))
    ms = total_ms % 1000
    total_seconds = total_ms // 1000
    secs = total_seconds % 60
    total_minutes = total_seconds // 60
    mins = total_minutes % 60
    hours = total_minutes // 60
    return f"{hours:02}:{mins:02}:{secs:02},{ms:03}"


def decode_subprocess_output(data: bytes | str | None) -> str:
    if data is None:
        return ""
    if isinstance(data, str):
        return data
    return data.decode("utf-8", errors="replace")


def segments_to_srt(segments: Sequence[TranscriptSegment]) -> str:
    blocks = []
    visible_index = 1
    for segment in segments:
        text = segment.text.strip()
        if not text:
            continue
        blocks.append(
            f"{visible_index}\n"
            f"{format_srt_timestamp(segment.start)} --> {format_srt_timestamp(segment.end)}\n"
            f"{text}\n"
        )
        visible_index += 1
    return "\n".join(blocks)


def merge_segments_to_text(segments: Iterable[TranscriptSegment]) -> str:
    lines = [segment.text.strip() for segment in segments if segment.text.strip()]
    return "\n".join(lines) + ("\n" if lines else "")


def discover_media_files(path: Path) -> list[Path]:
    path = path.expanduser().resolve()
    if path.is_file():
        return [path] if _is_supported_media(path) else []
    if not path.exists():
        raise FileNotFoundError(f"Input path does not exist: {path}")
    if not path.is_dir():
        return []

    files = [candidate for candidate in path.rglob("*") if _is_supported_media(candidate)]
    return sorted(files, key=lambda item: str(item).lower())


def extract_audio(source: Path | str, output_dir: Path, stem: str | None = None) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    source_text = str(source)
    if stem is None:
        stem = Path(source_text).stem or "source"
    audio_path = output_dir / f"{stem}.wav"
    command = [
        "ffmpeg",
        "-y",
        "-i",
        source_text,
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-f",
        "wav",
        str(audio_path),
    ]
    completed = subprocess.run(command, capture_output=True)
    if completed.returncode != 0:
        stderr = decode_subprocess_output(completed.stderr).strip()
        raise RuntimeError(
            f"FFmpeg failed for {source}\nSTDERR:\n{stderr}"
        )
    return audio_path


def transcribe_audio(
    audio_path: Path,
    model_name: str,
    language: str,
    device: str,
    compute_type: str,
    beam_size: int = 5,
) -> list[TranscriptSegment]:
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError(
            "Missing dependency: faster-whisper. Install it with "
            "`python -m pip install -r requirements.txt`."
        ) from exc

    model = WhisperModel(model_name, device=device, compute_type=compute_type)
    raw_segments, _info = model.transcribe(
        str(audio_path),
        language=language,
        beam_size=beam_size,
        vad_filter=True,
    )
    return [
        TranscriptSegment(start=segment.start, end=segment.end, text=segment.text)
        for segment in raw_segments
    ]


def write_transcript_files(
    source: Path, output_dir: Path, segments: Sequence[TranscriptSegment]
) -> TranscriptResult:
    output_dir.mkdir(parents=True, exist_ok=True)
    base_name = source.stem
    txt_path = output_dir / f"{base_name}.txt"
    srt_path = output_dir / f"{base_name}.srt"
    txt_path.write_text(merge_segments_to_text(segments), encoding="utf-8")
    srt_path.write_text(segments_to_srt(segments), encoding="utf-8")
    return TranscriptResult(
        source=source,
        txt_path=txt_path,
        srt_path=srt_path,
        segment_count=len([segment for segment in segments if segment.text.strip()]),
    )


def transcribe_media_file(
    source: Path,
    output_dir: Path,
    model_name: str,
    language: str,
    device: str,
    compute_type: str,
) -> TranscriptResult:
    return transcribe_media_source(
        source=str(source),
        output_dir=output_dir,
        output_stem=source.stem,
        model_name=model_name,
        language=language,
        device=device,
        compute_type=compute_type,
    )


def transcribe_media_source(
    source: str,
    output_dir: Path,
    output_stem: str,
    model_name: str,
    language: str,
    device: str,
    compute_type: str,
) -> TranscriptResult:
    with tempfile.TemporaryDirectory(prefix="douyin-caption-") as temp_dir:
        audio_path = extract_audio(source, Path(temp_dir), stem=output_stem)
        segments = transcribe_audio(
            audio_path=audio_path,
            model_name=model_name,
            language=language,
            device=device,
            compute_type=compute_type,
        )
    pseudo_source = output_dir / f"{output_stem}.mp4"
    return write_transcript_files(pseudo_source, output_dir, segments)


def _is_supported_media(path: Path) -> bool:
    return path.is_file() and path.suffix.lower() in SUPPORTED_MEDIA_EXTENSIONS
