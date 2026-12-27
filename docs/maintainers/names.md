# Names

- Scripts in `scripts/` are snake_case; a script for one delivery system only starts with it (`satellites_`,
  `cables_`, `terrestrial_`, `atsc_`), a general one has no prefix. A workflow for one delivery system only carries it too
  (`satellites-operators.yml`).
- Workflows: `[<types>-]<subject>`, nouns for what the workflow keeps or delivers
  (not the verb or the mechanism), lower case with hyphens; the file name is its `name:` (`receiver-uploads.yml`,
  `name: receiver-uploads`). The types come first when the workflow is for one or two delivery systems only
  (`satellites-operators`, `cables-terrestrial-sources`); a general workflow is one word (`tests`, `results`, `site`,
  `release`). A one-off probe is `probe-<subject>`, only on a throw-away branch, and its runs are deleted afterwards so
  it does not stay in the list of workflows. `tests/workflows/test_names.py` checks the names and the file names.
- File and folder names are plural per delivery system, like enigma2's XML files: `curated/cables/`,
  `sources/satellites/`, `services/terrestrial/`, `cables-changes.json`. Values in the
  files stay singular (`"delivery": "cable"`, `opt_in: ["cable"]`, `share_cable`).
- On the results branch a file per country or position is `<folder>/<kind>/<code>`: `reports/cables/nl.md`,
  `provenance/satellites/19.2e.json`. The code is in lower case: ISO 3166-1 alpha-2, `xx` for no country, or the real orbital position.
  Only `formats/enigma2/satellites/` has a file per position of enigma2, so C band is one step further (`38.3e.xml`).
- Another file of one kind starts with it: `satellites-changes.json`, `cables-regions.json`, `terrestrial-official.json`.
- A published file has a status in `PUBLISHED` of `dvbgen/layout.py`. The name of a fixed one never changes: [What is
  fixed](../data/what-is-fixed.md).
- In a report a region is `Hannington (GB-hannington)`, the name in the list and its key. A position is `0.8W Ku (-8)`, with the number of
  enigma2 (`network_name` and `position_name` in `dvbgen/report_pages.py`).
- Every folder a person or a program looks at has a short README.md; on the results branch they are generated
  (`dvbgen/readmes.py`), on main they are kept by hand (`tests/results/test_readmes.py` checks they are there and that
  `scripts/README.md` has one line per script).
- A path that is not fixed can be renamed. It then keeps no copy under the old name, and nothing falls back on one.
- The generator package is `dvbgen` (`python3 -m dvbgen`). A format that also goes round on its own has the name of its
  schema: `dvb-tuning-satellite-feed`, `dvb-tuning-network-feed`, `dvb-tuning-fleet-list`, `dvb-tuning-services`.
