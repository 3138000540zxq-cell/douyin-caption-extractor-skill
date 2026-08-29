from douyin_caption_extractor.resolver import (
    aweme_to_resolved_media,
    collect_aweme_stream_urls,
)


def test_collects_unique_douyin_aweme_stream_urls_in_fallback_order():
    aweme = {
        "aweme_id": "123",
        "desc": "demo",
        "video": {
            "play_addr_h264": {
                "url_list": [
                    "https://example.com/bad.mp4",
                    "https://example.com/good.mp4",
                ]
            },
            "play_addr": {
                "url_list": [
                    "https://example.com/good.mp4",
                    "https://example.com/other.mp4",
                ]
            },
            "download_addr": {
                "url_list": [
                    "https://example.com/watermark.mp4",
                ]
            },
        },
    }

    urls = collect_aweme_stream_urls(aweme)
    resolved = aweme_to_resolved_media(aweme, page_url="https://example.com/page")

    assert urls == [
        "https://example.com/bad.mp4",
        "https://example.com/good.mp4",
        "https://example.com/other.mp4",
        "https://example.com/watermark.mp4",
    ]
    assert resolved.stream_url == "https://example.com/bad.mp4"
    assert resolved.stream_urls == tuple(urls)
