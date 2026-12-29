# Website, change feeds and history

`python -m dvbgen site` (`dvbgen/site.py`, `dvbgen/history.py`, `dvbgen/atom.py`, one style sheet `dvbgen/site.css`)
builds a static website from what the results run already publishes. The workflow `site.yml` builds it after every
results run, on a change of its code and by hand, and uploads it as the artifact `site` of the run (kept 7 days).
Nothing it builds is committed to a branch. Standard library only; the reference output builds in a few seconds.

## What is on it

- `index.html`: what the files are, the totals, the latest changes, links to the files on the `results` branch;
- `satellites/index.html` and one page per entry of `satellites.xml` (`satellites/19.2e-ku.html`): the transponders,
  per line the sources that list it and the fields they disagree on (from `provenance/satellites/`), the number
  of services at that position, the reception reports, the recent changes and a chart of its transponders per day;
- `cables/<country>.html`, `terrestrial/<country>.html` and `atsc/<country>.html`: the providers, regions or lists of a country with their number
  of transponders, their sources and the lines with a disagreement;
- `map/index.html` and one page per country with a map (`map/nl.html`): find a terrestrial region by place
  ([below](#the-maps));
- `history.html`: charts of the transponders per day, DVB-S against DVB-S2, per band and the changes per week; the
  series as CSV and JSON in `data/`;
- `sources/index.html` and one page per source: what it adds, its age, who reports a change first, and the numbers per
  week ([source-quality.md](../data/source-quality.md));
- `search/index.html`: every line in one SQLite file, searched in the browser ([data-set.md](../data/data-set.md)). Only this
  page and the maps have scripts, all of them from the site itself. It needs a web server: opened as a file it says so;
- `json-draft/`: the JSON lists for receivers and programs, a draft, with the sources of every line and the latest changes
  ([tuning-list.md](../data/tuning-list.md)). Not there when the lists have no IDs;
- `meters/index.html` and one page per satellite meter (`meters/satlook.html`, `meters/satlink.html`): the text of the page in
  `docs/users/`, so change it there. Another meter: a line in `METERS` of `dvbgen/site.py`;
- `how-to-use.html`: the plugin, the files by hand, the feeds and the data;
- `feeds/all.atom` (every change), `feeds/satellites/<position>.atom` and `feeds/countries/<country>.atom` (cable,
  terrestrial and ATSC of one country): Atom 1.0, at most the newest 100 entries each.

Never on it: service names (services only as a count), receiver accounts or boxes (receiver scans only as
"receiver scans (n)"; the build stops when a receiver name turns up in a file, or three or more service names of at least two words, the SQLite file
included) and reception cells of fewer than 3
accounts. `tests/results/test_site.py` builds the site from a fixture and fails on a service name or a receiver name in any
file.

A contributor chooses the name of an account and a receiver, and it can be an ordinary word (`satellite`, `lyngsat`). So when a
name is found, the site is made a second time in a temporary folder, from the same results with other names for the receivers and
the services. The build only stops when a file has the name more often than that second site.

A word of the texts, the guides or the lists is on both sites as often; a name that comes from a scan is not. So an
ordinary word as a name does not stop the site, and is still found when it leaks. Two limits, both about the free texts of the data
(why a line is not listed): a word that is only there does stop the site, and a leaked ordinary word is not found there. Where the
data name a source, every name is checked.

## The maps

`dvbgen/map_page.py` makes them. A country has a map when `dvbgen/map/shapes.json` has the outline of an area that is a region of
`terrestrial.xml`. Now those are the countries with regions per province or county: Australia, Austria, Belarus, Colombia, Czechia, Finland, Germany,
Hungary, Indonesia, Lithuania, the Netherlands, Norway, Poland, Romania, Slovakia, South Africa, Spain and Sweden. The other countries are
on `map/index.html` with a link to their list.

- **What a page shows:** per area the name of the region in the receiver, its channels, its places and the transmitters with a region of
  their own. A region without an outline is below the map. The list works without the map and without scripts.
- **What it does not show:** reception. The outline is that of the area, not of what a transmitter covers. There are no transmitter sites
  on the map: some sources give their coordinates, but the feeds do not have them.
- **The outlines** come from Natural Earth (public domain). Another country, or a new edition: put its codes in
  `scripts/docs/map_shapes.py`, and run it with the folder that has `ne_10m_admin_1_states_provinces_lakes.shp` and `.dbf`:
  `python3 scripts/docs/map_shapes.py DIR`. The website itself downloads nothing.
- **Borders of before:** Natural Earth has the Norwegian counties of before 2018, and the script joins them to those of 2024. North
  Kalimantan (Indonesia) is still a part of its neighbour, so it is under "Not on the map" on the page.

## Where the data come from

- The pages: the files of the `results` branch (the newest run).
- The satellite series and the satellite changes: the `satellites.xml` of every run on the `history` branch, compared
  run by run with `dvbgen/changes.py`, back to the first run on that branch.
- The cable and terrestrial changes and the sources named at a satellite change: `*-changes-full.json` of every run on that branch.
- The pages per source: `metadata/sources-quality.json` of the `results` branch, which also measures how many days a source
  is ahead of or behind the others ([source-quality.md](../data/source-quality.md)); the history branch has no data per
  source.

`data/positions.csv` is sparse: one row per position on its first day, then only when its number of transponders
changed (0: no longer listed). A day is read by carrying the last value forward.

## Feeds

An entry is one change of one run: one orbital position, or the providers or regions of one country. Its id is a
`urn:uuid` made from the delivery system, the time of the run and the position or country, so it never changes; its
date is the time of the run. Ids and links in the feeds are absolute: they use the repository variable `SITE_URL`
(default `https://<owner>.github.io/<name>/`). The pages themselves link only relatively.

## Looking at it before it is public

Every link of the pages is relative and points at a file (`satellites/index.html`, never a folder or a path from
`/`), so the folder works anywhere:

- download the artifact `site` of a run of the `site` workflow, unpack it and open `index.html` in a browser
  (`file://`); or
- build it yourself and serve the folder:

```sh
git fetch origin results history
mkdir -p /tmp/results && git archive origin/results | tar -x -C /tmp/results
python3 scripts/results/search_data.py library sqljs   # the library of the search page, once
python3 -m dvbgen site --results /tmp/results --out _site --repo <owner>/<repo> --history . --history-ref origin/history --sqljs sqljs
cd _site && python3 -m http.server 8000   # http://localhost:8000/
```

Publishing on GitHub Pages is off until it is switched on: [Website](#website).

## Website

The job `deploy` of `site.yml` publishes the files of the artifact `site` on GitHub Pages. It is **off**: it runs only when the repository variable
`PAGES_ENABLED` is `true`, and only from `main`. It runs no code of this repository; it
takes the files the build of the same run made, after the tests of the site passed and `dvbgen site` found no service
or receiver name in them. Its rights are `pages: write` and `id-token: write`, nothing else.

Switching it on:

1. Settings > Pages > Source: **GitHub Actions**. GitHub makes the environment `github-pages`; it accepts deployments
   from `main` only (Settings > Environments, "Deployment branches").
2. Set the repository variable `PAGES_ENABLED` to `true` (and `SITE_URL` when the site gets another address than
   `https://<owner>.github.io/<repo>/`).
3. Start `site.yml` by hand on `main`. The job `deploy` is green and shows the address; open it and follow a few links.

Switching it off: delete `PAGES_ENABLED` (no new deployments), and Settings > Pages > **Unpublish site** to take the
pages down.
