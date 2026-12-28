# dvb-tuning

**Up-to-date satellite, cable and terrestrial lists for your receiver.**

A channel search only finds what is in the list on your box. This project builds a new list from receiver scans, open
lists and official frequency lists, and shows where they disagree.

**[Open the website](https://kevinrossnl.github.io/dvb-tuning/)** to look up a satellite or a country, search the
transponders and see what changed.

- **You have an enigma2 box:** [install the plugin](docs/users/install.md) "Channel Lists Update". It keeps the lists up
  to date. You need no account.
- **You make images or channel lists, or use another program:** [get the files](docs/data/README.md) for enigma2,
  dvbv5, Neutrino, VDR, DVBViewer/TransEdit and Kaffeine. Experimental: the satellite meter
  [Satlink ST-6986](docs/users/satlink.md) and [updating a Satlook Micro+, G2 or HD](docs/users/satlook.md), also
  [on the website](https://kevinrossnl.github.io/dvb-tuning/meters/index.html).
- **You want to help:** [send a scan, a correction or code](CONTRIBUTING.md).

## What the plugin does

- **It updates the lists.** Once a week, in standby, your receiver downloads the newest list and uses it. The plugin
  shows what changed.
- **You can always go back.** The list that came with your box is never changed or deleted. *Update lists* > *Restore*
  brings it back.
- **It leaves your channels alone.** Your channels and favourites stay as they are.
- **Your box can help others, if you want.** With a free GitHub account, *Contribute scans* checks which transponders
  your box receives and sends the result to this project.

## What this project is not

- **Not a way to watch TV.** There are no streams, keys or softcams here, and nothing that opens encrypted channels.
- **Not a channel list with favourites.** We make no bouquets and no channel order. The plugin updates the list of
  frequencies and leaves your channels and favourites as they are. To add new channels, you run a channel search, or you
  [let the plugin do it](docs/users/new-channels.md) (off by default).
- **Not a promise of reception.** A transponder in the list exists according to our sources. Whether you receive it
  depends on your dish or antenna, your location and your provider.
- **Not an official source.** We are not a regulator, broadcaster or provider, and not part of LyngSat, KingOfSat,
  oe-alliance or OpenPLi. Where our lists and an official document differ, please tell us.
- **Not a company or a helpdesk.** Volunteers make this in their free time. We can not promise that every transponder is
  right, or that the files are always available.

## Why

- **You search less.** With an old list, new channels stay hidden until you find their transponder yourself. With a new
  list, a normal channel search finds them.
- **A receiver scan is the best evidence.** A transponder that a real box receives exists, with the values the tuner
  reports. Websites and lists kept by hand are copied and go out of date.
- **We depend less on websites.** Almost every `satellites.xml` comes from LyngSat or KingOfSat. If such a site stops or
  blocks access, the lists stop too. Every contributed scan makes that risk smaller.

## Documentation

All documentation is in [docs/](docs/README.md), sorted by reader. The [glossary](docs/glossary.md) explains the words.

- [User guide of the plugin](docs/users/README.md)
- [The files and their formats](docs/data/README.md)
- [How the lists are made](docs/how-it-works/README.md) and [the sources](docs/sources/README.md)
- [For developers of the plugin](docs/plugin/README.md) and [for maintainers](docs/maintainers/README.md)
- [What is tested, and where help is welcome](docs/maintainers/testing.md)

Found a security problem? Report it privately: [SECURITY.md](SECURITY.md).

## Citing the data

Use the button **Cite this repository** on GitHub ([CITATION.cff](CITATION.cff)). For data that stay the same, see
[the data set to cite](docs/data/citable-data-set.md).

## Sources and credits

The lists are built from receiver scans and from the sources below. Thanks to the people who make them.

- **Cable, terrestrial and ATSC lists:** [dtv-scan-tables](https://github.com/tvheadend/dtv-scan-tables).
- **Satellite transponders of a channel list:** [HansSettings](https://gitlab.openpli.org/openpli/hanssettings), used with
  attribution under its licence, CC BY-NC 4.0.
- **Satellite transponders and channels:** [LyngSat](https://www.lyngsat.com) and [KingOfSat](https://kingofsat.net),
  delivered by the maintainers.
- **Official frequency lists** of regulators, network operators and cable providers. Among them are ČTÚ, Traficom, the
  Spanish Ministerio para la Transformación Digital y de la Función Pública, and Ofcom. Contains Ofcom data (c) Ofcom.

[Sources and attribution](docs/sources/attribution.md) has every source with its URL, licence and attribution.
[`SOURCES.md`](../../blob/results/SOURCES.md) says when each source was last read. Do you want your data removed? See
[removal requests](docs/sources/takedown.md).

## Licence

- **Code:** GNU General Public License v2.0 or later ([LICENSE](LICENSE)).
- **The published files:** GPL-2.0-or-later too ([DATA-LICENSE](DATA-LICENSE)).
- **Receiver scans:** CC0 1.0.
- **Data of other sources:** the terms of that source.

Details: [Licences](docs/data/licences.md).
