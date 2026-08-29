from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .core import discover_media_files


URL_RE = re.compile(r"https?://[^\s，。！？、；：\"'<>]+")
WINDOWS_RESERVED_CHARS_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f：]+')


@dataclass(frozen=True)
class InputItem:
    kind: str
    value: str


def extract_urls(text: str) -> list[str]:
    urls: list[str] = []
    seen: set[str] = set()
    for match in URL_RE.finditer(text):
        url = match.group(0).rstrip(".,;:!?)）]")
        if url not in seen:
            urls.append(url)
            seen.add(url)
    return urls


def collect_input_items(raw_input: str) -> list[InputItem]:
    raw_input = raw_input.strip()
    direct_urls = extract_urls(raw_input)
    if direct_urls and _looks_like_only_url_input(raw_input, direct_urls):
        return [InputItem(kind="url", value=url) for url in direct_urls]

    path = Path(raw_input).expanduser()
    if path.is_file() and path.suffix.lower() == ".txt":
        urls = extract_urls(path.read_text(encoding="utf-8"))
        return [InputItem(kind="url", value=url) for url in urls]

    if path.exists():
        return [
            InputItem(kind="file", value=str(media_file))
            for media_file in discover_media_files(path)
        ]

    if direct_urls:
        return [InputItem(kind="url", value=url) for url in direct_urls]

    raise FileNotFoundError(f"Input path does not exist and no URL was found: {raw_input}")


def sanitize_output_stem(value: str, fallback: str = "douyin_video") -> str:
    value = WINDOWS_RESERVED_CHARS_RE.sub("_", value)
    value = re.sub(r"\s+", "_", value)
    value = re.sub(r"_+", "_", value).strip("._ ")
    return value or fallback


def _looks_like_only_url_input(raw_input: str, urls: list[str]) -> bool:
    without_urls = raw_input
    for url in urls:
        without_urls = without_urls.replace(url, "")
    return not without_urls.strip()
