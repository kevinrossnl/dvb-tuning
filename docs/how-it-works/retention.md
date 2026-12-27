# When a transponder leaves

A transponder that its sources no longer support stays in the list until it was missing on **3 different days in a row**. So
one failed download or one incomplete feed removes nothing.

- The number of days is the repository variable `REMOVE_AFTER_DAYS` (default 3; 1 removes at once).
- A day counts once, however many runs it has.
- When the transponder comes back in between, the count starts again.

**Missing** means: the new output has no transponder with the same position, polarization, MIS and PLP within 2 MHz. A
transponder that moved further is a new one. The old one stays until its days are over.

A satellite leaves with its last transponder. It keeps its name until then.

## Where you see it

| File | What it shows |
|---|---|
| the page of the country or position in `reports/` | "Waiting to be removed": every line, its day and why |
| `CHANGES.md` | "Kept for now: ... (day 1 of 3)", and behind every removed line the [reason](../data/changes.md#why-a-line-left) |
| `satellites-changes.json` | `kept` and `remove_after_days` |
| `provenance/<kind>/<code>.json` | a kept transponder has no sources, but `kept_days` |
| `state/satellites-retention.json` | the state: every missing transponder with its values, the days it was missing and the sources that listed it last |

Without a previous output, in a first run, nothing is kept. The code is `dvbgen/retention.py` and
`scripts/satellites/keep_missing.py`.

Cable and terrestrial follow the same rule, with their own state in `state/`. Two exceptions:

- A line outside the broadcasting bands leaves at once.
- A country whose regions follow an official source waits while a run has no feed of that source. Its regions stay as they were
  and no day counts, until the feed is back. The report of terrestrial names these countries. ATSC does the same.
