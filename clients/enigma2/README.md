# enigma2 plugin "Channel Lists Update"

The plugin keeps `satellites.xml`, `cables.xml` and `terrestrial.xml` on an enigma2 box up to date and can contribute
what the box receives. `plugin/ChannelListsUpdate/` is the plugin, `build_ipk.py` builds the package
(`python3 clients/enigma2/build_ipk.py OUTDIR`), `po_tools.py` keeps the translations in step.

- Using it on a box: the user guide in [docs/users/](../../docs/users/README.md), starting with
  [Install](../../docs/users/install.md).
- How it is built, what it uploads, the update chain, languages, releases and tests:
  [docs/plugin/](../../docs/plugin/README.md).
