# How complete the lists are

Which part of the lists is confirmed, and by whom? Every results run answers that in
[`reports/completeness.md`](https://github.com/kevinrossnl/dvb-tuning/blob/results/reports/completeness.md) and, for programs, in
`metadata/completeness.json`. `scripts/results/completeness.py` (`dvbgen/completeness.py`) makes both from what the run already has. When
it fails, the run goes on without the page.

**Confirmed is not complete.** An official source can confirm every line of a country while a channel is missing. Nobody can count what
is missing.

## The numbers

| Word on the page | Meaning |
|---|---|
| Official source | the lines that a regulator, network operator or provider lists itself: the sources in "Official sources" of `reports/sources.md` |
| Measured | the lines that a receiver scan has, or a list in the signal itself (`sat-si`, `receiver-si`) |
| Both | an official source and a measurement |
| Only open lists | neither of the two |
| Start values | the official source is only the start frequency for a scan, so the other lines of that provider are not confirmed |

- The lists for any country (`XX`) do not count.
- The lists "all possible channels" and "channels in use" of a country do not count in the lines and regions: they repeat the
  regions or are worked out. An official source of only such a list does count for the number of countries.
- A line that [waits to be removed](../how-it-works/retention.md) has no source now, so it is in none of the parts (`no_source_now`).

## The status of a country

| Status | Meaning |
|---|---|
| complete | every line is confirmed, and the source is one of the [complete lists](../sources/cables-terrestrial-official.md#complete-lists) |
| all lines confirmed | every line is confirmed, but the source does not say that it names every channel |
| partly | some lines are confirmed |
| only a country list | the source names channels of the country, without their regions |
| start values only | the source only gives start frequencies |
| waiting for the first reading | a source is known, but the run had no reading of it |
| no official source | no official source is in use |

## Satellite

No official list of transponders exists. The page shows which lines were measured, and which have two or more independent sources. All
receivers together are one source.

## Measured lines of cable, terrestrial and ATSC

On this page they are only a total of the whole list. Which line was measured is in [`provenance/`](metadata.md#provenance), as a number
of receivers without names. The scans themselves are public too, after the [warning](../plugin/what-is-uploaded.md#cable-and-terrestrial-opt-in)
their owner agreed to. They count as soon as receivers send scans with the
[opt-in](../plugin/what-is-uploaded.md#cable-and-terrestrial-opt-in). Receivers send no ATSC yet.
