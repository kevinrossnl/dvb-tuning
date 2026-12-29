# Results and branches

The `results` workflow combines all sources, checks the output and publishes it on the branch `results`. Receivers download
their lists from there.

| Branch | What is in it | Written by | History |
|---|---|---|---|
| `main` | the code, the receiver scans, the feeds | maintainers, the merge of a scan | full |
| `results` | the newest output | `results` workflow | newest run only |
| `results-dev` | the output of the newest code: the same as `results`, unless it [waits for an approval](#new-code-and-results-dev) | `results` workflow | newest run only |
| `history` | the four lists of every run, what changed and what they were made from | `results` workflow | full |
| `cache` | derived data the next run needs | `results`, `cables-terrestrial-sources`, `satellites-operators` | newest version only |
| `operators-update` | the [weekly operators pull request](../maintainers/operators-pr.md) | `satellites-operators` workflow | rebuilt from `main` every run |

## When it runs

- every day at 01:43 UTC;
- after a push to `main` that changes `dvbgen/`, `scripts/`, `inputs/`, `curated/` or the workflow itself;
- after a merged receiver scan;
- by hand: Actions > results > Run workflow. The option *force* skips the comparison with the previous version. The
  option *approve* publishes the lists of [new code](#new-code-and-results-dev). The
  option *restore* starts from lists of the `history` branch ([runbook](../maintainers/runbook.md#put-a-list-of-before-back)).

**With new code** the run publishes only when the fast tests pass (job `fast-tests`: `python3 -m pytest -q tests -m "not slow"`). New
means: other than the code of the last publication, whatever started the run. `metadata/run.json` has the commit of `main` the results
were made from. Code is everything outside `inputs/` and `curated/`
(`scripts/checks/push_touches_code.py`).

A run by hand on another branch than `main` writes no branch and opens no issue. It ends with its artifacts, so it is a way to try
a change.

A run that does not publish opens an issue with the label `results-failed`. What stops a run:
[Checks before publishing](checks.md). What to do: [Runbook](../maintainers/runbook.md).

**What it downloads:** the open lists, the ITU list and the CelesTrak data. It never asks LyngSat, KingOfSat or an official
terrestrial or cable source.

## The jobs

| Job | Does | Rights |
|---|---|---|
| `compare` | downloads, combines, checks | read only, no stored credentials |
| `fast-tests` | runs the fast tests, divided over three jobs at the same time | read only |
| `save-cache` | writes the new position reference to `cache` | write |
| `publish` | writes `results` and `history`, opens and closes issues | write; reads no data of third parties |
| `publish-dev` | writes `results-dev` and the `results-approval` issue, only when lists wait | write; reads no data of third parties |
| `report-failure` | opens the `results-failed` issue | issues only |

So data of third parties and write rights are never in one job. `tests/workflows/test_workflows.py` checks this.

## New code and results-dev

A test or a limit does not find every mistake. So new code only changes the published lists after a maintainer looked at them.
When `main` has other code than the lists on `results` were made with, the job `compare` makes the lists twice from the same data: with the
new code and with the code published last.

| Result | What happens |
|---|---|
| The four enigma2 lists are the same | The new code counts as approved and publishes |
| A list differs | `results` gets the lists of the code published last, with the new data. `results-dev` gets the new ones, and an issue with the label `results-approval` says how many lines differ |
| The code published last can not read the new `curated/` | It works with its own `curated/` and the new `inputs/`. The issue says so: the changes of `curated/` are then among the differences |
| The code published last can not read the new `inputs/` either | `results` stays as it is, also without the new data. `results-dev` and the issue as above |

A run with only new data (`inputs/`, `curated/`) compares nothing. Two things are not compared: the comments in the lists, and the services and the other formats.
A receiver can test the new lists: set the source of its lists to `results-dev`. How to approve:
[runbook](../maintainers/runbook.md#lists-of-new-code-wait-issue-results-approval). In `metadata/run.json`, `code` is the commit of the generator.

## The results branch

At the top are only `README.md` (the front page: the lists, what needs attention, a link to every country), `LICENSE`, `SOURCES.md`, `CHANGES.md` and `SHA256SUMS`. The folders:

| Folder | What | More |
|---|---|---|
| `formats/enigma2/` | the lists for enigma2, whole and in parts | [enigma2](../data/formats/enigma2.md) |
| `formats/dvbv5/` | dvbv5 initial-tuning files | [dvbv5](../data/formats/dvbv5.md) |
| `formats/neutrino/` | the lists for Neutrino | [Neutrino](../data/formats/neutrino.md) |
| `formats/vdr/` | `channels.conf` files | [VDR](../data/formats/vdr.md) |
| `formats/dvbviewer/` | an archive for DVBViewer and TransEdit | [DVBViewer](../data/formats/dvbviewer.md) |
| `formats/kaffeine/` | an archive for Kaffeine | [Kaffeine](../data/formats/kaffeine.md) |
| `formats/satlink/` | experimental: a file for the satellite meter Satlink ST-6986 | [Satlink](../data/formats/satlink.md) |
| `formats/satlook/` | experimental: lists for the satellite meters Satlook Micro | [Satlook Micro](../data/formats/satlook.md) |
| `metadata/` | JSON files: what the run was made from, the changes, the regions, the checks | [Metadata](../data/metadata.md) |
| `provenance/` | which source gave which value, a file per country and position | [Provenance](../data/metadata.md#provenance) |
| `reports/` | the report: a page per country and position, one per list, `sources.md` and `run.md` | [The parts of a page](../data/results-layout.md#the-parts-of-a-page) |
| `sources/` | [one file per source](per-source-files.md) | |
| `services/` | the services of the receiver scans | [Services](../data/services.md) |
| `state/` | what the next run needs of this one, for nobody else | [When a transponder leaves](retention.md) |

What a user finds where: [Results](../data/results-layout.md). What a program can rely on: [What is fixed](../data/what-is-fixed.md). The code of the layout is `dvbgen/layout.py`.

- **Checksums.** Every folder in `formats/` has its own `SHA256SUMS`; receivers check against that file. `provenance/` and `reports/`
  have one too. The one at the top has all other files, and the checksums of those `SHA256SUMS`. What receivers look up stands first in it,
  because the shell script reads only the first 64 KB.
- **Names.** A file per country or position is `<folder>/<kind>/<code>`: `reports/cables/nl.md`, `provenance/satellites/19.2e.json`. A file of
  one kind starts with the kind, in the plural: `satellites-changes.json`.
- **No table is cut off.** Every line is on the page of its country or position, and the heading has the real number.
- **Replaced as a whole.** A folder loses the files a run no longer writes. Every file has a status (fixed,
  info or internal) in `PUBLISHED` of `dvbgen/layout.py`; a run with a file that is not in it does not publish.

`scripts/results/compare.sh` writes everything in one flat folder. After the checks of the lists, `scripts/results/layout.py`
puts the files in their folders, splits the provenance per country and position, and makes the archives.

The full output of every run is also the artifact `results` of that run, for 30 days. A release per week is prepared and
off: [Weekly releases of the lists](../maintainers/releases.md#weekly-releases-of-the-lists).

## The history branch

One normal commit per run, so git shows what changed between runs:

- `formats/enigma2/`: all four lists of that run;
- `metadata/run.json`: the commit and the sources they were made from;
- `metadata/<kind>-changes-full.json`: every changed line. The [website](../maintainers/website.md) uses it for its feeds and
  charts;
- `CHANGELOG.md`: one line per run that changed something, the last 100;
- `changelog/<year>-<month>.md`: the `CHANGES.md` of every run, per month. Above 400 KB a second part begins (`-2.md`);
- `README.md`: a fixed explanation.

The branch is only an archive. The next run reads the lists of before and their state both from `results`, so they always belong together.
The list of files is `HISTORY_FILES` in `.github/workflows/results.yml`.

## The cache branch

Only derived data, never a downloaded file:

| File | What |
|---|---|
| `positions/positions-reference.json` | the ITU filings and active satellites of the [position check](position-check.md), with the download dates |
| `cables-terrestrial/cables-terrestrial-feeds.zip` | the newest feed of every official source the workflow reads, with an `index.json` |
| `cables-terrestrial/requests.json` | when each of those sources was last asked, so none is asked too often |
| `cables-terrestrial/list-dates.json` | [since when](../data/list-ages.md) the lists of dtv-scan-tables have their content |
| `operators/missing.json` | the satellites missing in the last operators run |
| `operators/sec-fleets.json` | the fleet lists read from the reports at the SEC |

`scripts/common/publish_branch.sh latest` rebuilds `results` and `cache` with one commit per file and force-pushes them. So old
versions do not pile up, and every file keeps the date of its last change.

**Why the feeds are one zip.** The runs always need all feeds together, and one file keeps them together:

- The feeds and their `index.json` are saved in one step, so they always belong to the same run.
- A run that checks a pull request gets them with one request to GitHub.
- A feed that is no longer made is gone from the next zip. Nothing has to remove it from the branch.

GitHub does not show what is in a zip. When the feeds of the official sources vote, you can read the lines of each one in
[`sources/`](per-source-files.md) of the `results` branch.

## Downloaded files

Downloaded files are never published. The workflows keep them in the GitHub Actions cache of this repository, under the keys
`open-sources-` and `positions-sources-`.

- **Who can read it:** every workflow run of this repository, also a run for a pull request from a fork. So the cache is not
  public, but not secret either. A pull request can not change the entries of `main`.
- **When it is gone:** GitHub removes an entry after 7 days without use. The download limits still hold. The dates for ITU and
  CelesTrak are also in the branch `cache`, and the position gate works with the derived lists there.

Anyone can download the artifacts of a run, so they hold only derived data. For debugging, `cables-terrestrial-sources` adds
`fetch-index.json` with the URL, time, size and SHA-256 of every download. `tests/workflows/test_artifacts_derived.py` fails
when an artifact would hold a downloaded file.
