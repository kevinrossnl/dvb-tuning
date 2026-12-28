# Architecture of the plugin

The plugin does two jobs:

1. **It keeps the lists up to date.** No account needed. See [Updating the lists on the box](updating-the-lists.md).
2. **It contributes scans.** Optional, off by default. See [What is uploaded](what-is-uploaded.md).

## Three layers

| Layer | Files | Needs enigma2 |
|---|---|---|
| Screens, timers and tuners | `plugin.py` | Yes |
| Logic | the other modules of `clients/enigma2/plugin/ChannelListsUpdate/` | No |
| Downloads, checks, uploads and the command line | `clients/common/channel_lists_update.py` | No |

Only `plugin.py` imports enigma2. Everything else runs on a PC, so the tests can call it directly. Put new logic in one of
the lower layers.

## The modules

| Module | What it does |
|---|---|
| `plugin.py` | The screens, the scheduler, the scan jobs, the tune test and the GUI restart |
| `layout.py` | Which lines, labels and explanations a screen has; for the TV and the phone page |
| `scanlogic.py` | Schedules, the state of a scan, dishes, dates, backup and restore of the full scan |
| `si.py` | Reads what a provider broadcasts about a transponder |
| `webconfig.py` | The settings page for the phone, and the sign-in with GitHub |
| `selftest.py` | The self-test, the report and its JSON |
| `changes.py` | The texts of "What's new" |
| `regionchoice.py` | Keeps the region or provider of a tuner when the names change |
| `tuninglists.py` | Makes the lists from the JSON draft; only with the test setting `json_draft` ([JSON test](json-test.md)) |
| `countries.py` | The countries, and the country of the box |
| `i18n.py`, `languagepack.py` | Translations, and the package per language |
| `qrimage.py`, `qrcodegen.py` | QR codes as PNG. `qrcodegen.py` is Project Nayuki's library (MIT License, unchanged) |
| `channel_lists_update.py` | The update of the lists, the upload to GitHub, and the command `channel-lists-update` |

`build_ipk.py` in `clients/enigma2/` puts these files in one package. The package also installs
`/usr/bin/channel-lists-update`.

## What happens when enigma2 starts

`sessionstart` in `plugin.py` runs these steps. A step that fails is logged, and the others still run.

1. Follow the language and the clock of the box.
2. Read the state, and fill in settings that a new installation does not have yet.
3. Save which positions the tuners have, for the command line.
4. Start `RegionChoice`, which checks the region or provider of every tuner.
5. Start the `Scheduler`.
6. Register the settings page in OpenWebif.
7. Go back to standby when the plugin itself restarted the GUI in standby.

## An update and a scan

- **Update:** `Scheduler` or the screen calls `update_satellites` in `plugin.py`. That runs the tool in a thread. The tool
  downloads, checks and installs. Then `plugin.py` asks for a GUI restart or waits for one in standby.
- **Scan:** `Scheduler` or the screen starts a `ScanJob` (quick) or `FullScanJob` (full). The job writes
  `scan.lamedb5`. Then `upload` sends it with the tool in a thread.

`Scheduler` starts one job at a time. The plugin and the command line share a lock, so an update and an upload never run
together.

## Files on the box

| File in `/etc/enigma2/` | What |
|---|---|
| `channellistsupdate.conf` | The settings (INI) |
| `channellistsupdate.token` | The GitHub token, mode 600 |
| `channellistsupdate/state.json` | The results of the last runs |
| `channellistsupdate/upload-state.json` | The last upload, and the names this box used |
| `channellistsupdate/box-salt` | A random salt, never uploaded |
| `channellistsupdate/scan.lamedb5`, `scan-signal.json` | The last scan |
| `channellistsupdate/<file>.previous`, `<file>.own` | Backups of the lists |
| `channellistsupdate/restore/` | The backup of the channel list during a full scan or a search for new channels |
| `channellistsupdate/new-channels.json` | The channels the plugin [added](new-channels.md) |

The choice of satellites and countries is in `/etc/channel-lists-update.conf`. The lite plugin and the shell script read
the same file.
