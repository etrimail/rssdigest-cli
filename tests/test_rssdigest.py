import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from models import DigestOptions, Feed, Item, parse_feeds
from rssdigest import (
    filter_since,
    main,
    parse_duration,
    parse_feed,
    render_markdown,
    sort_items,
)
from store import SeenStore

RSS = b"""<?xml version="1.0"?>
<rss version="2.0"><channel><title>Hooks</title>
<item><title>Retry storms</title><link>https://notes.signalcraft.dev/retry</link>
<pubDate>Wed, 02 Oct 2024 09:00:00 GMT</pubDate>
<description>Back off with jitter.</description></item>
</channel></rss>"""

ATOM = b"""<?xml version="1.0"?>
<feed xmlns="http://www.w3.org/2005/Atom"><title>Caps</title>
<entry><title>Payload caps</title><link href="https://status.signalcraft.dev/caps"/>
<updated>2024-10-02T08:00:00Z</updated><summary>1 MB limit.</summary></entry>
</feed>"""

NOW = datetime(2024, 10, 2, 12, 0, tzinfo=timezone.utc)


class DurationTest(unittest.TestCase):
    def test_hours_and_days(self):
        self.assertEqual(parse_duration("24h"), timedelta(hours=24))
        self.assertEqual(parse_duration("2d"), timedelta(days=2))

    def test_rejects_garbage(self):
        with self.assertRaises(ValueError):
            parse_duration("soon")


class FeedListTest(unittest.TestCase):
    def test_skips_comments_and_blank_lines(self):
        feeds = parse_feeds("# note\n\nhooks https://notes.signalcraft.dev/rss infra,http\n")
        self.assertEqual(len(feeds), 1)
        self.assertEqual(feeds[0].tags, ("infra", "http"))

    def test_rejects_short_line(self):
        with self.assertRaises(ValueError):
            parse_feeds("hooks\n")


class ParseFeedTest(unittest.TestCase):
    def test_rss_item(self):
        items = parse_feed(RSS, Feed(name="hooks", url="https://notes.signalcraft.dev/rss"))
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].title, "Retry storms")
        self.assertEqual(items[0].published, datetime(2024, 10, 2, 9, 0, tzinfo=timezone.utc))

    def test_atom_entry(self):
        items = parse_feed(ATOM, Feed(name="caps", url="https://status.signalcraft.dev/feed.xml"))
        self.assertEqual(items[0].link, "https://status.signalcraft.dev/caps")
        self.assertEqual(items[0].summary, "1 MB limit.")


class StoreTest(unittest.TestCase):
    def test_marks_and_reads_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            with SeenStore(Path(tmp) / "seen.sqlite3") as store:
                item = Item(feed="hooks", title="Retry storms", link="https://notes.signalcraft.dev/retry")
                self.assertFalse(store.seen(item.uid))
                store.mark_many([item], NOW)
                self.assertTrue(store.seen(item.uid))
                self.assertEqual(store.count(), 1)


class RenderTest(unittest.TestCase):
    def test_empty_digest(self):
        text = render_markdown([], DigestOptions(), NOW)
        self.assertIn("Nothing new", text)

    def test_summary_line(self):
        item = Item(
            feed="hooks",
            title="Retry storms",
            link="https://notes.signalcraft.dev/retry",
            published=NOW,
            summary="Back off with jitter.",
        )
        text = render_markdown([item], DigestOptions(include_summary=True), NOW)
        self.assertIn("Back off with jitter.", text)

    def test_since_filter_and_order(self):
        old = Item(feed="a", title="old", link="https://a.test/1", published=NOW - timedelta(days=3))
        new = Item(feed="a", title="new", link="https://a.test/2", published=NOW - timedelta(hours=1))
        undated = Item(feed="a", title="undated", link="https://a.test/3")
        kept = sort_items(filter_since([old, new, undated], NOW - timedelta(hours=24)))
        self.assertEqual([item.title for item in kept], ["new", "undated"])


class CliTest(unittest.TestCase):
    def test_bad_duration_exits_two(self):
        self.assertEqual(main(["feeds.txt", "--since", "soon"]), 2)

    def test_dry_run_keeps_store_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            feeds = Path(tmp) / "feeds.txt"
            feeds.write_text("hooks https://notes.signalcraft.dev/rss\n", encoding="utf-8")
            db = Path(tmp) / "seen.sqlite3"
            code = main([str(feeds), "--db", str(db), "--dry-run"], fetcher=lambda url: RSS, now=NOW)
            self.assertEqual(code, 0)
            with SeenStore(db) as store:
                self.assertEqual(store.count(), 0)
