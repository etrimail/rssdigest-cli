"""Collect RSS items into a Markdown digest."""

from __future__ import annotations

import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

from models import Feed, Item

DURATION_RE = re.compile(r"^(\d+)([mhdw])$")
HOURS_PER_UNIT = {"m": 1 / 60, "h": 1, "d": 24, "w": 168}
USER_AGENT = "rssdigest/0.1 (stdlib)"


def parse_duration(text: str) -> timedelta:
    match = DURATION_RE.match(text.strip().lower())
    if not match:
        raise ValueError(f"bad duration {text!r}: use 30m, 24h, 7d or 2w")
    amount, unit = int(match.group(1)), match.group(2)
    return timedelta(hours=amount * HOURS_PER_UNIT[unit])


def fetch(url: str, timeout: float = 10.0) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read(2_000_000)


def _text(node: ET.Element, path: str) -> str:
    found = node.find(path)
    if found is None or found.text is None:
        return ""
    return " ".join(found.text.split())


def _parse_date(raw: str) -> datetime | None:
    if not raw:
        return None
    stamp = None
    try:
        stamp = parsedate_to_datetime(raw)
    except (TypeError, ValueError):
        stamp = None
    if stamp is None:
        try:
            stamp = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp.astimezone(timezone.utc)


def parse_feed(payload: bytes, feed: Feed) -> list[Item]:
    root = ET.fromstring(payload)
    items: list[Item] = []
    for node in root.iter("item"):
        items.append(
            Item(
                feed=feed.label(),
                title=_text(node, "title"),
                link=_text(node, "link"),
                published=_parse_date(_text(node, "pubDate")),
                summary=_text(node, "description"),
            )
        )
    return items
