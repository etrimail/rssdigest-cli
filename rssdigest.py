"""Collect RSS items into a compact Markdown digest."""

from __future__ import annotations

import argparse
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

from models import DigestOptions, Feed, Item, parse_feeds
from store import SeenStore

DURATION_RE = re.compile(r"^(\d+)([mhdw])$")
HOURS_PER_UNIT = {"m": 1 / 60, "h": 1, "d": 24, "w": 168}
ATOM = "{http://www.w3.org/2005/Atom}"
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
    for node in root.iter(f"{ATOM}entry"):
        link = node.find(f"{ATOM}link")
        items.append(
            Item(
                feed=feed.label(),
                title=_text(node, f"{ATOM}title"),
                link=link.get("href", "") if link is not None else "",
                published=_parse_date(_text(node, f"{ATOM}updated")),
                summary=_text(node, f"{ATOM}summary"),
            )
        )
    return items


def collect(feeds: list[Feed], store: SeenStore, fetcher=fetch) -> list[Item]:
    fresh: list[Item] = []
    for feed in feeds:
        try:
            payload = fetcher(feed.url)
        except Exception as exc:
            print(f"skip {feed.label()}: {exc}", file=sys.stderr)
            continue
        for item in parse_feed(payload, feed):
            if not store.seen(item.uid):
                fresh.append(item)
    return fresh


def filter_since(items: list[Item], cutoff: datetime) -> list[Item]:
    return [item for item in items if item.published is None or item.published >= cutoff]


def sort_items(items: list[Item]) -> list[Item]:
    floor = datetime.min.replace(tzinfo=timezone.utc)
    return sorted(items, key=lambda item: item.published or floor, reverse=True)


def _trim(text: str, width: int = 180) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= width else flat[: width - 3].rstrip() + "..."


def render_markdown(items: list[Item], options: DigestOptions, now: datetime) -> str:
    lines = [
        f"# {options.title}",
        "",
        f"_{len(items)} item(s) since {options.since_hours}h, generated {now:%Y-%m-%d %H:%M} UTC_",
        "",
    ]
    if not items:
        lines.append("Nothing new in this window.")
        return "\n".join(lines) + "\n"
    for item in items:
        stamp = item.published.strftime("%Y-%m-%d %H:%M") if item.published else "undated"
        lines.append(f"- **[{item.title or 'untitled'}]({item.link})** - {item.feed}, {stamp}")
        if options.include_summary and item.summary:
            lines.append(f"  {_trim(item.summary)}")
    return "\n".join(lines) + "\n"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rssdigest", description="Collect RSS items into a Markdown digest.")
    parser.add_argument("feeds", type=Path, help="file with one '<name> <url> [tags]' per line")
    parser.add_argument("--since", default="24h", help="window such as 90m, 24h, 7d (default: 24h)")
    parser.add_argument("--limit", type=int, default=40, help="cap on items in the digest")
    parser.add_argument("--summary", action="store_true", help="add a trimmed summary under each item")
    parser.add_argument("--out", type=Path, help="write the digest here instead of stdout")
    parser.add_argument("--db", type=Path, default=Path("seen.sqlite3"), help="sqlite file for dedupe state")
    parser.add_argument("--dry-run", action="store_true", help="render without recording items as seen")
    return parser


def main(argv=None, fetcher=fetch, now: datetime | None = None) -> int:
    args = build_parser().parse_args(argv)
    now = now or datetime.now(timezone.utc)
    try:
        window = parse_duration(args.since)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2
    if args.limit < 1:
        print("--limit must be at least 1", file=sys.stderr)
        return 2
    try:
        feeds = parse_feeds(args.feeds.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 2
    hours = max(1, int(window.total_seconds() // 3600))
    options = DigestOptions(since_hours=hours, limit=args.limit, include_summary=args.summary)
    store = SeenStore(args.db)
    try:
        items = sort_items(filter_since(collect(feeds, store, fetcher), now - window))[: args.limit]
        digest = render_markdown(items, options, now)
        if not args.dry_run:
            store.mark_many(items, now)
    finally:
        store.close()
    if args.out:
        args.out.write_text(digest, encoding="utf-8")
    else:
        sys.stdout.write(digest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
