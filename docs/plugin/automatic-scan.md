# The automatic scan

The plugin has three ways to find out what a box receives:

| Scan type | What it does | Channel list |
|---|---|---|
| [Quick scan](#the-quick-scan) (default) | Tunes every transponder of the list, plus at most 20 new frequencies | Not touched |
| [Full scan](#the-full-scan) | enigma2's own service scan with network search | Changed, then put back |
| [Channel list of the box](#the-channel-list-of-the-box) | No scan; sends the last scan of the user | Not touched |

For the user: [Contribute scans](../users/contribute-scans.md#when-and-what). Code: `ScanJob` and `FullScanJob` in
`plugin.py`, and `scanlogic.py`.

## Why not enigma2's own scan

enigma2's service scan always changes the channel list:

- Python can only use `eComponentScan` (`lib/components/scan.h`). When a scan finishes, it always writes the result to
  `lamedb`. The class that holds the result in memory, `eDVBScan`, is not available to Python.
- The scan also adds the channels to `userbouquet.LastScanned` and can remove old channels.

So the default is a scan of our own.

## The quick scan

In the code this is the transponder check. It tunes the way Satfinder does. For every chosen position:

1. It takes a free tuner that can see the position (`allocateRawChannel`).
2. It tunes every transponder that `satellites.xml` lists there and waits at most 6 seconds for a lock. A lock on a carrier
   more than half the symbol rate away does not count.
3. It reads the FEC, system and modulation from the tuner, and the TSID and ONID from the SDT (at most 4 seconds).
4. Meanwhile it reads [what the provider broadcasts](what-is-uploaded.md#what-the-provider-broadcasts) about the
   transponder.
5. It tries [new frequencies](#new-frequencies).

The transponders with a lock go to `/etc/enigma2/channellistsupdate/scan.lamedb5`. The channel list and the bouquets are
never touched.

**Reading the provider** (`si.py`) uses section filters on the PAT and the NIT, on the demux of the raw channel. It ends
when the row of the transponder is there. Without the row it ends after 10.5 seconds, or after 20 seconds when nothing was
heard. An SDT that comes during that wait still counts; without one the IDs come from the row of the provider. When it is not possible on an image or tuner, the scan goes on without it.

### New frequencies

New frequencies are those that a NIT names and `satellites.xml` does not have. At most 20 are tried per scan, first the
ones never tried before (`tried.json`). Only a lock with an SDT counts. Not tried are frequencies on a carrier of the list,
in a band or polarization the list does not have there, or with a stream selection.
A cable or terrestrial frequency that can not exist is not tried either: outside 40-1100 MHz for cable or 40-900 MHz for terrestrial, or a
cable symbol rate outside 1-7.5 MBd.

### A scan that receives nothing

A scan that receives nothing at all, or nothing on a position where the last good scan did, is incomplete. The last good scan stays,
nothing is uploaded and a scheduled scan is tried again later. This also holds for the full scan. A position that was never received is a
normal result.

**A motor dish.** A position that a tuner only reaches with a positioner is skipped. With `positioner = yes` in `[scan]` it
is scanned, and its first transponder waits up to 60 seconds for the dish.

## Cable and terrestrial

Only with their [opt-in](what-is-uploaded.md#cable-and-terrestrial-opt-in). The quick scan then also checks the
frequencies of the provider or region set in a tuner, and those the network names.

**DVB-T2** goes only to a tuner that can receive it (`frontendIsCompatible`). Without one the frequencies are skipped and
counted in the result.

**"DVB-T or T2"** (system -1 in `terrestrial.xml`) is first tuned as DVB-T. Without reception the same frequency is tuned
once more as DVB-T2, when the tuner can do that. enigma2 itself only does this in its own service scan. The two tries count
as one frequency, and the result has the system the tuner reports.

- "DVB-T or T2" stands for the DVB-T and the DVB-T2 line with the same channel width and PLP.
- A DVB-T2 line with another PLP goes first. When it locks, "DVB-T or T2" is only tried as DVB-T2.
- Some drivers lock a DVB-T2 signal also as DVB-T, and only repeat what was asked, with every other value "auto". Then the system and
  the PLP come from the row of the provider. Without that row the generator does not count the system
  (`unmeasured` in `dvbgen/sources/lamedb.py`).

**A lock on nothing.** Some drivers report a lock where there is no signal, for example just after a switch from DVB-T to
DVB-C. So a cable or terrestrial lock only counts with a TSID, or with an SNR or signal strength above 0. The scan waits up
to 4 seconds for one of them. A satellite lock needs no signal value. For
every kind, a lock that is gone when the scan stops waiting counts only when it gave an ID.

### Tuners that receive cable or antenna, one at a time

The plugin reads what the tuner is set to and never changes it. The other kind goes to another tuner, or is skipped and
counted. `tuner_set_to` in `plugin.py` finds it out:

| Image | How the image tells |
|---|---|
| OpenATV | Does not show it: the image switches by itself. The scan checks every kind that is on, one after the other |
| OpenPLi, OpenViX | `isMultiType`. A "combined" tuner (`isCombined`) receives both, so all kinds that are on are checked |
| Another image | `isMultiType` with `/proc/stb/frontend/N/mode`, or `getType` of an FBC tuner |
| An image that does not tell | All kinds that are on are checked |

On OpenATV the plugin afterwards tunes one transponder of the kind the driver was on before (`TunerBack`). It does not do
this while the tuner is in use or something records.

What was skipped is in the message of the scan, in `state.json`, and on the screen *When and what*.

## The full scan

This is the scan type "Thorough: full scan". It uses enigma2's service scan with network search. So it also finds the
transponders that the provider announces. The channel list is put back afterwards:

1. **Backup.** It copies `lamedb`, `lamedb5`, `lcndb`, `bouquets.tv`, `bouquets.radio` and your own
   `userbouquet.LastScanned.*` to `/etc/enigma2/channellistsupdate/restore/`, with a checksum of every file. Then it
   writes the marker `restore-pending`. Without a complete backup, or without enough free space, it does not start.
2. **Scan.** It scans one position after the other, starting from the transponders in `satellites.xml`.
3. **Take the result.** It copies the lines of the chosen positions from the new `lamedb5` to `scan.lamedb5`.
4. **Restore.** It puts the files back, removes what the scan added (also a `lamedb5` or `lcndb` that was not there before), and reloads the
   channel list. When a file had a problem, the next try does only those files. Changes that someone
   else made meanwhile, for example through OpenWebif, are kept.
5. **Check.** Only when every checksum matches, the marker and the backup are removed.

Is the marker still there at the next start, for example after a power cut? Then the plugin restores first. Removing the
package does this too.

The plugin does not know which demux enigma2 uses during this scan. It opens the same two filters on every demux and only
listens.

The search for [new channels after an update](new-channels.md) uses the same backup and restore.

### Restore by hand

Only when the plugin can not do it. The log names the problem.

1. Stop the GUI: `init 4`.
2. Run `python3 /usr/lib/enigma2/python/Plugins/Extensions/ChannelListsUpdate/scanlogic.py restore`.
3. Start the GUI: `init 3`.

Does step 2 fail? Then do this instead of step 2:

1. Copy `lamedb`, `lamedb5`, `lcndb`, `bouquets.tv` and `bouquets.radio` from
   `/etc/enigma2/channellistsupdate/restore/` to `/etc/enigma2/`.
2. Remove `/etc/enigma2/userbouquet.LastScanned.*`. Did you have one before the scan? Copy it back from the same folder.
3. Remove `/etc/enigma2/channellistsupdate/restore/restore-pending`.

## The channel list of the box

The scan type "No scan: the box's channel list" sends `/etc/enigma2/lamedb5`: the result of the last scan of the user.

A box on which no tuner has a satellite set did not scan that list itself. It was copied from another box or a settings
package. The upload is then refused. With the opt-in for cable or terrestrial, only that part is sent.

The command line can not ask enigma2 about the tuners. So the plugin saves their positions in `state.json`. While they are
unknown, the channel list is sent.

## When a scan runs

A scheduled scan starts only when all of this is true:

- it is the scheduled time or later, and within the [time window](#time-window);
- the box has been in standby for 150 seconds, and enigma2 has run for 10 minutes;
- nothing records;
- no record, zap or power timer starts during the expected time of the scan, or within a minute after it.

A recording that starts, or leaving standby, stops the scan. It is tried at most three times per scheduled time.

The expected time is:

| Scan | Per transponder | Extra |
|---|---|---|
| Quick | 17.5 seconds, or 11 when the providers can not be read | 20 new frequencies and 5 minutes |
| Quick, "DVB-T or T2" on a tuner with DVB-T2 | 7 seconds more | |
| Full | 40 seconds | 5 minutes |

**Scan now** stops live TV for the scan and plays it again afterwards. It shows the progress; closing the screen stops the
scan. It does not start while something records, or when a timer starts within the expected time.

## Time window

`window` is in `[scan]` and in `[satellites]`, in minutes. On the screens it is one choice, **Catch up a missed time**.

- **0** (the default): a missed time is caught up as soon as the conditions allow it, at any time of day.
- **1 to 720**: the job only starts within that many minutes after the scheduled time. Otherwise it waits for the next
  scheduled time.

A window may run past midnight or the end of the week. It decides when a job starts, not how long it runs. The scheduler
reads the settings at every check, so a change counts without a GUI restart.
