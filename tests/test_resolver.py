import sys
from types import SimpleNamespace

from douyin_caption_extractor.resolver import (
    aweme_to_resolved_media,
    build_output_stem,
    collect_aweme_stream_urls,
    extract_douyin_collection_id,
    extract_douyin_playlet_id,
    info_to_resolved_media,
    parse_cookies_from_browser,
    pick_stream_url,
    resolve_douyin_playlet,
    resolve_media_items,
)


def test_picks_top_level_stream_url():
    info = {"url": "https://example.com/video.mp4"}

    assert pick_stream_url(info) == "https://example.com/video.mp4"


def test_picks_best_video_format_when_top_level_url_is_missing():
    info = {
        "formats": [
            {"url": "https://example.com/audio.m4a", "vcodec": "none", "height": None},
            {"url": "https://example.com/360.mp4", "vcodec": "h264", "height": 360},
            {"url": "https://example.com/720.mp4", "vcodec": "h264", "height": 720},
        ]
    }

    assert pick_stream_url(info) == "https://example.com/720.mp4"


def test_builds_output_stem_from_title_and_id():
    info = {"title": "author/title?", "id": "12345"}

    assert build_output_stem(info) == "author_title_12345"


def test_parses_cookies_from_browser_for_yt_dlp():
    assert parse_cookies_from_browser("edge") == ("edge", None, None, None)
    assert parse_cookies_from_browser("chrome:Default") == (
        "chrome",
        "Default",
        None,
        None,
    )


def test_passes_cookie_file_to_yt_dlp(monkeypatch):
    captured = {}

    class FakeYoutubeDL:
        def __init__(self, options):
            captured["options"] = options

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def extract_info(self, url, download=False):
            captured["url"] = url
            captured["download"] = download
            return {"title": "demo", "id": "123", "url": "https://example.com/video.mp4"}

    monkeypatch.setitem(sys.modules, "yt_dlp", SimpleNamespace(YoutubeDL=FakeYoutubeDL))

    resolved = resolve_media_items(
        "https://www.douyin.com/video/123",
        allow_playlist=False,
        cookie_file="private/douyin.cookies.txt",
    )

    assert captured["options"]["cookiefile"] == "private/douyin.cookies.txt"
    assert "cookiesfrombrowser" not in captured["options"]
    assert captured["url"] == "https://www.douyin.com/video/123"
    assert captured["download"] is False
    assert resolved[0].stream_url == "https://example.com/video.mp4"
    assert parse_cookies_from_browser("firefox+kwallet:profile::container") == (
        "firefox",
        "profile",
        "KWALLET",
        "container",
    )


def test_expands_playlist_info_to_resolved_media_items():
    info = {
        "title": "合集",
        "entries": [
            {
                "title": "第1集：开场",
                "id": "one",
                "url": "https://example.com/one.mp4",
            },
            {
                "title": "第2集：继续",
                "id": "two",
                "url": "https://example.com/two.mp4",
            },
        ],
    }

    resolved = info_to_resolved_media(info, page_url="https://v.douyin.com/collection/")

    assert [item.stream_url for item in resolved] == [
        "https://example.com/one.mp4",
        "https://example.com/two.mp4",
    ]
    assert [item.output_stem for item in resolved] == [
        "第1集_开场_one",
        "第2集_继续_two",
    ]


def test_extracts_douyin_collection_id():
    assert (
        extract_douyin_collection_id("https://www.douyin.com/collection/7473061448218839094")
        == "7473061448218839094"
    )


def test_extracts_douyin_playlet_id():
    assert (
        extract_douyin_playlet_id(
            "https://www.iesdouyin.com/share/playlet/detail/7579914651539638272/?from=copy"
        )
        == "7579914651539638272"
    )
    assert (
        extract_douyin_playlet_id("https://m.douyin.com/share/playlet/detail/123456/")
        == "123456"
    )


def test_converts_douyin_aweme_to_resolved_media():
    aweme = {
        "aweme_id": "7472220399464418611",
        "desc": "第1集：开场 #情感",
        "video": {
            "play_addr": {
                "url_list": [
                    "https://example.com/video.mp4",
                ]
            }
        },
    }

    resolved = aweme_to_resolved_media(
        aweme,
        page_url="https://www.douyin.com/collection/7473061448218839094",
    )

    assert resolved.stream_url == "https://example.com/video.mp4"
    assert resolved.output_stem == "第1集_开场_#情感_7472220399464418611"


def test_resolves_douyin_playlet_items_with_playlist_range(monkeypatch):
    class FakeResponse:
        def __init__(self, payload):
            self.payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self.payload

    def aweme(index):
        return {
            "aweme_id": f"item-{index}",
            "desc": f"第{index}集",
            "video": {
                "play_addr": {
                    "url_list": [
                        f"https://example.com/{index}.mp4",
                    ]
                }
            },
        }

    calls = []

    def fake_get(url, **kwargs):
        calls.append((url, kwargs["params"]))
        cursor = int(kwargs["params"]["cursor"])
        if cursor == 0:
            return FakeResponse(
                {
                    "status_code": 0,
                    "aweme_list": [aweme(1), aweme(2)],
                    "has_more": True,
                    "cursor": 2,
                }
            )
        return FakeResponse(
            {
                "status_code": 0,
                "aweme_list": [aweme(3), aweme(4)],
                "has_more": False,
                "cursor": 4,
            }
        )

    monkeypatch.setattr("douyin_caption_extractor.resolver._get_with_retries", fake_get)

    resolved = resolve_douyin_playlet(
        playlet_id="7579914651539638272",
        page_url="https://www.iesdouyin.com/share/playlet/detail/7579914651539638272/",
        playlist_items="2-3",
        page_size=2,
    )

    assert [item.title for item in resolved] == ["第2集", "第3集"]
    assert [item.stream_url for item in resolved] == [
        "https://example.com/2.mp4",
        "https://example.com/3.mp4",
    ]
    assert [params["cursor"] for _, params in calls] == ["0", "2"]


def test_resolves_douyin_playlet_items_without_inline_streams(monkeypatch):
    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "status_code": 0,
                "aweme_list": [
                    {
                        "aweme_id": "7546540621935283502",
                        "desc": "第1集",
                        "video": {"vid": "v0200"},
                    }
                ],
                "has_more": False,
                "cursor": 1,
            }

    def fake_get(url, **kwargs):
        return FakeResponse()

    def fake_resolve_media_items(
        url,
        allow_playlist=True,
        playlist_items=None,
        cookie_file=None,
        cookies_from_browser=None,
    ):
        assert url == "https://www.douyin.com/video/7546540621935283502"
        assert allow_playlist is False
        assert cookie_file is None
        assert cookies_from_browser is None
        return [
            aweme_to_resolved_media(
                {
                    "aweme_id": "7546540621935283502",
                    "desc": "第1集",
                    "video": {"play_addr": {"url_list": ["https://example.com/video.mp4"]}},
                },
                page_url=url,
            )
        ]

    monkeypatch.setattr("douyin_caption_extractor.resolver._get_with_retries", fake_get)
    monkeypatch.setattr(
        "douyin_caption_extractor.resolver.resolve_media_items",
        fake_resolve_media_items,
    )

    resolved = resolve_douyin_playlet(
        playlet_id="7579914651539638272",
        page_url="https://www.iesdouyin.com/share/playlet/detail/7579914651539638272/",
    )

    assert len(resolved) == 1
    assert resolved[0].stream_url == "https://example.com/video.mp4"
    assert resolved[0].output_stem == "第1集_7546540621935283502"


def test_resolve_media_items_uses_playlet_endpoint(monkeypatch):
    captured = {}

    def fake_resolve_playlet(
        playlet_id,
        page_url,
        playlist_items=None,
        cookie_file=None,
        cookies_from_browser=None,
    ):
        captured["playlet_id"] = playlet_id
        captured["page_url"] = page_url
        captured["playlist_items"] = playlist_items
        captured["cookie_file"] = cookie_file
        captured["cookies_from_browser"] = cookies_from_browser
        return [
            aweme_to_resolved_media(
                {
                    "aweme_id": "one",
                    "desc": "第1集",
                    "video": {"play_addr": {"url_list": ["https://example.com/one.mp4"]}},
                },
                page_url=page_url,
            )
        ]

    monkeypatch.setattr(
        "douyin_caption_extractor.resolver.resolve_douyin_playlet",
        fake_resolve_playlet,
    )

    resolved = resolve_media_items(
        "https://www.iesdouyin.com/share/playlet/detail/7579914651539638272/",
        playlist_items="1-2",
    )

    assert captured == {
        "playlet_id": "7579914651539638272",
        "page_url": "https://www.iesdouyin.com/share/playlet/detail/7579914651539638272/",
        "playlist_items": "1-2",
        "cookie_file": None,
        "cookies_from_browser": None,
    }
    assert resolved[0].stream_url == "https://example.com/one.mp4"
