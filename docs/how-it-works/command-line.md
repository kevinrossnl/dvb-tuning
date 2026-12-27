# Command line

Combine two lists into one, with a report:

```
python3 -m dvbgen combine \
	--source first=first.xml:1.5 \
	--source second=second.xml \
	--min-sources 1 --out satellites.xml --report report.md --provenance satellites-provenance.json
```

A source is `--source [TYPE:]NAME=PATH[:WEIGHT]`; the default type is `satxml`. More sources, for example:

```
	--source observations:lyngsat=inputs/feeds/lyngsat.json:1.5 \
	--source lamedb:anna/vuduo4kse=inputs/receivers/anna/vuduo4kse.lamedb5:3
```

A `lamedb` source named `account/receiver` belongs to the [group of receivers](receiver-scans.md#how-scans-count).

| Option | What it does |
|---|---|
| `--min-sources`, `--single-source-weight` | a transponder is in with this many sources (2), or with this weight (3). The results run asks a [weight of 2](voting.md#the-two-rules) |
| `--enough-alone NAME` | a transponder this source lists is in, [also without another source](sources-and-weights.md#lyngsat-is-enough-alone) |
| `--names-from NAME\|file:PATH` | takes the satellite names from a source, or from another satellites.xml; repeat it for fallbacks |
| `--align-to NAME\|file:PATH` | aligns the [positions](voting.md#positions) to a source or another satellites.xml; repeat it for fallbacks |
| `--previous`, `--celestrak`, `--itu`, `--approved` | the data of the [position gate](position-check.md#the-position-gate); without `--celestrak` it is off. Give the previous output as the first `--align-to` too |
| `--reception PATH` | writes the [reception report](signal-values.md) |
| `--services DIR` | writes the [services](../data/services.md) to `DIR/<delivery>/<group>/`; `--previous-services DIR` and `--remove-after-days N` (3) keep a missing one for some days |

All options: `python3 -m dvbgen combine --help`.

## Cable and terrestrial

```
python3 -m dvbgen networks --delivery terrestrial \
	--source dtv-t:dtv-scan-tables=open/dtv-scan-tables \
	--out terrestrial.xml --report report.md --per-source sources/terrestrial \
	[--previous OLD.xml --state terrestrial-retention.json --state-out new-terrestrial-retention.json --remove-after-days 3] \
	[--feeds network-feeds --regions curated/terrestrial/regions.json]
```

Source types `cablesxml` and `terrestrialxml` (enigma2 files), `dtv-c` and `dtv-t` (dtv-scan-tables). Check a file as
the workflow does: `python3 scripts/checks/enigma2_parse.py terrestrial.xml`; compare it with the official lists:
`python3 scripts/cables-terrestrial/check_official.py fetch official/ --feeds inputs/feeds` and
`... check terrestrial.xml official/ --feeds DIR`, with DIR the output of `sources.py unpack`.

The sources and options: [Cable and terrestrial](cables-terrestrial.md). Check the services as the workflow does:
`python3 scripts/checks/services.py DIR`.

## A feed

Write a [feed](../sources/satellites.md) from any source:

```
python3 -m dvbgen feed --source second=second.xml --out second.json [--generated 2026-12-12] [--weight-hint 1]
```

## The whole run

As the workflow does it: `scripts/results/compare.sh OPEN_DIR OUT_DIR` (see the script).
