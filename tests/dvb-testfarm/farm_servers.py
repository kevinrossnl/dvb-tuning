"""The lists and the clients with the servers they are for: TVHeadend takes a list of every kind through its client, VDR loads all
lists, and the client for VDR works with every shell and downloader next to a running VDR."""
import os
from pathlib import Path

import checklines
import containers
import pytest
from conftest import HERE, REPO
from dvb_testfarm.report import evidence
from dvb_testfarm.services.tvheadend import compare, read_list

CLIENT = "/tmp/client.py"
KINDS = ("satellite", "multistream", "cable", "terrestrial")
# A channel of before the update, for `restore`. Only the sources that the lists of the test need.
VDR_CONFIG = {
	"channels.conf": b":Before\nMy channel;Me:11494:HC23M5O0P0S1:S19.2E:22000:0:0:0:0:1:1:1:0\n",
	"sources.conf": b"S19.2E  Astra 19.2E\nC       Cable\nT       Terrestrial\n",
	"setup.conf": b"EPGScanTimeout = 0\nUpdateChannels = 0\nsatip.OperatingMode = 0\n",
	"svdrphosts.conf": b"127.0.0.1\n",
}


@pytest.fixture(scope="session")
def results(request):
	return Path(request.config.getoption("--results"))


def chosen(folder, kind):
	"""One list of this kind; for multistream one that has it, for terrestrial one with DVB-T2."""
	def lists(part, word=""):
		return [path for path in sorted((folder / part).iterdir()) if word in path.read_text(encoding="utf-8")]
	if kind == "satellite":
		return next(path for path in lists("dvb-s") if path.name.endswith("-19.2E"))
	return {"multistream": lists("dvb-s", "PLS_CODE"), "cable": lists("dvb-c"), "terrestrial": lists("dvb-t", "DVBT2")}[kind][0]


@pytest.mark.dut("system=tvheadend", impact="reversible")
@pytest.mark.parametrize("kind", KINDS)
def test_the_client_puts_a_list_in_tvheadend(dut, results, kind):
	"""Every transponder once, and the second time nothing changes."""
	path = chosen(results / "formats/dvbv5", kind)
	dut.write(CLIENT, Path(REPO, "clients/tvheadend/channel_lists_update_tvheadend.py").read_bytes())
	dut.write("/tmp/" + path.name, path.read_bytes())
	install = ["python3", CLIENT, "--tvh", "http://127.0.0.1:9981", "install", "/tmp/" + path.name]
	done = dut.run(install, timeout=300)
	assert done.code == 0, done.stdout + done.stderr
	listed, muxes = read_list(path.read_text(encoding="utf-8")), dut.muxes()
	_, left_out, _ = compare(listed.muxes, muxes)
	evidence.log(path.name, "%d transponders in the list, %d in TVHeadend" % (len(listed.muxes), len(muxes)))
	assert (listed.refused, left_out, len(muxes)) == ([], [], len(listed.muxes))
	done = dut.run(install, timeout=300)
	assert done.code == 0, done.stdout + done.stderr
	assert sorted(map(str, dut.muxes())) == sorted(map(str, muxes))


@pytest.mark.dut("system=vdr", impact="reversible")
def test_vdr_takes_every_list_at_once(dut, results):
	lists = sorted([*(results / "formats/vdr").rglob("*.conf"), *(results / "services").rglob("*.conf")])
	loaded = dut.load(*lists)
	evidence.log("VDR", "%d lists, %d channels" % (len(lists), len(loaded.channels)))
	assert loaded.channels
	assert (loaded.refused, loaded.changed) == ([], [])


def test_the_client_for_vdr_with_every_shell_and_downloader(results):
	"""vdr/inside.sh in a container of its own: Debian with VDR, dash, BusyBox, GNU wget and curl. It has no network."""
	files = {"t/config/" + name: data for name, data in VDR_CONFIG.items()}
	files.update({"t/inside.sh": os.path.join(HERE, "vdr/inside.sh"),
		"t/art/channel-lists-update-vdr.sh": os.path.join(REPO, "clients/vdr/channel-lists-update-vdr.sh"),
		"t/art/lists-common.sh": os.path.join(REPO, "clients/shell/lists-common.sh"),
		"t/feed/formats/vdr": results / "formats/vdr", "t/feed/services": results / "services", "t/feed/SHA256SUMS": results / "SHA256SUMS"})
	_code, text = containers.run(containers.build("vdr", os.path.join(HERE, "vdr")), ["sh", "/t/inside.sh"], containers.packed(files), ["--network=none"])
	evidence.log("the checks", text)
	found = checklines.read(text)
	assert found.get("vdr.done"), text[-3000:]
	assert checklines.judge(found, {})[0] == {}
