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

- 1.0 (first public version): the enigma2 plugin "Channel Lists Update", with a main screen of four lines (Update lists,
  Contribute scans, Test and report a problem, Advanced) and a settings page for the phone.
  - **Update lists** (for everyone, no account): installs the newest `satellites.xml`. With a cable or terrestrial tuner
    also `cables.xml` and `terrestrial.xml`, and with an ATSC or QAM-B tuner `atsc.xml`. Every list is checked before it
    is installed. The lists of the image are never changed, and Restore brings them back.
  - **What the lists cover**: besides the lists of the image also channels from official sources.
    - `terrestrial.xml` has a list of the whole country and lists per area for many countries. Among them are Bulgaria, Belarus, Åland, Gibraltar, Kosovo, Morocco, Uzbekistan, the French overseas territories,
      Greece, Serbia, Namibia, Colombia, Cyprus, Georgia, Lesotho and South Africa. Some come from an official plan, so not every channel
      need be on air. "All channels, scan list" finds everything where not every channel is known.
    - `cables.xml` has networks in Germany (Magdeburg, Dittersdorf, Engen, Dachau), Austria (Mölltal), Finland and Estonia (Elisa), Poland (ZW Media),
      Ukraine (Maxnet) and on Åland. Eleven small networks have only a start frequency: choose the network scan of the box.
    - `atsc.xml` has the United States, Canada, the Bahamas, the Dominican Republic, Mexico and South Korea.
  - **What's new**: shows what changed after an update, first for your own satellites and region.
  - **Your region or provider** stays set in the tuner when its name differs in the new list.
  - **Contribute scans** (optional, off by default): a quick scan or a full scan in standby, sent as a pull request.
    Cable and terrestrial are only sent after a separate choice.
  - **GitHub**: sign in with a code and a QR code, or use a token of your own. The token is never shown.
  - **Test and report a problem**: a self-test, a tune test, and a report for a GitHub issue without personal data.
  - **Advanced**: catching up a missed time, sending right after a scan, scanning behind a positioner, and updating the
    fork automatically.
  - **Updates of the plugin** come from its own opkg feed, with the software update of the image.
  - **Languages**: 45. English, German and Dutch are included; the plugin offers the language pack for the others.
