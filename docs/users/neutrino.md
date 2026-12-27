# Neutrino receivers

The script `channel-lists-update-neutrino.sh` keeps the scan lists of a Neutrino box up to date. It works on gui-neutrino,
neutrino-ddt and neutrino-tangos, and has a small menu in Neutrino. It does not scan and sends nothing back. To find
channels you use Neutrino's own channel search.

The lists are `satellites.xml`, `cables.xml` and `terrestrial.xml` in `/var/tuxbox/config`. On the Yocto images of
tuxbox-neutrino this is `/etc/neutrino/config`; the script finds it. They have the same transponders as the enigma2 lists,
in [Neutrino's format](../data/formats/neutrino.md).

## Install

Everything comes as one archive for `/var/tuxbox/plugins` (the folder of Neutrino's own plugins, writable on every
image; on the Yocto images of tuxbox-neutrino `/etc/neutrino/plugins`):

```sh
cd /var/tuxbox/plugins
curl -fsSL -o /tmp/cl.tar.gz https://github.com/kevinrossnl/dvb-tuning/releases/latest/download/channel-lists-update-neutrino.tar.gz
tar -xzf /tmp/cl.tar.gz && rm /tmp/cl.tar.gz
chmod 755 channel-lists-update-neutrino.sh
```

| file | what |
|------|------|
| `channel-lists-update-neutrino.sh` | the script |
| `lists-common.sh` | functions the script needs (download, checksums, log), shared with the enigma2 shell script |
| `channel-lists-update.lua`, `channel-lists-update.cfg` | the menu "Channel Lists Update" in Neutrino's service menu and plugin list |
| `channellistsupdate-neutrino.cron.example` | a cron line, if you prefer to write it yourself |

"curl: (60) SSL certificate problem": the curl of some images (NI, neutrino-tangos) does not look for the certificates
where the image has them. Name them: `curl --cacert /etc/ssl/certs/ca-certificates.crt -fsSL -o /tmp/cl.tar.gz ...`. The
script does this by itself.

After the first copy, reload the plugins (service menu, "Reload plugins") or restart Neutrino to see the menu.

### Checksums

The script reads the checksum of a list with `sha256sum`, else with `openssl`, else with the `lua` of the image. The NI
image for the Coolstream boxes has only Lua: there it takes about 7 seconds for `satellites.xml` and 17 for `cables.xml`.
Without any of the three the default source is refused.

### https and certificates

The script uses `curl` when the image has it, otherwise `wget`. GNU wget and curl check the certificate of GitHub.
Without certificates on the box (no `ca-certificates`) curl fails and says why.

**BusyBox wget does not check the certificate.** Anyone between the box and GitHub could give it another file and
checksum. The script therefore refuses BusyBox wget. Install curl when your image has a package for it. `-k` allows
BusyBox wget anyway; that is not recommended.

## Use

```sh
cd /var/tuxbox/plugins
./channel-lists-update-neutrino.sh countries         # the countries of terrestrial.xml
./channel-lists-update-neutrino.sh countries gb      # the regions of a country, per part when it has parts
./channel-lists-update-neutrino.sh -c nl             # choose the country (kept) and update the lists
./channel-lists-update-neutrino.sh -c nl,de          # two countries in one terrestrial.xml (a border area)
./channel-lists-update-neutrino.sh -c auto           # the country of your scan settings or time zone
./channel-lists-update-neutrino.sh -C nl -P auto     # only Dutch cable providers, only the satellites set up
./channel-lists-update-neutrino.sh                   # update with the choices kept before
./channel-lists-update-neutrino.sh status            # settings, installed lists, backups, cron job
./channel-lists-update-neutrino.sh previous          # the previous lists back (once more: undo)
./channel-lists-update-neutrino.sh original          # the lists of the image back
./channel-lists-update-neutrino.sh cron              # check weekly (uncron removes the job)
./channel-lists-update-neutrino.sh -h                # every option
```

In Neutrino, open "Channel Lists Update" in the service menu or the plugin list. There you can update now, choose the
country of `terrestrial.xml`, see the settings and the installed lists, and put back the previous lists or those of the
image. Each action says how it went, for example "Lists updated." or "Failed: ...".

## What an update does

1. **Download.** The script downloads `satellites.xml`, `cables.xml` and the `terrestrial.xml` of your country into RAM
   (`/tmp`). They come from `formats/neutrino/` of the
   [results branch](https://github.com/kevinrossnl/dvb-tuning/tree/results/formats/neutrino).
2. **Check.** Every list must match its checksum and must be complete and readable for Neutrino. When one chosen list
   fails, nothing is installed.
3. **Compare.** A list that only has another date stays as it is. A list with more than 25% fewer transponders, or more
   than twice as many, than the one this script installed before is refused. `-f` installs it anyway.
4. **Replace.** The list of the image is kept once as `<list>.xml.orig`, the previous version as
   `<list>.xml.channel-lists-update.bak`. After a power cut you have the old list or the new one, never half of one.
5. **Reload.** The script asks Neutrino to read the lists again (`pzapit -c`). The box never reboots.

Good to know:

- The first install is not compared with the list of the image. Nor is a list of another choice of countries or
  satellites.
- Is the flash too small for all new lists at once? Then they are installed one at a time. A list that does not fit stays
  as it was, and the last line says so.
- Added, removed or renamed entries only show in the scan menu after a restart of Neutrino. The script says so when that
  is the case. `-R restart` restarts Neutrino through its web interface instead; Neutrino refuses that while it records.

The limits the lists are checked against: at least 50 satellites, at most 255 cable providers and at most 239 terrestrial
regions. More: [the format](../data/formats/neutrino.md#limits-positions-of-cable-and-terrestrial-entries).

### Country and parts

`terrestrial.xml` holds the regions of one country (`nl`, `de`, ...) or `generic`, the lists meant for any country
(brute force and band lists). `-n` with any choice of country or part only shows what would happen.

Neutrino can not hold more than 239 regions in one file. A country with more is published in parts: `gb-1`, `gb-2`, and
so on. Then choose the part with your transmitter. `countries` says which countries come in parts, and `countries gb`
shows the first and the last region of each part.

**Several countries** (`-c nl,de`) are put together in one `terrestrial.xml`, in the order given. Together they keep to
the 239 regions of Neutrino: above that nothing is installed. A region name that both countries have gets " (2)",
because Neutrino finds a region by its name.

**`-c auto`** looks for the country once and keeps what it found (`COUNTRY=nl`), so later runs do not change it:

1. the region or provider chosen in Neutrino's scan menu (`terrestrialName` and `cableName` in `scan.conf`), when it is
   one of the image's own lists (German DVB-T2 regions; Ziggo, Kabel Deutschland and so on) or of a country installed by
   this script. The first entry of a list says nothing, because Neutrino fills that one in by itself;
2. else the time zone, when the image can tell its country. NI and neutrino-tangos can not (their zone is `CET`), and a
   zone that Neutrino's menu gives for several countries (Dublin, Lisbon and London) is not used.

It says what it found and why. Finding nothing, it leaves `terrestrial.xml` as it is and asks for `-c`. In the menu:
"Proposal" at the top of the countries.

**After a change of country** the region set in Neutrino's scan menu may not be in the new list; the script says so.
Choose the region again there, or Neutrino takes the first one.

Without a chosen country `terrestrial.xml` is left as it is. `cables.xml` is one file today; if
it is ever split (above 255 providers) the script asks for a part with `-p N`.

### Countries of cables.xml

`-C nl` (or `-C nl,de`) installs only the cable providers of those countries; `generic` has the search lists for any
network, `-C all` (the default) is the whole list.

On neutrino-ddt with a cable **and** a terrestrial tuner you need this choice. It can only tell 256 entries of both lists
together apart, and the whole `cables.xml` takes most of them. The script warns above 256.

### Satellites

`-P` keeps only some satellites in `satellites.xml`: `-P auto` those set up in Neutrino (`zapit/frontend.conf`),
`-P 19.2E,13.0E` these positions, `-P 30W-45E` a range, `-P all` (the default) everything. A satellite that is set up in
Neutrino always stays in the list: Neutrino can otherwise forget its settings. Set up a new satellite with the whole
list (`-P all`), then go back to `auto`.

### Which lists

Neutrino reads `cables.xml` only when the box has a cable tuner and `terrestrial.xml` only with a terrestrial tuner. By
default (`-o auto`) an update therefore handles the lists for the tuners in `/proc/bus/nim_sockets`, and says which lists
it left alone. A multi-standard tuner counts for each of its modes.

The Coolstream boxes do not have that file. There the script looks at what is set up in Neutrino. It updates only
`satellites.xml` when every tuner has a satellite, and there is no provider or region in the tuner setup, the scan menu or
the channel list. In any other case it handles all three lists. `status` says what an update does.

Do you connect a cable or an antenna to such a box for the first time? Run the script once with `-o all`.

`-o satellites`, `-o cables,terrestrial`, `-o all`: these lists, also without a tuner for them (with a note; also in
the settings file as `LISTS=satellites`). Choosing a country in the menu updates `terrestrial.xml` this way.

### Settings file

`channel-lists-update-neutrino.conf` in Neutrino's configuration folder (`/var/tuxbox/config`, or
`/etc/neutrino/config` on tuxbox-neutrino; `status` names it), lines of `KEY=value`; only these keys are read, nothing in it
is executed. `-c`, `-C`, `-P` and `-p` write their choice there once every list has passed its checks.

| key | default | what |
|-----|---------|------|
| `COUNTRY` | none | country (and part) of terrestrial.xml, or several (`nl,de`); `auto`: replaced by the country found |
| `CABLE_COUNTRIES` | `all` | countries of cables.xml |
| `POSITIONS` | `all` | satellites of satellites.xml: positions, a range or `auto` |
| `CABLE_PART` | none | part of cables.xml, when it is published in parts |
| `LISTS` | `auto` | the lists to keep up to date: `auto` (those for the tuners of the box), `all`, or some of `satellites,cables,terrestrial` |
| `RELOAD` | `zapit` | after a change: `zapit` (pzapit -c), `zapit-bg` (the same, without waiting), `restart`, `none` |
| `WEBIF` | `http://127.0.0.1` | Neutrino's web interface, for `restart` |
| `URL` | the results branch | the folder with the lists (a mirror of `formats/neutrino/`) |
| `SOURCE` | none | a local folder with the lists instead of a download |

### Weekly from cron

`channel-lists-update-neutrino.sh cron` adds a weekly job to root's crontab; `uncron` removes it. The day and the time
(between 01:00 and 06:00) are chosen at random once, so that not every box asks GitHub at the same moment. The job only
writes to the log.

`busybox crond` must run on the box: some images start it only when it is enabled. Without a `crontab` command `cron` says
that cron is not available and changes nothing. Other lines of the crontab stay. The job is found by its marker at the
end of the line, `# channel-lists-update-neutrino.sh`.

## Going back

- `previous` swaps every list with its backup: the version before the last update is back, and running it again
  brings the newest back. A backup that is incomplete (a full flash, a power cut) is never put back.
- `original` puts the image's lists back (`<list>.xml.orig`) and removes the backups; a list the image did not have
  is removed. Both handle all three lists (whatever the tuners), or those of `-o`.

The weekly job installs the newest lists again after `previous` or `original`; the script says so. `uncron` stops it.

Neutrino forgets the settings (DiSEqC) of a satellite that is not in the `satellites.xml` it started with, the next time
it stops. After `original` with an image's list of only a few satellites, set up the others again when you need them.
Other plugins that write `satellites.xml` (such as "Settings Updater") replace this list too, with the same effect: run
the update again before you restart Neutrino.

## Testing with a copy of the lists

You can also use a copy of `formats/neutrino/`, for example on a box without internet:

- `-s DIR` reads the lists from a folder on the box: a copy of `formats/neutrino/` of the results branch, or the
  unpacked `neutrino.tar.gz` of that folder. Copy it to the box with scp, for instance to `/tmp/neutrino`. Then run
  `./channel-lists-update-neutrino.sh -s /tmp/neutrino -c nl`.
- `-u URL` downloads from another address that serves the same folder (a mirror, or a web server on your computer:
  `python3 -m http.server` in the folder, then `-u http://<computer>:8000`).

The checks are the same as for the default source, except that a missing `SHA256SUMS` is only noted (for the default
source it stops the update).

## Exit codes and log

- 0: installed, unchanged, skipped (no country chosen) or a dry run (`-n`).
- 1: refused or failed; the log says why. Every list is as it was, unless the last line says "updated: ...; not updated:
  ...", or `previous` or `original` could not put a list back.
- 2: wrong usage.

The log is `/tmp/channel-lists-update-neutrino.log`, with the last 500 lines.

## Not there yet

- It does not send scans back, as the enigma2 plugin does.
- Tested in a fake file system with sh, dash and BusyBox sh (`tests/clients/neutrino/`), also with the tools of NI
  (a BusyBox `head` without `-c`, a `sh` without the `command` builtin, `openssl` or only Lua instead of `sha256sum`); the menu is
  tested against stand-ins of Neutrino's Lua functions. Reports from real boxes (which image, which fork) are welcome:
  [Test and report a problem](test-and-report.md).
- Older Neutrino versions (Coolstream "neutrino-hd") were not checked; neutrino-ddt has no `/control/restart`, there
  `-R restart` falls back to `pzapit -c`.
