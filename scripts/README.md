# Scripts

One line per script: what it does and, between brackets, who runs it. There is a folder per part. `tests/results/test_readmes.py`
keeps this list complete.

## Satellites (`satellites/`)

- `satellites/check_operators.py`: fetches the fleet pages of `curated/satellites/operators.json` and compares the satellite names on them, information only (satellites-operators workflow).
- `satellites/check_output.py`: checks satellites.xml before it is published: no satellite without transponders, two names on one position (results workflow, `compare.sh`).
- `satellites/fetch_script_pages.py`: reads the fleet pages that are built by scripts with a headless browser (satellites-operators workflow).
- `satellites/fetch_settings.py`: fetches the lamedb of the channel lists used as open lists (`open_sources_cached.py`, `compare.sh`).
- `satellites/keep_missing.py`: keeps a transponder that left satellites.xml until it has been missing long enough, with `state/satellites-retention.json` (`compare.sh`).
- `satellites/operators_md.py`: writes `curated/satellites/operators.md` from `curated/satellites/operators.json` (satellites-operators workflow; by hand after an edit).
- `satellites/operators_update.py`: the weekly proposals for `curated/satellites/operators.json` from the CelesTrak data (satellites-operators workflow).
- `satellites/position_issues.py`: opens an issue for a position that lost its active object (results workflow).
- `satellites/positions_sources_cached.py`: the ITU and CelesTrak data of the [position check](../docs/how-it-works/position-check.md#downloads-and-cache), at most once per 30 days and 24 hours (results and satellites-operators workflows).
- `satellites/sec_fleets.py`: fleet lists from the reports at the SEC into `inputs/fleets/` (satellites-operators workflow).

## Cable and terrestrial (`cables-terrestrial/`)

- `cables-terrestrial/check_official.py`: compares terrestrial.xml with official transmitter lists, information only (results workflow).
- `cables-terrestrial/check_output.py`: checks cables.xml and terrestrial.xml before they are published: no line outside the [broadcasting bands](../docs/how-it-works/checks.md#output-check) (results workflow, `compare.sh`).
- `cables-terrestrial/operators.py`: checks `curated/cables/operators.json` and `curated/terrestrial/operators.json` (by hand, the tests); `--coverage` writes the section "not in the list of operators" of `reports/cables.md` and `reports/terrestrial.md` (`compare.sh`).
- `cables-terrestrial/sources.py`: the [feeds of official sources](../docs/sources/cables-terrestrial-official.md): download, guard, unpack, compare and guard baseline (cables-terrestrial-sources and results workflows).

## The results run (`results/`)

- `results/check_published.py`: the [check of the complete results folder](../docs/how-it-works/checks.md#published-files) before it is published, also for missing files; an error stops the publication (results workflow).
- `results/compare.sh`: combines all sources and writes the results (results workflow, `checks/receiver_generate.sh`; by hand).
- `results/export_format.py`: writes the lists in every other format of `dvbgen/formats/registry.py` (`compare.sh`). `--check FORMAT DIR` and `--check-all FORMATS_DIR` only check them (results workflow).
- `results/fetch_open_sources.sh`: downloads the open lists into `open/` (`open_sources_cached.py`; by hand).
- `results/layout.py`: puts the flat output of `compare.sh` in the [folders of the results branch](../docs/how-it-works/results-and-branches.md#the-results-branch) and writes the lists and the provenance per country and position (results workflow).
- `results/parts.py`: the [lists per country and per position](../docs/how-it-works/lists-per-country.md): `write` and `check` them; `previous` rebuilds the previous full list from its parts.
- `results/monitor.py`: watches the load of the project and opens an issue past a threshold (results workflow).
- `results/open_sources_cached.py`: the open lists and channel lists, each asked at most once per 24 hours; after a failed download the older copy stays in use (results workflow).
- `results/region_ids.py`: the [stable IDs](../docs/how-it-works/cables-terrestrial-regions.md#region-ids) of regions and providers. `record` adds new ones, `former` adds former names (by hand), `map` writes the table of old and new names (`compare.sh`).
- `results/citable.py`: the data set others can cite, one archive from a copy of the results branch (`dvbgen/citable.py`; by hand, publishes nothing).
- `results/search_data.py`: the searchable data set and the static JSON files by hand; `library` fetches the pinned sql.js of the search page (site workflow).
- `results/list_dates.py`: looks up since when the open lists have [their content](../docs/data/list-ages.md#where-the-dates-come-from) (workflow cables-terrestrial-sources, once a week).
- `results/completeness.py`: the page [how complete the lists are](../docs/data/completeness.md) (`compare.sh`; information only).
- `results/source_quality.py`: the [quality report per source](../docs/data/source-quality.md) (results workflow; information only).
- `results/approval.py`: whether the lists of new code [wait for an approval](../docs/how-it-works/results-and-branches.md#new-code-and-results-dev), and the text of the issue (results workflow).
- `results/published_code.sh`: makes the lists a second time, with the code published last and the data of now (results workflow).
- `results/finish.sh`: the checks and the layout for those lists (results workflow).
- `results/restore_lists.py`: starts a run from lists of the `history` branch instead of the published ones (results workflow, input `restore`).
- `results/update_changelog.py`: adds the changes of one run to `changelog/` (a file per month) and `CHANGELOG.md` of the `history` branch (results workflow).
- `results/version.py`: `SHA256SUMS` of the results (results workflow).
- `results/weekly_release.py`: the [weekly release](../docs/maintainers/releases.md#weekly-releases-of-the-lists) `lists-<date>` (results workflow; off until the first public release).

## Checks (results, receiver pull requests, workflows) (`checks/`)

- `checks/coverage_summary.py`: the code coverage of the tests for the summary of `tests.yml`. `--baseline` compares with main, `--save-total` saves the total.
- `checks/coverage_baseline.py`: fetches the coverage of the newest passed run of main, to compare with (`tests.yml`).
- `checks/parts_complete.py`: whether the parts of the tests together ran every test once (`tests.yml`, job `unit`).
- `checks/denylist.py`: accounts and receivers that may no longer contribute, `inputs/denylist.json` (`compare.sh`).
- `checks/enigma2_parse.py`: reads a satellites.xml, cables.xml or terrestrial.xml the way enigma2 does and checks it is what the generator meant (results workflow, `checks/receiver_generate.sh`).
- `checks/perf_budget.py`: the [performance budgets](../docs/maintainers/performance.md) of the check on a receiver, and the size of the results branch (tests, `results/monitor.py`).
- `checks/previous.py`: compares the new lists with the [previous version](../docs/how-it-works/checks.md#comparison-with-the-previous-version) and checks them as a receiver does (results workflow, `checks/receiver_generate.sh`).
- `checks/privacy.py`: looks for [personal details](../docs/maintainers/privacy.md) in the repository (`tests.yml`).
- `checks/push_touches_code.py`: whether the code differs from the code of the last publication, so publishing waits for the fast tests (results workflow). The commit is in `metadata/run.json`.
- `checks/receiver_generate.sh`: runs the generator with the receiver scan of a pull request before it is merged (receiver-uploads workflow).
- `checks/receiver_pr.py`: checks a pull request that adds or updates a receiver scan (receiver-uploads workflow; the plugin reads its limits).
- `checks/services.py`: checks the services output (`services/<satellites|cables|terrestrial>/<group>/`) before it is published (results workflow).

## Releases of the plugin (`release/`)

- `release/i18n_extract.py`: finds the translatable texts of the plugin and updates the translation files (by hand, `clients/enigma2/po_tools.py`).
- `release/opkg_index.py`: the opkg feed index of the plugin packages (release workflow).
- `release/release_notes.py`: the release notes of one plugin version from `docs/plugin/releases.md` (release workflow).

## Shared by the workflows (branches, cache, commit subjects) (`common/`)

- `common/commit_subject.py`: the [fixed subjects](../docs/maintainers/commit-subjects.md) of the commits that bots and tools make (workflows).
- `common/fetch_branch.sh`: fetches the newest commit of a branch, telling a missing branch from one that cannot be read (workflows).
- `common/fetch_cache.sh`: copies the derived data of the `cache` branch (position reference, feeds, operators state; workflows).
- `common/git_read_auth.sh`: gives git read access to the branches of this repository for one step (workflows).
- `common/publish_branch.sh`: publishes files on `results` or `cache` (`latest`: only the newest files) or `history` (`history`: a normal commit) (workflows, `save_cache.sh`).
- `common/save_cache.sh`: saves derived data on the `cache` branch (workflows; never a downloaded file).

## Documentation (`docs/`)

- `docs/testing_matrix.py`: writes the tables in `docs/maintainers/testing.md` from `docs/maintainers/testing-matrix.json` (by hand after a test; the tests run `--check`). With `--reports`, in the results workflow: the full tables in `reports/` of the branch `results`.
- `docs/curated_md.py`: writes the readable pages of the data in `curated/` (channel plans, old and new names, band limits, operators); `--check` names the ones that are not up to date (by hand after an edit; the tests; docs/maintainers/readable-data.md).
- `docs/channel_plans_md.py`: the pages of the channel plans, for `curated_md.py`.
- `docs/map_shapes.py`: the outlines of the areas for the [maps of the website](../docs/maintainers/website.md#the-maps), from Natural Earth (by hand, for a new country or edition).
- `docs/markdown_text.py`: escaping, links and tables, for `curated_md.py` and `channel_plans_md.py`.
