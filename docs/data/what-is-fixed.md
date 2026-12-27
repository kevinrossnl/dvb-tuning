# What is fixed

A program can rely on the files in the first table: their place, their name and their meaning stay. Everything else on the `results`
branch is public too, but can change without notice. A run that wants to publish a file without a place in these tables stops
(`PUBLISHED` in `dvbgen/layout.py`).

In a path `<kind>` is `satellites`, `cables`, `terrestrial` or `atsc`, `<regions>` is `cables` or `terrestrial`, and `<code>` is a
country (`nl`, or `xx` for no country) or an orbital position (`19.2e`). A path that ends in `/` is everything below it.

## Fixed

| Path | What | Schema |
|---|---|---|
| `SHA256SUMS` | The checksums. What receivers read stands first | |
| `formats/` | The lists, a folder per [format](formats/README.md). `formats/enigma2/index.json` names the [parts](../how-it-works/lists-per-country.md) | [lists-index](../../schemas/lists-index.schema.json) |
| `services/` | The [channels](services.md) per position, provider or region | [services](../../schemas/services.schema.json) |
| `metadata/run.json` | [What the run was made from](metadata.md#runjson) | [run](../../schemas/run.schema.json) |
| `metadata/<kind>-changes.json` | [The last change](changes.md), small, for receivers | [changes](../../schemas/changes.schema.json) |
| `metadata/<kind>-changes-full.json` | The last change with every line and the reasons | [changes](../../schemas/changes.schema.json) |
| `metadata/<regions>-regions.json` | [The regions or providers](metadata.md#regions-and-old-names) with their stable IDs | [region-list](../../schemas/region-list.schema.json) |
| `metadata/<regions>-region-map.json` | Old names and where they went | [region-map](../../schemas/region-map.schema.json) |

On the [`history`](../how-it-works/results-and-branches.md#the-history-branch) branch the same files are fixed: the four lists,
`metadata/run.json` and `metadata/<kind>-changes-full.json` of every run.

## What can change in a fixed file

- **The data.** Lines, names and numbers follow the sources. A file per country, position or region is only there as long as the list has it.
- **New fields.** Ignore a field you do not know.
- **Sentences for people.** `summary`, `lines` and `about` can get other words. Use the other fields in a program.
- **The name and the key of a region.** Its `id` stays. An old name is in the region map.

A field does not go away, and does not get another meaning or unit.

## Public, but it can change

| Path | What |
|---|---|
| `README.md` | The front page |
| `formats/satlink/` | Experimental: the file for the [Satlink ST-6986](formats/satlink.md). It can change or go |
| `formats/satlook/` | Experimental: the lists for the [Satlook Micro](formats/satlook.md). They can change or go |
| `CHANGES.md` | The last change, to read |
| `SOURCES.md` | Every source and its terms |
| `LICENSE` | The licence |
| `formats/README.md` | Which format is for what |
| `services/README.md` | The kinds of services |
| `services/<kind>/README.md` | The groups of one kind |
| `metadata/left-out.json` | What the feeds have and no list takes |
| `metadata/not-listed.json` | Every line that is not in a list, with the reason |
| `metadata/satellites-positions.json` | The [position check](../how-it-works/position-check.md) |
| `metadata/satellites-reception.json` | [Reception](../how-it-works/signal-values.md) per country and dish size |
| `metadata/terrestrial-official.json` | The comparison with official transmitter lists |
| `metadata/sources-quality.json` | [Numbers per source](source-quality.md) |
| `metadata/completeness.json` | [How complete the lists are](completeness.md) |
| `provenance/SHA256SUMS` | The checksums of that folder |
| `provenance/<kind>/<code>.json` | [Which source gave which value](metadata.md#provenance). It has a [schema](../../schemas/provenance.schema.json) |
| `reports/SHA256SUMS` | The checksums of that folder |
| `reports/<name>.md` | The report of a list, the sources or the run |
| `reports/<kind>/<code>.md` | The report of a country or position |
| `sources/` | [What each source says itself](../how-it-works/per-source-files.md) |

## Internal

Only the next run reads these. Do not use them.

| Path | What |
|---|---|
| `state/<kind>-retention.json` | The lines that [wait to be removed](../how-it-works/retention.md) |
| `state/sources-quality.json` | The measurements behind the numbers per source |
| `state/monitor.json` | The [load of the project](../maintainers/monitoring.md) |

## When a fixed file must change after all

Then a new version comes, and the old one is not changed in place:

1. The new file stands next to the old one, under another name. A JSON file also gets a higher `format`.
2. The front page of the `results` branch and the [release notes](../plugin/releases.md) say what is new, and until which day the
   old file stays.
3. After that day the old file goes away. It never gets the new meaning under the old name.

So check `format`, and stop when it is a number you do not know.

## Other addresses with a promise

- The [weekly releases of the lists](../maintainers/releases.md#weekly-releases-of-the-lists): a release is never replaced.

## Checking a file against its schema

A schema describes the files of its own commit. Take it from the commit in `metadata/run.json`, because an older schema refuses a
field that came later.
