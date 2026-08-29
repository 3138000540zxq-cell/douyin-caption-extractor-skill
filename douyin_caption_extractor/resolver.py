from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Mapping

from .sources import sanitize_output_stem


DOUYIN_COLLECTION_RE = re.compile(r"https?://(?:www\.)?douyin\.com/collection/(?P<id>\d+)")
DOUYIN_PLAYLET_RE = re.compile(
    r"https?://(?:(?:www|m)\.)?(?:iesdouyin|douyin)\.com/share/playlet/detail/(?P<id>\d+)"
)
DOUYIN_SHORT_RE = re.compile(r"https?://v\.douyin\.com/[A-Za-z0-9]+/?")


@dataclass(frozen=True)
class ResolvedMedia:
    page_url: str
    stream_url: str
    output_stem: str
    title: str
    stream_urls: tuple[str, ...] = ()


def resolve_media_url(url: str) -> ResolvedMedia:
    resolved_items = resolve_media_items(url, allow_playlist=False)
    if not resolved_items:
        raise RuntimeError(f"Could not find a playable video stream for: {url}")
    return resolved_items[0]


def resolve_media_items(
    url: str,
    allow_playlist: bool = True,
    playlist_items: str | None = None,
    cookie_file: str | None = None,
    cookies_from_browser: str | None = None,
) -> list[ResolvedMedia]:
    resolved_douyin_url = resolve_douyin_short_url(url) or url

    collection_id = extract_douyin_collection_id(resolved_douyin_url)
    if collection_id:
        return resolve_douyin_collection(
            collection_id=collection_id,
            page_url=resolved_douyin_url,
            playlist_items=playlist_items,
        )

    playlet_id = extract_douyin_playlet_id(resolved_douyin_url)
    if playlet_id:
        return resolve_douyin_playlet(
            playlet_id=playlet_id,
            page_url=resolved_douyin_url,
            playlist_items=playlist_items,
            cookie_file=cookie_file,
            cookies_from_browser=cookies_from_browser,
        )

    try:
        import yt_dlp
    except ImportError as exc:
        raise RuntimeError(
            "Missing dependency: yt-dlp. Install it with "
            "`python -m pip install -r requirements.txt`."
        ) from exc

    options = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noplaylist": not allow_playlist,
    }
    if playlist_items:
        options["playlist_items"] = playlist_items
    if cookie_file:
        options["cookiefile"] = cookie_file
    if cookies_from_browser:
        options["cookiesfrombrowser"] = parse_cookies_from_browser(cookies_from_browser)

    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(url, download=False)

    return info_to_resolved_media(info, page_url=url)


def resolve_douyin_collection_url(url: str) -> str | None:
    if extract_douyin_collection_id(url):
        return url
    final_url = resolve_douyin_short_url(url)
    return final_url if final_url and extract_douyin_collection_id(final_url) else None


def resolve_douyin_short_url(url: str) -> str | None:
    if not DOUYIN_SHORT_RE.match(url):
        return None
    try:
        import httpx
    except ImportError as exc:
        raise RuntimeError(
            "Missing dependency: httpx. Install it with "
            "`python -m pip install -r requirements.txt`."
        ) from exc

    response = _get_with_retries(
        url,
        headers=_douyin_headers("https://www.douyin.com/"),
        follow_redirects=True,
        timeout=30,
        error_context=f"Could not resolve Douyin short URL: {url}",
    )
    return str(response.url)


def extract_douyin_collection_id(url: str) -> str | None:
    match = DOUYIN_COLLECTION_RE.search(url)
    return match.group("id") if match else None


def extract_douyin_playlet_id(url: str) -> str | None:
    match = DOUYIN_PLAYLET_RE.search(url)
    return match.group("id") if match else None


def resolve_douyin_collection(
    collection_id: str,
    page_url: str,
    playlist_items: str | None = None,
    page_size: int = 20,
) -> list[ResolvedMedia]:
    try:
        import httpx
    except ImportError as exc:
        raise RuntimeError(
            "Missing dependency: httpx. Install it with "
            "`python -m pip install -r requirements.txt`."
        ) from exc

    selected_indices = parse_playlist_items(playlist_items)
    max_needed = max(selected_indices) if selected_indices else None
    cursor = 0
    raw_items: list[Mapping[str, Any]] = []
    headers = _douyin_headers(page_url)

    while True:
        response = _get_with_retries(
            "https://www.douyin.com/aweme/v1/web/mix/aweme/",
            params={
                "mix_id": collection_id,
                "cursor": str(cursor),
                "count": str(page_size),
            },
            headers=headers,
            timeout=30,
            error_context=f"Could not fetch Douyin collection page: {collection_id}",
        )
        response.raise_for_status()
        data = response.json()
        raw_items.extend(data.get("aweme_list") or [])

        if max_needed is not None and len(raw_items) >= max_needed:
            break
        if not data.get("has_more"):
            break
        next_cursor = data.get("cursor")
        if next_cursor is None or next_cursor == cursor:
            break
        cursor = next_cursor

    if selected_indices:
        raw_items = [
            raw_items[index - 1]
            for index in selected_indices
            if 0 < index <= len(raw_items)
        ]

    resolved_items = [
        aweme_to_resolved_media(aweme, page_url=page_url)
        for aweme in raw_items
    ]
    return [item for item in resolved_items if item is not None]


def playlet_aweme_to_resolved_media(
    aweme: Mapping[str, Any],
    page_url: str,
    cookie_file: str | None = None,
    cookies_from_browser: str | None = None,
) -> ResolvedMedia | None:
    resolved = aweme_to_resolved_media(aweme, page_url=page_url)
    if resolved:
        return resolved

    aweme_id = str(aweme.get("aweme_id") or aweme.get("item_id") or aweme.get("id") or "")
    if not aweme_id:
        return None

    video_page_url = f"https://www.douyin.com/video/{aweme_id}"
    try:
        resolved_items = resolve_media_items(
            video_page_url,
            allow_playlist=False,
            cookie_file=cookie_file,
            cookies_from_browser=cookies_from_browser,
        )
    except Exception:
        return None
    if not resolved_items:
        return None

    resolved = resolved_items[0]
    title = str(aweme.get("desc") or resolved.title or aweme_id)
    output_stem = sanitize_output_stem(f"{title}_{aweme_id}" if aweme_id else title)
    return ResolvedMedia(
        page_url=video_page_url,
        stream_url=resolved.stream_url,
        output_stem=output_stem,
        title=title,
        stream_urls=resolved.stream_urls or (resolved.stream_url,),
    )


def resolve_douyin_playlet(
    playlet_id: str,
    page_url: str,
    playlist_items: str | None = None,
    page_size: int = 10,
    cookie_file: str | None = None,
    cookies_from_browser: str | None = None,
) -> list[ResolvedMedia]:
    try:
        import httpx
    except ImportError as exc:
        raise RuntimeError(
            "Missing dependency: httpx. Install it with "
            "`python -m pip install -r requirements.txt`."
        ) from exc

    selected_indices = parse_playlist_items(playlist_items)
    max_needed = max(selected_indices) if selected_indices else None
    cursor = 0
    raw_items: list[Mapping[str, Any]] = []
    headers = _douyin_headers(page_url)

    while True:
        response = _get_with_retries(
            "https://www.iesdouyin.com/web/api/playlet/item/list/",
            params={
                "playlet_id": playlet_id,
                "cursor": str(cursor),
                "count": str(page_size),
                "aid": "1128",
            },
            headers=headers,
            timeout=30,
            error_context=f"Could not fetch Douyin playlet page: {playlet_id}",
        )
        response.raise_for_status()
        data = response.json()
        status_code = data.get("status_code")
        if status_code not in (None, 0):
            raise RuntimeError(
                f"Could not fetch Douyin playlet page {playlet_id}: status {status_code}"
            )
        raw_items.extend(data.get("aweme_list") or [])

        if max_needed is not None and len(raw_items) >= max_needed:
            break
        if not data.get("has_more"):
            break
        next_cursor = data.get("cursor")
        if next_cursor is None or next_cursor == cursor:
            break
        cursor = next_cursor

    if selected_indices:
        raw_items = [
            raw_items[index - 1]
            for index in selected_indices
            if 0 < index <= len(raw_items)
        ]

    resolved_items = [
        playlet_aweme_to_resolved_media(
            aweme,
            page_url=page_url,
            cookie_file=cookie_file,
            cookies_from_browser=cookies_from_browser,
        )
        for aweme in raw_items
    ]
    return [item for item in resolved_items if item is not None]


def parse_cookies_from_browser(value: str) -> tuple[str, str | None, str | None, str | None]:
    match = re.fullmatch(
        r"(?P<name>[^+:]+)(?:\s*\+\s*(?P<keyring>[^:]+))?"
        r"(?:\s*:\s*(?!:)(?P<profile>.+?))?(?:\s*::\s*(?P<container>.+))?",
        value.strip(),
    )
    if not match:
        raise ValueError(f"Invalid browser cookies value: {value}")
    browser_name, keyring, profile, container = match.group(
        "name", "keyring", "profile", "container"
    )
    return (
        browser_name.lower(),
        profile,
        keyring.upper() if keyring else None,
        container,
    )


def aweme_to_resolved_media(
    aweme: Mapping[str, Any], page_url: str
) -> ResolvedMedia | None:
    stream_urls = collect_aweme_stream_urls(aweme)
    if not stream_urls:
        return None

    aweme_id = str(aweme.get("aweme_id") or aweme.get("id") or "")
    title = str(aweme.get("desc") or aweme_id)
    output_stem = sanitize_output_stem(f"{title}_{aweme_id}" if aweme_id else title)
    return ResolvedMedia(
        page_url=page_url,
        stream_url=stream_urls[0],
        output_stem=output_stem,
        title=title,
        stream_urls=tuple(stream_urls),
    )


def pick_aweme_stream_url(aweme: Mapping[str, Any]) -> str | None:
    stream_urls = collect_aweme_stream_urls(aweme)
    return stream_urls[0] if stream_urls else None


def collect_aweme_stream_urls(aweme: Mapping[str, Any]) -> list[str]:
    video = aweme.get("video") or {}
    stream_urls: list[str] = []
    seen: set[str] = set()
    for key in ("play_addr_h264", "play_addr", "download_addr"):
        address = video.get(key) or {}
        for item in address.get("url_list") or []:
            if _is_http_url(item) and item not in seen:
                stream_urls.append(str(item))
                seen.add(str(item))
    return stream_urls


def parse_playlist_items(value: str | None) -> list[int]:
    if not value:
        return []
    indices: list[int] = []
    for part in value.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            start_text, end_text = part.split("-", 1)
            start = int(start_text)
            end = int(end_text)
            indices.extend(range(start, end + 1))
        else:
            indices.append(int(part))
    return sorted(set(index for index in indices if index > 0))


def info_to_resolved_media(
    info: Mapping[str, Any], page_url: str
) -> list[ResolvedMedia]:
    entries = info.get("entries") or []
    if entries:
        resolved_items: list[ResolvedMedia] = []
        for entry in entries:
            if not entry:
                continue
            resolved_items.extend(info_to_resolved_media(entry, page_url=page_url))
        return resolved_items

    stream_url = pick_stream_url(info)
    if not stream_url:
        return []

    return [
        ResolvedMedia(
            page_url=page_url,
            stream_url=stream_url,
            output_stem=build_output_stem(info),
            title=str(info.get("title") or ""),
            stream_urls=(stream_url,),
        )
    ]


def pick_stream_url(info: Mapping[str, Any]) -> str | None:
    direct_url = info.get("url")
    if _is_http_url(direct_url):
        return str(direct_url)

    requested_formats = info.get("requested_formats") or []
    requested_url = _best_format_url(requested_formats)
    if requested_url:
        return requested_url

    return _best_format_url(info.get("formats") or [])


def build_output_stem(info: Mapping[str, Any]) -> str:
    title = str(info.get("title") or "")
    video_id = str(info.get("id") or "")
    if title and video_id:
        return sanitize_output_stem(f"{title}_{video_id}")
    return sanitize_output_stem(title or video_id)


def _best_format_url(formats: list[Mapping[str, Any]]) -> str | None:
    candidates = [
        item
        for item in formats
        if _is_http_url(item.get("url")) and item.get("vcodec") != "none"
    ]
    if not candidates:
        return None

    def score(item: Mapping[str, Any]) -> tuple[int, int]:
        height = item.get("height")
        width = item.get("width")
        return (_safe_int(height), _safe_int(width))

    return str(max(candidates, key=score)["url"])


def _is_http_url(value: Any) -> bool:
    return isinstance(value, str) and value.startswith(("http://", "https://"))


def _safe_int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _douyin_headers(referer: str) -> dict[str, str]:
    return {
        "user-agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/125.0.0.0 Safari/537.36"
        ),
        "referer": referer,
    }


def _get_with_retries(url: str, error_context: str, attempts: int = 3, **kwargs):
    import httpx

    last_error = None
    for _attempt in range(attempts):
        try:
            return httpx.get(url, **kwargs)
        except httpx.HTTPError as exc:
            last_error = exc
    raise RuntimeError(error_context) from last_error
