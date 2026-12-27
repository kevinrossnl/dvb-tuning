# The data set to cite

The lists change every day, so an article or a program that has to say exactly which data it used needs a copy that stays the
same. That is a dated snapshot: one archive with everything in it, kept by a site for research data that gives it a permanent
number (a DOI). No snapshot has been published yet; when there is one, its DOI is on this page.

- **For today's lists**, cite this repository and the date. GitHub shows the text under **Cite this repository** (from
  [CITATION.cff](../../CITATION.cff)).
- **For a snapshot**, cite its version and DOI. The archive holds its own `CITATION.cff` with both.

## What is in a snapshot

`dvb-tuning-data-<version>.zip`, about 0.4 MB:

| File | What |
|---|---|
| `README.md` | the description: the version, how to cite it, every column, the licence |
| `data/dvb-tuning.sqlite` | every published line in one SQLite file, the one of the [search page](data-set.md) |
| `data/satellites.csv`, `cables.csv`, `terrestrial.csv`, `atsc.csv` | the four views of that file as plain tables |
| `SOURCES.md` | every source with its address, terms and attribution |
| `CITATION.cff`, `LICENSE`, `SHA256SUMS` | the citation, the licence, the checksums |

Services and the names of receivers are not in it. The licence is that of the output, GPL-2.0-or-later
([licences.md](licences.md)); the terms of the sources stay with their data.

## Versions

The version is the year and month of the lists: `2026.12`. A second one in the same month gets `.2`, then `.3`. It says when, not
how much changed. What a column means can only change together with the number `format` in the table `info` of the
database ([data-set.md](data-set.md)). A published version never changes: a mistake is corrected in the next one.

## Making one (maintainers)

```sh
git clone --depth 1 --branch results https://github.com/<owner>/<repo>.git results
python3 scripts/results/citable.py results out
```

This writes the archive and `dvb-tuning-data-<version>.json`, the texts for the fields of the upload form. Nothing is published.
The same results give the same archive, byte for byte.

1. Take the results of a run without open problems, and read [takedown.md](../sources/takedown.md) for requests that are not handled yet.
2. Make a new upload on the archive site and let it reserve the DOI first (Zenodo: *Do you already have a DOI?* No, *Get a DOI
   now!*). For a later version use *New version* on the page of the previous one, so they stay together under one DOI for all versions.
3. Run the command again with `--doi <that DOI>`, so the description and the citation in the archive have it. Upload the `.zip` and fill
   in the fields from the `.json`.
4. Look at the preview and publish. After that the files stay: Zenodo lets the owner delete a record only in the first 30 days.
5. Put the DOI on this page and in `CITATION.cff` (`doi:`, the one for all versions).

One or two snapshots a year are enough.
