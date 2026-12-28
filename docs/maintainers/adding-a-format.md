# Adding an output format

A new format is one module and one entry in the format register, [`dvbgen/formats/registry.py`](../../dvbgen/formats/registry.py). The register has
every format of the results branch that is made from the lists (`formats/<format>/`).

These read the register, so a new format needs no line in any of them:

- the layout of the branch (`dvbgen/layout.py`);
- the published-files check (`dvbgen/published.py`);
- the export command (`scripts/results/export_format.py`) and `scripts/results/compare.sh`;
- the results workflow.

## What a new format needs

1. **A module** `dvbgen/formats/<format>.py`: [what is in it](#the-module).
2. **One entry in the register**, `FORMATS` in `registry.py`: [its fields](#the-entry-in-the-register).
3. **Tests**:
   - golden files in `tests/data/<format>/`: input lists and `expected/`;
   - a test file `tests/formats/test_<format>.py`. It tests the writer against the golden files and against an independent reading of the format,
     and it tests the check of the folder.

   `tests/formats/test_registry.py` runs every entry through the licence filter and the layout by itself.
4. **Docs**:
   - a page `docs/data/formats/<format>.md`, named in `docs/data/formats/README.md`;
   - a row in the test matrix: `testing-matrix.json`, then `python3 scripts/docs/testing_matrix.py`;
   - a line where the formats are listed for users: `README.md`, `docs/data/results-layout.md`, `docs/data/licences.md` and the others of `DOCS` in
     `tests/formats/test_registry.py`. That test fails when a page does not name a format.

   The site and the attribution texts read the register.
5. **Its size**: a line in `results.folders` of `scripts/checks/perf-budgets.json` with the files and bytes of the folder
   ([performance.md](performance.md#size-of-the-results-branch)). A test fails without it.

### The module

| Part | What |
|---|---|
| a writer, for example `export(lists)` | turns the lists into files: `{relative path: text}`, or bytes for a binary file |
| `README` | the `README.md` of its folder: what the files are, which program reads them, what is left out and why, the licence |
| `validate_folder(directory) -> (files checked, problems)` | checks the folder as published, as the program of the format reads it |
| `ARCHIVE` and `archive(directory)` | the archive of the folder. It is reproducible: name order, and no dates, owners or modes of the machine (see `dvbv5.archive`) |

- **`lists`** has the finished lists per delivery type: `{"satellite": [model.Satellite], "cable": [model.Network], ...}`. It has only the types the run
  made and the entry names, and never the provenance.
- **`evidence=True`** in the register also gives the writer, per transponder, how well it is known (`dvbgen/formats/evidence.py`). That is for a format
  with room for only a few.
- **Problems** of `validate_folder` are paths relative to the folder. `README.md`, `SHA256SUMS` and the archive belong in the folder. Any other stray
  file is a problem.

### The entry in the register

| Field | What |
|---|---|
| `name` | the folder: lower case, letters and digits |
| `title` | as in "no `<title>` files" |
| `readme` | its entry in `formats/README.md` |
| `deliveries` | the delivery types it takes |
| `module`, `archive` | the module, and the archive of the folder (its `ARCHIVE`) |
| `make` | calls the writer and returns `(files, notes)` |
| `summary` | its line in the run report |
| `report` | the text of the link to its folder in the report |
| `use` | the programs that read it, for the download list of the site |

Only when needed:

| Field | What |
|---|---|
| `folders` | the text per delivery type for `{folders}` in `report`: the folders this run wrote |
| `always` | folders written also when they stay empty |
| `archive_only` | for a format of a program on a PC: only the archive and its README are published |
| `statuses` | lines of the feeds other than the normal ones (`dvbgen/status.py`). No format uses it yet, so `export()` does not pass such lines on: the first one adds that |

## An experimental format

Set `experimental=True` for a format that is not proven yet. It can then never stop a run: `make_files()` in the register catches every error of the writer
and every problem of its check. The folder then has only its README and the archive with it, and `reports/run.md` says why. A file that is damaged
after that check still stops the publication.

- Say "experimental" in `readme`, `report` and `use`.
- Start the README with what can go wrong.
- Its folder is `INFO` in `PUBLISHED` of `dvbgen/layout.py`: it may change or go.

## The licence filter

Some satellite transponders come only from channel lists with a licence that does not allow free reuse (HansSettings). They never go into a format.
`registry.export()` removes them (`dvbgen/formats/licence.py`) before it calls the writer, and counts them for the summary.

A writer gets no provenance and can not leave the filter out. `test_registry.py` checks this for every entry: a run in which every transponder is
restricted gives the same files as a run without satellites.

## Keeping the output equal

A refactoring of the register or of a format must not change a published byte:

1. Take one set of lists, for example those of the last results run.
2. Run the export of the formats on it before and after the change, with `export_format.py <format>` and `scripts/results/layout.py`.
3. Compare the folders and the `SHA256SUMS`.

The golden files of the formats catch most of it in the tests.

## What the register does not cover

- **The lists themselves**: `formats/enigma2/`, the first entry, written by the generator.
- **The services**: `services/`, `dvbgen/services.py`.
- **The delivery types** (satellite, cable, terrestrial). A new delivery type is not a format: see [adding-a-kind.md](adding-a-kind.md).
