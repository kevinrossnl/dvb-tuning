# The plugin in a real enigma2, without a receiver

The other tests call the code of the plugin with stand-ins for enigma2. This series runs the plugin itself in the real
enigma2 of [dvb-testfarm](https://github.com/kevinrossnl/dvb-testfarm): built for the pc, with tuners that only pretend, and
in the image of a receiver, with its own opkg, Python and OpenSSL. It is not part of the CI, and `pytest tests` shows its files
as skipped: it needs Docker and takes about 55 minutes, without `farm_guide.py`, `farm_images.py` and `farm_servers.py`.

```sh
pip install -e path/to/dvb-testfarm            # Python 3.11 or newer
cp tests/dvb-testfarm/devices.example.yaml tests/dvb-testfarm/devices.yaml
git fetch origin results
tests/dvb-testfarm/run.sh                          # everything; the report is out/testfarm/report.html
tests/dvb-testfarm/run.sh farm_air.py              # one file, or any option of pytest
```

| File | What it shows |
|---|---|
| `farm_update.py` | An update from the screen and the command line: the files byte for byte, what enigma2 has loaded after the restart, twice the same outcome, exactly which files change in `/etc`, a list that differs too much, two runs at once, chosen countries and positions |
| `farm_faults.py` | Downloads that are cut, stall or give an error, no network, a wrong certificate, a broken list with a right checksum, a full disk, a kill halfway, damaged settings and state: the lists in use stay as they are, and the next update works |
| `farm_restore.py` | The three ways back for all three lists, on the screen and the command line |
| `farm_screens.py` | Every screen in English, Dutch and Arabic; change, save and read back; the self-test and the report |
| `farm_air.py` | **That a list works**: [proven without a dish](#a-list-that-is-proven-without-a-dish) |
| `farm_github.py` | Linking with GitHub: agreed, refused, cancelled, not public, link removed; where the token is and where it goes |
| `farm_schedule.py` | The update that runs by itself: only in standby, once, with a restart of enigma2 that comes back in standby; a missed time, a timer that starts soon, a server that is busy, somebody who switches the receiver on halfway |
| `farm_scan.py` | Scanning and sending it in: the quick and the full scan, by hand and at night, a transponder only its provider names, one pull request, and that this pull request passes `scripts/checks/receiver_pr.py`; cable and terrestrial only when shared |
| `farm_phone.py` | The settings page in OpenWebif as a phone uses it: the link of the QR code, the question on the TV, wrong values, requests from elsewhere, a login |
| `farm_countries.py` | As `farm_air.py`, for Greece, Bulgaria and Cyprus, with DVB-T and DVB-T2 kept apart; and a tuner whose region is not in the newest list any more |
| `farm_shell.py` | `channel-lists-update.sh` without the plugin, on the pc and in an image: the same lists as the plugin, what goes wrong, the ways back, the weekly job, and cable and terrestrial lists read by the enigma2 of the image |
| `farm_image.py` | The package in an image: install, update, remove, nothing left behind, and an update of the lists there |
| `farm_images.py` | [Many images](#many-images), also with Python 2, VTi or Neutrino: the scripts, the lite plugin, the command line, the language packs and opkg, with the tools of each image |
| `farm_guide.py` | The screens of the user guide, made again: the keys lead there, the texts fit, and how much the pictures differ |
| `farm_servers.py` | The lists and their clients with TVHeadend and VDR |

## A list that is proven without a dish

`farm_air.py` puts transponders on air for the pretended tuners. The plugin installs its list, enigma2 starts with it and
searches with its own functions. A pretended tuner only locks at the right frequency, polarisation and symbol rate, so a
channel that is found proves a line of the list and that enigma2 reads that line as it is meant. What is on air does not come
from the list: for satellite it is what receivers received (`services/`), for cable and terrestrial the data of the operator
or the authority (`sources/`). A control removes lines from the list and shows that those channels are then not found.

It says nothing about the reception on a real receiver, and does not look at the FEC, the modulation, DVB-S or DVB-S2,
multistream, the bandwidth or the PLP: the pretended tuner locks whatever they are. `farm_countries.py` does look at DVB-T or
DVB-T2.

## Many images

`farm_images.py` runs a script in each image (`in_image/inside.sh`), without enigma2. So it works in every image that
dvb-testfarm can start. Name them in `devices.yaml` and in `images.tsv`; copy that from `images.example.tsv`.

- Every check prints one line: `@@ script.previous ok ...`. A line with `fail` makes the test red, unless the check is in
  `known-failures.tsv` with its reason (copy `known-failures.example.tsv`).
- `in_image/prepare.sh` makes what the checks need from this checkout and the results branch.
- `TESTFARM_ONLINE=1` adds one test that goes to github.com: do the certificates of the image work, and does the address
  that is built in?

The files can be somewhere else: `TESTFARM_IMAGE_TABLE` and `TESTFARM_KNOWN_FAILURES`.

## The user guide

`guide/scenes.json` says which keys lead to which picture of `docs/users/images`, and which pictures are not made. The new
pictures and `differences.json` are in `out/testfarm/guide`. A difference is no failure, because the guide may lag behind.

## The servers

The tests of `farm_servers.py` with TVHeadend and VDR need a device of kind `tvheadend` or `vdr` in `devices.yaml`; without it
they are skipped. The client for VDR has a container of its own (`vdr/`), with every shell and downloader it can use. Making
that container needs the internet once.

## GitHub is made up

`fakegithub.py` runs in the container of the test and answers for `raw.githubusercontent.com`, `api.github.com` and
`github.com`, over https, with a certificate that only that container trusts. The plugin is not changed and does not know.
Apart from `TESTFARM_ONLINE=1`, the containers have no network, there is no account, and the only token is one that this server makes up itself. The project's
repository, the fork and the pull requests are a file in the container, so a test can see what was sent. The lists are those of
the results branch, or a changed copy (`lists.py`).

## Known faults

A test for a fault that is not repaired yet is marked `xfail(strict=True)`: the series stays green, and turns red as soon as
the fault is repaired, so that the mark is taken away.
