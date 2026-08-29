from __future__ import annotations

import argparse
from pathlib import Path

from .core import transcribe_media_file, transcribe_media_source
from .ocr import extract_ocr_subtitles, parse_crop_ratio
from .resolver import ResolvedMedia, resolve_media_items
from .sources import collect_input_items, sanitize_output_stem


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Transcribe downloaded Douyin videos into TXT and SRT files."
    )
    parser.add_argument(
        "input",
        nargs="?",
        default="input_videos",
        help="Video/audio file or folder. Default: input_videos",
    )
    parser.add_argument(
        "-o",
        "--output",
        default="output_text",
        help="Output folder for .txt and .srt files. Default: output_text",
    )
    parser.add_argument(
        "-m",
        "--model",
        default="small",
        help="Whisper model name, such as small, medium, or large-v3. Default: small",
    )
    parser.add_argument(
        "--language",
        default="zh",
        help="Speech language code. Use zh for Chinese. Default: zh",
    )
    parser.add_argument(
        "--device",
        default="cpu",
        choices=["cpu", "cuda", "auto"],
        help="Run model on cpu, cuda, or auto. Default: cpu",
    )
    parser.add_argument(
        "--compute-type",
        default="int8",
        help="faster-whisper compute type. CPU default is int8.",
    )
    parser.add_argument(
        "--mode",
        default="asr",
        choices=["asr", "ocr"],
        help="Extraction mode: asr for speech recognition, ocr for visible subtitles.",
    )
    parser.add_argument(
        "--ocr-fps",
        type=float,
        default=1.5,
        help="Frames per second to sample in OCR mode. Default: 1.5",
    )
    parser.add_argument(
        "--ocr-crop",
        default="0.05,0.50,0.90,0.42",
        help="OCR crop as left,top,width,height ratios. Default targets lower screen.",
    )
    parser.add_argument(
        "--ocr-min-score",
        type=float,
        default=0.5,
        help="Minimum OCR confidence score to keep a text item. Default: 0.5",
    )
    parser.add_argument(
        "--ocr-device",
        default="cpu",
        choices=["cpu", "cuda", "directml", "auto"],
        help="OCR inference device: cpu, cuda, directml, or auto. Default: cpu",
    )
    parser.add_argument(
        "--playlist-items",
        default=None,
        help="Playlist item range to process, such as 1-3 or 1,3,5. Default: all.",
    )
    cookie_group = parser.add_mutually_exclusive_group()
    cookie_group.add_argument(
        "--cookies",
        default=None,
        help=(
            "Read cookies from a Netscape-format cookies.txt file for URL resolving. "
            "Used only for yt-dlp URL extraction."
        ),
    )
    cookie_group.add_argument(
        "--cookies-from-browser",
        default=None,
        help=(
            "Load cookies from a local browser for URL resolving, such as "
            "edge, chrome, or chrome:Default. Used only for yt-dlp URL extraction."
        ),
    )
    parser.add_argument(
        "--skip-existing",
        action="store_true",
        help="Skip items whose .txt and .srt outputs already exist.",
    )
    parser.add_argument(
        "--continue-on-error",
        action="store_true",
        help="Continue with later items when one item fails.",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    output_dir = Path(args.output)
    if args.cookies and not Path(args.cookies).is_file():
        parser.error(f"Cookies file does not exist: {args.cookies}")
    try:
        input_items = collect_input_items(args.input)
    except FileNotFoundError as exc:
        parser.error(str(exc))

    if not input_items:
        parser.error(f"No supported video/audio files or URLs found in: {args.input}")

    crop_ratio = parse_crop_ratio(args.ocr_crop)
    processing_items = expand_processing_items(input_items, args)
    errors = []
    print(f"Found {len(processing_items)} item(s). Output: {output_dir.resolve()}", flush=True)
    for index, item in enumerate(processing_items, start=1):
        label = item.value if item.kind == "file" else item.media.title or item.media.page_url
        if args.skip_existing and item_outputs_exist(item, output_dir, args.mode):
            print(f"[{index}/{len(processing_items)}] Skipping existing: {label}", flush=True)
            continue
        print(f"[{index}/{len(processing_items)}] Processing: {label}", flush=True)
        try:
            result = _process_item(item, output_dir, args, crop_ratio)
        except Exception as exc:
            errors.append((label, exc))
            print(f"  !! Failed: {exc}", flush=True)
            if not args.continue_on_error:
                raise
            continue
        print(
            f"  -> {result.txt_path} | {result.srt_path} "
            f"({result.segment_count} segment(s))",
            flush=True,
        )

    if errors:
        print(f"Done with {len(errors)} failure(s).", flush=True)
        for label, exc in errors:
            print(f"  - {label}: {exc}", flush=True)
        return 1

    print("Done.", flush=True)
    return 0


def expand_processing_items(input_items, args):
    expanded_items = []
    for item in input_items:
        if item.kind == "url":
            resolved_items = resolve_media_items(
                item.value,
                allow_playlist=True,
                playlist_items=args.playlist_items,
                cookie_file=args.cookies,
                cookies_from_browser=args.cookies_from_browser,
            )
            if not resolved_items:
                raise RuntimeError(f"Could not resolve any playable videos for: {item.value}")
            for resolved in resolved_items:
                expanded_items.append(ProcessingItem(kind="resolved", value=item.value, media=resolved))
        else:
            expanded_items.append(ProcessingItem(kind=item.kind, value=item.value, media=None))
    return expanded_items


def _process_item(item, output_dir: Path, args, crop_ratio):
    if item.kind == "file":
        path = Path(item.value)
        output_stem = sanitize_output_stem(path.stem)
        item_output_dir = build_item_output_dir(output_dir, output_stem)
        if args.mode == "ocr":
            return extract_ocr_subtitles(
                source=str(path),
                output_dir=item_output_dir,
                output_stem=output_stem,
                fps=args.ocr_fps,
                crop_ratio=crop_ratio,
                min_score=args.ocr_min_score,
                ocr_device=args.ocr_device,
            )
        return transcribe_media_file(
            source=path,
            output_dir=item_output_dir,
            model_name=args.model,
            language=args.language,
            device=args.device,
            compute_type=args.compute_type,
        )

    if item.kind == "resolved":
        resolved = item.media
        item_output_dir = build_item_output_dir(output_dir, resolved.output_stem)
        sources = resolved.stream_urls or (resolved.stream_url,)
        if args.mode == "ocr":
            return process_with_fallback_sources(
                sources=sources,
                process=lambda source: extract_ocr_subtitles(
                    source=source,
                    output_dir=item_output_dir,
                    output_stem=resolved.output_stem,
                    fps=args.ocr_fps,
                    crop_ratio=crop_ratio,
                    min_score=args.ocr_min_score,
                    ocr_device=args.ocr_device,
                ),
            )
        return process_with_fallback_sources(
            sources=sources,
            process=lambda source: transcribe_media_source(
                source=source,
                output_dir=item_output_dir,
                output_stem=resolved.output_stem,
                model_name=args.model,
                language=args.language,
                device=args.device,
                compute_type=args.compute_type,
            ),
        )

    raise ValueError(f"Unsupported input item kind: {item.kind}")


class ProcessingItem:
    def __init__(self, kind: str, value: str, media: ResolvedMedia | None):
        self.kind = kind
        self.value = value
        self.media = media


def build_item_output_dir(output_root: Path, output_stem: str) -> Path:
    return output_root / sanitize_output_stem(output_stem)


def process_with_fallback_sources(sources, process):
    source_list = list(sources)
    last_error = None
    for index, source in enumerate(source_list, start=1):
        try:
            return process(source)
        except RuntimeError as exc:
            last_error = exc
            if index >= len(source_list):
                break
            print(
                f"  !! Stream {index} failed, retrying alternate stream...",
                flush=True,
            )
    raise last_error


def item_outputs_exist(item: ProcessingItem, output_root: Path, mode: str) -> bool:
    txt_path, srt_path = expected_output_paths(item, output_root, mode)
    return txt_path.exists() and srt_path.exists()


def expected_output_paths(item: ProcessingItem, output_root: Path, mode: str) -> tuple[Path, Path]:
    folder_stem, file_stem = item_output_stems(item, mode)
    item_output_dir = build_item_output_dir(output_root, folder_stem)
    return item_output_dir / f"{file_stem}.txt", item_output_dir / f"{file_stem}.srt"


def item_output_stems(item: ProcessingItem, mode: str) -> tuple[str, str]:
    if item.kind == "file":
        raw_stem = Path(item.value).stem
        folder_stem = sanitize_output_stem(raw_stem)
        file_stem = folder_stem if mode == "ocr" else raw_stem
        return folder_stem, file_stem
    if item.kind == "resolved":
        output_stem = item.media.output_stem
        return output_stem, output_stem
    raise ValueError(f"Unsupported input item kind: {item.kind}")


if __name__ == "__main__":
    raise SystemExit(main())
