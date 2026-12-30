# Releases

What is in a release, and what changed per version. How a maintainer makes one:
[Release of the plugin](../maintainers/runbook.md#release-of-the-plugin).

## What the workflow does

The `release` workflow starts when a maintainer pushes the tag `v<version>`, for example `v1.0`.

1. It checks that the tag matches `VERSION` in `clients/common/channel_lists_update.py` and is on `main`, and runs all tests.
2. It builds the `.ipk` and the [language packs](languages.md#language-packs).
3. It adds the other files of the release:
   - `channel-lists-update.sh`, the script for images without the plugin, as one file;
   - `channel-lists-update-neutrino.tar.gz`, the [Neutrino client](../users/neutrino.md);
   - the package of [Channel Lists Update Lite](../../clients/enigma2-lite/README.md), which is not in the opkg index;
   - `Packages` and `Packages.gz`, the opkg index;
   - `SHA256SUMS`.
4. It publishes everything as a GitHub release. The text is the entry under Changes.

The opkg feed of the boxes points at the latest release. So a box finds the new version at its next `opkg update`.

## Changes

Each entry is the text of its release. Write a first line, and then one indented item per part of the plugin.

- 1.1: the plugin can add new channels by itself, and Lite works on more images. Your settings and channels stay as they are. With 1.0
  installed, the new version comes with the software update of the image.
  - **New channels** (off by default): after an update of the list the plugin searches the new satellite transponders in standby
    and adds the channels it finds. How it works: https://github.com/kevinrossnl/dvb-tuning/blob/main/docs/users/new-channels.md
  - **Update lists**: "Which lists" shows the right country before the first update too. The time zone is also found on images that only
    set the link `/etc/localtime`.
  - **Without a satellite dish**: the first question and the summary of the lists only name the lists that your tuners use.
  - **Contribute scans**: a DVB-T2 transponder no longer counts as DVB-T when the tuner does not measure the difference. A scan that
    always finds the same is sent again after 60 days, before it stops counting.
  - **German**: the plugin says "Sie" everywhere.
  - **Lite**: downloads with the Python of the image, so OpenPLi and the original Vu+ image no longer need `curl`. A wrong clock of the
    receiver gets a clear message. Lite does not update itself: install the new package by hand.
  - **Scripts**: a full flash no longer removes the settings file, the weekly job also runs when the script is not executable, and
    the Neutrino client takes over the lock of a run that was stopped.
  - **TVHeadend**: a separate program in the repository can contribute what TVHeadend found. It was not tested with a real TVHeadend yet.
  - **Tested on**: OpenATV 8.0, OpenPLi 9.2, OpenViX 6.9, the original Vu+ image and NI-Neutrino. New is a receiver of another brand,
    an Octagon SF8008 with DVB-T2 reception.
  - **Not tested yet**: reception by cable or ATSC, Unicable, motor dishes, multistream and T2MI.
- 1.0 (first public version): the enigma2 plugin "Channel Lists Update". It keeps the lists of satellite, cable and
  terrestrial frequencies on your receiver up to date, so that a channel search finds new channels. You need no account.
  How to install: https://github.com/kevinrossnl/dvb-tuning/blob/main/docs/users/install.md
  - **Update lists**: installs the newest `satellites.xml`, once a week in standby or when you press a button. With a cable
    or terrestrial tuner also `cables.xml` and `terrestrial.xml`, and with an ATSC or QAM-B tuner `atsc.xml`. Every list
    is checked before it is installed. Your channels and favourites do not change.
  - **Going back**: the lists of the image are never changed. Restore brings them back.
  - **Terrestrial**: many countries have a list of the whole country and lists per area, made from official sources. Some
    come from an official plan, so not every channel need be on air.
  - **Cable**: networks with "(start frequency)" in their name have only that one frequency. For those, choose the network
    scan of the box. Is your provider or region not in the list? Use "all possible channels" of your country, if it is there.
  - **ATSC**: the United States, Canada, the Bahamas, the Dominican Republic, Mexico and South Korea.
  - **What's new**: shows what changed after an update, first for your own satellites and region.
  - **Your region or provider** stays set in the tuner when its name differs in the new list.
  - **Contribute scans** (optional, off by default): your box checks in standby what it receives and sends the result as a
    public pull request. This needs a GitHub account. Cable and terrestrial are only sent after a separate choice.
  - **Test and report a problem**: a self-test, a tune test, and a report for a GitHub issue. You read the report before you
    send it.
  - **Advanced**: catching up a missed time, sending right after a scan, scanning behind a positioner, and updating your copy
    of the project (fork) automatically.
  - **New versions** of the plugin come with the software update of the image.
  - **Languages**: English and 45 translations. German and Dutch are included; for the others the plugin offers a language
    pack. All except English and Dutch are machine translations.
  - **Other images**: for Python 2 there are a small menu plugin (Lite) and a script. On OpenPLi and the original Vu+ image
    Lite needs `opkg install curl` first. There is also a client for Neutrino.
  - **Not tested yet**: reception with a cable, DVB-T, DVB-T2 or ATSC tuner, Unicable, motor dishes, multistream, T2MI, and
    enigma2 boxes of other brands. The boxes in the tests were Vu+ and, without reception, a DM800se.
  - **Experimental**: the lists for the satellite meters Satlink ST-6986 and Satlook Micro+, G2 and HD.
