# Supported images and tuners

## Which plugin for which image

| Your image | Use |
| --- | --- |
| With Python 3.9 or newer: OpenATV 7.x and 8.x, OpenPLi 9.x, OpenViX 6.x and images based on them | The plugin [Channel Lists Update](install.md) |
| With Python 2: VTi, OpenATV 6.x, the original Vu+ image, older images | [Channel Lists Update Lite](#channel-lists-update-lite-a-menu-for-python-2-images), or the script |
| DreamOS, or an image without `opkg` | The script [`channel-lists-update.sh`](#other-images-vti-dreamos-older-images-update-only) |

Not sure? Log in with telnet or ssh and run `python3 --version`. Does the box not know this command? Then it has Python 2.

The brand and the processor of the box do not matter.

## What has been tested

| Image | Plugin | Script `channel-lists-update.sh` |
| --- | --- | --- |
| OpenATV 8.0.1 | Tested: updates, full scan, upload, settings page and reports | Tested |
| OpenATV 7.6 | Tested: updates, self-test, tune test. The scans should work | Tested |
| OpenPLi 9.2, OpenViX 6.9 | Tested: updates, self-test, tune test. The scans should work | Tested |
| OpenBH 6.0, Egami 11.0 | Tested: updates, self-test. The scans should work | Tested |
| PurE2, OpenSPA and other images based on these | Should work, not tested | Should work, not tested |
| VTi 16, OpenATV 6.4, the original Vu+ image | Does not work (Python 2) | Tested |
| DreamOS | Does not work (no `opkg`) | Not tested |

"Tested" means that it worked on that day; the plugin and the script have changed since. These tests were done on Vu+ boxes with satellite tuners, and without reception on a DM800se. Not tested yet: reception by
cable and antenna, Unicable, motor dishes, multistream and T2MI, and boxes of other brands. Can you help? [What is tested](../maintainers/testing.md)
says how old each test is, and how to send a report.

**Is something missing in your image?** Then the plugin switches off only the part that needs it, and says so. For
example: "the full scan is not available on this image". Updating the lists keeps working.

## Motor dishes

A satellite that needs the motor of the dish is skipped by a scan, because tuning it turns the dish. To include such
satellites, switch on **Advanced > Also scan behind a positioner**. If another tuner of the box receives the satellite
without the motor, the scan uses that tuner.

## Slow tuners

With Unicable, JESS, an FBC tuner or a long cable, tuning can take longer. Are transponders missing that you do receive?

1. Open `/etc/enigma2/channellistsupdate.conf` on the box.
2. In the part `[scan]`, raise `lock_timeout`. It is the number of seconds per transponder, from 2 to 30. The default is
   6.

On a shared Unicable or JESS cable another receiver can be in the way. The next scan checks again. A transponder that is
missing in one scan does not count against it.

## Other images (VTi, DreamOS, older images): update only

The script `channel-lists-update.sh` keeps the lists for the tuners of your box up to date. It needs no Python. It does
not scan, contribute or show what changed.

Log in with telnet or ssh and run:

```
wget -O /usr/bin/channel-lists-update.sh https://github.com/kevinrossnl/dvb-tuning/releases/latest/download/channel-lists-update.sh
chmod 755 /usr/bin/channel-lists-update.sh
channel-lists-update.sh status    # which lists it would update, and what is installed
channel-lists-update.sh           # update the lists now
```

Then restart the GUI. The last line of the script says how.

```
channel-lists-update.sh cron      # update every week by itself; uncron stops it. Not on VTi
channel-lists-update.sh restore   # back to the lists of before the first update
```

The download needs `curl` or GNU `wget`, because they check the certificate of the server. BusyBox `wget` can not do
that: run `opkg update; opkg install curl` first. All options, and what is safe on which image: [the script](../../clients/shell/README.md).

### Channel Lists Update Lite: a menu for Python 2 images

This small plugin puts the script in a menu on the TV: update now, restore, status, and a weekly update. The weekly
update is not available on VTi. Like the script, it does not scan or contribute.

1. Download [the package](https://github.com/kevinrossnl/dvb-tuning/releases/latest/download/enigma2-plugin-extensions-channellistsupdate-lite_all.ipk)
   on a PC and copy it to `/tmp` on the box. Many old images can not download from GitHub themselves.
2. Run `opkg install /tmp/enigma2-plugin-extensions-channellistsupdate-lite_all.ipk` on the box.
3. Restart the GUI.

Version 1.0 can not download on OpenPLi without `opkg install curl`, and not at all on the original Vu+ image. Use a newer version there.

More: [Channel Lists Update Lite](../../clients/enigma2-lite/README.md).

### By hand, from a PC

For an image that can not download at all.

1. Download the lists for your tuners on the PC:
   [satellites.xml](https://raw.githubusercontent.com/kevinrossnl/dvb-tuning/results/formats/enigma2/satellites.xml),
   [cables.xml](https://raw.githubusercontent.com/kevinrossnl/dvb-tuning/results/formats/enigma2/cables.xml) or
   [terrestrial.xml](https://raw.githubusercontent.com/kevinrossnl/dvb-tuning/results/formats/enigma2/terrestrial.xml).
2. On VTi, DreamOS and the original Vu+ image the lists are in `/etc/tuxbox`. Copy your own file there to the PC first, to go back later.
3. Copy the new file over it with an FTP program. On OpenATV, OpenPLi and OpenViX use `/etc/enigma2` instead.
4. Restart the GUI.
5. Cable or terrestrial: open the tuner setup and choose your provider or region again, because the names can differ.
