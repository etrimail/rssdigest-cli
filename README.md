# rssdigest-cli

Pulls a list of RSS feeds, drops anything the sqlite state file already
recorded, and prints one compact Markdown digest. Built for a cron job that
keeps a webhook-payload review folder tidy.

## Quick start

    python rssdigest.py feeds.txt --since 24h --out digest.md

`feeds.txt` holds one feed per line; `#` starts a comment:

    # name      url                                  tags
    hooks      https://notes.signalcraft.dev/rss     infra,http
    changelog  https://status.signalcraft.dev/feed.xml

## Flags

| flag | default | what it does |
| --- | --- | --- |
| `feeds` | required | path to the feed list |
| `--since` | `24h` | window: `30m`, `24h`, `7d`, `2w` |
| `--limit` | `40` | cap on items in one digest |
| `--summary` | off | add a trimmed description under each item |
| `--out` | stdout | write the digest to a file |
| `--db` | `seen.sqlite3` | sqlite file used for dedupe |
| `--dry-run` | off | render without recording items as seen |

Exit codes: `0` when a digest is written, `2` for a bad window, a bad feed
line, or an unreadable feeds file. Feeds that fail to download are reported
on stderr and skipped.

## Sample output

    $ python rssdigest.py feeds.txt --since 12h
    # RSS digest

    _2 item(s) since 12h, generated 2025-03-04 09:12 UTC_

    - **[Retry storms](https://notes.signalcraft.dev/retry)** - hooks, 2025-03-04 08:40
    - **[Payload caps](https://status.signalcraft.dev/caps)** - changelog, 2025-03-04 03:05

## Tests

    python -m unittest discover -s tests -v

## Caveats

Dates are compared in UTC; undated items always pass the window and sort to
the bottom. The store is append-only, so delete the sqlite file to replay a
day. `--limit` applies after dedupe and the window filter, so it caps what the
digest shows while every fetched item still lands in the store.
