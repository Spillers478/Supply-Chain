"""
Supply-chain risk taxonomy, query definitions and reference lists for the
Supply Chain Risk Watch brief.

This repo is a sibling of Daily Update (github.com/Spillers478/Daily-Update):
same pipeline (fetch -> red team -> dedupe -> rank -> synthesize -> build ->
archive), retargeted from geopolitical/military awareness to supply-chain
disruption. Almost everything that makes it a *supply-chain* brief lives in
this one file, so tuning the product means editing this file:

- TIER1: the two flagship topics (shipping chokepoints, disasters that hit
  production/logistics). Rendered first on the page.
- TOPICS: the sweep. Each is one NewsAPI /everything call and one newsdata.io
  call per day.
- REGIONS / SECTORS: the fixed tag vocabularies redteam.py assigns to every
  kept article (this replaces Daily Update's COCOM tag). Fixed lists on
  purpose, so tags can be counted and trended.
- RSS_FEEDS: free trade-press feeds (fetch_rss.py). They cost no API
  requests. Each item is matched to topics by `rss_keywords`, then vetted by
  redteam.py like every other article.
- CHOKEPOINTS: which IMF PortWatch chokepoints the measured-traffic strip
  tracks (fetch_portwatch.py).

-- Request budget --

NewsAPI's free Developer plan allows 100 requests/day PER KEY. If this repo
uses the same NEWSAPI_KEY as Daily Update, both briefs share that 100.
This file defines 2 flagships + 13 topics = 15 requests per run (no
"US media lens" calls here); Daily Update uses ~20. The workflow's retry
runs skip the fetch when today's raw files already exist, so a normal day
costs ~35 of the 100 across both repos.

-- Noise control (same levers as Daily Update) --

1. Phrase-anchoring ("port congestion", not "port").
2. search_in="title" or "title,description" where body-only matches were noise.
3. NOT clauses for observed noise.
Expect to spend the first week tuning: "supply chain" appears in nearly every
earnings story, "shortage" in housing/labor stories, "port" in software.
redteam.py is the backstop and its _report.json shows what was discarded.

-- newsdata_query --

newsdata.io caps q/qInTitle at 100 characters, so every topic carries a
hand-shortened `newsdata_query`. Run `python scripts/fetch_newsdata.py
--dry-run` after editing to check lengths (costs zero credits).
"""

BRIEF_TITLE = "Supply Chain Risk Watch"
BRIEF_TAGLINE = "Daily open-source brief on disruptions to global supply chains"

TOPIC_SWEEP_ENABLED = True

# Same reasoning as Daily Update: whole sources that were pure noise.
# timesofindia's city-desk content matches "port", "strike", "shortage" etc.
EXCLUDE_DOMAINS = "lifesciencesworld.com,rlsbb.cc,timesofindia.indiatimes.com"

# Shared NOT-suffix for topics prone to finance/markets noise: stock-tip and
# earnings-preview articles mention supply chains constantly without
# reporting any disruption.
_MARKETS_EXCLUSION = (
    ' NOT ("stock to buy" OR "stocks to buy" OR "price target" OR "shares rose" OR '
    '"shares fell" OR dividend OR "earnings preview" OR "Motley Fool")'
)

TIER1 = [
    {
        # Physical flow through the sea lanes most of world trade depends on.
        # Two-gate query: a named chokepoint AND a shipping term, so general
        # Middle East politics that merely mentions the Red Sea stays out.
        "id": "SC01",
        "label": "Shipping Chokepoints & Maritime Disruption",
        "severity": 8,
        "search_in": "title,description",
        "query": '("Red Sea" OR "Bab el-Mandeb" OR "Suez Canal" OR Hormuz OR "Panama Canal" OR '
                 '"Strait of Malacca" OR "Taiwan Strait" OR "Black Sea" OR "Cape of Good Hope" OR '
                 'Bosporus) AND (shipping OR vessels OR tanker OR tankers OR "container ships" OR '
                 'transits OR rerouting OR diverted OR freight OR "war risk" OR insurers OR cargo)',
        "newsdata_query": '("Red Sea" OR Hormuz OR "Suez Canal" OR "Panama Canal") AND (shipping OR tanker)',
        "rss_keywords": ["red sea", "bab el-mandeb", "suez", "hormuz", "panama canal", "malacca",
                         "taiwan strait", "black sea", "cape of good hope", "bosporus", "houthi",
                         "rerout", "war risk"],
    },
    {
        # Daily Update's T15 two-gate design (hazard AND effect), with the
        # effect gate pointed at production and logistics instead of
        # military access.
        "id": "SC02",
        "label": "Disasters Hitting Production & Logistics",
        "severity": 7,
        "search_in": "title,description",
        "query": '(earthquake OR typhoon OR cyclone OR hurricane OR tsunami OR flood OR flooding OR '
                 'wildfire OR drought OR "winter storm" OR landslide) AND (factory OR factories OR '
                 'plant OR "production halted" OR "production suspended" OR port OR refinery OR '
                 '"rail line" OR "supply chain" OR fab OR mine OR shipping OR "power outage")',
        "newsdata_query": '(earthquake OR typhoon OR flood OR hurricane) AND (factory OR port OR "supply chain")',
        "newsdata_timeframe": 24,
        "rss_keywords": ["earthquake", "typhoon", "cyclone", "hurricane", "tsunami", "flood",
                         "wildfire", "drought", "low water", "winter storm"],
    },
]

# tier: "tripwire" | "slow" | "event"
#   tripwire = high-severity alert category; redteam.py applies a stricter
#              "must be an actual incident" rule to it.
# severity: 1-10, feeds threads.py's ranking score.
TOPICS = [
    {
        "id": "SC03", "label": "Ports, Rail & Trucking Disruption", "tier": "event", "severity": 6,
        "search_in": "title,description",
        "query": '"port congestion" OR "port closure" OR "port closed" OR "port strike" OR '
                 'dockworkers OR longshoremen OR "rail strike" OR "rail disruption" OR '
                 '"truckers strike" OR "trucking strike" OR "terminal closed" OR "vessel backlog" OR '
                 '"container backlog" OR "cargo backlog" OR "berth delays" OR "freight rates" '
                 'NOT (USB OR "port forwarding" OR wine OR laptop OR "charging port")',
        "newsdata_query": '"port congestion" OR "port strike" OR dockworkers OR "rail strike" OR "freight rates"',
        "rss_keywords": ["port congestion", "port closure", "port strike", "dockworker", "longshore",
                         "rail strike", "trucker", "backlog", "berth", "freight rate"],
    },
    {
        "id": "SC04", "label": "Sanctions, Export Controls & Entity Listings", "tier": "event", "severity": 7,
        "search_in": "title,description",
        "query": '("export controls" OR "export control" OR "entity list" OR "export restrictions" OR '
                 '"export ban" OR OFAC OR "secondary sanctions" OR "new sanctions" OR blacklist OR '
                 'blacklisted) AND (companies OR firms OR chips OR semiconductors OR technology OR '
                 'shipping OR oil OR tankers OR minerals OR suppliers OR exports)',
        "newsdata_query": '("export controls" OR "entity list" OR "export ban" OR OFAC) AND (companies OR chips)',
        "rss_keywords": ["export control", "entity list", "export ban", "export restriction", "ofac",
                         "sanction", "blacklist"],
    },
    {
        # Very high-volume topic, so title-only. redteam.py keeps tariff
        # changes that move goods and drops campaign/horse-race coverage.
        "id": "SC05", "label": "Tariffs & Trade Policy", "tier": "slow", "severity": 5,
        "search_in": "title",
        "query": '(tariff OR tariffs OR "trade war" OR "trade deal" OR "anti-dumping" OR '
                 '"countervailing duties" OR "Section 232" OR "Section 301" OR "de minimis" OR '
                 '"trade agreement" OR "import duties") NOT (NFL OR NBA OR "fantasy football")'
                 + _MARKETS_EXCLUSION,
        "newsdata_query": 'tariffs OR "trade war" OR "anti-dumping" OR "Section 232" OR "de minimis"',
        "rss_keywords": ["tariff", "trade war", "trade deal", "anti-dumping", "countervailing",
                         "section 232", "section 301", "de minimis", "duties"],
    },
    {
        "id": "SC06", "label": "Critical Minerals & Rare Earths", "tier": "event", "severity": 7,
        "search_in": "title,description",
        "query": '("rare earth" OR "rare earths" OR "critical minerals" OR gallium OR germanium OR '
                 'antimony OR graphite OR lithium OR cobalt OR tungsten OR nickel OR "rare-earth magnets") '
                 'AND (export OR exports OR supply OR shortage OR ban OR restrictions OR mine OR '
                 'refinery OR processing OR stockpile)' + _MARKETS_EXCLUSION,
        "newsdata_query": '("rare earth" OR "critical minerals" OR gallium OR germanium) AND (export OR supply)',
        "rss_keywords": ["rare earth", "critical mineral", "gallium", "germanium", "antimony", "graphite",
                         "lithium", "cobalt", "tungsten", "nickel"],
    },
    {
        "id": "SC07", "label": "Semiconductors & Electronics", "tier": "event", "severity": 6,
        "search_in": "title,description",
        "query": '(semiconductor OR semiconductors OR chipmaker OR "chip shortage" OR foundry OR TSMC '
                 'OR "memory chips" OR wafer OR "chip supply" OR "chip exports") AND (shortage OR supply '
                 'OR outage OR "export controls" OR fab OR plant OR disruption OR halt OR fire OR '
                 'earthquake OR restrictions)' + _MARKETS_EXCLUSION,
        "newsdata_query": '(semiconductor OR chipmaker OR "chip shortage" OR TSMC) AND (supply OR shortage)',
        "rss_keywords": ["semiconductor", "chipmaker", "chip shortage", "foundry", "tsmc", "wafer",
                         "memory chip"],
    },
    {
        "id": "SC08", "label": "Energy & Fuel Supply", "tier": "event", "severity": 6,
        "search_in": "title,description",
        "query": '(refinery OR pipeline OR LNG OR "gas supply" OR "oil supply" OR "fuel shortage" OR '
                 '"diesel shortage" OR "jet fuel" OR OPEC OR "crude exports" OR "bunker fuel") AND '
                 '(outage OR shutdown OR disruption OR attack OR fire OR halted OR cut OR cuts OR '
                 '"force majeure" OR shortage OR sanctions OR explosion)' + _MARKETS_EXCLUSION,
        "newsdata_query": '(refinery OR pipeline OR LNG OR OPEC) AND (outage OR shutdown OR "force majeure")',
        "rss_keywords": ["refinery", "pipeline", "lng", "fuel shortage", "diesel", "jet fuel", "opec",
                         "crude", "bunker"],
    },
    {
        "id": "SC09", "label": "Food, Fertilizer & Agricultural Supply", "tier": "slow", "severity": 5,
        "search_in": "title,description",
        "query": '"grain exports" OR "wheat exports" OR "rice exports" OR "corn exports" OR '
                 '"fertilizer supply" OR "fertilizer shortage" OR "fertilizer exports" OR '
                 '"food export ban" OR "crop failure" OR "harvest failure" OR "grain corridor" OR '
                 '"food supply chain" OR "potash exports"',
        "newsdata_query": '"grain exports" OR "fertilizer shortage" OR "food export ban" OR "crop failure"',
        "rss_keywords": ["grain", "wheat", "rice export", "corn export", "fertilizer", "potash",
                         "crop failure", "harvest"],
    },
    {
        "id": "SC10", "label": "Plant Incidents & Force Majeure", "tier": "event", "severity": 7,
        "search_in": "title,description",
        "query": '"force majeure" OR "factory fire" OR "plant fire" OR "plant explosion" OR '
                 '"factory explosion" OR "production halted" OR "production suspended" OR '
                 '"halts production" OR "suspends production" OR "plant shutdown" OR '
                 '"halted production" OR "suspended production" NOT (NFL OR NBA OR film OR movie)',
        "newsdata_query": '"force majeure" OR "factory fire" OR "halts production" OR "suspends production"',
        "rss_keywords": ["force majeure", "factory fire", "plant fire", "explosion", "halts production",
                         "suspends production", "production halt", "plant shutdown"],
    },
    {
        "id": "SC11", "label": "Cyberattacks on Logistics & Manufacturing", "tier": "tripwire", "severity": 8,
        "search_in": "title,description",
        "query": '(cyberattack OR "cyber attack" OR ransomware OR "cyber incident") AND (port OR '
                 'shipping OR logistics OR manufacturer OR factory OR "supply chain" OR freight OR '
                 'terminal OR carrier OR plant OR production)',
        "newsdata_query": '(cyberattack OR ransomware) AND (port OR shipping OR logistics OR manufacturer)',
        "rss_keywords": ["cyberattack", "cyber attack", "ransomware", "cyber incident"],
    },
    {
        # Defense industrial base: production capacity and bottlenecks for
        # munitions, ships, missiles and their inputs.
        "id": "SC12", "label": "Defense Industrial Base", "tier": "slow", "severity": 6,
        "search_in": "title,description",
        "query": '"defense industrial base" OR "munitions production" OR "artillery shells" OR '
                 '"shell production" OR "ammunition production" OR "solid rocket motors" OR '
                 '"defense supply chain" OR "missile production" OR "weapons production" OR '
                 '"shipbuilding capacity" OR "submarine industrial base" OR "munitions shortage"',
        "newsdata_query": '"defense industrial base" OR "munitions production" OR "solid rocket motors"',
        "rss_keywords": ["defense industrial", "munitions", "artillery shell", "ammunition", "rocket motor",
                         "naval shipbuilding", "naval shipyard", "missile production"],
    },
    {
        "id": "SC13", "label": "Pharmaceutical & Medical Supply", "tier": "slow", "severity": 6,
        "search_in": "title,description",
        "query": '"drug shortage" OR "drug shortages" OR "medicine shortage" OR "medicine shortages" OR '
                 '"medical supply shortage" OR "active pharmaceutical ingredients" OR '
                 '"generic drug supply" OR "IV fluid shortage" OR "drug supply chain"',
        "newsdata_query": '"drug shortage" OR "medicine shortage" OR "active pharmaceutical ingredients"',
        "rss_keywords": ["drug shortage", "medicine shortage", "pharmaceutical", "iv fluid",
                         "active ingredient"],
    },
    {
        # Supplier and carrier financial distress: an insolvent supplier is a
        # supply disruption that never shows up as a "disaster".
        "id": "SC14", "label": "Supplier & Carrier Insolvency", "tier": "event", "severity": 6,
        "search_in": "title,description",
        "query": '("files for bankruptcy" OR "bankruptcy protection" OR "Chapter 11" OR insolvency OR '
                 '"enters administration" OR receivership) AND (supplier OR manufacturer OR carrier OR '
                 '"shipping line" OR logistics OR "auto parts" OR trucking OR freight OR shipyard OR '
                 'factory)',
        "newsdata_query": '("files for bankruptcy" OR insolvency) AND (supplier OR carrier OR manufacturer)',
        "rss_keywords": ["bankruptcy", "chapter 11", "insolvency", "enters administration", "receivership",
                         "shuts down", "ceases operations"],
    },
    {
        # Labor actions outside ports/rail (which live in SC03): strikes at
        # plants and in key industries that halt output. In this brief a labor
        # strike is signal, the reverse of Daily Update.
        "id": "SC15", "label": "Industrial Labor Actions", "tier": "event", "severity": 5,
        "search_in": "title",
        "query": '(strike OR strikes OR walkout OR lockout OR "work stoppage") AND (workers OR union '
                 'OR plant OR factory OR miners OR refinery OR assembly OR production) '
                 'NOT (airstrike OR "air strike" OR missile OR drone OR NFL OR NBA OR MLB OR '
                 'bowling OR "strike price" OR "lightning strike")',
        "newsdata_query": '("work stoppage" OR walkout OR strike) AND (union OR factory OR plant)',
        "rss_keywords": ["strike", "walkout", "lockout", "work stoppage"],
    },
]

# ---------------------------------------------------------------------------
# Tag vocabularies for redteam.py. Code -> description shown to the model.
# ---------------------------------------------------------------------------
REGIONS = {
    "EAS": "East Asia (China, Taiwan, Japan, South Korea, Mongolia, Hong Kong)",
    "SEA": "Southeast Asia (Vietnam, Thailand, Malaysia, Singapore, Indonesia, Philippines, Myanmar...)",
    "SAS": "South Asia (India, Pakistan, Bangladesh, Sri Lanka, Nepal)",
    "MENA": "Middle East & North Africa, including the Red Sea, Suez and Hormuz",
    "SSA": "Sub-Saharan Africa",
    "EUR": "Europe, including Russia, Ukraine, Turkey and the Black Sea",
    "NAM": "North America (United States, Canada, Mexico)",
    "LAC": "Latin America & Caribbean, including the Panama Canal",
    "OCE": "Oceania (Australia, New Zealand, Pacific islands)",
    "GLOBAL": "Genuinely global or spans several regions",
}

SECTORS = {
    "ENERGY": "Oil, gas, LNG, refined fuels, power",
    "SEMIS": "Semiconductors and electronics",
    "MINERALS": "Metals, mining, critical minerals, rare earths",
    "AGRI": "Food, grain, fertilizer, agriculture",
    "PHARMA": "Pharmaceuticals and medical supplies",
    "AUTO": "Automotive and auto parts",
    "DEFENSE": "Defense production, munitions, shipbuilding",
    "CHEM": "Chemicals and plastics",
    "LOGISTICS": "Shipping, ports, freight, rail, trucking in general (no single goods sector)",
    "MULTI": "Cross-sector, or no single sector dominates",
}

# Short reader-facing names for the sector strip on the page.
SECTOR_LABELS = {
    "ENERGY": "Energy", "SEMIS": "Semis & electronics", "MINERALS": "Minerals & metals",
    "AGRI": "Food & ag", "PHARMA": "Pharma & medical", "AUTO": "Automotive", "DEFENSE": "Defense",
    "CHEM": "Chemicals", "LOGISTICS": "Logistics", "MULTI": "Cross-sector",
}

# ---------------------------------------------------------------------------
# Free trade-press RSS feeds (fetch_rss.py). "verified" = confirmed to serve
# a well-formed RSS feed when this list was written (2026-12-01); the others
# blocked automated checks from the build environment and may or may not
# answer GitHub's runners. A dead feed only logs a warning.
# ---------------------------------------------------------------------------
RSS_FEEDS = [
    {"name": "gCaptain", "url": "https://gcaptain.com/feed/", "verified": True},
    {"name": "Supply Chain Dive", "url": "https://www.supplychaindive.com/feeds/news/", "verified": True},
    {"name": "FreightWaves", "url": "https://www.freightwaves.com/news/feed", "verified": True},
    {"name": "Splash247", "url": "https://splash247.com/feed/", "verified": False},
    {"name": "The Loadstar", "url": "https://theloadstar.com/feed/", "verified": False},
    {"name": "MINING.COM", "url": "https://www.mining.com/feed/", "verified": False},
]

# ---------------------------------------------------------------------------
# IMF PortWatch chokepoints tracked in the measured-traffic strip
# (fetch_portwatch.py). IDs are PortWatch's own portid values.
# ---------------------------------------------------------------------------
CHOKEPOINTS = [
    ("chokepoint6", "Strait of Hormuz"),
    ("chokepoint4", "Bab el-Mandeb Strait"),
    ("chokepoint1", "Suez Canal"),
    ("chokepoint7", "Cape of Good Hope"),
    ("chokepoint2", "Panama Canal"),
    ("chokepoint5", "Malacca Strait"),
    ("chokepoint11", "Taiwan Strait"),
    ("chokepoint3", "Bosporus Strait"),
    ("chokepoint8", "Gibraltar Strait"),
]
