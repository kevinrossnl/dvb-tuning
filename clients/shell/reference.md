# Reference of `channel-lists-update.sh`

Every detail of the script, for people who maintain it or build it into an image. How to install and use it:
[README](README.md).

## Options

Options may come before or after the command.

| Option | Meaning |
| --- | --- |
| `-l LISTS` | `auto` (the default): the lists for the tuners of the box. Or `satellites`, `cables`, `terrestrial`, `atsc`, `all`, or several with commas. A list you name is also installed without a tuner for it |
| `-c COUNTRIES` | The countries of the cable and terrestrial lists: `nl,de`, `auto` or `all` |
| `-C`, `-T` | The same for only `cables.xml`, or only `terrestrial.xml` |
| `-p POSITIONS` | The satellites: `19.2E,13.0E`, `auto`, `all`, or a range such as `30W-45E` or `60W-75E` |
| `-e` | Extended search lists in a `cables.xml` of chosen countries |
| `-n` | Download and check, change nothing |
| `-f` | Install a list that differs a lot |
| `-q` | Only the log file, no output |
| `-k` | Allow a download without a check of the certificate. Not recommended |
| `-u URL` | Another folder with the lists |
| `-s DIR` | A local folder with the lists. Its `SHA256SUMS` is checked when it is there |
| `-d DIR` | Where the lists go |

**Exit code:** 0 is installed, unchanged, nothing to do or a dry run. 1 is refused or failed for at least one list. 2 is
wrong usage.

**Two more commands:** `countries [cables|terrestrial]` shows what the results have. `proposal` is for the lite plugin: the
same as `suggest`, without a download.

The log keeps the last 500 lines. Two runs at the same time are not possible.

## Which lists: the tuners of the box

With `-l auto` the script reads the tuners from `/proc/bus/nim_sockets`, as enigma2 does. It looks at the `Type:` line of a
tuner, and at the `Mode n:` lines of a multi-standard tuner:

| The line starts with | List |
| --- | --- |
| `DVB-S` | `satellites.xml` |
| `DVB-C`, `J83` | `cables.xml` |
| `DVB-T` | `terrestrial.xml` |
| `ATSC`, or QAM-B cable (`J83B`, `DVB-C ANNEX B`, `QAM-B`) | `atsc.xml` |

A `DVB-C` tuner also counts for `atsc.xml` when ATSC is switched on for it in the tuner setup. With the example below the
script handles all three main lists:

```
NIM Socket 0:
	Type: DVB-S2
	Name: BCM4506 (internal)
NIM Socket 1:
	Type: DVB-T2
	Mode 0: DVB-T2
	Mode 1: DVB-C
	Name: Si2168 (internal)
```

The script looks again at every run, so a weekly job follows a changed tuner.

- **No tuner lines**, for example on a very old image: only `satellites.xml`, with a note. Every enigma2 reads that file.
- **Tuners, but none of these**, for example only ISDB-T: nothing to update, exit code 0.
- **`-l all`**: the three lists every image has. `atsc.xml` only with a tuner for it, or when you name it.

## Lists per country and position

The project also publishes the lists in parts. The script takes only what the box needs, the same choice as the plugin. See
[Lists per country](../../docs/how-it-works/lists-per-country.md).

- **Countries, `auto`** (the default): the country of the region or provider set in a tuner, else of the time zone.
- **Positions, default:** all. On a weak box (MIPS, or less than 512 MB of memory) only the positions of the tuners.
- **Search lists, default:** only CableBruteforce Kurz.

How it works:

1. The script downloads `index.json` and checks it against `SHA256SUMS`.
2. It downloads the chosen parts and checks each against the index. For this it needs `sha256sum`, `openssl` or `lua`.
3. It puts them together with `awk`, in RAM.

The exact counts of the index replace the [minimums](#what-it-checks). A region or provider set in a tuner is always in the list. Only
lists of the same choice are compared with each other; the choice is kept next to the list as
`<file>.channel-lists-update.selection`, and with chosen countries or positions the numbers of the whole list as `<file>.channel-lists-update.whole`.
Without an index the script takes the full list.

**A region or provider with another name** in the new list is looked up in the table of names of the project. The list then
has it under both names, so the tuner keeps working. Details: [the shell script and the lite
plugin](../../docs/plugin/region-choice.md#the-shell-script-and-the-lite-plugin).

## What it checks

Nothing is installed before all of this passes, for each file.

**Checksum.** The download must match `SHA256SUMS`. For the default source a missing checksum is an error. So is an image
without `sha256sum`, `openssl` or `lua`. A folder of your own (`-u` or `-s`) may come without `SHA256SUMS`. The log then says
"only the content was checked".

**Form.** At most 2 MB, UTF-8, starts with `<?xml`, no DOCTYPE or entities, and a complete root element.

| List | Content |
| --- | --- |
| `satellites.xml` | At least 50 satellites, each with a name and a position from -1802 to 1802. Every transponder is inside a satellite, with a frequency in the S/C, Ku or Ka band, a symbol rate of 50000 to 100000000 and a polarization of 0 to 3 |
| `cables.xml` | At least 10 providers, each name once. Every transponder has a frequency and a symbol rate |
| `terrestrial.xml` | At least 10 regions, each name once. Every transponder has a centre frequency |
| `atsc.xml` | At least 3 lists, each name once. Every transponder has a frequency. The list set in a tuner must be in it |

The script reads line by line, with one element per line as the project writes it. It has no XML parser and does not check
other values, such as FEC and modulation. The plugin does.

**Deviation.** The new list is compared with the one enigma2 reads now. These are the limits of the plugin, and `-f`
installs anyway. Refused is:

- more than 25 % fewer transponders, or more than twice as many;
- more than 10 % of the satellites (by position), providers or regions missing.

Only a list of this project is compared: one that the script or the plugin installed. The list of the image is often years
old and uses other names. So the first update installs without `-f`, after all other checks, and keeps the original.

The download lands in `/tmp` (RAM). Only a checked file goes to the flash.

## Certificates: curl or GNU wget

The script uses `curl` when it is there, otherwise GNU `wget`. Both check the certificate of the server. BusyBox `wget` can
not, so the script refuses it unless you give `-k`.

- **The certificates** come from the bundle of the image: `/etc/ssl/certs/ca-certificates.crt`,
  `/etc/pki/tls/certs/ca-bundle.crt` or `/etc/ssl/cert.pem`. The script names that file to curl and wget, because on some
  images curl does not find it. `SATUPD_CA=none` leaves the choice to the program.
- **A server that does not answer** ends the run: curl after 120 seconds, `wget` after 150 seconds where the image has
  `timeout`. `SATUPD_DL_TIMEOUT` changes that. Every file is tried once.

## Cron

`cron` adds one line to root's crontab: a weekly run with `-q`, at a random day and time between 01:00 and 06:00. So not
every box asks GitHub at the same minute.

- **Options** given with `cron` go into the line: `-l`, `-u`, `-d`, `-k`, `-c`, `-C`, `-T`, `-p` and `-e`. `-f` never does:
  a large change waits for a run by hand.
- **A value with spaces, quotes or `%`** can not go into a cron line. Put it in the [settings
  file](README.md#settings-file).
- **The marker** at the end of the line, `# channel-lists-update.sh`, is how `cron`, `uncron` and `status` find the job.
  Other lines stay.

On some images there is no cron:

- **VTi** has no `crontab` and no `crond`. `cron` and `uncron` say "not available on this image" and change nothing.
- **OpenPLi 7.3** has a `crontab`, but no `crond` and no folder for it. `cron` says so and exits with 1.

Run the script by hand there, for example after an image update.

The cron line of the plugin's command line is another one: `clients/common/channellistsupdate.cron.example`. See
[Configuration](../../docs/maintainers/configuration.md#receiver-side).

## Per image, in detail

"Source" means read in the code of enigma2. "Test" is a run on a box. "Derived" is concluded from related code, because
the enigma2 of that image is closed source.

| | OE-A (OpenATV, OpenPLi, OpenViX, ...) | VTi | DreamOS | Other / older images |
| --- | --- | --- | --- | --- |
| Recognised by | `/usr/lib/enigma.info` or `/etc/enigma.info`, else the name in `/etc/image-version` or `/etc/issue` | `/etc/vtiversion.info` | `/var/lib/dpkg/status` (dpkg instead of opkg) without `enigma.info` | none of these |
| Where enigma2 reads the lists | `/etc/enigma2/<file>` when it exists, else `/etc/tuxbox/<file>`, for all three files (source: `eDVBDB::readSatellites`, `readCables`, `readTerrestrials` in `lib/dvb/db.cpp` of OpenATV and OpenPLi) | `/etc/tuxbox/<file>` (derived: VTi is closed source; the enigma2 code it comes from reads only `/etc/tuxbox/<file>`) | `/etc/tuxbox/<file>` (derived: DreamOS's enigma2 is closed source; the last open Dream Multimedia code reads only `/etc/tuxbox/<file>`) | `/etc/tuxbox/<file>`, the file every enigma2 reads |
| Script writes | `/etc/enigma2/<file>` | `/etc/tuxbox/<file>` + `.orig` | `/etc/tuxbox/<file>` + `.orig` | `/etc/tuxbox/<file>` + `.orig` |
| Tuners (which lists `auto` handles) | `/proc/bus/nim_sockets` with `Type:` and `Mode n:` lines (source: `NimManager.py`; test: OpenATV 8.0.1) | the same format (derived from the same code) | the same format (derived from the open Dream Multimedia `NimManager.py`) | the same format |
| Download | curl or GNU wget (test: OpenATV 8.0.1 has GNU wget) | often only BusyBox wget: install curl or use `-k` (not tested) | curl or wget of the image (not tested) | curl, GNU wget, or BusyBox wget with `-k` |
| GUI restart (said in the log) | `/sbin/init 4; sleep 3; /sbin/init 3` | `/sbin/init 4; sleep 3; /sbin/init 3` | `systemctl restart enigma2` | `/sbin/init 4; sleep 3; /sbin/init 3` |
| Cron | `crontab` and `crond` (test: OpenATV 8.0.1 and 6.4, OpenPLi 9.2) | no `crontab` and no `crond` (test: VTi 16): `cron` says so, run the script by hand | `crontab` of the image (not tested) | when the image has `crontab` |
| Tested on a box | OpenATV 8.0.1, 7.6 and 6.4, OpenViX 6.9, OpenPLi 9.2 (Vu+ Solo4K) | VTi 16 (Vu+ Solo4K) | not yet | not yet |

## Testing, in detail

First do the steps in [Testing on a box](README.md#testing-on-a-box). Then look at this:

- **OE-A:** `status` says "OE-A image" and `/etc/enigma2`. After the update `/etc/tuxbox/<file>` is unchanged; compare its
  `md5sum`. `restore` removes the files in `/etc/enigma2`.
- **VTi:** `status` says "VTi" and `/etc/tuxbox`. After the update `<file>.orig` has the list of the image. `restore` puts it
  back and removes `.orig` and `.bak`. `cron` says that it is not available.
- **An image with only BusyBox tools:** `status`, the update and `restore` run without an error about a missing tool. The
  script does not need `head -c` or the `command` builtin, which some images miss.
- **Every image:** run the update twice; the second run says "unchanged". Restart the GUI and open a channel scan to see the
  new lists. Try `cron` and `uncron`, with `crontab -l` in between.

To try it without touching the files of the box, set `SATUPD_ROOT=/tmp/fake`. Every path is then under `/tmp/fake`. First
copy `/etc/tuxbox`, `/etc/enigma2/*.xml`, `/proc/bus/nim_sockets` and the file that tells the image to that folder.

The tests on a PC cover every image with a fake file system: `tests/clients/shell/test_update_script.py`.

## Shared functions: `lists-common.sh`

`lists-common.sh` has the functions that the scripts for enigma2 and [Neutrino](../neutrino/README.md) share: the log, the
download, the checksums, and copying a file whole or not at all.

A release has `channel-lists-update.sh` as one file. `bundle.sh` makes it: it puts the functions in place of the lines
between `# BEGIN lists-common.sh` and `# END lists-common.sh`. A copy of the script without `lists-common.sh` next to it
stops with "lists-common.sh not found".
