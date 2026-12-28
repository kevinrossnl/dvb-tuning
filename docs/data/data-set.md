# The searchable data set

`search/` of the website searches every published line in the browser of the visitor, for example "all transponders on
19.2E with 8PSK 2/3" or "all regions with channel 36". There is no server behind it: the page fetches one SQLite file,
`search/dvb-tuning.sqlite`, and runs the query itself. The same file can be downloaded and used with any SQLite program.

## Find a line

The first ready-made search answers the usual question: is this line in the list, who has it, and if not, why? Fill in a position
(`19.2E`), a country code, a provider, a region or a town, and a frequency. The answer has:

- the lines in the list within 2 MHz, their sources, how many of those are independent, and what the sources disagree on;
- the lines a source has and the list has not, with the reason;
- the changes of before, the newest first.

The address of the page then has the search in it, so you can send somebody the answer:
`search/index.html#line?place=0.8W&mhz=12399`. The frequencies on the pages of the satellites link to it.

The same on the command line, with a copy of the `results` branch:

```sh
python3 -m dvbgen explain --results results 0.8W 12399 H
python3 -m dvbgen explain --results results --history . --history-ref origin/history Enschede
```

## What is in it

| Name | One row per |
|---|---|
| view `satellites` | satellite transponder: `position`, `degrees_east`, `name`, `mhz`, `polarization`, `ksym`, `system`, `modulation`, `fec`, `band`, `is_id`, `pls_mode`, `pls_code`, `t2mi_plp_id`, `t2mi_pid` |
| view `cables` | cable line: `country`, `country_name`, `name`, `key`, `mhz`, `ksym`, `system`, `modulation`, `fec` |
| view `terrestrial` | terrestrial line: `country`, `country_name`, `name`, `key`, `mhz`, `channel`, `bandwidth_mhz`, `system`, `modulation`, `fec`, `guard_interval`, `transmission_mode`, `plp_id` |
| view `atsc` | line of atsc.xml: `country`, `country_name`, `name`, `key`, `mhz`, `channel` (television, none for cable), `system`, `modulation` |
| view `lines` | line of any list: `delivery`, `place` (position or country), `name`, `key`, `network`, `mhz`, `line` (its values as text), `sources`, `independent`, `votes` (what the sources disagree on, with the weights), `kept`, `receivers` |
| table `site` | place of a country or area list: `network`, `key`, `name` |
| table `not_listed` | line that a source has and the list has not: `delivery`, `place`, `name`, `mhz`, `line`, `why`, `sources` |
| table `change` | changed line, the newest first and at most 5000 per kind of list: `delivery`, `changed_at`, `place`, `name`, `status`, `mhz`, `line` |
| table `info` | `format`, `generated` (the time of the run), `licence` |

**The first four views also have:**

| Column | What |
|---|---|
| `sources`, `source_count` | the sources of the line, and how many |
| `independent` | how many of them do not rest on each other; all receiver scans are one |
| `disputed` | the fields the sources disagree on |
| `kept` | 1: no source lists it any more |

- **`receivers`** of a satellite line is `seen` or `not seen`, only at a position with a receiver scan. Not seen is no proof that it is off.
- **`channel`** is the UHF channel of the 8 MHz raster (474 MHz is 21), and for ATSC the television channel. VHF and other rasters have none, because
  countries number them differently.
- **`NULL`** is "not known", as a missing field in the [JSON files](tuning-list.md).

The tables behind the views are not a contract. No services, no receiver names.

```sh
sqlite3 dvb-tuning.sqlite "SELECT country, name, mhz FROM terrestrial WHERE channel = 36"
```

## Why SQLite

Compared on 2026-12-22 with the data of that day (23,000 lines). Sizes: as stored / with gzip.

| Choice | Library in the browser | Licence | Data | Notes |
|---|---|---|---|---|
| SQLite with sql.js 1.17.0 | 0.75 MB / about 0.36 MB | MIT | 1.0 MB / 0.23 MB | written with the Python standard library; full SQL |
| SQLite with the official WebAssembly build 3.55.0 | wasm alone 0.91 MB / 0.42 MB | Apache-2.0 | the same | more than is needed here (files kept in the browser) |
| Parquet with hyparquet 1.35.3 | 0.21 MB / 0.05 MB | MIT | not made | reads columns, has no SQL: every query is code; writing needs pyarrow |
| Parquet with DuckDB-Wasm 1.33.1 | wasm alone 36 MB / 8 MB | MIT | not made | full SQL, much larger than the data |

SQLite with sql.js is the lightest that has SQL and needs nothing outside the standard library to write the file.

The page loads the library from the website itself, never from another site. `scripts/results/search_data.py library` takes it from the npm
package. Every build checks its checksums.

**A new version of the library**, in `dvbgen/search_data.py`:

1. Change the URL, the version and the `sha512` in `LIBRARY`. The last one is `dist.integrity` of the package on registry.npmjs.org.
2. Change the SHA-256 of its three files in `LIBRARY_SHA256`.
3. Run the browser test of `tests/results/test_search_data.py`.
