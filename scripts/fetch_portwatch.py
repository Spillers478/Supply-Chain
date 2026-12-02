"""
Measured shipping traffic through key chokepoints, from IMF PortWatch.

PortWatch publishes daily transit counts for 28 maritime chokepoints, derived
from satellite AIS ship-tracking data, as a public ArcGIS feature service (no
key needed). This gives the brief one thing news can't: a measured number to
check the headlines against. If reporting says "Red Sea traffic is
recovering" and Bab el-Mandeb transits are still 70% below last year, the
reader sees both.

For each chokepoint in topics.CHOKEPOINTS this script pulls about 13 months
of daily rows and computes:

  avg7       mean daily transits over the latest 7 days of data
  wow_pct    change vs the 7 days before that
  yoy_pct    change vs the same 7 days one year earlier (364 days back, so
             weekdays line up)
  flag       "sharp_drop" / "sharp_rise" when the move crosses the
             thresholds below, else None

and writes data/<date>/indicators/portwatch.json. build_brief.py renders it as
a strip near the top of the page; synthesize.py gives the numbers to the BLUF
as measured context.

Caveats worth keeping in view (also printed on the page):
- PortWatch data lags by several days; "latest" is the latest settled day,
  not today. The page says "data through <date>".
- AIS can undercount ships that switch transponders off -- which happens
  most in exactly the conflict zones this is watching.

Citation PortWatch asks for: "Sources: UN Global Platform; IMF PortWatch".

Fault-isolated like every other enhancement layer: any failure writes what it
could (or nothing) and exits 0, and the page renders without the strip.
"""
import json
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests

from topics import CHOKEPOINTS

ROOT = Path(__file__).resolve().parent.parent
QUERY_URL = ("https://services9.arcgis.com/weJ1QsnbMYJlCHdG/arcgis/rest/services/"
             "Daily_Chokepoints_Data/FeatureServer/0/query")
FIELDS = "date,year,month,day,portid,portname,n_total,n_tanker,n_container,n_dry_bulk"
REQUEST_TIMEOUT = 30
REQUEST_PAUSE_SECONDS = 0.5
SPARK_DAYS = 60

# Flag thresholds (percent). A chokepoint already far below last year (a
# standing crisis) is flagged every day it stays there -- that is the point.
SHARP_DROP_YOY = -30.0
SHARP_DROP_WOW = -25.0
SHARP_RISE_WOW = 30.0
MIN_DAYS_IN_WINDOW = 5  # a 7-day window needs at least this many days of data


def _row_date(attrs):
    """PortWatch's `date` is a date-only field; depending on the service
    version it arrives as 'YYYY-MM-DD' or epoch milliseconds. Falls back to
    the separate year/month/day integer fields."""
    d = attrs.get("date")
    if isinstance(d, str) and len(d) >= 10:
        try:
            return date.fromisoformat(d[:10])
        except ValueError:
            pass
    if isinstance(d, (int, float)):
        return datetime.fromtimestamp(d / 1000, tz=timezone.utc).date()
    try:
        return date(int(attrs["year"]), int(attrs["month"]), int(attrs["day"]))
    except (KeyError, TypeError, ValueError):
        return None


def fetch_series(portid, since_year):
    """[{date, n_total, n_tanker, n_container, n_dry_bulk}] for one chokepoint
    from Jan 1 of since_year onward. Filters on the integer `year` field: the
    service accepts that without a token (a date-literal filter or an
    orderByFields clause got 'Token Required' in testing)."""
    rows, offset = [], 0
    while True:
        params = {
            "where": f"portid='{portid}' AND year>={since_year}",
            "outFields": FIELDS,
            "returnGeometry": "false",
            "resultOffset": offset,
            "resultRecordCount": 2000,
            "f": "json",
        }
        resp = requests.get(QUERY_URL, params=params, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        payload = resp.json()
        if "error" in payload:
            raise RuntimeError(f"PortWatch error: {payload['error']}")
        feats = payload.get("features") or []
        for f in feats:
            a = f.get("attributes") or {}
            d = _row_date(a)
            if d is None:
                continue
            rows.append({"date": d, **{k: a.get(k) for k in ("n_total", "n_tanker", "n_container", "n_dry_bulk")}})
        if not payload.get("exceededTransferLimit") or not feats:
            break
        offset += len(feats)
        time.sleep(REQUEST_PAUSE_SECONDS)
    return rows


def _window_avg(by_date, end, days=7, field="n_total"):
    vals = [by_date[d][field] for d in (end - timedelta(days=i) for i in range(days))
            if d in by_date and by_date[d].get(field) is not None]
    if len(vals) < MIN_DAYS_IN_WINDOW:
        return None
    return sum(vals) / len(vals)


def _pct(cur, base):
    if cur is None or base is None or base == 0:
        return None
    return round(100.0 * (cur - base) / base, 1)


def summarize(portid, name, rows):
    """Pure function (tested offline): rows -> one chokepoint's summary."""
    by_date = {r["date"]: r for r in rows}
    if not by_date:
        return {"id": portid, "name": name, "latest_date": None, "error": "no rows"}
    latest = max(by_date)
    avg7 = _window_avg(by_date, latest)
    prev = _window_avg(by_date, latest - timedelta(days=7))
    yoy = _window_avg(by_date, latest - timedelta(days=364))
    wow_pct, yoy_pct = _pct(avg7, prev), _pct(avg7, yoy)

    flag = None
    if (yoy_pct is not None and yoy_pct <= SHARP_DROP_YOY) or (wow_pct is not None and wow_pct <= SHARP_DROP_WOW):
        flag = "sharp_drop"
    elif wow_pct is not None and wow_pct >= SHARP_RISE_WOW:
        flag = "sharp_rise"

    spark_start = latest - timedelta(days=SPARK_DAYS - 1)
    spark = [by_date[d]["n_total"] if d in by_date else None
             for d in (spark_start + timedelta(days=i) for i in range(SPARK_DAYS))]

    def r1(x):
        return round(x, 1) if x is not None else None

    return {
        "id": portid, "name": name, "latest_date": latest.isoformat(),
        "avg7": r1(avg7), "avg7_prev": r1(prev), "avg7_yoy": r1(yoy),
        "wow_pct": wow_pct, "yoy_pct": yoy_pct,
        "tanker_avg7": r1(_window_avg(by_date, latest, field="n_tanker")),
        "container_avg7": r1(_window_avg(by_date, latest, field="n_container")),
        "flag": flag, "spark": spark,
    }


def main():
    now = datetime.now(timezone.utc)
    out_dir = ROOT / "data" / now.strftime("%Y-%m-%d") / "indicators"
    since_year = now.year - 1
    results, errors = [], []
    for portid, name in CHOKEPOINTS:
        print(f"PortWatch: {name} ({portid})")
        try:
            rows = fetch_series(portid, since_year)
            s = summarize(portid, name, rows)
            results.append(s)
            print(f"  {len(rows)} days; latest {s.get('latest_date')}; 7d avg {s.get('avg7')} "
                  f"(wow {s.get('wow_pct')}%, yoy {s.get('yoy_pct')}%) {s.get('flag') or ''}")
        except Exception as e:  # noqa: BLE001 -- enhancement layer, never fatal
            print(f"  WARNING: {name} failed: {type(e).__name__}: {e}", file=sys.stderr)
            errors.append({"id": portid, "name": name, "error": f"{type(e).__name__}: {e}"})
        time.sleep(REQUEST_PAUSE_SECONDS)

    if not results:
        print("PortWatch returned nothing usable -- no indicators file written; the page renders without the strip.",
              file=sys.stderr)
        return
    out_dir.mkdir(parents=True, exist_ok=True)
    latest = max((r["latest_date"] for r in results if r.get("latest_date")), default=None)
    with open(out_dir / "portwatch.json", "w") as f:
        json.dump({
            "source": "IMF PortWatch (portwatch.imf.org), daily chokepoint transit calls from AIS",
            "citation": "Sources: UN Global Platform; IMF PortWatch",
            "fetched_at": now.isoformat(timespec="seconds"),
            "data_through": latest,
            "chokepoints": results,
            "errors": errors,
        }, f, indent=1)
    print(f"Wrote {out_dir / 'portwatch.json'} ({len(results)} chokepoints, data through {latest})")


if __name__ == "__main__":
    main()
