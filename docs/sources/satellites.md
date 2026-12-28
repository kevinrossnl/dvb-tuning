# Satellite feeds and fleet lists (maintainers only)

A feed holds the transponders of one source as a JSON file. The maintainers read a source once, so not every user has to. The file goes
into `inputs/feeds/<name>.json`; the receiver check refuses that folder to everyone else.

Cable and terrestrial feeds have [their own format](cables-terrestrial-feeds.md#the-format). How a feed counts:
[Sources and weights](../how-it-works/sources-and-weights.md).

## Example

```json
{"format": "dvb-tuning-satellite-feed", "version": 1, "source": "lyngsat", "generated": "2026-12-12", "source_fetched": "2026-12-11T13:41:19Z", "schema_version": 1, "weight_hint": 1.5,
 "observations": [
  {"position": 30, "satellite": "Eutelsat 3B", "frequency": 12583000, "polarization": "H", "symbol_rate": 30000000, "fec": "3/4", "system": "DVB-S2", "modulation": "8PSK", "is_id": 5, "t2mi_plp_id": 0, "t2mi_pid": 4098, "updated": "2026-11-30"}
 ]}
```

There is one transponder per line, sorted by position, frequency, polarization, MIS, PLP and PID. So git stores only the lines that
changed.

## Writing a feed

1. Make it with `python3 -m dvbgen feed`, or with `dumps()` of `dvbgen/feed.py`. Both check the format.
2. Commit one feed per commit, with the subject `feeds: <name>: <date of the feed>`
   ([Commit subjects](../maintainers/commit-subjects.md)).

A feed holds only transponder and service data: no addresses, page text or other content of the source, and nothing about encryption.

## The header

All on the first line:

| Key | Meaning |
|---|---|
| `format`, `version` | always `dvb-tuning-satellite-feed` and 1 |
| `source` | the short name |
| `generated` | the day the feed was written |
| `source_fetched` | optional: when the source was read, in UTC. The report warns after 14 days (`STALE_DAYS`) |
| `schema_version` | optional: the version of the optional fields; the newest is `SCHEMA_VERSION` in `dvbgen/feed.py` (4) |
| `weight_hint` | information only; the weight is set in `scripts/results/compare.sh` |

A feed with a newer `schema_version` is still read; fields the reader does not know are ignored.

## A transponder

| Field | Value |
|---|---|
| `position` | tenths of a degree, west negative. C band one step further out, Ka band two, as in `satellites.xml` |
| `satellite` | the name |
| `frequency` | kHz |
| `polarization` | `H`, `V`, `L` or `R` |
| `symbol_rate` | symbols per second |
| `fec`, `system`, `modulation` | as text: `3/4`, `DVB-S2`, `8PSK` |
| `is_id`, `t2mi_plp_id`, `t2mi_pid` | optional |
| `pls_mode`, `pls_code` | optional; how they are read is under this table |
| `updated` | optional: the day the source last changed the line. An old line [weighs less](../how-it-works/voting.md#the-two-rules) |
| `source_changed` | optional, from `schema_version` 3: the day the source itself gives as the last change. Only [shown in the reports](../data/list-ages.md): it has no weight, unlike `updated` |
| `delivery` | optional; only `satellite` |

**PLS.** A root code is read as its gold code, and gold code 0 as no PLS. A feed that gives no PLS on any line does not know it, so it
does not vote on it. Does the source say "no PLS"? Then write `"pls_mode": 1, "pls_code": 0`.

## Services

Optional, per transponder: `tsid` and `onid` (always both), and `services`:

```json
{"sid": 28006, "name": "Das Erste HD", "provider": "ARD", "type": 25}
```

- `sid` is 1 to 65535, and is there once per transponder and type. `type` is the DVB service type. `lcn` is optional.
- Names are at most 255 characters.
- The generator computes the namespace itself. More: [Services](../data/services.md).

## Lines that are not for the lists

A feed keeps everything its source gives. A line that does not belong in the lists has a `status`, and a `note` that says why in our own
words. **Only the lines without a status go into the lists** (`dvbgen/status.py`). This needs `schema_version` 2, or 4 in the cable and
terrestrial feeds (5 for `planned`).

| `status` | Meaning |
|---|---|
| `normal` (not written) | in use |
| `test` | a test signal |
| `data` | data only, no television or radio for the public |
| `feed` | temporary use (news and sports links) |
| `analogue` | analogue television |
| `regional` | a local or regional multiplex of another broadcaster than the source describes |
| `planned` | still to come: not assigned or not built yet. Only in cable and terrestrial feeds, with `schema_version` 5 |
| `inactive` | not on the air, stopped, or not licensed |
| `implausible` | values that can not be right, or that differ from the signal on the air |
| `unsupported` | a system or modulation `satellites.xml` has no value for; the line has the nearest one, `extra` the real one |
| `unlisted` | the source shows it, but leaves it out of the list it publishes |
| `stream` | the channels of one stream of a multistream transponder, when the source does not say which stream. Only in satellite feeds, from `schema_version` 4 |

A line with a status the reader does not know stays out of the lists.

A `stream` line has `tsid`, `onid` and `services`, and no `is_id`: one line per TSID and ONID. The transponder has its normal line too.
It only confirms channels: [Channels on multistream transponders](../data/services.md#channels-on-multistream-transponders).

Other optional fields, not used by a list yet: `rolloff`, `pilot`, `beam`, `first_seen`, `last_seen`, and `extra` for what else the
source knows.

## Fleet lists

A fleet list has the satellites an operator shows on its own page. The maintainers make one when a workflow can not read that page. It is
the file `inputs/fleets/<operator>.json`, with the name in small letters, digits and `-`.

The [weekly operators pull request](../maintainers/operators-fleet-pages.md) compares it with
`curated/satellites/operators.json`. The generator does not read it. A list older than 30 days is marked outdated.

```json
{"format": "dvb-tuning-fleet-list", "version": 1, "operator": "Arabsat", "fetched": "2026-12-13",
 "satellites": [
  {"name": "Arabsat 5A", "position": 30.5},
  {"name": "Badr-7", "position": 26.0},
  {"name": "Arabsat 7A"}
 ]}
```

| Field | Meaning |
|---|---|
| `operator` | the `name` of the operator in `operators.json` |
| `fetched` | the day the page was read |
| `satellites` | one per line, sorted by name |
| `name` | as on the page; use the spelling of `operators.json` when the satellite is there |
| `position` | only when the page shows it: degrees, west negative |

The file holds only names and positions, no other text or addresses of the page (`tests/workflows/test_no_raw_sources.py`). Change the
format only with a new version.

**Commit** one list per commit, with the subject `fleets: <operator>: <date the page was read>`.

### Lists from reports at the SEC

For an operator with `fleet_access` `sec` (EchoStar) the weekly workflow writes the list itself:
[Reports at the SEC](../maintainers/operators-fleet-pages.md#reports-at-the-sec). Three things differ:

- `fetched` is the filing date;
- the list is outdated after 120 days;
- `source` on the second line names the report. This is the only address a fleet list may hold:

```json
{"url": "https://www.sec.gov/Archives/edgar/data/1415404/000110465926121675/sats-20260930x10q.htm", "form": "10-Q",
 "period": "2026-09-30", "accession": "0001104659-26-121675"}
```
