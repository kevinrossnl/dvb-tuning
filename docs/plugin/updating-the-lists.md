# Updating the lists on the box

The plugin downloads the lists of this project, checks them and installs them in `/etc/enigma2/`. enigma2 reads a list
there before the one of the image. The list of the image in `/etc/tuxbox/` is never changed.

This is off until the user says yes to the first question or switches it on in Update lists. For the user:
[Update lists](../users/update-lists.md). Code: `clients/common/channel_lists_update.py`.

## Settings

In the section `[satellites]` of `channellistsupdate.conf`:

| Key | Default | Meaning |
|---|---|---|
| `schedule` | `off` | `off`, `weekly` or `daily` |
| `weekday`, `time` | a random moment per box | When the update runs. 0 is Monday |
| `window` | `0` | Minutes after `time` in which it may start; 0 is always. See [Time window](automatic-scan.md#time-window) |
| `source` | `results:formats/enigma2/satellites.xml` | branch:path of the list; the other lists are next to it |
| `cables`, `terrestrial`, `atsc` | `yes` | Update that list too, on a box with a tuner for it |
| `whats_new` | `yes` | The short note on the TV after an update |
| `report_problems` | `no` | The notice of a failed [self-test](self-test-json.md#report-problems) |
| `new_channels` | `no` | [Search the new transponders](new-channels.md) and add the channels |

No token and no upload settings are needed.

## Download

- The files come from `raw.githubusercontent.com` without a token. These requests do not count for GitHub's API limit.
  Only on a 404, and only with a token set, the contents API is asked.
- Nothing larger than 2 MB is read.
- Every file must match the `SHA256SUMS` next to it. When the branch changed between the two downloads, both are
  downloaded once more.
- For the default source a missing or unreadable `SHA256SUMS` is an error, and nothing is installed. A source of your own
  may come without it. It then only gets the content checks, and the tool says so.

**When it fails.** A failure that may pass is tried again after 15, 30 and 60 minutes, within the window. Examples are the
network, the rate limit, a server error, or a branch that is just being published. A file that fails the checks waits for
the next scheduled time.

## Checks

Nothing is replaced before all checks pass.

**The form of every list:** well-formed XML in plain UTF-8, without a DOCTYPE or entities.

| List | Must have |
|---|---|
| `satellites.xml` | At least 50 satellites, each with a name and a position from -1802 to 1802 |
| `cables.xml`, `terrestrial.xml` | At least 10 networks, each name once, and nothing that enigma2 would skip |
| `atsc.xml` | At least 3 lists, and the list that is set in a tuner |

**The values of `satellites.xml`:**

| Value | Range |
|---|---|
| Frequency | 2.5-4.9 GHz, 10-14.5 GHz or 17.3-31 GHz |
| Symbol rate | 50 kS/s to 100 MS/s |
| Polarization, FEC, system, modulation | 0-3, 0-15, 0-1, 0-5 |
| MIS, PLS code, PLS mode | -1 to 255, 0 to 262143, 0-3 |
| T2MI PLP, T2MI PID | -1 to 255, 0 to 8191 |

In the other lists every attribute that enigma2 reads must be a whole number within a wide range.

These rules are for the download. A list that is already on the box is read in the encoding it declares, up to 4 MB. The
`cables.xml` of OpenATV declares iso-8859-1, for example.

## A list that differs too much

The new list is compared with the one enigma2 reads now. It is not installed when:

- more than 10% of the positions or networks are missing;
- it has more than 25% fewer transponders; or
- it has more than twice as many transponders.

A list of chosen countries or positions is small, so there one less would soon be more than 10%. For such a list the same limits
therefore apply to the **whole** list of the project: its numbers in `index.json` now, against those at the last update (`whole`
in `state.json`). A mistake in one single country or position can get through.

This stops a broken list. A scheduled update only reports it. "Update now" asks with the numbers, and `--force` on the
command line installs it anyway. One refused list does not stop the others.

**Only lists of this project are compared.** The tool knows them by the checksum in `state.json`, or by the marks of the
shell script. The list of the image is often years old and uses other names. So the first installation gets all other
checks, but not this one. The results workflow makes the same comparison before it publishes
(`scripts/checks/previous.py`).

## Install, backup and restore

- The new file is written next to the old one and then moved into place. A power cut never leaves half a file.
- The file of ours that is replaced becomes `/etc/enigma2/channellistsupdate/<file>.previous`.
- A file that is not ours, but of the user, is kept once as `<file>.own`. That copy is never overwritten.
- A download that only differs in the line "File created on" is "unchanged". Nothing is installed, and `.previous` stays.

| Restore | What it does | Command line |
|---|---|---|
| Restore the previous satellites.xml | Swaps the list with `.previous`; twice goes back again | `--restore-satellites previous` |
| Use the list that came with the box again | Removes our file, so enigma2 reads the one of the image | `--restore-satellites image` |
| Put your own satellites.xml back | Puts `.own` back | `--restore-satellites own` |

`--restore-cables`, `--restore-terrestrial` and `--restore-atsc` do the same for the other lists. A list that the [shell
script](../../clients/shell/README.md#where-it-writes-backup-and-restore) installed is known to the plugin, and the other
way round. Both give back the user's own list, whichever came first.

When the file of the image is newer than the installed one, the status line says so. Nothing changes by itself.

## The GUI restart

enigma2 reads the lists when the GUI starts. One restart loads every list that waits. The plugin restarts the GUI, not the
box, and only when all of this is true:

- the box is in standby;
- nothing records, streams to another device (port 8001 or OpenWebif), or is paused by standby;
- no recording, zap or power timer starts soon;
- no job runs in enigma2, such as a backup, a software update or an EPG import;
- the time is within the window.

Afterwards the box goes back to standby without waking the TV. When the restart can not happen, the new file waits. The
status and the self-test say so. A restart by the user uses the new file too.

After "Update now" or a restore the plugin asks to restart. Yes goes through enigma2's `TryQuitMainloop`, which checks
recordings and jobs itself.

## What's new

There are two sources, and the screen shows them one below the other.

**For this box** (`own_changes`). At an installation the tool compares the list the box had with the new one. It only looks
at the positions, regions and providers set in the tuners.

- It counts a transponder that came or went, or that has another symbol rate, system, modulation or stream.
- It does not count a move within 2 MHz (cable and terrestrial 1 MHz), another FEC, or a value that was "auto" on one
  side.
- It does not compare with a list that is not of this project, or with a region that was split.
- The result is kept in `state.json` until it was shown, and adds up over several updates.

**For everyone.** The tool reads `metadata/<type>-changes.json` of the results branch, at most 256 KB. See [What
changed](../data/changes.md). When it is missing, only the counts are shown. After another choice of countries only the
countries in both lists are counted.

**The note on the TV** (`show_own_changes`) comes 8 seconds after the box leaves standby, for 10 seconds. It has at most
three satellites or regions "and N more". It is drawn over live TV only, and takes no key. A recording in the background
does not stop it. A box that was in deep standby does not show it.

## cables.xml and terrestrial.xml

They are updated together with `satellites.xml`: the same schedule, checks, backup and restart. The differences:

- **Only with a tuner for it.** The tuners come from `/proc/bus/nim_sockets`: `Type: DVB-C`, `DVB-T2`, and the `Mode n:`
  lines of multi-standard tuners. Without one, nothing of that list is shown, downloaded or installed.
- **The region or provider of a tuner** is kept when its name changes. See [The region or provider of a
  tuner](region-choice.md).

## atsc.xml

The plugin updates `atsc.xml` on a box with a tuner for ATSC or QAM-B cable (North America, South Korea). It works like the
other lists, but there are no countries to choose: always the whole file, about 150 KB. How such a tuner is recognised:
[ATSC](../how-it-works/atsc.md#on-the-box).

## Lists per country and per position

With an `index.json` next to the lists, the update only takes the chosen countries and positions (`list_from_index`). Each
part is checked against the index. The exact counts of the index replace the minimum numbers of entries. Only lists of the same choice
are compared with each other. When the index can not be read for a moment, the box keeps its list and tries again later.

The rules: [Lists per country](../how-it-works/lists-per-country.md).

## Command line

```
channel-lists-update --update-satellites --update-cables --update-terrestrial --update-atsc
```

| Option | What it does |
|---|---|
| `--dry-run` | Download and check, install nothing |
| `--force` | Install a list that differs too much |
| `--satellites-source branch:path` | Another source |
| `--positions`, `--countries`, `--cable-countries`, `--terrestrial-countries`, `--search-lists` | The choice, for this run |
| `--save-lists` | Save that choice instead of updating |
| `--all-lists` | The full lists, this once |
| `--suggest-lists` | Show the proposal and why |
| `--pretend-tuner cable` | With `--dry-run` only: act as if the box had that tuner |

The command line does not restart the GUI. `channel-lists-update --help` has every option.
