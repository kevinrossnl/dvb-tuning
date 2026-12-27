# Use the files

The newest lists are on the `results` branch of this repository. You can download them without an account. For example:

`https://raw.githubusercontent.com/kevinrossnl/dvb-tuning/results/formats/enigma2/satellites.xml`

| You use | Format | Folder in [`formats/`](https://github.com/kevinrossnl/dvb-tuning/tree/results/formats) |
|---|---|---|
| enigma2 | [enigma2](formats/enigma2.md) | `formats/enigma2/` |
| dvbv5-scan, TVHeadend | [dvbv5](formats/dvbv5.md) | `formats/dvbv5/` |
| Neutrino | [Neutrino](formats/neutrino.md) | `formats/neutrino/` |
| VDR | [VDR](formats/vdr.md) | `formats/vdr/` |
| DVBViewer, TransEdit | [DVBViewer/TransEdit](formats/dvbviewer.md) | `formats/dvbviewer/` |
| Kaffeine | [Kaffeine](formats/kaffeine.md) | `formats/kaffeine/` |
| The satellite meter Satlink ST-6986 | [Satlink](formats/satlink.md), **experimental**: start with [the user page](../users/satlink.md) | `formats/satlink/` |
| The satellite meters Emitor Satlook Micro+, G2 and HD (`.smd`) | [Satlook Micro](formats/satlook.md), **experimental**: start with [the user page](../users/satlook.md) | `formats/satlook/` |

- **Check a download** with the `SHA256SUMS` in the same folder. See [Checking by
  hand](../plugin/update-chain.md#checking-by-hand).
- **How often?** The lists are built again every day. Download a list at most once a day, and only when its checksum
  changed.
- **Only some countries or positions?** Take the parts of the lists: [Lists per
  country](../how-it-works/lists-per-country.md). The [JSON lists](tuning-list.md) will do that too, but they are still a draft.
- **Channels with their IDs**, for bouquets: [Services](services.md).
- **Making a program?** Read [What is fixed](what-is-fixed.md) first.
- **Always the same version?** Use a commit of the [history branch](results-layout.md#the-history-branch).
- **You may share the files** under GPL-2.0-or-later. See [Licences](licences.md).

There is no guarantee that the files are always available, or that every transponder is right.

## Pages

- [The results branch](results-layout.md): what is in which folder, and where to look
- [What is fixed](what-is-fixed.md): the files a program can rely on, and what can change
- [formats/](formats/README.md): the formats, value by value
- [Services (channels)](services.md): the channels per position, provider or region
- [What changed](changes.md): the changes per run, for people and for programs
- [Metadata and provenance](metadata.md): the JSON files next to the lists, and which source gave which value
- [JSON lists for receivers](tuning-list.md): a **draft in development**, do not build on it yet
- [The searchable data set](data-set.md): every line in one SQLite file
- [The data set to cite](citable-data-set.md): a dated copy for articles and research
- [Quality per source](source-quality.md): what each source adds
- [How complete the lists are](completeness.md): what an official source confirms, and what was measured
- [How old the lists are](list-ages.md): when the content of a list last changed at its source
- [Licences](licences.md): what you may do with the files
