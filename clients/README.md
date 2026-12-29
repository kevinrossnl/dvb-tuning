# Clients

The programs that bring the lists of the `results` branch to a receiver or a DVB program.

- [enigma2/](enigma2/README.md): the enigma2 plugin "Channel Lists Update" (keeps the lists up to date, contributes
  scans), built as an `.ipk` by `build_ipk.py`.
- `common/`: the part of the plugin that also runs on its own, `channel_lists_update.py` (the command line
  `channel-lists-update`), with `minimum-version.json`, `channellistsupdate.conf.example` and
  `channellistsupdate.cron.example` (the cron line for `channel-lists-update --tool cron`). `scan_import.py` contributes what
  TVHeadend found; it is not in the plugin package.
- [shell/](shell/README.md): `channel-lists-update.sh`, the update-only script (satellites.xml, cables.xml, terrestrial.xml, atsc.xml) for images
  where the plugin does not run (VTi, DreamOS, older images); see [Supported images and tuners](../docs/users/supported-images.md).
- [enigma2-lite/](enigma2-lite/README.md): "Channel Lists Update Lite", a small Python 2/3 enigma2 plugin around
  `shell/channel-lists-update.sh` (a menu on the TV: update, restore, status, weekly update) for Python 2 images, built
  as an `.ipk` by its `build_ipk.py`.
- [neutrino/](neutrino/README.md): `channel-lists-update-neutrino.sh` and a Lua menu, the scan lists of
  `formats/neutrino/` on a Neutrino receiver; see [Neutrino receivers](../docs/users/neutrino.md).
- [vdr/](vdr/README.md): `channel-lists-update-vdr.sh`, the channels.conf files of `formats/vdr/` and of the services
  groups into VDR's `channels.conf`, with a backup and a stop and start of VDR; see
  [docs/data/formats/vdr.md](../docs/data/formats/vdr.md).
- [tvheadend/](tvheadend/README.md): `channel_lists_update_tvheadend.py`, the dvbv5 files of `formats/dvbv5/` into
  TVHeadend as muxes through its HTTP API (also the APSK transponders, which TVHeadend's own reader of these files skips).

Documentation: for box owners the user guide in [docs/users/](../docs/users/README.md); for developers of the plugin
[docs/plugin/](../docs/plugin/README.md).
