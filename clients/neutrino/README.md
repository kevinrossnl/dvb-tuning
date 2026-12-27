# Neutrino client

`channel-lists-update-neutrino.sh` keeps the scan lists of a Neutrino receiver up to date (gui-neutrino, neutrino-ddt,
neutrino-tangos).

## Install and use

Follow [docs/users/neutrino.md](../../docs/users/neutrino.md): one archive for the plugin folder of the box. Then, with
your own country:

```sh
./channel-lists-update-neutrino.sh -c nl
```

`previous` and `original` go back to the lists of before. A weekly job (`cron`) then installs the newest lists again;
`uncron` stops it.

## What it does

1. Downloads `satellites.xml`, `cables.xml` and the `terrestrial.xml` of the chosen country (and part) from
   `formats/neutrino/` of the results branch ([the format](../../docs/data/formats/neutrino.md)).
2. Checks them against their checksums and as Neutrino reads them.
3. Keeps the lists of the image and the previous version.
4. Replaces the lists in `/var/tuxbox/config`, together or not at all.
5. Asks zapit to read them again (`pzapit -c`).

It does not scan, and it sends no scans back.

## Files

| file | what |
|---|---|
| `channel-lists-update-neutrino.sh` | the script (sh and BusyBox) |
| `../shell/lists-common.sh` | functions it shares with the enigma2 shell script; in the release archive next to it |
| `channel-lists-update.lua`, `channel-lists-update.cfg` | the menu in Neutrino, a Lua plugin for `/var/tuxbox/plugins` |
| `channellistsupdate-neutrino.cron.example` | a weekly cron line |

The release has them as `channel-lists-update-neutrino.tar.gz`. Tests: `tests/clients/neutrino/`.
