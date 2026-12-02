# Supply Chain Risk Watch

A daily open-source brief on disruptions to global supply chains. It is generated and published automatically, with no one in the loop.

This is the supply-chain sibling of [Daily Update](https://github.com/Spillers478/Daily-Update). It runs the same unattended pipeline, retargeted from geopolitical and military awareness to what moves, or stops moving, goods, materials and energy.

**[View today's brief →](https://spillers478.github.io/Supply-Chain/)**

## What it does

Every morning the pipeline:

- **Collects** the day's reporting across 15 supply-chain topics: shipping chokepoints, disasters hitting production and logistics, ports/rail/trucking, sanctions and export controls, tariffs, critical minerals, semiconductors, energy, food and fertilizer, plant incidents and force majeure, cyberattacks on logistics, the defense industrial base, pharmaceutical supply, supplier insolvency, and industrial labor actions. Sources are two news APIs plus free trade-press feeds.
- **Measures** ship traffic through key maritime chokepoints (Hormuz, Bab el-Mandeb, Suez, Panama, Malacca, Taiwan Strait and others) using IMF PortWatch satellite AIS data, so headlines can be checked against counts.
- **Vets** every article with AI. It confirms the article reports a real supply-side development, reassigns or discards it, and tags the affected region and goods sector.
- **Groups** coverage of the same event into story threads and ranks them by corroboration, source quality, recency, and disruption signals such as closures, force majeure, shortages and export controls.
- **Tracks change** from day to day, flagging stories as new, continuing, returning, or growing.
- **Writes** a BLUF (Bottom Line Up Front) from the top developments, plus a short summary for each topic that states impacts only where the reporting does.
- **Publishes** the result as a briefing page with a measured chokepoint-traffic table and a sector and region exposure strip.

## Design highlights

- **Fully unattended.** It runs on a schedule and needs no server or database.
- **Fault-tolerant.** If an AI stage, a feed or the traffic data fails, the brief still publishes without that layer.
- **Measured and reported, kept apart.** Chokepoint traffic is labelled as measured data; news is labelled as reporting.
- **Honest about gaps.** A topic with nothing relevant shows "No signal today" and says how many articles were filtered out.
- **Auditable.** Every vetting decision, tag and ranking score is logged alongside that day's data.

## Built with

Python · GitHub Actions · Claude API · GitHub Pages · IMF PortWatch
