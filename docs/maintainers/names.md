# Names

How files, folders and workflows are named. `tests/workflows/test_names.py` checks the names of scripts and workflows.

## Scripts

- Scripts in `scripts/` are snake_case.
- A script for one delivery system only starts with it: `satellites_`, `cables_`, `terrestrial_`, `atsc_`. A general one has no prefix.

## Workflows

The name is `[<types>-]<subject>`, in lower case with hyphens. The file name is its `name:` (`receiver-uploads.yml`, `name: receiver-uploads`).

- **The subject** is a noun for what the workflow keeps or delivers, not the verb or the mechanism.
- **The types** come first when the workflow is for one or two delivery systems only: `satellites-operators`, `cables-terrestrial-sources`.
- **A general workflow** is one word: `tests`, `results`, `site`, `release`.
- **A one-off probe** is `probe-<subject>`, only on a throw-away branch. Delete its runs afterwards, so that it does not stay in the list of
  workflows.

## Files and folders

- **Plural per delivery system**, like the XML files of enigma2: `curated/cables/`, `sources/satellites/`, `services/terrestrial/`,
  `cables-changes.json`. Values in the files stay singular: `"delivery": "cable"`, `opt_in: ["cable"]`, `share_cable`.
- **A file of one kind** starts with the kind: `satellites-changes.json`, `cables-regions.json`, `terrestrial-official.json`.
- **A file per country or position** on the results branch is `<folder>/<kind>/<code>`: `reports/cables/nl.md`, `provenance/satellites/19.2e.json`.
  The code is in lower case: ISO 3166-1 alpha-2, `xx` for no country, or the real orbital position. Only `formats/enigma2/satellites/` has a
  file per position of enigma2, so C band is one step further (`38.3e.xml`).
- **A README.md**, a short one, is in every folder a person or a program looks at. On the results branch they are generated
  (`dvbgen/readmes.py`). On main they are kept by hand: `tests/results/test_readmes.py` checks that they are there, and that `scripts/README.md` has one
  line per script.

## Names that stay

- A published file has a status in `PUBLISHED` of `dvbgen/layout.py`. The name of a fixed one never changes:
  [What is fixed](../data/what-is-fixed.md).
- A path that is not fixed can be renamed. It then keeps no copy under the old name, and nothing falls back on one.

## In a report

- A region is `Hannington (GB-hannington)`: the name in the list and its key.
- A position is `0.8W Ku (-8)`, with the number of enigma2.

The code: `network_name` and `position_name` in `dvbgen/report_pages.py`.

## The generator and its formats

The generator package is `dvbgen` (`python3 -m dvbgen`). A format that also goes round on its own has the name of its schema:
`dvb-tuning-satellite-feed`, `dvb-tuning-network-feed`, `dvb-tuning-fleet-list`, `dvb-tuning-services`.
