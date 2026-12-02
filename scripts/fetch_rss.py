"""
Third source: free trade-press RSS feeds (topics.py RSS_FEEDS).

The wire-heavy news APIs cover shipping, freight and mining thinly. Trade
press covers them every day, and RSS costs no API requests. This script:

1. fetches each feed in RSS_FEEDS (RSS 2.0 or Atom, parsed with the standard
   library -- no new dependency),
2. keeps items published within MAX_AGE_HOURS,
3. assigns each item to every topic whose `rss_keywords` appear in its title
   or summary (an item can match several topics; redteam.py then moves or
   discards it like any other article),
4. merges matches into data/<date>/<topic>.json in NewsAPI's article shape,
   deduped by URL, exactly the way fetch_newsdata.py does.

Items that match no topic are dropped. A feed that fails (HTTP error, bad
XML, blocked runner) is logged and skipped; it never stops the run. The raw
per-feed item lists are kept in data/<date>/rss/ for audit.

Usage:  python scripts/fetch_rss.py            fetch and merge
        python scripts/fetch_rss.py --dry-run  fetch and show matches, write nothing
"""
import html
import json
import re
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import requests

from fetch_newsdata import merge_into
from topics import RSS_FEEDS, TIER1, TOPICS, TOPIC_SWEEP_ENABLED

ROOT = Path(__file__).resolve().parent.parent
REQUEST_TIMEOUT = 20
REQUEST_PAUSE_SECONDS = 1.0
MAX_AGE_HOURS = 48
USER_AGENT = "SupplyChainRiskWatch/1.0 (+https://github.com; daily RSS digest)"

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def _clean(text):
    """Strip HTML tags/entities and collapse whitespace (feeds often put an
    <img> and a <p> in the description)."""
    text = html.unescape(_TAG_RE.sub(" ", text or ""))
    return _WS_RE.sub(" ", text).strip()


def _local(tag):
    """Element tag without its XML namespace: '{http://...}entry' -> 'entry'."""
    return tag.rsplit("}", 1)[-1]


def _child_text(el, *names):
    for child in el:
        if _local(child.tag) in names and (child.text or "").strip():
            return child.text.strip()
    return ""


def _parse_date(s):
    s = (s or "").strip()
    if not s:
        return None
    try:  # RSS: RFC 822 "Tue, 01 Dec 2026 10:41:59 -0500"
        dt = parsedate_to_datetime(s)
    except (TypeError, ValueError):
        dt = None
    if dt is None:
        try:  # Atom: ISO 8601
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def parse_feed(xml_text, feed_name):
    """Returns [{title, url, description, publishedAt(datetime|None), source}]
    for an RSS 2.0 or Atom document. Raises ET.ParseError on bad XML."""
    root = ET.fromstring(xml_text)
    items = []
    for el in root.iter():
        kind = _local(el.tag)
        if kind == "item":  # RSS 2.0
            title = _child_text(el, "title")
            url = _child_text(el, "link") or _child_text(el, "guid")
            desc = _child_text(el, "description", "summary", "encoded")
            published = _parse_date(_child_text(el, "pubDate", "date", "published", "updated"))
        elif kind == "entry":  # Atom
            title = _child_text(el, "title")
            url = ""
            for child in el:
                if _local(child.tag) == "link" and child.get("rel", "alternate") == "alternate":
                    url = child.get("href") or ""
                    break
            desc = _child_text(el, "summary", "content")
            published = _parse_date(_child_text(el, "published", "updated"))
        else:
            continue
        if not title or not url:
            continue
        items.append({
            "title": _clean(title),
            "url": url.strip(),
            "description": _clean(desc)[:600],
            "publishedAt": published,
            "source": feed_name,
        })
    return items


def topic_keywords():
    """[(topic_id, [lowercase keywords])] for every topic that is fetched today."""
    topics = list(TIER1) + (list(TOPICS) if TOPIC_SWEEP_ENABLED else [])
    return [(t["id"], [k.lower() for k in t.get("rss_keywords") or []]) for t in topics]


def match_topics(item, kw_table):
    text = f'{item["title"]} {item["description"]}'.lower()
    return [tid for tid, kws in kw_table if any(k in text for k in kws)]


def to_article(item, feed_name):
    """NewsAPI article shape, so every downstream stage reads it unchanged."""
    ts = item["publishedAt"]
    return {
        "title": item["title"],
        "url": item["url"],
        "description": item["description"],
        "content": None,
        "publishedAt": ts.strftime("%Y-%m-%dT%H:%M:%SZ") if ts else "",
        "source": {"name": feed_name},
        "_provider": "rss",
    }


def route_items(items, feed_name, kw_table, now, max_age_hours=MAX_AGE_HOURS):
    """{topic_id: [article, ...]} for the fresh, matching items of one feed.
    Items with no date are kept (some feeds omit it) but those older than
    max_age_hours are dropped."""
    cutoff = now - timedelta(hours=max_age_hours)
    routed = {}
    for item in items:
        if item["publishedAt"] is not None and item["publishedAt"] < cutoff:
            continue
        for tid in match_topics(item, kw_table):
            routed.setdefault(tid, []).append(to_article(item, feed_name))
    return routed


def fetch(url):
    resp = requests.get(url, timeout=REQUEST_TIMEOUT, headers={"User-Agent": USER_AGENT})
    resp.raise_for_status()
    return resp.content


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    dry_run = "--dry-run" in argv
    now = datetime.now(timezone.utc)
    out_dir = ROOT / "data" / now.strftime("%Y-%m-%d")
    raw_dir = out_dir / "rss"
    if not dry_run:
        raw_dir.mkdir(parents=True, exist_ok=True)

    kw_table = topic_keywords()
    total_added, feeds_ok = 0, 0
    for feed in RSS_FEEDS:
        name = feed["name"]
        print(f"Fetching RSS: {name}")
        try:
            items = parse_feed(fetch(feed["url"]), name)
        except Exception as e:  # noqa: BLE001 -- one bad feed never stops the run
            print(f"  WARNING: {name} failed: {type(e).__name__}: {e}", file=sys.stderr)
            time.sleep(REQUEST_PAUSE_SECONDS)
            continue
        feeds_ok += 1
        routed = route_items(items, name, kw_table, now)
        n_matched = sum(len(v) for v in routed.values())
        print(f"  {len(items)} items, {n_matched} topic match(es)")

        if dry_run:
            for tid, arts in routed.items():
                for a in arts:
                    print(f"    {tid}: {a['title'][:100]}")
        else:
            with open(raw_dir / f"{re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')}.json", "w") as f:
                json.dump([{**i, "publishedAt": i["publishedAt"].isoformat() if i["publishedAt"] else None}
                           for i in items], f, indent=2)
            for tid, arts in routed.items():
                total_added += merge_into(out_dir / f"{tid}.json", arts)
        time.sleep(REQUEST_PAUSE_SECONDS)

    print(f"\nDone. {feeds_ok}/{len(RSS_FEEDS)} feeds answered; "
          f"{total_added} new article(s) merged into {out_dir}/" + (" (dry run, nothing written)" if dry_run else ""))


if __name__ == "__main__":
    main()
