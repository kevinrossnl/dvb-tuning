# Position check

The position check answers one question per orbital position: is there really a satellite? It compares every position with the
ITU filings, the active satellites of CelesTrak and the fleet lists of the operators. The report is
[`satellites-positions.md`](https://github.com/kevinrossnl/dvb-tuning/blob/results/reports/satellites-positions.md) on the `results`
branch, with the same data in `metadata/satellites-positions.json`.

## What it changes

| Part | Effect |
|---|---|
| [Position gate](#the-position-gate) | **blocks** a new position without a known satellite |
| [Alignment](voting.md#positions) | **moves** a new position to the one nearest to an active satellite |
| [Check of a receiver scan](receiver-scans.md#pass-review-or-fail) | **holds back** a pull request with such a position (`needs-review`) |
| Issue `position-check` | reports a position that lost its active satellite since the previous run |
| Name suggestions | reports a better satellite name; never applied by itself |
| The report | reports the status of every position |

## The position gate

The gate (`dvbgen/gate.py`) leaves a transponder out of `satellites.xml` when all of this is true:

- its position is not in the previous output;
- no active satellite is within 0.3 degree;
- no ITU filing is within 0.5 degree;
- the position is not in `curated/satellites/positions-allowlist.json`.

`reports/satellites.md` lists it under "Positions to review". A maintainer approves a real position by hand:
[Approving a position](../maintainers/by-hand.md#approving-a-position). A satellite in an inclined orbit is an example: it does
not count as geostationary.

Positions that are already in the list are never held back. Without CelesTrak data the gate is off, and `reports/satellites.md`
says so at the top.

## The sources

| Source | What | Asked | Within |
|---|---|---|---|
| ITU | the [list of geostationary networks](https://www.itu.int/en/ITU-R/space/snl/Pages/reportSTS.aspx) (sheet "Annex 1A GSO"): name, administration, filed longitude | once per 30 days | 0.5 degree |
| CelesTrak | the [orbital elements](https://celestrak.org/NORAD/documentation/gp-data-formats.php) of the active geosynchronous objects (`GROUP=geo`) | once per 24 hours | 0.3 degree |
| Operators | the fleets in [operators.md](../../curated/satellites/operators.md), kept by hand and by the [weekly pull request](../maintainers/operators-pr.md) | not asked here | 0.3 degree |

A source that is missing is reported as "not checked"; the others still count.

First the band step is undone. `satellites.xml` lists the C band of a position 0.1 degree further out and the Ka band 0.2 degree.

## Status of a position

| Status | Meaning |
|---|---|
| OK | an active geostationary satellite is within 0.3 degree |
| ITU only | no active satellite, but a filing within 0.5 degree. A filing reserves a position; it proves no satellite |
| no active object found | neither |
| unknown | the CelesTrak data was not available |

A position that goes from OK to "no active object found" gets one issue with the label `position-check`
(`scripts/satellites/position_issues.py`). A run without CelesTrak data opens none.

The report also lists satellites of TV operators that are near no position of `satellites.xml`. Often these are spares,
satellites without TV, or satellites that are moving.

## What counts as a satellite in place

- **Geostationary:** eccentricity at most 0.01, inclination at most 3 degrees and a drift of at most 0.5 degree per day.
- **The longitude** comes from a two-body orbit with the mean elements (`sublongitude` in `dvbgen/positions.py`). Compared with a
  full SGP4 calculation the difference was at most 0.08 degree on the day of the elements, and 0.22 degree six days later.

## Name suggestions

The satellite name is compared with the operator lists and the names of the active satellites at that position. When none
matches, the report suggests a name from the operator list, else from CelesTrak. A maintainer changes a name by hand:
[Names](../maintainers/by-hand.md#names).

## Downloads and cache

`scripts/satellites/positions_sources_cached.py` keeps the two downloaded files in the
[GitHub Actions cache](results-and-branches.md#downloaded-files). The derived lists with the download dates are in
`positions/positions-reference.json` of the branch `cache`.

- After a failed download the older copy stays in use, and the source is not asked again within 24 hours.
- When the cache is empty, the derived lists are used until the source may be asked again. The gate gives the same result with
  them. The longitudes in the report are then an approximation within a few hundredths of a degree.

## Limits of the check

- The ITU list has filings, not satellites, and many filings share one position.
- CelesTrak uses its own names. The report shows which satellites are near, not that the named one is there.
- A satellite that moved recently counts at the position where it is now.
- The [ITU terms of use](https://www.itu.int/en/about/Pages/terms-of-use.aspx) apply to the ITU list. Only counts, names and
  longitudes are in the report.

## Command line

```
python3 -m dvbgen positions --satellites satellites.xml --itu positions/itu.xlsx \
	--celestrak positions/celestrak-geo.json --operators curated/satellites/operators.json \
	[--fetched positions/index.json] --out satellites-positions.md --json satellites-positions.json
```
