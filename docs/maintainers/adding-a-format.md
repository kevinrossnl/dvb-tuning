# Adding an output format

Every format of the results branch that is made from the lists (`formats/<format>/`) is one entry of the format
register, [`dvbgen/formats/registry.py`](../../dvbgen/formats/registry.py). The layout of the branch
(`dvbgen/layout.py`), the published-files check (`dvbgen/published.py`), the export command
(`scripts/results/export_format.py`), `scripts/results/compare.sh` and the results workflow read the register, so a new
format needs no line in any of them.

## What a new format needs

1. **A module** `dvbgen/formats/<format>.py` with:
   - a writer that turns the lists into files (`evidence=True` in the register also gives it, per transponder, how well it is known:
     `dvbgen/formats/evidence.py`, for a format with room for only a few): `{relative path: text}`, or bytes for a binary file (for example `export(lists)`); `lists`
     has the finished lists per delivery type (`{"satellite": [model.Satellite], "cable": [model.Network], ...}`, only
     the types the run made and the entry names), never the provenance;
   - `README`: the `README.md` of its folder (what the files are, which program reads them, what is left out and why,
     the licence);
   - `validate_folder(directory) -> (files checked, problems)`: the check of the folder as published, as the program
     of the format reads it (problems as paths relative to the folder; `README.md`, `SHA256SUMS` and the archive
     belong in the folder, any other stray file is a problem);
   - `ARCHIVE` and `archive(directory)`: the archive of the folder, reproducible (name order, no dates, owners or modes
     of the machine; see `dvbv5.archive`).
2. **One entry in the register** (`FORMATS` in `registry.py`): `name` (the folder, lower case, letters and digits),
   `title` (as in "no <title> files"), `readme` (its entry in `formats/README.md`), `deliveries` (the delivery types it
   takes), `module`, `archive`, `make` (calls the writer and returns `(files, notes)`), `summary` (its line in the run
   report), `report` (the text of the link to its folder in the report) and, if needed, `folders`, `always`,
   `statuses` (lines of the feeds other than the normal ones, `dvbgen/status.py`; no format uses it yet, so `export()` does
   not pass such lines on: the first one adds that); `archive_only` for a
   format of a program on a PC: only the archive and its README are published; `use`: the programs that read it, for the
   download list of the site.
3. **Tests**: golden files in `tests/data/<format>/` (input lists and `expected/`), a test file
   `tests/formats/test_<format>.py` that checks the writer against the golden files and against an independent reading
   of the format, and the check of the folder. `tests/formats/test_registry.py` runs every entry through the licence
   filter and the layout by itself.
4. **Docs**: a page `docs/data/formats/<format>.md` (named in `docs/data/formats/README.md`), a row in the test matrix
   (`testing-matrix.json`, then `python3 scripts/docs/testing_matrix.py`) and, where the formats are listed for users, a
   line there (`README.md`, `docs/data/results-layout.md`, `docs/data/licences.md` and the others of `DOCS` in
   `tests/formats/test_registry.py`, which fails when a page does not name a format). The site and the attribution
   texts read the register.
5. **Its size**: a line in `results.folders` of `scripts/checks/perf-budgets.json` with the files and bytes of the folder
   ([performance.md](performance.md#size-of-the-results-branch)); a test fails without it.

## An experimental format

Set `experimental=True` for a format that is not proven yet. It can then never stop a run: `make_files()` in the register catches
every error of the writer and every problem of its check. The folder then has only its README and the archive with it, and
`reports/run.md` says why. Say "experimental" in `readme`, `report` and `use`, and start the README with what can go wrong. A file that
is damaged after that check still stops the publication.

Its folder is `INFO` in `PUBLISHED` of `dvbgen/layout.py`: it may change or go.

## The licence filter

A satellite transponder whose sources are all channel lists with a licence that does not allow free reuse
(HansSettings) never goes into a format: `registry.export()` removes them (`dvbgen/formats/licence.py`) before it calls
the writer, and counts them for the summary. A writer gets no provenance and can not leave the filter out;
`test_registry.py` checks for every entry that a run in which every transponder is restricted gives the same files as a
run without satellites.

## Keeping the output equal

A refactoring of the register or of a format must not change a published byte. Run the export of the formats on the
same lists before and after the change (for example the lists of the last results run, through `export_format.py
<format>` and `scripts/results/layout.py`), compare the folders and the `SHA256SUMS`; the golden files of the formats
catch most of it in the tests.

## What the register does not cover

The lists themselves (`formats/enigma2/`, the first entry, written by the generator), the services (`services/`,
`dvbgen/services.py`) and the delivery types (satellite, cable, terrestrial): a new delivery type is not a format, see
[adding-a-kind.md](adding-a-kind.md).
