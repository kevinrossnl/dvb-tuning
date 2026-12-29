# Tests

Run them all, from the root of the repository:

```
pip install -r requirements-dev.txt
python3 -m pytest -q tests
```

You need Python 3.9 or newer. What is tested on real receivers, and what is not tested at all:
[Testing](../docs/maintainers/testing.md).

## Running a part

| You want | Command |
|---|---|
| one file | `python3 -m pytest -q tests/generator/test_checks.py` |
| without the slow git tests | `python3 -m pytest -q tests -m "not slow"` |
| in parallel | `python3 -m pytest -q tests -n auto` (or `-n 4`) |
| one part of three, as in GitHub Actions | `python3 -m pytest -q tests --part 1/3` |
| what a test file is for | read the text at its top |

A test that needs a program or package you do not have is skipped: OpenCV, `openssl`, `jq`, shellcheck, BusyBox, Lua or
Playwright. GitHub Actions has no Playwright, so run the settings page in a real browser yourself after a change of it:

```
pip install -r requirements-playwright.txt && playwright install chromium webkit
python3 -m pytest -q tests/clients/enigma2/test_web_page_browser.py
```

**Markers.** `slow`: builds git repositories and takes minutes. `long`: takes far longer than the others, so it starts first in a
parallel run.

## The folders

| Folder | Tests of |
|---|---|
| `generator/` | reading, matching, voting, positions and names (`dvbgen/`) |
| `formats/` | the files for other programs |
| `official/` | the official cable and terrestrial sources; one file per source, `test_<country>_<source>.py` |
| `results/` | the results run: comparing, layout, published files, website |
| `receiver_pr/` | the scans of receivers and the check of their pull requests |
| `clients/` | the plugin, the lite plugin, the scripts and the shared code |
| `workflows/` | the workflows, releases, documentation and the texts in the repository |
| `data/` | input files; `perf-baseline.json` belongs to [Performance](../docs/maintainers/performance.md#regression-between-commits) |

The satellite lists in `data/` are copies of oe-alliance and OpenPLi of 2026-12-11.

[`dvb-testfarm/`](dvb-testfarm/README.md) is a series of its own: the plugin in a real enigma2, the clients in the images of
receivers, and the lists with TVHeadend and VDR. It needs Docker and is not part of CI: `pytest tests` shows its files as skipped.
Start it with `tests/dvb-testfarm/run.sh`.

## Writing a test

- Every feature and every fix has a test. For a fix, first see the test fail.
- Test what the code does, not how its text looks.
- Start a new file with a few lines that say what it tests. There is no other list of the tests.
- **Independent:** use `tmp_path`, no fixed network port, and no change that stays behind (`monkeypatch`). The tests run in parallel, in
  any order.
- **No network:** no test asks a source or a receiver.
- A new source gets a small copy of its file in `data/cables-terrestrial/`. No personal data in any file.

## In GitHub Actions

`tests.yml` runs on every pull request and every push to `main`:

| Job | Does |
|---|---|
| `part` | all tests on Python 3.9, 3.12 and 3.14, per version divided over three or five jobs |
| `unit` | per version: green when every part passed and the parts together ran every test once |
| `py2` | the lite plugin on Python 2.7 |
| `lint` | pyflakes, actionlint and shellcheck |
| `sonar` | [code analysis](../docs/maintainers/code-analysis.md), advice only |

The [results run](../docs/how-it-works/results-and-branches.md#when-it-runs) runs the tests without `slow` when the code differs from that
of the last publication.
The release runs all tests in one job. The number of parallel workers is the repository variable `TEST_WORKERS` (default 6).

**Parts.** The id of a test decides its part (`split_tests.py`), so a new test needs nothing. To change the number of parts, change the
matrix of `part` or `fast-tests`; the required checks are the names of `unit`, and those stay the same.

## Coverage

The Python 3.14 jobs measure which code the tests run. The summary is in the job `unit`, and the full report is the artifact
`coverage-html`. A run with a red test has no report.
Coverage never makes a run red. A drop of more than 0.5 percentage point compared with `main` gives a warning.

`.coveragerc` says what is measured: the generator, the scripts and the Python of the clients. The shell clients are not.

Run it yourself, then open `coverage-html/index.html`:

```
COVERAGE_DIR=$PWD python3 -m pytest -q tests -n auto --cov --cov-config=.coveragerc --cov-report=html
```
