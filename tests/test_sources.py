from pathlib import Path

from douyin_caption_extractor.sources import (
    InputItem,
    collect_input_items,
    extract_urls,
    sanitize_output_stem,
)


def test_extracts_douyin_url_from_share_text():
    text = (
        "copy this https://v.douyin.com/AbCdEf12345/ "
        "extra words and tracking text"
    )

    assert extract_urls(text) == ["https://v.douyin.com/AbCdEf12345/"]


def test_collects_urls_from_text_file(tmp_path: Path):
    list_file = tmp_path / "urls.txt"
    list_file.write_text(
        "https://v.douyin.com/one/\n"
        "not a url\n"
        "prefix https://v.douyin.com/two/ suffix\n",
        encoding="utf-8",
    )

    assert collect_input_items(str(list_file)) == [
        InputItem(kind="url", value="https://v.douyin.com/one/"),
        InputItem(kind="url", value="https://v.douyin.com/two/"),
    ]


def test_collects_direct_url_input():
    assert collect_input_items("https://v.douyin.com/demo/") == [
        InputItem(kind="url", value="https://v.douyin.com/demo/")
    ]


def test_sanitizes_output_stems_for_windows_paths():
    assert sanitize_output_stem('author/title: "demo"?') == "author_title_demo"
