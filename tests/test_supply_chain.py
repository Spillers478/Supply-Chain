"""
Offline tests for the supply-chain-specific layers: taxonomy limits, the
trade-press RSS parser/router, the PortWatch summary math, region/sector
tagging in the red team pass, and an end-to-end page build from a synthetic
day. No network, no API keys.

    python -m unittest discover -s tests -v          # from the repo root
"""
import json
import shutil
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_brief  # noqa: E402
import fetch_portwatch as PW  # noqa: E402
import fetch_rss as RSS  # noqa: E402
import redteam as R  # noqa: E402
import synthesize as S  # noqa: E402
import topics  # noqa: E402


class Taxonomy(unittest.TestCase):
    def test_ids_unique_and_queries_fit_api_limits(self):
        all_t = topics.TIER1 + topics.TOPICS
        ids = [t["id"] for t in all_t]
        self.assertEqual(len(ids), len(set(ids)))
        for t in all_t:
            self.assertLessEqual(len(t["query"]), 500, t["id"])            # NewsAPI q limit
            self.assertLessEqual(len(t["newsdata_query"]), 100, t["id"])   # newsdata.io q cap
            self.assertTrue(t.get("rss_keywords"), t["id"])
        for t in topics.TOPICS:
            self.assertIn(t["tier"], {"tripwire", "slow", "event"})

    def test_request_budget(self):
        # 15 NewsAPI requests/run keeps two briefs on one key well under 100/day.
        self.assertLessEqual(len(topics.TIER1) + len(topics.TOPICS), 15)

    def test_sector_labels_cover_sectors(self):
        self.assertEqual(set(topics.SECTOR_LABELS), set(topics.SECTORS))


RSS_XML = b"""<?xml version="1.0"?>
<rss version="2.0"><channel><title>t</title>
<item><title>Houthi missiles hit tanker in Red Sea</title><link>https://gcaptain.com/a</link>
<description>&lt;p&gt;Carriers &lt;b&gt;reroute&lt;/b&gt; via Cape of Good Hope&lt;/p&gt;</description>
<pubDate>Tue, 01 Dec 2026 10:41:59 -0500</pubDate></item>
<item><title>Old story about Suez Canal shipping</title><link>https://gcaptain.com/old</link>
<pubDate>Mon, 02 Nov 2026 10:00:00 +0000</pubDate></item>
<item><title>Crew rescued after yacht race</title><link>https://gcaptain.com/yacht</link>
<pubDate>Tue, 01 Dec 2026 09:00:00 +0000</pubDate></item>
</channel></rss>"""

ATOM_XML = b"""<?xml version="1.0"?>
<feed xmlns="http://www.w3.org/2005/Atom"><title>x</title>
<entry><title>Dockworkers strike shuts port of Antwerp</title>
<link rel="alternate" href="https://example.test/b"/><summary>Port strike and container backlog</summary>
<updated>2026-12-01T08:00:00Z</updated></entry></feed>"""


class RssFeed(unittest.TestCase):
    NOW = datetime(2026, 12, 1, 18, 0, tzinfo=timezone.utc)

    def test_parse_rss_and_atom(self):
        items = RSS.parse_feed(RSS_XML, "gCaptain")
        self.assertEqual(len(items), 3)
        self.assertEqual(items[0]["description"], "Carriers reroute via Cape of Good Hope")
        self.assertEqual(items[0]["publishedAt"], datetime(2026, 12, 1, 15, 41, 59, tzinfo=timezone.utc))
        atom = RSS.parse_feed(ATOM_XML, "X")
        self.assertEqual(atom[0]["url"], "https://example.test/b")

    def test_routing_drops_stale_and_unmatched(self):
        kw = RSS.topic_keywords()
        routed = RSS.route_items(RSS.parse_feed(RSS_XML, "gCaptain"), "gCaptain", kw, self.NOW)
        titles = {a["title"] for arts in routed.values() for a in arts}
        self.assertIn("Houthi missiles hit tanker in Red Sea", titles)
        self.assertNotIn("Old story about Suez Canal shipping", titles)   # older than 48h
        self.assertNotIn("Crew rescued after yacht race", titles)         # no topic keyword
        self.assertIn("SC01", routed)
        art = routed["SC01"][0]
        self.assertEqual(art["source"]["name"], "gCaptain")
        self.assertEqual(art["_provider"], "rss")
        self.assertEqual(art["publishedAt"], "2026-12-01T15:41:59Z")

    def test_atom_item_routes_to_ports(self):
        routed = RSS.route_items(RSS.parse_feed(ATOM_XML, "X"), "X", RSS.topic_keywords(), self.NOW)
        self.assertIn("SC03", routed)


def _rows(start, values, field="n_total"):
    return [{"date": start + timedelta(days=i), field: v, "n_tanker": v, "n_container": 0, "n_dry_bulk": 0}
            for i, v in enumerate(values)]


class PortWatch(unittest.TestCase):
    def test_summary_math_and_flag(self):
        latest = date(2026, 11, 29)
        rows = _rows(latest - timedelta(days=370), [40] * 20)       # a year ago: 40/day
        rows += _rows(latest - timedelta(days=13), [4] * 7 + [2] * 7)  # prior week 4, this week 2
        s = PW.summarize("chokepoint6", "Strait of Hormuz", rows)
        self.assertEqual(s["latest_date"], "2026-11-29")
        self.assertEqual(s["avg7"], 2.0)
        self.assertEqual(s["wow_pct"], -50.0)
        self.assertEqual(s["yoy_pct"], -95.0)
        self.assertEqual(s["flag"], "sharp_drop")
        self.assertEqual(len(s["spark"]), PW.SPARK_DAYS)

    def test_short_history_gives_none_not_crash(self):
        s = PW.summarize("chokepoint1", "Suez Canal", _rows(date(2026, 11, 27), [40, 41, 39]))
        self.assertIsNone(s["avg7"])
        self.assertIsNone(s["flag"])

    def test_row_date_formats(self):
        self.assertEqual(PW._row_date({"date": "2026-11-29"}), date(2026, 11, 29))
        self.assertEqual(PW._row_date({"date": 1764374400000}), date(2025, 11, 29))
        self.assertEqual(PW._row_date({"year": 2026, "month": 1, "day": 2}), date(2026, 1, 2))


class RedTeamTags(unittest.TestCase):
    def test_parse_and_apply_region_sector(self):
        valid = {t.lower(): t for t, _ in R.all_topic_defs()}
        parsed = R.parse_lines("0|SC03|EUR|LOGISTICS\n1|-\n2|SC07|eas|semis\n3|SC01|MARS|ENERGY",
                               valid, {0, 1, 2, 3})
        self.assertEqual(parsed[0], {"topic": "SC03", "region": "EUR", "sector": "LOGISTICS"})
        self.assertIsNone(parsed[1]["topic"])
        self.assertEqual(parsed[2]["sector"], "SEMIS")
        self.assertIsNone(parsed[3]["region"])  # off-list region stays None

        arts = {"SC03": [{"url": "a"}, {"url": "b"}, {"url": "c"}, {"url": "d"}]}
        cls = {f"SC03#{i}": d for i, d in parsed.items()}
        final, report = R.apply_classifications(arts, cls, {"SC03", "SC07", "SC01"})
        self.assertEqual(final["SC03"][0]["region"], "EUR")
        self.assertEqual(final["SC07"][0]["_original_topic_id"], "SC03")
        self.assertEqual(report["totals"]["discarded"], 1)

    def test_rss_items_survive_the_cap(self):
        arts = [{"url": str(i), "publishedAt": "2026-12-01T00:00:00Z"} for i in range(40)]
        arts += [{"url": f"r{i}", "_provider": "rss", "publishedAt": f"2026-12-01T0{i}:00:00Z"} for i in range(3)]
        kept = R.prioritize(arts)
        self.assertEqual(len(kept), R.MAX_ARTICLES_PER_TOPIC)
        self.assertEqual([a["url"] for a in kept[:3]], ["r2", "r1", "r0"])


def _article(title, url, source="Reuters", region="MENA", sector="ENERGY"):
    return {"title": title, "url": url, "description": title + ".", "source": {"name": source},
            "publishedAt": "2026-12-01T06:00:00Z", "region": region, "sector": sector}


class EndToEndPage(unittest.TestCase):
    """Builds a whole page from a synthetic day the way the workflow would
    after fetch + red team + PortWatch + synthesis, and checks every
    supply-chain layer renders."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.day = self.tmp / "2026-12-01"
        (self.day / "redteam").mkdir(parents=True)
        (self.day / "indicators").mkdir()
        files = {
            "SC01": [_article("Tanker struck near Bab el-Mandeb as carriers reroute", "https://www.reuters.com/1"),
                     _article("Tanker attacked near Bab el-Mandeb, carriers reroute ships", "https://apnews.com/2",
                              source="Associated Press")],
            "SC07": [_article("Earthquake halts production at Taiwan chip fab", "https://www.bloomberg.com/3",
                              source="Bloomberg", region="EAS", sector="SEMIS")],
        }
        for tid, arts in files.items():
            with open(self.day / "redteam" / f"{tid}.json", "w") as f:
                json.dump({"articles": arts}, f)
        with open(self.day / "redteam" / "_report.json", "w") as f:
            json.dump({"topics": {"SC01": {"retrieved": 2}, "SC07": {"retrieved": 1},
                                  "SC03": {"retrieved": 4, "discarded": 4}}, "failed_topics": []}, f)
        latest = date(2026, 11, 29)
        rows = _rows(latest - timedelta(days=370), [40] * 20) + _rows(latest - timedelta(days=59), [3] * 60)
        with open(self.day / "indicators" / "portwatch.json", "w") as f:
            json.dump({"citation": "Sources: UN Global Platform; IMF PortWatch", "data_through": "2026-11-29",
                       "chokepoints": [PW.summarize("chokepoint6", "Strait of Hormuz", rows)]}, f)
        with open(self.day / "synthesis.json", "w") as f:
            json.dump({"bluf": "Tanker attacks near Bab el-Mandeb are forcing reroutes.",
                       "topics": {"SC01": "Two outlets report a tanker attack."}}, f)

    def tearDown(self):
        shutil.rmtree(self.tmp)
        build_brief._DAY_CACHE.clear()

    def test_page_renders_all_layers(self):
        html = build_brief.build_page("2026-12-01", self.day)
        self.assertIn("<title>Supply Chain Risk Watch", html)
        self.assertIn("Chokepoint traffic", html)
        self.assertIn("Strait of Hormuz", html)
        self.assertIn("sharp drop", html)
        self.assertIn("<svg class=\"spark\"", html)
        self.assertIn("Where today&#x27;s stories hit", html.replace("'", "&#x27;"))
        self.assertIn("Semis &amp; electronics", html)
        self.assertIn("Middle East &amp; N. Africa", html)
        self.assertIn("Tanker attacks near Bab el-Mandeb", html)       # BLUF
        self.assertIn("No signal today", html)                          # quiet topics say so
        self.assertIn("4 filtered out as not relevant", html)           # ...and why
        self.assertNotIn("Global Situation Watch", html)

    def test_two_outlets_one_story(self):
        res, _rep = build_brief.get_day(self.day)
        sc01 = [t for t in res["threads"] if t["home"] == "SC01"]
        self.assertEqual(len(sc01), 1)
        self.assertEqual(sc01[0]["n_independent"], 2)

    def test_synthesis_gets_measured_traffic(self):
        block = S.build_indicators_block(self.day)
        self.assertIn("Strait of Hormuz: 3 ships/day", block)
        self.assertIn("vs same week last year", block)
        prompt = S.build_prompt(self.day)
        self.assertIn("SUPPLY-CHAIN RISK", prompt)
        self.assertIn("MEASURED SHIPPING TRAFFIC", prompt)

    def test_page_renders_without_optional_layers(self):
        (self.day / "indicators" / "portwatch.json").unlink()
        (self.day / "synthesis.json").unlink()
        html = build_brief.build_page("2026-12-01", self.day)
        self.assertNotIn("Chokepoint traffic", html)
        self.assertIn("Supply Chain Risk Watch", html)


if __name__ == "__main__":
    unittest.main()
