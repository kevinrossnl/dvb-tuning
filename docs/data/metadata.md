# Metadata and provenance

The JSON files next to the lists: `metadata/` and `provenance/` on the `results` branch. Which of them a program can rely on:
[What is fixed](what-is-fixed.md).

| File | What | Schema |
|---|---|---|
| `metadata/run.json` | [What the run was made from](#runjson) | [run](../../schemas/run.schema.json) |
| `metadata/<kind>-changes.json`, `-changes-full.json` | [What changed](changes.md) in the last change of the list | [changes](../../schemas/changes.schema.json) |
| `metadata/<kind>-regions.json`, `-region-map.json` | [The regions and the old names](#regions-and-old-names) of cable and terrestrial | [region-list](../../schemas/region-list.schema.json), [region-map](../../schemas/region-map.schema.json) |
| `provenance/<kind>/<code>.json` | [Which source gave which value](#provenance) | [provenance](../../schemas/provenance.schema.json) |
| `metadata/left-out.json` | [Lines of the feeds that are not for the lists](#left-outjson) | |
| `metadata/not-listed.json` | [Every line that is not in a list, with the reason](#not-listedjson) | |
| `metadata/satellites-positions.json` | [The position check](../how-it-works/position-check.md) | |
| `metadata/satellites-reception.json` | [Reception per transponder, country and dish size](../how-it-works/signal-values.md) | |
| `metadata/terrestrial-official.json` | [The comparison with official transmitter lists](../sources/cables-terrestrial-official.md#terrestrial-officialjson) | |
| `metadata/sources-quality.json` | [Numbers per source](source-quality.md) | |
| `metadata/completeness.json` | [How complete the lists are](completeness.md) | |

Files without `generated` are of the same run as `run.json`, which has the time. They have none of their own, so they only change when their
content does.

`<kind>` is `satellites`, `cables`, `terrestrial` or `atsc`. `<code>` is a country (`nl`, or `xx` for lists without a country) or an
orbital position (`19.2e`).

## run.json

It says what a run was made from:

- `generated`: the time of the run. The lists, the reports and `provenance/` have the same time and commit in their head.
- `commit`: the commit of `main` with the data. `code`: the commit of the generator, nearly always the same one. It is an earlier one while
  the lists of newer code [wait for an approval](../how-it-works/results-and-branches.md#new-code-and-results-dev).
- `run`: the number of the workflow run, for `https://github.com/<owner>/<repo>/actions/runs/<run>`.
- `lists`: per list the number of entries and lines, and the checksum.
- `sources`: per source the day it was read, and its checksum or commit. `"state": "not delivered"` means that this run did not have it.

So a line that looks wrong leads to the code and the input it came from: open the repository at `commit`. A feed in
`inputs/feeds/` there is the one that was read: it has the same checksum. The feeds the workflow reads itself are only on the `cache` branch, in
their newest version. The [`history`](results-layout.md#the-history-branch) branch
has this file of every run.

## Provenance

Every country and every position has its own file, with one entry per line of the list. The C, Ku and Ka band of a position are together in
one file.

```json
{"line": "12399 H 30000 DVB-S2 8PSK 3/4", "frequency": 12399000, "symbol_rate": 30000000,
 "sources": ["kingofsat", "lyngsat", "settings-openpli-community"],
 "disputed": {"fec_inner": [
  {"value": "3/4", "weight": 2.5, "sources": ["kingofsat", "settings-openpli-community"]},
  {"value": "2/3", "weight": 1.5, "sources": ["lyngsat"]}]}}
```

- **Find a line** by its position or key, and the text in `line`. When two lines have the same text, the second has `"n": 2`.
- **`disputed`** has every value the sources gave for a field, with its weight. The first one is in the list. Sources that copy each other
  count once. Weight 0 means: the source it shares a vote with gave another value, or it only confirms.
- **`fields`** is only there when not every source of the line gave the value.
- **`changed`** is next to the `name` of a cable, terrestrial or ATSC list: per source the day its content [last changed](list-ages.md). A source that is
  not in it has no known day.
- **`kept_days`**: no source lists the line any more. It [leaves in a few days](../how-it-works/retention.md).
- **`sites`** is in a list of a country or area: the transmitter sites the line comes from. `site_names` has their names, and
  `sites_disputed` what the sources disagree on at one site.

For people the same is on the page of the country or position in `reports/`.

## Regions and old names

- **`cables-regions.json` and `terrestrial-regions.json`** have every provider or region, in the order of the list. `id` stays when the name
  changes. `sites` has the regions in a list of a country or area. `"kept": true` means that the region is leaving, and `goes_to` where to.
- **`cables-region-map.json` and `terrestrial-region-map.json`** have the old names per country. `likely` is the ID a name should become.
  `kind` says what happened: `1:1` the same, `n:1` merged, `1:n` split, `dropped` gone (to the list of the country).

People read the old names easier on these pages: [terrestrial](../../curated/terrestrial/region-map.md),
[cable](../../curated/cables/region-map.md). ATSC lists have no ID.

## left-out.json

What the feeds hold and the lists do not: test signals, analogue television, transmitters that are off or still to come, and values that can not
be right. Every line has its `source`, `status` and `note`. The meaning of a status is in the file, and in [the
feeds](../sources/satellites.md).

These lines are also on the page of their country or position in `reports/`, under "Not in the list", with the status as the reason. A line that lost the vote is
in [`not-listed.json`](#not-listedjson).

## not-listed.json

Every row of "Not in the list" of the pages in `reports/`, for programs and for [the search](data-set.md): `kind` (the list), `code` (the
country or position), `name`, `line`, `why` and `sources`. The texts are those of the pages.
