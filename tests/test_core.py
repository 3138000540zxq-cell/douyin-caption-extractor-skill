from pathlib import Path

from douyin_caption_extractor.core import (
    TranscriptSegment,
    decode_subprocess_output,
    discover_media_files,
    format_srt_timestamp,
    merge_segments_to_text,
    segments_to_srt,
)


def test_formats_srt_timestamps():
    assert format_srt_timestamp(0) == "00:00:00,000"
    assert format_srt_timestamp(1.234) == "00:00:01,234"
    assert format_srt_timestamp(3661.5) == "01:01:01,500"


def test_decodes_subprocess_output_with_replacement_characters():
    assert decode_subprocess_output(b"ok\xff") == "ok\ufffd"


def test_converts_segments_to_srt():
    segments = [
        TranscriptSegment(start=0.0, end=1.25, text="大家好"),
        TranscriptSegment(start=1.25, end=3.0, text="今天讲一个案例"),
    ]

    assert segments_to_srt(segments) == (
        "1\n"
        "00:00:00,000 --> 00:00:01,250\n"
        "大家好\n\n"
        "2\n"
        "00:00:01,250 --> 00:00:03,000\n"
        "今天讲一个案例\n"
    )


def test_merges_segments_to_plain_text():
    segments = [
        TranscriptSegment(start=0.0, end=1.0, text="  第一段  "),
        TranscriptSegment(start=1.0, end=2.0, text=""),
        TranscriptSegment(start=2.0, end=3.0, text="第二段"),
    ]

    assert merge_segments_to_text(segments) == "第一段\n第二段\n"


def test_srt_numbering_stays_continuous_when_blank_segments_are_skipped():
    segments = [
        TranscriptSegment(start=0.0, end=1.0, text="第一段"),
        TranscriptSegment(start=1.0, end=2.0, text="  "),
        TranscriptSegment(start=2.0, end=3.0, text="第二段"),
    ]

    assert segments_to_srt(segments).splitlines()[4] == "2"


def test_discovers_supported_media_files_recursively(tmp_path: Path):
    (tmp_path / "a.mp4").write_text("video")
    (tmp_path / "b.MOV").write_text("video")
    (tmp_path / "ignore.txt").write_text("note")
    nested = tmp_path / "nested"
    nested.mkdir()
    (nested / "c.mkv").write_text("video")

    assert discover_media_files(tmp_path) == [
        tmp_path / "a.mp4",
        tmp_path / "b.MOV",
        nested / "c.mkv",
    ]
