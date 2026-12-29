# The region or provider of a tuner

enigma2 keeps the terrestrial region and the cable provider of a tuner **by name**. The regions of this project follow
the official source of a country ([cables-terrestrial.md](../how-it-works/cables-terrestrial.md)), those of the images
do not, so the same tuner needs another name with another list. The plugin converts the name when the list changes, in
both directions. Code: `clients/enigma2/plugin/ChannelListsUpdate/regionchoice.py` (the decision, no enigma2) and
`RegionChoice` in `plugin.py`; tests: `tests/clients/enigma2/test_region_choice.py`.

## How enigma2 stores the choice

Read in the sources on 2026-12-21: OpenATV `master` 4affe42c, OpenPLi `wrynose` ed417212, OpenViX `Developer` 910c26d8
(`lib/python/Components/NimManager.py`, `Components/config.py`, `Screens/Satconfig.py`, `StartEnigma.py`,
`Components/PluginComponent.py`, `lib/dvb/db.cpp`).

| | OpenATV | OpenPLi, OpenViX |
|---|---|---|
| Region | `config.Nims.<n>.dvbt.terrestrial` | `config.Nims.<n>.terrestrial` |
| Provider | `config.Nims.<n>.dvbc.scan_provider` (default: the first of the list) | `config.Nims.<n>.cable.scan_provider` (default `"0"`) |
| The user confirmed the tuner setup | `...dvbt.settingsConfigured`, `...dvbc.settingsConfigured` | not kept |

- `NimManager.readTransponders` reads `cables.xml` and `terrestrial.xml` when the GUI starts, only with a tuner for
  them: `/etc/enigma2/<file>`, else `/etc/tuxbox/<file>`. The lists are `nimmanager.cablesList` and
  `nimmanager.terrestrialsList`: `(name, flags, countrycode)`.
- Each setting is a `ConfigSelection` with the names as its choices; only the name is written to
  `/etc/enigma2/settings`, no country.
- **An unknown name silently becomes the first entry** (`choicesList.index` returns 0). The settings file keeps the
  old name (`saved_value`) until something saves the setting; the tuner configuration does that as soon as it opens,
  and the name is gone.
- **The first entry of the list is never written** (it is the default; `save()` writes nothing for a default unless
  `save_forced` is set). Such a choice looks the same as "never chosen", and another list has another first entry.
- A scan reads the setting when it starts, so a new value works without a GUI restart. Channels, bouquets and timers do
  not refer to it.
- When enigma2 stops it saves its settings (`configfile.save()`) and then calls the autostart function of every plugin
  with `reason=1` (`plugins.shutdown()`). Removing a plugin in the plugin browser calls it as well.

## What the plugin does

At every start of the GUI, for every tuner on its own (`decide`), the name in the settings is compared with the list
enigma2 has loaded. An installation needs no check of its own: enigma2 only uses the new list after that start.

| Situation | What happens |
|---|---|
| The name is in the list | Nothing. A name the plugin did not set is the user's own choice and is remembered as that |
| Never chosen | Nothing is set; the self-test suggests the list of the country (time zone of the box) |
| One region has it now, also after a merge | Set, with one note |
| The region was split | The list of the whole country is set and the user is asked **once**, the likeliest first; closing the question keeps the country list |
| The region is gone | The list of the whole country, with a note (its scan list when it has no list of the channels in use: Cyprus) |
| The list of before is back (an image update, a flash, **Restore**) | The exact name of before, also when that list has the country list the tuner got meanwhile; without a memory of it (a flash) the table is read backwards |
| The source renamed a region | Found by its stable ID, also when the box missed versions in between |
| The name is not known at all, or its country has no list any more ([no DVB-T there](../how-it-works/cables-terrestrial-values.md#countries-with-another-television-system)) | Nothing is changed; a note and a warning in the self-test. The name comes back with its list. While a tuner has such a name, a list of chosen countries without it is not installed: the list on the box stays |

- The change waits while something records, streams or scans, and while a scan screen or the tuner configuration is
  open, and while `state.json` can not be written (a full disk: the old name would not be kept); it is tried again every
  minute. In standby the change is made and the note waits until the box is switched on.
- The settings the plugin manages get `save_forced`, so a first entry is written too.
- When something else replaced or removed the `cables.xml` or `terrestrial.xml` this project installed, and a tuner
  uses it, the lists are updated again at the next check in standby, once per replacement and only with automatic
  updates on (`Scheduler.lists_put_back`). Without automatic updates the replaced list stays, also after a change of the
  tuners (`lists_follow_tuners`). Until then the tuner has the name of the list that is there.
- The first installation of a list of chosen countries used to be refused when the tuner name was not in it; a name
  the table knows now counts under its new name (`check_selection`).
- **Restore** ("Use the terrestrial.xml that came with the box again", or the previous one) is the way back by hand:
  the region goes back with the list at the next start. There is no separate button.
- `state.json` has it under `regions`: per tuner `current`, `other` (the name with the other list) and `by`.

**Removing the package** (not an update): for a list whose region or provider the plugin converted, `prerm` puts the
list of before back (the user's own, else the image's) together with the names of before (`regionchoice.uninstall`). A
list without a converted name stays, and so does one where a tuner would lose its region. The enigma2 that still runs
would overwrite the settings when it stops, so it gets the names through `region-uninstall.json`.

## The table

`metadata/<kind>-region-map.json` and `metadata/<kind>-regions.json` of the results branch, both checked against the
`SHA256SUMS` at the top of the branch before use, and downloaded only when a checksum there changed. The box keeps
them in one file, `/etc/enigma2/channellistsupdate/<kind>-region-table.json`, together with every former name it has
seen. Results without the files, a file of another `format` or a wrong checksum change nothing and never stop an
update. Clients that do not know the files do not read them.

Both `terrestrial` and `cables` have a table. It holds the names of the lists of OpenATV and OpenPLi and the earlier
names of this project itself (`sources` in a row says which); a row counts when its old name is in the loaded list.

The names of regions and providers tell roughly where a box is: the TV and the log show them, a report for GitHub has
`<region>` instead.

Checked on a VU+ Solo4K with OpenATV 8.0.1 on 2026-12-22, with stand-in DVB-T2 and DVB-C slots (no such tuner, so no
reception): the conversion after a GUI restart, the question, the list of the image back, an older backup of the
settings, and the removal while the GUI runs (the `prerm` by hand, not `opkg remove`). Not checked on a box: OpenPLi
and OpenViX, a real tuner, the update that puts a replaced list back, and waiting for a recording.

## The shell script and the lite plugin

The script (`find_names` in `clients/shell/channel-lists-update.sh`) looks a name up in the same
`<kind>-region-map.json`, only when a region or provider is set in a tuner, and checks it against the
`SHA256SUMS` at the top of the results. It can not ask anything, so a split region gets the list of its country.

- **While enigma2 runs** it would overwrite a changed settings file when it stops. So the settings stay as they are and
  the list on the box has the region **under both names**: the tuner keeps working whatever happens next.
  - With the lite plugin: it sets the new name at the next start of the GUI (`save_names`). The next update then leaves the old name out.
  - Without the lite plugin: the list keeps both names, until the user chooses the new one in the tuner setup.
- **While enigma2 is stopped** the script changes the name in `/etc/enigma2/settings` itself, and only that line.
- `restore` and `previous` go back to the name of before in the same two ways.
- `/etc/enigma2/channellistsupdate/region-names` has one line per name: list, from, to, and `todo` or `done`.
- A name the table does not have, or results without a table: a list of chosen countries is refused as before, and with
  the full list there is a note in the log.

Tested with stand-ins for enigma2 (`tests/clients/shell/test_lists_script.py`,
`tests/clients/enigma2-lite/test_lite_plugin_lists.py`), not on a box.
