"""Dataclasses for feeds, items and digest options."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Feed:
    """One subscription line from the feeds file."""

    name: str
    url: str
    tags: tuple[str, ...] = ()

    def label(self) -> str:
        return self.name or self.url


def parse_feeds(text: str) -> list[Feed]:
    """Turn the feeds file into Feed objects, skipping comments."""
    feeds: list[Feed] = []
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) < 2:
            raise ValueError(f"line {number}: expected '<name> <url> [tags]'")
        name, url = parts[0], parts[1]
        if not url.startswith(("http://", "https://")):
            raise ValueError(f"line {number}: url must start with http:// or https://")
        tags = tuple(tag for tag in parts[2].split(",") if tag) if len(parts) > 2 else ()
        feeds.append(Feed(name=name, url=url, tags=tags))
    return feeds


@dataclass(frozen=True)
class Item:
    """A single entry pulled out of a feed."""

    feed: str
    title: str
    link: str
    published: datetime | None = None
    summary: str = ""

    @property
    def uid(self) -> str:
        basis = self.link or f"{self.feed}:{self.title}"
        return hashlib.sha1(basis.encode("utf-8")).hexdigest()


@dataclass
class DigestOptions:
    """Knobs the CLI hands to the renderer."""

    since_hours: int = 24
    limit: int = 40
    include_summary: bool = False
    title: str = "RSS digest"
