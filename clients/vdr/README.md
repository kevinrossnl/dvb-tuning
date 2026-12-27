# VDR client

`channel-lists-update-vdr.sh` puts channels of this project into the `channels.conf` of [VDR](https://www.tvdr.de).

## Install

Download the script and the functions it needs into one folder:

```sh
for f in vdr/channel-lists-update-vdr.sh shell/lists-common.sh; do
    curl -fsSLO "https://raw.githubusercontent.com/kevinrossnl/dvb-tuning/main/clients/$f"
done
```

It runs on an ordinary Linux (Debian, Ubuntu, yaVDR, MLD, a container) and needs `sh`, `awk`, `curl` or GNU `wget`, and
`sha256sum` or `openssl`.

## Use

This installs every cable and terrestrial file of your country (here the Netherlands) in place of your channels:

```sh
sudo sh channel-lists-update-vdr.sh install --country nl
```

To go back to your own `channels.conf`:

```sh
sudo sh channel-lists-update-vdr.sh restore original
```

Other commands:

```sh
sh channel-lists-update-vdr.sh list 19.2E             # the files whose name contains 19.2E
sh channel-lists-update-vdr.sh -n install 19.2E.conf  # dry run: download, check, say what would change
sudo sh channel-lists-update-vdr.sh install dvb-s/Astra-1KR-1L-1M-1N-19.2E.conf
sudo sh channel-lists-update-vdr.sh -m append install services/satellites/19.2e/channels.conf
sudo sh channel-lists-update-vdr.sh restore           # the newest backup back
sh channel-lists-update-vdr.sh status                 # channels.conf and its backups
```

A name is the full name of a file, or a part that only one name contains. You can give several names: they are put
together in that order.

There are two kinds of files ([the format, and why](../../docs/data/formats/vdr.md)):

- transponder lines, `dvb-s/`, `dvb-c/` and `dvb-t/`: one file per satellite, cable provider or terrestrial region. VDR
  finds the channels itself.
- channels, `services/<type>/<group>/channels.conf`: the channels of a services group.

## What it does

1. Reads the names of the files and their checksums (`SHA256SUMS`) from the `results` branch.
2. Downloads the chosen files. Checks each against its checksum, and checks that VDR can read every line. At the first
   problem it stops and changes nothing.
3. Makes the new `channels.conf`. `-m replace` (the default): only the chosen files. `-m append`: your channels, then the
   new ones, whose channel ID you do not have yet, with their group line.
4. Stops VDR. VDR can not read `channels.conf` again while it runs, and writes its own copy when it ends.
5. Keeps your file of before the first install as `channels.conf.orig`, and a backup of the file as it is now
   (`channels.conf.<date>-<time>.bak`, the newest 5).
6. Writes the new file, with the owner and mode of the old one. When `channels.conf` is a link, the file it points to is
   replaced.
7. Starts VDR again, also after an error or Ctrl-C.

It does not scan and sends nothing back.

`restore` puts the newest backup back, `restore original` the file of before the first install. Both put the file back as
it was, whatever is in it. When your original is back, the next install keeps a new one.

## A country

`--country nl` (or `nl,de`) goes with `install` and `list`: every `dvb-c/nl-*` and `dvb-t/nl-*` file. The codes are:

- ISO codes; `gb` finds the `uk-` files.
- `generic`: the search lists for any country (the `auto-` files).
- `auto`: the country of the time zone of the machine (from the system's `zone.tab`).

You can add names: `install --country nl 19.2E.conf`.

The files of a country overlap: one list for the whole country and one per area, or two cable networks on the same
frequency. VDR keeps one channel per channel ID, so each ID goes in once, from the first file that has it. Of two cable
networks with the same frequency but another symbol rate or modulation only the first is kept. Install the file of your
own provider when you know it.

## Options

| option | |
|---|---|
| `-c FILE` | VDR's channels.conf (default `/var/lib/vdr/channels.conf`, else `/etc/vdr/channels.conf`) |
| `-m MODE` | `replace` (default) or `append` |
| `-R MODE` | how VDR is stopped and started: `auto` (default: `systemctl` when VDR is a systemd service), `systemd`, or `none` (VDR is not stopped) |
| `-S NAME` | the systemd unit (default `vdr`) |
| `-u URL` | the results branch (default `https://raw.githubusercontent.com/kevinrossnl/dvb-tuning/results`) |
| `-s DIR` | a local copy of the results branch, or an unpacked `vdr.tar.gz` (then without the `services/` names) |
| `-n` | dry run |
| `-f` | write also while VDR runs outside its service; without it the script refuses that |
| `-q` | quiet |
| `-k` | allow BusyBox wget, which does not check certificates |

The log is `/tmp/channel-lists-update-vdr.log` (the last 500 lines). Exit code 0: installed, unchanged or dry run;
1: refused or failed; 2: wrong usage.

## After the install

With transponder lines, set "Update channels" (Setup, DVB) to 4 or 5 (5 is VDR's default). VDR then adds the channels of
a transponder when it tunes one of its lines, also in its EPG scan. With the channels of a services group it reads the
PIDs when it tunes a channel. `svdrpsend LSTC` lists the channels (SVDRP, port 6419).

For a SAT>IP server (vdr-plugin-satip): the satellite lines carry `S<position>`. The plugin takes the `src` of the
request from the description of that source in VDR's `sources.conf` (a number at its start, else 1). It sends no stream ID
for DVB-S2 multistream and no PLS.

## Tests

`tests/clients/vdr/test_vdr_update.py`: sh, dash and BusyBox sh, against a local results folder and a fake `systemctl`.
