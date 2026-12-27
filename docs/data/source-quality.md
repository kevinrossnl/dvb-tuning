# Quality per source

What does each source add, and how good is it? `scripts/results/source_quality.py` (`dvbgen/source_quality.py`) answers that
after every results run: `reports/<type>-source-quality.md` and `metadata/sources-quality.json` on the `results` branch, and a
page per source on the website. It is information only: the weights of the vote do not follow from it.

| Number | Meaning |
|---|---|
| Lines | the lines the source lists itself (`sources/<type>/<source>.xml`) |
| In the output | the published lines that name the source |
| Only here | published lines that no other source has |
| In the minority | published lines where the output has another value than the source on at least one field; a field the source never fills in does not count |
| Last read, Data of | from `SOURCES.md`: the day we read it, and the date the source gives its own data, when it gives one |

For cable and terrestrial *In the output* can be higher than *Lines*: a line of a country list counts there as well.

## What a source rests on

`basis` in `metadata/sources-quality.json` (and in the [JSON files per country](tuning-list.md)) says it per source, where it is known:

| `basis` | Meaning |
|---|---|
| `plan` | an official plan or assignment: nobody confirmed that the channel is on the air |
| `operator` | the list of the provider, the broadcaster or the network operator itself |
| `measurement` | received off the air: the receiver scans |

A source without it is a register of licences or another list that does not say it. It changes no list and no vote: the lines of a plan are
in the lists like the others. The website says it above the regions of a country. It is set per source (`FeedSource.basis`,
`dvbgen/official/common.py`), not worked out from scans.

## Who reports a change first

The results branch only has the present, so the days are measured from run to run. A change is dated by the run that first
saw it at a source, and is kept for 180 days after a source last reported it (`state/sources-quality.json`).

- **Satellites:** the file of each source is compared with its file in the run before: a line that appears or leaves, or
  another symbol rate, FEC, system or modulation. Frequencies match within the tolerance of the generator.
- **Cable and terrestrial:** sources name their networks differently, so only the lines of the output are compared: a source
  that starts or stops listing one. A network that is new or gone is not compared (often it only got another name).

*First* counts the changes another source reported on a later day, *Lead* is the median number of days until the second
source. *Later* and *Lag* are the opposite, from the first source on. *Caught up*: another source already had it when the
measurement began or before, so the number of days is not known.

Read it with care:

- The day is the day of the run that read the source. A source that is read weekly can look up to a week late.
- Sources that copy each other follow each other quickly; that is not a confirmation.
- The first weeks say little: with a few changes the median is an accident. `measured_since` is the first day.
- Without the state (a new `results` branch) the measurement starts again.

Receiver scans are one row without lead and lag. The series per week (`series` in the JSON file) keeps 104 weeks.
