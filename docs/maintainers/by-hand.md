# Corrections, names and positions by hand

What a maintainer changes by hand in `curated/`, and how. Every change is a commit on `main`; the next results run uses it. When to
do this: the front page and the reports of a run show it, see the [runbook](runbook.md).

| You want to | Change |
|---|---|
| correct, add or remove a line | [`corrections.json`](#corrections) |
| rename a satellite, provider or region | [`names.json`](#names) |
| let in a position the gate holds back | [`positions-allowlist.json`](#approving-a-position) |
| confirm what one receiver reports | [Proposals from receivers](#proposals-from-receivers) |
| set how a country is divided into regions | [`regions.json`](#terrestrial-regions) |
| send an old cable network to the one it is part of now | [`joined-networks.json`](#joined-providers) |
| record the ID of a new region | [`region-ids.json`](#region-ids) |
| set the highest frequency of a country | [`band-limits.json`](#band-limits) |
| get a refused official list through | [Official sources](#official-sources) |

## Corrections

`curated/<satellites|cables|terrestrial|atsc>/corrections.json` has one entry per correction:

```json
{"action": "add", "position": 192, "transponder": {"frequency": 11229000, "symbol_rate": 22000000, "polarization": 1,
	"fec_inner": 2, "system": 1, "modulation": 2}, "reason": "...", "evidence": "https://..."}
```

- **`action`**: `add` for a line as it should be, `remove` for a line that must go.
- **`position`** (satellite, tenths of a degree, east positive) or **`network`** (the network key).
- **`transponder`**: for `add` all values. For `remove` at least the frequency, and the polarization for satellite.
- **`reason`** and **`evidence`** are required. Evidence is a link to the operator's page, or what was seen where.

The full format is `schemas/corrections.schema.json`. A correction outweighs all other sources:
[how it counts](../how-it-works/sources-and-weights.md#maintainers-corrections).

`reports/<kind>.md` lists every correction with its effect. Remove one that says "no line matched", or that all sources now agree with.

## Names

- **A satellite:** change `name` in `curated/satellites/names.json`. The same file sets the order and the flags.
- **A cable provider or region:** `curated/cables/names.json` or `curated/terrestrial/names.json`, by network key. A provider under
  the wrong country gets the right `countrycode` here. Its key stays the same.
- **A new position or network** is listed in `reports/<kind>.md` until it is in these files. Add it with the name it should have.

"Name suggestions" in `satellites-positions.md` are never applied by themselves. In a country with an official feed the names of the
regions come from that feed.

## Approving a position

`reports/satellites.md` lists new positions the [position gate](../how-it-works/position-check.md#the-position-gate) holds back, under
"Positions to review". A receiver pull request can also wait for this (`needs-review`).

1. Check that a satellite is really there: the operator's page, LyngSat or KingOfSat.
2. Add it to `curated/satellites/positions-allowlist.json`, in degrees, west negative:

   ```json
   {"position": 12.5, "approved": "2026-12-14", "note": "Example 1 in an inclined orbit, still carries TV"}
   ```

3. For a receiver pull request: merge it by hand after that.

Remove the entry when the satellite is gone.

## A position lost its satellite

An issue with the label `position-check` says so. It is information; the output does not change.

1. Look at `satellites-positions.md` on the `results` branch.
2. When the satellite moved or retired, update `curated/satellites/operators.json`. The
   [Monday pull request](operators-pr.md) often proposes this already.
3. Run `python3 scripts/satellites/operators_md.py`. The tests fail when `operators.md` is out of date.
4. Close the issue.

## Proposals from receivers

One account that is not trusted can not change the lists. `reports/satellites.md` lists what it saw under
"Proposals from receivers". When it is
right, for example a transponder that moved, do one of these:

- wait for a second account;
- check it at the operator, LyngSat or KingOfSat, and scan it with a trusted receiver;
- add a correction.

**Trusted accounts** are in `curated/trusted-receivers.json`, by GitHub account id (`gh api users/<login> --jq .id`). Only accounts of
the maintainers belong there. A receiver pull request can not change this file.

## Terrestrial regions

`curated/terrestrial/regions.json` divides the countries with an official feed:
[Regions per country](../how-it-works/cables-terrestrial-regions.md#regions-per-country). Look at the table "Terrestrial: regions per
country" of `reports/terrestrial.md` after a change of a source.

- **A site without an area:** add `"<network key>": "<area>"` under `areas`, with the same spelling for every site of an area. The
  countries with `"areas": "map"` need this, because their source gives no area.
- **A site that should have its own region:** add its key under `main`. A relay with many channels goes under `relay`.
- **Too many regions:** set `fold` and `main_channels`, within the limits below.

**Limits of `terrestrial.xml`.** Older receivers have little flash and read a large list slowly. Before you add a source or a country, keep to
these limits:

| Limit | What guards it |
|---|---|
| at most 100 regions per country | nothing: look at the table yourself |
| `terrestrial.xml` below about 1.5 MB | nothing: look at its size on the `results` branch |
| 60 regions per country (`limit` in `regions.json`) | that table warns |
| 90 % of 2 MiB, which is 1.89 MB | the results run warns; above 2 MiB the list is [frozen](performance.md#sizes-of-the-published-lists) |

Every site stays in the feed of its source, also when its region is folded into an area or a country list.

Many regions at once can stop the run, because it differs too much from the previous one. Look at `CHANGES.md` in the artifact `results` of the run first. When
the change is meant, start `results` by hand with *force*.

## Region IDs

`reports/cables.md` and `reports/terrestrial.md` name the regions and providers whose ID is not recorded. Download `terrestrial-regions.json` or `cables-regions.json` from
`metadata/` on the `results` branch and run:

```
python3 scripts/results/region_ids.py record terrestrial-regions.json
```

It adds what is new and never changes an entry. Two cases need more:

- **The source renamed a site:** add the old network key to `former_keys` of its entry, so the region keeps its ID. The next
  run then reads the list of before under the new key, so the region is not in the list twice.
- **A former name should lead to a region:** `region_ids.py former terrestrial-regions.json names.json`, with `{"old name": "ID"}` in
  `names.json`. A name that is still in the list is refused.

## Joined providers

`curated/cables/joined-networks.json` has the cable networks that [went into another one](../how-it-works/cables-terrestrial-regions.md#joined-providers):

```json
{"key": "DE-oldname", "into": "DE-newname", "reason": "...", "evidence": "https://..."}
```

- **Only when it is certain** that the whole old network has the channels of the new one. A list whose name only looks like it stays.
- The new network needs an official feed. Without it the entry does nothing.
- Leave the old network in `names.json` and `region-ids.json`: they are needed when its list comes back.

## Band limits

`curated/terrestrial/band-limits.json` has the highest broadcasting frequency per country:
[Band limits](../how-it-works/cables-terrestrial-values.md#band-limits). Nothing fetches it.

- **A country that clears the band** joins a group, or gets its own entry.
- **A country that broadcasts above its limit** gets an entry under `countries` with `limit_mhz` (`null` for no limit), `from`,
  `reference` and `url`.
- **A country that ended its terrestrial television** gets the frequencies still in use under `in_use`.
- **A country with another system than DVB-T** (ISDB-T, DTMB, ATSC) gets an empty `mhz` and the `system` under `in_use`.

## Official sources

The workflow `cables-terrestrial-sources` runs on Tuesdays at 04:23 UTC. By hand it has two options:

| Option | Use it when |
|---|---|
| `only` | the front page says a source is not delivered, or you want these sources asked now, also when they were asked this week |
| `force` | the [guard](../sources/cables-terrestrial-rules.md#the-guard) refused a feed and the change is real; fill in `only` too. It never takes an empty feed |

A source that GitHub can not reach has `maintainers=True` in its module, and the maintainers deliver its feed. Deliver a [complete list](../sources/cables-terrestrial-official.md#complete-lists) at least every
45 days (`COMPLETE_FEED_MAX_AGE_DAYS`), or it stops counting.
