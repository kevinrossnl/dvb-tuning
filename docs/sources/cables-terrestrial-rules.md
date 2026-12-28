# Cable and terrestrial: rules for every source

How the workflow `cables-terrestrial-sources` reads an official source, how often, and when it refuses a feed. What it makes of them:
[Official sources](cables-terrestrial-official.md).

## What may be read

- **Official only:** the regulator, the network operator's own project site, or the provider's own support document.
  One exception: Vodafone in Germany, from [a site of volunteers](cables-notes.md#germany).
- **robots.txt first** (`dvbgen/official/fetch.py`). A URL it disallows is not fetched. A robots.txt that can not be read (other than 404)
  stops that host for the run. Crawl-delay is respected; a host that asks for more than 60 seconds is not fetched.
- **A refusal is respected.** A 403, 429, 503 or bot check is reported and never worked around: no other User-Agent and no second try. The
  previous feed of that source stays.
- **Only facts are taken:** frequencies, symbol rates, modulation, IDs and the names of sites, regions and providers. No other text and no
  personal data: some documents name contact persons and addresses, and none of that is read.

## How it is read

- One request at a time, at least 5 seconds apart per host.
- User-Agent: `dvb-tuning official frequency lists (enigma2 cables.xml/terrestrial.xml; weekly, one request at a time;
  https://github.com/kevinrossnl/dvb-tuning)`, and `Accept: */*`. No cookies and no Referer.
- https only, also after a redirect. A missing intermediate certificate is fetched from the address in the server certificate, with the
  certificate check on (`dvbgen/aia.py`).
- When a page loads its data by script, the address of that data is read directly, as any other file.
- **Limits:** 60 seconds per request, 2 to 20 MB per file (set per source), and 20 files for a source of several files: all of them or
  none. Unpacked content, HTML text, XLS cells and `pdftotext` have limits too, and XML with a DTD is refused.
- The job that downloads and parses has read rights only. The job that writes the cache branch reads nothing of third parties.
- A cable line outside 47 to 999 MHz is left out.

## How often a source is asked

Every source is asked **at most once a week**, whatever starts the run (`WEEKLY` and `fetch` in `dvbgen/official/feeds.py`).

- **The record** `cables-terrestrial/requests.json` in the cache branch has the last request per source and its result; a failed one counts
  too. A source asked less than 6.5 days ago keeps its last feed, and the job summary says from when it can be asked. The half day lets the
  weekly run start a little earlier than the week before.
- **An unreadable record:** nobody is asked until a person repairs or removes it.
- **A push** in `dvbgen/official/` starts the workflow, but asks only a source that is new. A changed parser waits for the next turn of its
  source; until then the last feed stays in use. Put several changes in one push.
- **By hand** the same rule holds. The input `only` (`fi-traficom,hu-nmhh`) asks exactly these sources, also when they were asked this week.
- **Time:** one source gets at most 10 minutes. After 30 minutes no other source is asked; the next run asks it.

The results run asks no source: it reads the feeds. The workflow never asks the sources of the maintainers.

Three sources are different:

- **`at-rtr` (Austria)** is never asked more than once in 7 days (`MIN_INTERVAL`). There is no margin of half a day, and `only` makes no
  exception. robots.txt is not read for this interface, which is meant for programs. HTTP 503 is a rate limit.
- **`fr-jorf` (France)** reads in its weekly turn every new edition once
  ([the Official Journal](cables-terrestrial-overseas.md#french-overseas-territories-the-official-journal)).
- **`th-nbtc` (Thailand)** waits while its key is not set, without a warning. Its week is not used up.

## The guard

`dvbgen/official/guard.py` refuses a feed and keeps the previous one when it has:

- no lines;
- more than 15 % fewer lines or networks than the previous feed or the baseline (`dvbgen/official/guard-baseline.json`);
- more than 25 % more, or more than 10 % of its lines gone, new or changed. This counts only from 10 lines;
- more than 5 % of its rows not understood, or 1 % for a complete list. The job summary has what each parser left out.

The run then fails. Look at the source first. When the change is real, start the workflow with `force` and the source in `only`. It never
takes an empty feed, or one the parser does not understand.
