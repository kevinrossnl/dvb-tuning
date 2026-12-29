# enigma2 plugin "Channel Lists Update Lite"

A small menu on the TV that updates the lists, for images where the full plugin "Channel Lists Update" does not run: VTi,
OpenATV 6.x, the original Vu+ image and other images with Python 2.
[Which plugin for which image](../../docs/users/supported-images.md#which-plugin-for-which-image).

## Install and remove

Download [the package of the newest
release](https://github.com/kevinrossnl/dvb-tuning/releases/latest/download/enigma2-plugin-extensions-channellistsupdate-lite_all.ipk),
copy it to `/tmp` of the box and install it:

```sh
opkg install /tmp/enigma2-plugin-extensions-channellistsupdate-lite_all.ipk
```

Version 1.0 can not download on OpenPLi without `opkg install curl`, and not at all on the original Vu+ image. Newer versions
[can](#an-image-without-curl-or-with-old-certificates).

Restart the GUI, open the plugin menu, choose **Channel Lists Update Lite** and then **Update the lists now**.

To remove it, first choose **Restore the lists** if you want the lists of the image back: removing the plugin leaves the
lists as they are. Then:

```sh
opkg remove enigma2-plugin-extensions-channellistsupdate-lite
```

This removes the plugin's folder and its weekly job. A weekly job of a copy of the script elsewhere stays.

For a test with other lists put them in a folder
of the box and name it in the settings file (`SOURCE=/tmp/lists`), as described in
[Testing on a box](../shell/README.md#testing-on-a-box). Remove the line afterwards.

## What it does

1. You choose a line in the menu.
2. The plugin starts [`channel-lists-update.sh`](../shell/README.md) with one command. The script does the work: download,
   checks, backup, restore, weekly job.
3. The plugin shows what the script prints.
4. When a list changed, it asks to restart the GUI: enigma2 reads the lists only when it starts.

It does not scan, contribute, show what changed or have a settings page. That is the full plugin, which needs Python 3.9 or
newer.

## Menu

| Entry | What it runs | Afterwards |
| --- | --- | --- |
| Update the lists now | `update`: the lists for the tuners of the box (`-l auto`) | When a list changed: "restart the GUI now?" |
| Which lists | the choice per country and position ([below](#which-lists)) | "Update the lists now with this choice?" |
| Restore the lists | a choice: `previous` (the version of before the last update) or `restore` (the lists of before the first update, the image's) | the same question when a list changed |
| Status | `status`: image, tuners, what is installed, backups, weekly job, source | back to the menu |
| Weekly update: on / off | `cron` or `uncron`, after a yes/no question | back to the menu |

Without a `crontab` command (VTi) the last entry reads "Weekly update: not available on this image" and only explains
why. The job is on when `crontab -l` has a line that ends in `# channel-lists-update.sh`, whatever the path of the script:
the same job as `channel-lists-update.sh cron` by hand.

## An image without curl, or with old certificates

OpenPLi and the original Vu+ image have no `curl`, only BusyBox `wget`. That can not check that a download really comes from the
project. The certificates of the original Vu+ image are of 2014, too old to know GitHub: there `curl` does not help either.

So the package (newer than version 1.0) has `fetch.py`, which downloads with the Python of the image, and `roots.pem`, the root
certificates that GitHub needs. The script uses them when there is no `curl` or GNU `wget`, and when `curl` refuses the certificate.
They need Python 2.7.9 or newer.

- **The clock must be right.** Some boxes start in 1970 until they receive a channel. Then no certificate can be checked, and the
  script says so.
- **Python older than 2.7.9 and only BusyBox wget:** the menu asks whether it may install `curl`. **Yes** runs
  `opkg update; opkg install curl`, with the feed of the image itself, and then the same update again. **No** changes nothing.
- **Nothing works?** [Copy the lists from a PC](../../docs/users/supported-images.md#by-hand-from-a-pc).
- The menu never uses `-k`, which skips the check.
- `curl` comes in the way of every other package of the image, so it is as safe as the updates of that image.
- When the feed has no `curl`, the menu says so and the lists stay as they are. Without `opkg` (DreamOS) it does not ask.

## Which lists

This line sets the [lists per country and position](../../docs/how-it-works/lists-per-country.md):

- **Satellites**: the default of this box, all, my positions, 30W-45E or 60W-75E.
- **Cable** and **Terrestrial**: the proposal, the border area with the neighbouring countries, all, or countries you tick
  in a list. Tick at least one. The proposal comes from `channel-lists-update.sh proposal`.
- **Search lists for cable**: short or extended.
- **All lists for now**: every list, this once.

Each screen opens on the current choice. The list of countries opens again after every tick, with the cursor on that
country.

The choice is saved with `channel-lists-update.sh set` in `/etc/channel-lists-update.conf`, the file the full plugin uses
too. When it can not be saved (a full flash), the plugin says "Not saved" with the reason. Else it asks to update the lists
now.

The menu line shows a summary that fits on the screen: a line of a ChoiceBox is cut off at the right edge, about 58
characters on a 1280 skin. Per kind of tuner of the box (the last field of the `proposal` output; all three when the
script does not say) that is "My positions", "All", a range or at most two countries ("DE,AT +7"). The screen of the kinds
shows the positions as the full plugin does (13.0E,19.2E) and up to six countries.

## The script and its files

- The script is `/usr/lib/enigma2/python/Plugins/Extensions/ChannelListsUpdateLite/channel-lists-update.sh`. It reads the
  same settings file as the script on its own, `/etc/channel-lists-update.conf` (`URL=`, `LISTS=`, `DIR=`, `SOURCE=`).
- The output of every run goes to the console and to `/tmp/channellistsupdate-lite.out`. After the console closes the
  plugin looks there for the script's line "restart the GUI to read the lists again".
- The console ends with a line of the plugin itself ("Finished. Exit closes this window."). It takes the place of enigma2's
  "Execution finished!!", which OpenATV 6.4 shows in Dutch as "the full backup is done". Another closing text of an image
  stays.
- The restart goes through enigma2's own `TryQuitMainloop(3)`, which asks first when a recording is running. An image
  without it gets `quitMainloop(3)`.
- At the start of enigma2, and when you open the menu, the plugin writes the positions of the satellite tuners to
  `/etc/enigma2/channellistsupdate/tuners`, which the script reads for `-p auto`.
- The description in the plugin menu is translated again at the start of the session and when the language changes. Images
  that read the plugins before the language is known (VTi among them) otherwise keep it in English.

## The region or provider of a tuner

When the new list has the region or provider of a tuner under another name, the script puts it in the list under both
names and the plugin sets the new one at the next start of the GUI
([region-choice.md](../../docs/plugin/region-choice.md#the-shell-script-and-the-lite-plugin)).

## The code

- `plugin/ChannelListsUpdateLite/`: the plugin. `plugin.py` is the menu (ChoiceBox, MessageBox, Console and
  TryQuitMainloop, which VTi and OpenATV 6.4 have), `logic.py` the part without enigma2 (the command lines, the weekly
  job, what the output means; `VERSION`), `i18n.py` the translations.
- `build_ipk.py`: builds `enigma2-plugin-extensions-channellistsupdate-lite_<version>_all.ipk`
  (`python3 clients/enigma2-lite/build_ipk.py OUTDIR`), with the script as one file (`clients/shell/bundle.sh`) next to
  the plugin and the `.mo` files compiled from the `.po` files. `Depends: enigma2` only.
- `i18n_extract.py`: writes the `.pot` and brings every `.po` in line with the texts of `plugin.py`, with the functions
  of the full plugin (`clients/enigma2/po_tools.py`). Languages: English (the texts), Dutch, German.

## Python 2 and 3

The code runs on Python 2.7 and 3: no f-strings, `from __future__ import absolute_import, division, print_function`,
only `os`, `re` and `gettext` of the standard library and the screens of enigma2 (`os.popen` for `crontab -l`, no
`subprocess`). Under Python 2 the translated texts are UTF-8 byte strings, as enigma2 expects there.

## Tests

- `tests/clients/enigma2-lite/test_lite_plugin.py`: the menu, the commands, the restart question, the weekly job (with
  and without `crontab`), the translations and the Python 2 rules (no f-strings, only allowed imports), with stubs of
  the enigma2 modules. unittest only: the `py2` job of `tests.yml` runs it on Python 2.7, the `unit` job on 3.x.
- `tests/clients/enigma2-lite/test_lite_build.py`: the package (name, `Depends`, the bundled script, the `.mo` files,
  the package scripts, removing only its own weekly job) and the translations (the `.pot` current, Dutch and German
  complete).
- The box tests are in the [full test tables](https://github.com/kevinrossnl/dvb-tuning/blob/results/reports/testing-matrix-scripts.md#channel-lists-update-lite-a-menu-around-the-script-function--image).
