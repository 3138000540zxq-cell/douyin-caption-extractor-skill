from __future__ import annotations

import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from .core import (
    TranscriptResult,
    TranscriptSegment,
    decode_subprocess_output,
    write_transcript_files,
)


@dataclass(frozen=True)
class OcrFrame:
    time: float
    text: str


def normalize_ocr_text(text: str) -> str:
    return " ".join(text.split())


def merge_ocr_frames(
    frames: Iterable[OcrFrame], frame_interval: float
) -> list[TranscriptSegment]:
    segments: list[TranscriptSegment] = []
    current_text = ""
    current_start = 0.0
    current_end = 0.0

    for frame in frames:
        text = normalize_ocr_text(frame.text)
        if not text:
            if current_text:
                segments.append(
                    TranscriptSegment(
                        start=current_start, end=current_end, text=current_text
                    )
                )
                current_text = ""
            continue

        frame_end = frame.time + frame_interval
        if text == current_text:
            current_end = frame_end
            continue

        if current_text:
            segments.append(
                TranscriptSegment(start=current_start, end=current_end, text=current_text)
            )

        current_text = text
        current_start = frame.time
        current_end = frame_end

    if current_text:
        segments.append(
            TranscriptSegment(start=current_start, end=current_end, text=current_text)
        )

    return segments


def parse_crop_ratio(value: str) -> tuple[float, float, float, float]:
    parts = [float(part.strip()) for part in value.split(",")]
    if len(parts) != 4:
        raise ValueError("Crop ratio must contain left,top,width,height")
    left, top, width, height = parts
    if any(part < 0 or part > 1 for part in parts):
        raise ValueError("Crop ratio values must be between 0 and 1")
    if width <= 0 or height <= 0:
        raise ValueError("Crop width and height must be positive")
    if left + width > 1 or top + height > 1:
        raise ValueError("Crop rectangle must stay inside the frame")
    return left, top, width, height


def extract_ocr_subtitles(
    source: str,
    output_dir: Path,
    output_stem: str,
    fps: float,
    crop_ratio: tuple[float, float, float, float],
    min_score: float = 0.5,
    ocr_device: str = "cpu",
) -> TranscriptResult:
    frame_interval = 1.0 / fps
    with tempfile.TemporaryDirectory(prefix="douyin-ocr-") as temp_dir:
        frame_dir = Path(temp_dir)
        frame_paths = extract_frames(source, frame_dir, fps=fps, crop_ratio=crop_ratio)
        engine = create_ocr_engine(ocr_device=ocr_device)
        ocr_frames = [
            OcrFrame(
                time=index * frame_interval,
                text=ocr_image(frame_path, min_score=min_score, engine=engine),
            )
            for index, frame_path in enumerate(frame_paths)
        ]
    segments = merge_ocr_frames(ocr_frames, frame_interval=frame_interval)
    pseudo_source = output_dir / f"{output_stem}.mp4"
    return write_transcript_files(pseudo_source, output_dir, segments)


def extract_frames(
    source: str,
    output_dir: Path,
    fps: float,
    crop_ratio: tuple[float, float, float, float],
) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    left, top, width, height = crop_ratio
    crop = (
        f"crop=iw*{width}:ih*{height}:iw*{left}:ih*{top},"
        "scale=iw*2:ih*2"
    )
    pattern = output_dir / "frame_%06d.png"
    command = [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-i",
        source,
        "-vf",
        f"fps={fps},{crop}",
        str(pattern),
    ]
    completed = subprocess.run(command, capture_output=True)
    if completed.returncode != 0:
        stderr = decode_subprocess_output(completed.stderr).strip()
        raise RuntimeError(f"FFmpeg frame extraction failed\nSTDERR:\n{stderr}")
    return sorted(output_dir.glob("frame_*.png"))


def get_ocr_execution_providers() -> list[str]:
    try:
        import onnxruntime as ort
    except ImportError:
        return []
    return list(ort.get_available_providers())


def build_rapidocr_kwargs(
    ocr_device: str,
    available_providers: list[str] | None = None,
) -> dict[str, bool]:
    device = ocr_device.lower()
    providers = available_providers
    if providers is None:
        providers = get_ocr_execution_providers()

    if device == "auto":
        if "CUDAExecutionProvider" in providers:
            device = "cuda"
        elif "DmlExecutionProvider" in providers:
            device = "directml"
        else:
            device = "cpu"

    if device == "cuda":
        return {
            "det_use_cuda": True,
            "cls_use_cuda": True,
            "rec_use_cuda": True,
        }
    if device == "directml":
        return {
            "det_use_dml": True,
            "cls_use_dml": True,
            "rec_use_dml": True,
        }
    if device == "cpu":
        return {}

    raise ValueError(f"Unsupported OCR device: {ocr_device}")


def create_ocr_engine(ocr_device: str = "cpu"):
    try:
        from rapidocr_onnxruntime import RapidOCR
    except ImportError:
        try:
            from rapidocr import RapidOCR
        except ImportError as exc:
            raise RuntimeError(
                "Missing OCR dependency. Install it with "
                "`python -m pip install -r requirements.txt`."
            ) from exc

    kwargs = build_rapidocr_kwargs(ocr_device)
    return RapidOCR(**kwargs)


def ocr_image(image_path: Path, min_score: float = 0.5, engine=None) -> str:
    if engine is None:
        engine = create_ocr_engine()
    result, _ = engine(str(image_path))
    return ocr_result_to_text(result, min_score=min_score)


def ocr_result_to_text(result, min_score: float = 0.5) -> str:
    lines = []
    for item in result or []:
        if len(item) >= 3 and _safe_float(item[2]) < min_score:
            continue
        if len(item) >= 2:
            lines.append(str(item[1]))
    return normalize_ocr_text(" ".join(lines))


def _safe_float(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0
