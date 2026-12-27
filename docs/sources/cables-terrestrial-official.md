# Cable and terrestrial: official sources

How the frequency lists of regulators, network operators and cable providers get into the lists. Each source with its URL, terms and
attribution: [Sources and attribution](attribution.md). Every feed, and whether it is complete: [Feeds](cables-terrestrial-feeds.md).

The code is `dvbgen/official/`, with one module per source in `dvbgen/official/parsers/`.

1. **Every week** the workflow `cables-terrestrial-sources` (Tuesdays 04:23 UTC, or by hand) downloads the sources and makes one feed of
   each. It keeps the feeds in the `cache` branch (`cables-terrestrial/cables-terrestrial-feeds.zip`, only the newest version). The
   downloaded files are not published: the artifact of the run has the feeds and the URL, size and SHA-256 of each file.
2. **The maintainers** deliver [the feeds a workflow can not make](cables-terrestrial-feeds.md#feeds-of-the-maintainers).
3. **The results run** reads both kinds. `reports/sources.md` has per feed the counts, the comparison with `cables.xml` or
   `terrestrial.xml`, and what would change if it voted.
4. **A check** compares four regulator lists with `terrestrial.xml` and changes nothing:
   [the two uses of the official lists](../how-it-works/cables-terrestrial-inputs.md#two-uses-of-the-official-lists).

How a source is read, how often, and when a feed is refused: [Rules for every source](cables-terrestrial-rules.md).

## Voting

The feeds vote only when the repository variable `CABLES_TERRESTRIAL_FEEDS_VOTE` is `on`. The default is `off`: then the output is the same
as without them. Before switching it on, look for a week at "If it votes: + / − / ≠" per feed in `reports/sources.md`.

Feeds of the workflow and of the maintainers have the same rules. With the setting on, every feed that votes also gets a file of its own in
`sources/cables/` or `sources/terrestrial/` of the results branch.

- **Weight** (`WEIGHTS` in `dvbgen/official/common.py`): a terrestrial list 2, a cable provider 1.5. For comparison: dtv-scan-tables 1,
  receiver scans at most 3.
- **A vote never removes a frequency.** It confirms lines, adds lines and networks, and votes on the values it states. A feed whose vote
  would take a line out does not vote in that run, and the front page of the results names it.
- **Merged is not removed.** An open list can have a cable frequency twice, with the same symbol rate and another modulation. The value of
  the provider makes one line of them, and the report counts it as "merged". In terrestrial nothing is merged: DVB-T and DVB-T2, or two
  PLPs, on one frequency are both real.
- **A value the source does not state is no vote**, also not for "auto". The provenance names the feed only for the values it states, and
  its own file has enigma2's default for the others.
- **Another system:** a terrestrial feed that says DVB-T where the line has DVB-T2, or the other way round, votes "auto" for the values that
  belong to a system (modulation, code rates, guard interval, transmission mode, hierarchy), unless it states them.
- A network the output already has keeps its name.

Two rules after the vote do remove lines, both through the normal retention: a [complete list](#complete-lists), and the
[band limits](../how-it-works/cables-terrestrial-values.md#band-limits).

A feed that adds many networks at once stops the publication, as any big change does. Then start the run by hand with `force`.

## Complete lists

A list is complete when a regulator or network operator publishes every multiplex of the country, also the regional and local ones, at the
sites it names. Old lines of the open lists should not stay next to it. The module of such a source has `complete=True`
(`FeedSource.complete`). A feed without that mark is "not complete" in the report and removes nothing.
[Which feeds are complete, and why the others are not](cables-terrestrial-feeds.md#terrestrial).

**What a complete list does** (`dvbgen/official/complete.py`): in every region the feed lists, a line that only dtv-scan-tables gives leaves
when the feed has nothing within 1 MHz of it. It leaves through the retention (`REMOVE_AFTER_DAYS`). Lines of another source, such as
receiver scans and corrections, stay, and so do regions the feed does not list.

**It counts only when the feed:**

- voted in this run;
- was read at most `COMPLETE_FEED_MAX_AGE_DAYS` days ago (default 45; a refused download does not count as read);
- passes the [guard](cables-terrestrial-rules.md#the-guard) against its baseline;
- has at most half of its sites with a single channel (from 10 sites). Else the list probably has one multiplex per site.

The section "complete official lists" of `reports/terrestrial.md` says per feed whether it was used and why not, and what it made
unconfirmed. The lines are on the page of their country, under "Not in the list".

### When one channel per site is right

Two declarations in the module replace the rule about a single channel. Both need a baseline in `guard-baseline.json`. The other rules stay.

- **`local_sites`**: the list has many real local stations with one channel, as in Poland. At least 10 sites must have two or more.
- **`multiplexes`** (`Multiplexes(count, since, reference, url)`): the country has fewer multiplexes. At most half of the sites may have fewer
  channels than declared. When the country gets another multiplex, change the declaration together with the parser.

| Feed | Channels per site | Since | Source |
|---|---|---|---|
| `se-teracom` | 1 | 2026-01-12 | [Nordicom, regulation 2026: Sweden](https://www.nordicom.gu.se/digi-pub/2026-2-nordic-terrestrial-television-regulation/sweden.html) (only MUX 1); [TV4, 12 January 2026](https://www.tv4.se/artikel/tt-260112-tvfyra1-42d013c2/tv4-forsvinner-fran-marknatet) (TV4 leaves the network that day) |

### Marking a feed

Check this first, in `reports/sources.md` and in a test run with the feed marked:

1. It lists every multiplex at most of its sites, or [declares](#when-one-channel-per-site-is-right) why not.
2. Its regions are those of the open lists. A feed per municipality does not cover open lists per station.
3. It has a baseline in `dvbgen/official/guard-baseline.json`.
4. The lines it would remove are really gone: take a sample, with a receiver scan or the page of the operator.

Then set `complete=True` and change its row in [Feeds](cables-terrestrial-feeds.md#terrestrial); a test compares the two. A cable feed is
only ever complete for the provider's own network.

## Adding a source

The registry finds the sources itself, so no list in the code changes.

1. **The module** `dvbgen/official/parsers/<cables|terrestrial|atsc>_<country>_<source>.py` with its parser and `FEED` (a `FeedSource`; a second
   feed is `FEED_<NAME>`). `CHECK` is for a list that `terrestrial.xml` is compared with. A file name that does not fit the feed stops every
   run. `basis` says [what its lines rest on](../data/source-quality.md#what-a-source-rests-on), when that is known.
2. **Terrestrial:** the channel plan of the country in `dvbgen/official/channelplan.py`. A country without one is an error, and a feed with a
   frequency outside it is refused. Outside Europe the parser names its country: `terrestrial_values(khz=..., country=COUNTRY)`.
3. **The day of the list:** when the document says when it was changed, the parser calls `set_day()` of `dvbgen/official/dated.py`, for the
   [age of the list](../data/list-ages.md). Not with a date that is new every day.
4. **The test** `tests/official/test_<country>_<source>.py`, on a small copy of the source in `tests/data/cables-terrestrial/`. A source of
   the workflow names that copy in `SAMPLES`.
5. **The documentation:** a row in [Feeds](cables-terrestrial-feeds.md) (with "a plan" when `basis` is `plan`) and in
   [Removal requests](takedown.md#when-a-source-asks-to-stop-takedown), and what is special about the source in the notes. Then
   `python3 -m dvbgen attribution docs`. `tests/official/test_source_registry.py` names what is missing.
6. **After its first good run** its line in the guard baseline (`scripts/cables-terrestrial/sources.py baseline`). Until then its name is in
   `NO_BASELINE_YET` of that test, with the reason.

## terrestrial-official.json

The check as JSON on the results branch, format 1: `format`, `about`, `countries` and `feeds`.

| Key | Per | Fields |
|---|---|---|
| `countries` | list of the check | `country`, `source`, `page`, `attribution`, `terms`, `date`, `error`, `feed` (the feed it was read from, else null), `download_error` (always null) and `state`: "checked", "not available (...)" or "not readable (...)" |
| | the same, when checked | `official_sites`, `official_channels`, `networks`, `our_channels`, `not_official`, `not_ours`, `sites` |
| `feeds` | terrestrial feed of the registry | `source`, `country`, `state` ("read", "not delivered" or "not readable (...)"), `date` (when the source was read), `lines`, `networks`, `check` (the country of `countries` that reads the same list, else null) |

The check of the published files (`dvbgen/published.py`) stops a run when a feed of `sources/terrestrial/` is missing in `feeds`, or when a
source with a published feed is not "checked".
