# Performance: budgets and limits

Receivers are small computers: a slow processor, little memory and a flash that is nearly full. Every receiver checks every list it
downloads. So the project guards four things:

| What | Limit | When it is passed |
|---|---|---|
| [Size of a list](#sizes-of-the-published-lists) | 2 MiB for enigma2, 4 MiB for Neutrino | an error, or a frozen list |
| [Size of the results branch](#size-of-the-results-branch) | 1.5 times the recorded size | an issue |
| [Time and memory of the check](#budgets-of-the-check-on-a-receiver) | a budget per list | a red test |
| [More work than before](#regression-between-commits) | 20 % | a red test |

## Sizes of the published lists

A receiver refuses a list above its limit: 2 MiB for enigma2 and 4 MiB for Neutrino. A receiver that is never updated keeps that limit.
So a larger list would fail there, also after a new client.

The results workflow checks every list before it publishes (`check_list_sizes` in `dvbgen/published.py`):

| Size | What happens |
|---|---|
| above 90 % of the limit (`LIST_BUDGET`) | a warning; the list is published |
| `satellites.xml` above the limit | an error: nothing is published |
| `cables.xml` or `terrestrial.xml` above the limit | the last smaller version stays (**frozen**), and the lists per country stay current ([more](../how-it-works/lists-per-country.md#a-full-list-above-2-mib)) |
| one part above 2 MiB, or all parts together above 4 MiB | an error (`dvbgen/parts.py`) |
| the lists for every country above 90 % of 300 KB | a warning |

`cables.xml` and `terrestrial.xml` are the largest, at about 60 % (December 2026). After a warning, make the list smaller, or raise the limit in the clients long
before it is reached. `tests/clients/common/test_perf_budget.py` checks that `LIST_LIMITS` is the limit of the clients.

## Size of the results branch

Every run compares each folder of the `results` branch with the size recorded in `results` of `scripts/checks/perf-budgets.json`
(`scripts/results/monitor.py`). More than 1.5 times the files or bytes opens the [monitoring](monitoring.md) issue. No run fails.

**Check it by hand:**

```
gh api 'repos/<owner>/<repo>/git/trees/results?recursive=1' > tree.json
python3 scripts/checks/perf_budget.py results tree.json
```

**After a new format, or growth that is meant:** run the last command with `--write` and say why in the commit. A test asks for a
recorded size of every format.

The branch is about 52 MB with 5100 files (December 2026). The limit of 1.5 times leaves room for new countries and sources.

**The largest files that people or programs open** (December 2026):

| File | Size |
|---|---:|
| `README.md`, the front page | 6 KB, at most 60 lines |
| `CHANGES.md` | 47 KB; it names at most 100 entries per list |
| `reports/terrestrial/ru.md`, the largest page | 380 KB |
| `reports/terrestrial/co.md` | 361 KB |
| `reports/atsc/us.md` | 198 KB |
| `reports/terrestrial/es.md` | 168 KB |
| every other page | below 135 KB |
| `metadata/left-out.json` | 1.1 MB |
| `metadata/not-listed.json` | 1.8 MB |
| `provenance/terrestrial/ru.json`, the largest of `provenance/` | 1.3 MB |

A page has no limit of its own. When one comes near 500 KB, it is slow to open: split it, do not cut it off.

**Slow runs.** A run takes about 3.5 to 6.5 minutes. When the median of a day is above 15 minutes, the monitoring issue says so. The
wait for a runner is part of that time.

## Budgets of the check on a receiver

`scripts/checks/perf_budget.py` runs the check of the receivers (`validate_satellites`, `validate_network`) on three fixed lists. It
measures the time (best of 3), the peak memory (`tracemalloc`) and the number of Python instructions. The budgets are in
`scripts/checks/perf-budgets.json`:

| List | Lines | Time budget | Measured on a desktop | Memory budget | Measured |
|---|---:|---:|---:|---:|---:|
| satellites.xml | 3331 | 1 s | 0.02 s | 8 MB | 5.6 MB |
| cables.xml | 10355 | 2 s | 0.04-0.05 s | 14 MB | 8.3-9.1 MB |
| terrestrial.xml | 14402 | 3 s | 0.08-0.12 s | 22 MB | 13.3-14.4 MB |

The first is a copy of oe-alliance's list in `tests/data/`. The script makes the other two, with a fixed seed.

The time budget is wide, because the tests share a busy CI computer. It only catches a large mistake, such as a loop that becomes
quadratic. The memory budget is 1.5 times the peak. Smaller steps are caught by the next measure.

## Regression between commits

The time differs per run, but the number of instructions does not. `tests/data/perf-baseline.json` has the instructions and the peak
memory of every check, per Python version (3.9, 3.10, 3.12 and 3.14). The test fails when one of them rises more than 20 %
(`regression_limit`). A Python version without a baseline is not compared.

| Your change | What to do |
|---|---|
| makes the check cheaper | lower the baseline; the test says so |
| makes it more expensive on purpose | `python3 scripts/checks/perf_budget.py baseline --write` with every Python version of the file, in the same commit, with the reason |

Run the check yourself with `python3 scripts/checks/perf_budget.py check`.

## Measurements on real receivers

An update is also measured on real receivers: the time, peak memory, processor load, the start of enigma2 and the free flash. The values
and the limits per model are on [testing-matrix-performance.md](https://github.com/kevinrossnl/dvb-tuning/blob/results/reports/testing-matrix-performance.md). A value names the model and the image,
never the owner or the place of the box.
