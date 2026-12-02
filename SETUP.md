# Setup and operations

## One-time setup (about 10 minutes)

1. **Create the repo.** On GitHub, create an empty public repository named `Supply-Chain`. Don't add a README, license or .gitignore (this folder already has them).
2. **Push this folder** to it:
   ```
   git init -b main
   git add .
   git commit -m "Initial commit: Supply Chain Risk Watch"
   git remote add origin https://github.com/Spillers478/Supply-Chain.git
   git push -u origin main
   ```
3. **Add the secrets.** Go to Settings → Secrets and variables → Actions → New repository secret, and add these. You can reuse the values from Daily Update.
   - `NEWSAPI_KEY`
   - `NEWSDATA_KEY`
   - `ANTHROPIC_API_KEY`

   Paste only the key, with no quotes and no trailing space. A stray newline shows up later as "Connection error".
4. **Let Actions write to the repo.** Go to Settings → Actions → General → Workflow permissions and choose "Read and write permissions". The workflow commits each day's data and page.
5. **Turn on Pages.** Go to Settings → Pages → Build and deployment, choose "Deploy from a branch", then pick `main` and `/docs`.
6. **Run it once by hand.** Go to Actions → Supply Chain Risk Watch → Run workflow. The first page is live a few minutes after the run finishes, at `https://spillers478.github.io/Supply-Chain/`.

After that it runs on its own every morning and is published by 6:00 AM Eastern.

## Schedule and quotas

| | Daily Update | Supply Chain Risk Watch |
|---|---|---|
| Primary run (UTC) | 07:23 | 07:47 |
| Retry checks (UTC) | 08:29, 09:09 | 08:43, 09:19 |
| Deadline alarm (UTC) | 09:57 | 09:53 |
| NewsAPI requests per run | ~20 | 15 |
| newsdata.io credits per run | ~18 | 15 |

- **NewsAPI** allows 100 requests a day per key on the free Developer plan, so two briefs on one key use about 35. Retry runs skip the fetch when today's raw files already exist. A manual "Run workflow" always refetches, so each manual run of both repos costs about 35 more.
- **newsdata.io** allows 200 credits a day and 30 per 15 minutes. The two schedules are about 25 minutes apart so their sweeps don't land in the same window.
- **RSS feeds and IMF PortWatch** need no key and use no quota.
- **Licensing:** NewsAPI's free plan is for development only. Fine for a portfolio piece, but a paid product would need a paid plan.

## What runs, in order

| Step | Script | If it fails |
|---|---|---|
| NewsAPI fetch | `fetch_news.py` | Run fails (no data, no page) |
| newsdata.io fetch | `fetch_newsdata.py` | Skipped, page still builds |
| Trade-press RSS | `fetch_rss.py` | Skipped |
| Chokepoint traffic | `fetch_portwatch.py` | Page builds without the traffic table |
| Relevance vetting + region/sector tags | `redteam.py` | Topics fall back to unvetted articles, marked on the page |
| Same-story grouping | `dedupe_stories.py` | Flat lists |
| Ranking + change detection | `rank_day.py` (audit), `threads.py`, `changes.py` | Flat layout |
| BLUF + topic summaries | `synthesize.py` | Headlines only |
| Page | `build_brief.py` | Run fails |
| Archive + CSVs | `archive.py` | Live page unaffected |

## Tuning

Almost everything that makes this a supply-chain brief is in **`scripts/topics.py`**:

- **Topics and queries**: add, remove or tighten queries. After editing, run `python scripts/fetch_newsdata.py --dry-run` to check newsdata's 100-character limit. It costs nothing.
- **`rss_keywords`**: decide which trade-press items go to which topic.
- **`RSS_FEEDS`**: add or remove feeds. Splash247, The Loadstar and MINING.COM blocked automated checks when this was built and may not answer GitHub's runners. A dead feed only logs a warning.
- **`CHOKEPOINTS`**: choose which of PortWatch's 28 chokepoints appear in the traffic table.
- **`REGIONS` / `SECTORS`**: the tag vocabularies.

Ranking weights and the disruption vocabulary are in `scripts/threads.py` (`RANK_WEIGHTS`, `ESCALATION_TERMS`). Source quality tiers, including the trade press, are in `scripts/source_tiers.py`.

**Expect a week of query tuning.** "Supply chain" appears in nearly every earnings story, and "shortage" and "port" both have common unrelated meanings. Each day's `data/<date>/redteam/_report.json` shows what was kept, moved and discarded per topic. A topic that discards most of what it retrieves needs a tighter query.

## Running locally

```
pip install -r requirements.txt
python -m unittest discover -s tests -v       # offline, no keys needed
python scripts/fetch_rss.py --dry-run          # see which trade-press items match which topics
```

## Known limits

- News arrives about a day late on NewsAPI's free plan, and PortWatch data lags 2–5 days. This is a "what changed since yesterday" brief, not real-time alerting.
- AIS ship-tracking undercounts vessels that switch transponders off, which happens most in conflict zones.
- The sector and region strip counts stories, not the size of a disruption.
- The brief doesn't map supplier networks. It shows what is being reported and measured, not which specific suppliers are exposed.
