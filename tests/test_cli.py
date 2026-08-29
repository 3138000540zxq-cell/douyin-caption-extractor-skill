from pathlib import Path
from types import SimpleNamespace

import pytest

from douyin_caption_extractor import cli
from douyin_caption_extractor.cli import build_item_output_dir, build_parser
from douyin_caption_extractor.core import TranscriptResult
from douyin_caption_extractor.resolver import ResolvedMedia


def test_cli_accepts_ocr_mode_options():
    args = build_parser().parse_args(
        [
            "urls.txt",
            "--mode",
            "ocr",
            "--ocr-fps",
            "2",
            "--ocr-crop",
            "0.05,0.50,0.90,0.42",
            "--ocr-min-score",
            "0.7",
            "--ocr-device",
            "cuda",
            "--playlist-items",
            "1-3",
            "--cookies-from-browser",
            "edge",
            "--skip-existing",
            "--continue-on-error",
        ]
    )

    assert args.mode == "ocr"
    assert args.ocr_fps == 2
    assert args.ocr_crop == "0.05,0.50,0.90,0.42"
    assert args.ocr_min_score == 0.7
    assert args.ocr_device == "cuda"
    assert args.playlist_items == "1-3"
    assert args.cookies_from_browser == "edge"
    assert args.skip_existing is True
    assert args.continue_on_error is True


def test_cli_accepts_cookie_file_option():
    args = build_parser().parse_args(["urls.txt", "--cookies", "private/douyin.cookies.txt"])

    assert args.cookies == "private/douyin.cookies.txt"
    assert args.cookies_from_browser is None


def test_cli_defaults_to_grouped_subtitle_directory():
    args = build_parser().parse_args(["urls.txt"])

    assert args.output == "output_text"


def test_cli_rejects_cookie_file_and_browser_together():
    with pytest.raises(SystemExit):
        build_parser().parse_args(
            ["urls.txt", "--cookies", "private/douyin.cookies.txt", "--cookies-from-browser", "edge"]
        )


def test_builds_per_item_output_directory():
    assert build_item_output_dir(Path("output_text"), "author/title?") == (
        Path("output_text") / "author_title"
    )


def test_main_skips_existing_item_outputs(tmp_path, monkeypatch):
    output_root = tmp_path / "output_text"
    item_dir = output_root / "demo"
    item_dir.mkdir(parents=True)
    (item_dir / "demo.txt").write_text("already done\n", encoding="utf-8")
    (item_dir / "demo.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nalready done\n", encoding="utf-8")

    item = cli.ProcessingItem(kind="file", value="demo.mp4", media=None)
    monkeypatch.setattr(cli, "collect_input_items", lambda raw_input: [object()])
    monkeypatch.setattr(cli, "expand_processing_items", lambda input_items, args: [item])

    def fail_if_processed(*args, **kwargs):
        raise AssertionError("existing outputs should not be processed again")

    monkeypatch.setattr(cli, "_process_item", fail_if_processed)
    monkeypatch.setattr(
        "sys.argv",
        [
            "transcribe_douyin.py",
            "demo.mp4",
            "-o",
            str(output_root),
            "--skip-existing",
        ],
    )

    assert cli.main() == 0


def test_process_resolved_item_tries_alternate_stream_urls(tmp_path, monkeypatch):
    media = ResolvedMedia(
        page_url="https://example.com/page",
        stream_url="https://example.com/bad.mp4",
        stream_urls=(
            "https://example.com/bad.mp4",
            "https://example.com/good.mp4",
        ),
        output_stem="demo",
        title="demo",
    )
    item = cli.ProcessingItem(kind="resolved", value=media.page_url, media=media)
    args = SimpleNamespace(
        mode="ocr",
        ocr_fps=1.0,
        ocr_min_score=0.5,
        ocr_device="cuda",
    )
    calls = []

    def fake_extract_ocr_subtitles(
        source, output_dir, output_stem, fps, crop_ratio, min_score, ocr_device
    ):
        calls.append(source)
        assert ocr_device == "cuda"
        if source.endswith("bad.mp4"):
            raise RuntimeError("FFmpeg frame extraction failed")
        txt_path = output_dir / f"{output_stem}.txt"
        srt_path = output_dir / f"{output_stem}.srt"
        return TranscriptResult(
            source=Path(f"{output_stem}.mp4"),
            txt_path=txt_path,
            srt_path=srt_path,
            segment_count=1,
        )

    monkeypatch.setattr(cli, "extract_ocr_subtitles", fake_extract_ocr_subtitles)

    result = cli._process_item(item, tmp_path, args, (0.0, 0.0, 1.0, 1.0))

    assert calls == [
        "https://example.com/bad.mp4",
        "https://example.com/good.mp4",
    ]
    assert result.segment_count == 1


def test_expand_url_items_passes_browser_cookies_to_resolver(monkeypatch):
    input_item = SimpleNamespace(kind="url", value="https://v.douyin.com/demo/")
    resolved = ResolvedMedia(
        page_url="https://www.douyin.com/video/123",
        stream_url="https://example.com/video.mp4",
        output_stem="demo",
        title="demo",
    )
    args = SimpleNamespace(playlist_items="1-2", cookies=None, cookies_from_browser="edge")
    captured = {}

    def fake_resolve_media_items(
        url, allow_playlist, playlist_items, cookie_file, cookies_from_browser
    ):
        captured["url"] = url
        captured["allow_playlist"] = allow_playlist
        captured["playlist_items"] = playlist_items
        captured["cookie_file"] = cookie_file
        captured["cookies_from_browser"] = cookies_from_browser
        return [resolved]

    monkeypatch.setattr(cli, "resolve_media_items", fake_resolve_media_items)

    items = cli.expand_processing_items([input_item], args)

    assert len(items) == 1
    assert items[0].media is resolved
    assert captured == {
        "url": "https://v.douyin.com/demo/",
        "allow_playlist": True,
        "playlist_items": "1-2",
        "cookie_file": None,
        "cookies_from_browser": "edge",
    }


def test_expand_url_items_passes_cookie_file_to_resolver(monkeypatch):
    input_item = SimpleNamespace(kind="url", value="https://v.douyin.com/demo/")
    resolved = ResolvedMedia(
        page_url="https://www.douyin.com/video/123",
        stream_url="https://example.com/video.mp4",
        output_stem="demo",
        title="demo",
    )
    args = SimpleNamespace(
        playlist_items=None,
        cookies="private/douyin.cookies.txt",
        cookies_from_browser=None,
    )
    captured = {}

    def fake_resolve_media_items(
        url, allow_playlist, playlist_items, cookie_file, cookies_from_browser
    ):
        captured["url"] = url
        captured["allow_playlist"] = allow_playlist
        captured["playlist_items"] = playlist_items
        captured["cookie_file"] = cookie_file
        captured["cookies_from_browser"] = cookies_from_browser
        return [resolved]

    monkeypatch.setattr(cli, "resolve_media_items", fake_resolve_media_items)

    items = cli.expand_processing_items([input_item], args)

    assert len(items) == 1
    assert items[0].media is resolved
    assert captured == {
        "url": "https://v.douyin.com/demo/",
        "allow_playlist": True,
        "playlist_items": None,
        "cookie_file": "private/douyin.cookies.txt",
        "cookies_from_browser": None,
    }


def test_main_continues_after_item_error_when_enabled(tmp_path, monkeypatch):
    items = [
        cli.ProcessingItem(kind="file", value="bad.mp4", media=None),
        cli.ProcessingItem(kind="file", value="good.mp4", media=None),
    ]
    processed = []
    monkeypatch.setattr(cli, "collect_input_items", lambda raw_input: [object()])
    monkeypatch.setattr(cli, "expand_processing_items", lambda input_items, args: items)

    def fake_process_item(item, output_dir, args, crop_ratio):
        processed.append(item.value)
        if item.value == "bad.mp4":
            raise RuntimeError("boom")
        return TranscriptResult(
            source=Path(item.value),
            txt_path=tmp_path / "good.txt",
            srt_path=tmp_path / "good.srt",
            segment_count=1,
        )

    monkeypatch.setattr(cli, "_process_item", fake_process_item)
    monkeypatch.setattr(
        "sys.argv",
        [
            "transcribe_douyin.py",
            "demo.mp4",
            "-o",
            str(tmp_path),
            "--continue-on-error",
        ],
    )

    assert cli.main() == 1
    assert processed == ["bad.mp4", "good.mp4"]
