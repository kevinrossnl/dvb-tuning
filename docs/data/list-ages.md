# How old the lists are

When did the content of a list last change at its source? The column "Last changed" answers that, on the page of every country and
position in [`reports/`](https://github.com/kevinrossnl/dvb-tuning/tree/results/reports). `reports/cables.md`, `terrestrial.md` and
`atsc.md` count the lists per year.

It is never the day we read the source. For cable, terrestrial and ATSC another name, order or layout is no change either.

## What the column says

| Text | Meaning |
|---|---|
| `2023-05-11 (dtv-scan-tables)` | the lines of that source are the same since that day. The newest source is first |
| `2019-04 (at-magenta)` | the document of the source only names a month |
| `2016-10-31 or earlier (dtv-scan-tables)` | the history of the source starts there, or can not be read before it |
| `not known` | no source with a date |
| `worked out` | a list of every channel, made by this project |
| `received 2026-12-24` | satellite only: the newest receiver scan of the position. It is a measurement, not a change |
| **old** | every source we name is more than three years without a change |

A source without a date is not named in the column. The page of the country or `provenance/` shows it with its lines.

**Cable, terrestrial and ATSC: nothing about receiver scans.** The column and the mark leave them out, also when they confirm an old
list. Otherwise it would show where somebody measures. So "old" does not mean that nobody received the list.

## Where the dates come from

| Source | Date |
|---|---|
| dtv-scan-tables | the first version in their git history with the same lines |
| official sources | the date in the document. A document with a new date and the same lines for a region keeps the old day for that region |
| LyngSat | the date LyngSat itself gives per transponder; the newest one of the position |

**Satellite: it can be a channel.** LyngSat also gives a new date when only a channel on the transponder changed, such as its
name or encryption. So a recent date does not mean that a frequency changed. When a transponder has several dates, the newest
counts. When a line of the position has no date, the position has none. The other satellite sources give no date here.

These dates are only shown. They have no weight, so they change nothing in `satellites.xml`.

Many official sources have no date, or make a new file every day. For those it is not known.

The workflow `cables-terrestrial-sources` looks up the dates of dtv-scan-tables, at most once a week (`scripts/results/list_dates.py`),
and keeps them on the branch `cache`. When that fails, the dates of before stay. A list that changed since then is "not known" until the
next time.

For programs the dates of cable, terrestrial and ATSC lists are in [`provenance/`](metadata.md#provenance), as `changed`.

## Help with an old list

An old list can still be right. You can help in two ways:

- **You receive it:** [send a scan](../users/contribute-scans.md). Read there first what becomes public.
- **You know the frequencies**, for example from your provider: [report it](https://github.com/kevinrossnl/dvb-tuning/issues/new/choose)
  with a link to the source.
