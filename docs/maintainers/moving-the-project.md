# Moving the project

The workflows and the generator use the repository they run in, so the project can be transferred or renamed. The clients have
`<owner>/<name>` as the default source, and that needs a release:

| Where | What |
|---|---|
| `UPSTREAM` in `clients/common/channel_lists_update.py`, and `channellistsupdate.conf.example` | the repository the plugin reads from and sends scans to; the setting `upstream` replaces it |
| `DEFAULT_URL` in the clients for the shell, Neutrino, VDR and TVHeadend | the address of the lists; `-u URL` replaces it |
| `FEED_REPO` in `clients/enigma2/build_ipk.py` | only the default of a local build: the release workflow writes the repository it runs in |
| the User-Agents, `REPOSITORY` in `dvbgen/run_info.py`, two links in `dvbgen/networks.py`, the issue forms and the links in the documentation | change them in the same commit |

GitHub redirects the old address after a transfer or a new name, as long as no other repository takes the old one. Receivers with an older
version depend on that. The upload tool of the plugin follows a moved repository.

`ID_NAMESPACE` in `dvbgen/atom.py` never changes: the IDs of the Atom feeds come from it.
