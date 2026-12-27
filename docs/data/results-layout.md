# The results branch

The branch [`results`](https://github.com/kevinrossnl/dvb-tuning/tree/results) has the newest lists and everything about them. Start at its
front page: it names the lists, every format for other receivers, programs and meters, what needs attention, and has a link to
every country.

## I am looking for...

| Question | Go to |
|---|---|
| The list for my receiver or program | [the lists](#the-lists) |
| Everything about my country or satellite | [`reports/`](https://github.com/kevinrossnl/dvb-tuning/tree/results/reports), then the kind, then the country or position |
| Everything about one line: is it there, who has it, why not, when it changed | [Find a line](data-set.md#find-a-line), on the search page or with a command |
| Why is a line in the list, or not? | the same page, under "Sources disagree" and "Not in the list" |
| Lines a source itself calls temporary, planned or off, for a program | [`left-out.json`](metadata.md#left-outjson) |
| Which region has my town? | the page of your country in `reports/terrestrial/`: search for the town, in the column "Places" |
| Which source gave a value? | [`provenance/`](metadata.md#provenance), one file per country or position |
| How old is a list? | the column [Last changed](list-ages.md) on the page of the country or position |
| Where did a region go? | the page of your country, search for the old name: "now in ..." |
| Since when is a value like this? | the [history branch](#the-history-branch): open the list there and choose "History", or search the changelog |
| Why did a line or region leave? | [`CHANGES.md`](https://github.com/kevinrossnl/dvb-tuning/blob/results/CHANGES.md), and the [changelog](#the-history-branch) for older changes |
| Which files can my program rely on? | [What is fixed](what-is-fixed.md) |

## The lists

| Folder | What | Page |
|---|---|---|
| [`formats/enigma2/`](https://github.com/kevinrossnl/dvb-tuning/tree/results/formats/enigma2) | `satellites.xml`, `cables.xml`, `terrestrial.xml` and `atsc.xml`; the first three also [per country and position](../how-it-works/lists-per-country.md) | [enigma2](formats/enigma2.md) |
| [`formats/dvbv5/`](https://github.com/kevinrossnl/dvb-tuning/tree/results/formats/dvbv5) | Files for dvbv5-scan, TVHeadend and other Linux programs | [dvbv5](formats/dvbv5.md) |
| [`formats/neutrino/`](https://github.com/kevinrossnl/dvb-tuning/tree/results/formats/neutrino) | Lists for Neutrino, with a file per country | [Neutrino](formats/neutrino.md) |
| [`formats/vdr/`](https://github.com/kevinrossnl/dvb-tuning/tree/results/formats/vdr) | `channels.conf` files per satellite, provider and region | [VDR](formats/vdr.md) |
| [`formats/dvbviewer/`](https://github.com/kevinrossnl/dvb-tuning/tree/results/formats/dvbviewer) | `.ini` lists per position, only satellites, only as archive | [DVBViewer/TransEdit](formats/dvbviewer.md) |
| [`formats/kaffeine/`](https://github.com/kevinrossnl/dvb-tuning/tree/results/formats/kaffeine) | `scanfile.dvb`, only as archive | [Kaffeine](formats/kaffeine.md) |
| [`formats/satlink/`](https://github.com/kevinrossnl/dvb-tuning/tree/results/formats/satlink) | Experimental: `user_db.bin` for the meter Satlink ST-6986 | [Satlink](formats/satlink.md) |
| [`formats/satlook/`](https://github.com/kevinrossnl/dvb-tuning/tree/results/formats/satlook) | Experimental: `.smd` lists for the meters Satlook Micro | [Satlook Micro](formats/satlook.md) |

Every folder has a `SHA256SUMS`. Every folder except `formats/enigma2/` also has one archive with all files, for example
`dvbv5.tar.gz`.

## Everything else

| Folder or file | What |
|---|---|
| `reports/` | For people: a page per country (`reports/cables/nl.md`) and position (`reports/satellites/19.2e.md`). `reports/README.md` lists them all, with their numbers |
| `reports/satellites.md`, `cables.md`, `terrestrial.md`, `atsc.md` | How each list was made in this run |
| `reports/sources.md`, `reports/run.md` | What every source delivered; the settings and weights of the run |
| `reports/testing-matrix.md` | What is tested on which receiver and image, and how old each test is |
| `provenance/` | For programs: [which source gave which value](metadata.md#provenance) |
| `metadata/` | [JSON files](metadata.md): what the run was made from, what changed, the regions |
| `services/` | The channels per position, provider or region. See [Services](services.md) |
| [`sources/`](https://github.com/kevinrossnl/dvb-tuning/tree/results/sources) | One file per open list, feed and official source, each with its own licence. Never per receiver |
| `CHANGES.md` | The newest change of the lists. See [What changed](changes.md) |
| `SOURCES.md` | Every source, its terms, and when it was last read |
| `state/` | Only for the next run. Do not use it |

Three reports that people often look for:

- [`completeness.md`](https://github.com/kevinrossnl/dvb-tuning/blob/results/reports/completeness.md) says per country which part of
  the lists an official source confirms. See [How complete the lists are](completeness.md).
- [`satellites-positions.md`](https://github.com/kevinrossnl/dvb-tuning/blob/results/reports/satellites-positions.md)
  compares every orbital position with the ITU, CelesTrak and the operators. See [Position
  check](../how-it-works/position-check.md).
- [`satellites-reception.md`](https://github.com/kevinrossnl/dvb-tuning/blob/results/reports/satellites-reception.md) says
  how well a transponder is received, per country and dish size. It only shows groups of receivers of at least three
  accounts. See [Signal values](../how-it-works/signal-values.md).

## The parts of a page

A page of a country or position has these parts, in this order. A part with nothing in it is not there.

| Part | What it says |
|---|---|
| Positions, Providers, Regions or Lists | Every one with its number of lines and when it [last changed](list-ages.md); for terrestrial also the places it covers |
| Sources disagree | Every value with its weight and sources; the one in the list is bold |
| Not in the list | The lines that were left out, and why |
| Waiting to be removed | The lines that [leave in a few days](../how-it-works/retention.md), and why |
| Check these lines | Values that look strange |

A region is `Hannington (GB-hannington)`: the name in the list, then its key. A position is `0.8W Ku (-8)`: the number is the position in
enigma2.

## The history branch

The branch [`history`](https://github.com/kevinrossnl/dvb-tuning/tree/history) keeps all four lists of every run.

- **What changed when:** [`CHANGELOG.md`](https://github.com/kevinrossnl/dvb-tuning/blob/history/CHANGELOG.md) has a line per run, the newest
  first. `changelog/` has the text of `CHANGES.md` of every run, a file per month. A very large change is cut off
  there at 100 entries per list; `metadata/<kind>-changes-full.json` of that commit has every line.
- **An older list:** open the [commits](https://github.com/kevinrossnl/dvb-tuning/commits/history), choose a day and open the file there. To see
  what changed between two days, compare the two commits.
- **A fixed address:** use the commit in place of the branch, for example
  `https://raw.githubusercontent.com/kevinrossnl/dvb-tuning/<commit>/formats/enigma2/cables.xml`.
