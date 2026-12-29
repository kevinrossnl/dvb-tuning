"""clients/common/scan_import.py: what TVHeadend found as a receiver scan, against a made-up TVHeadend (the fake API of
test_tvheadend_client.py with a service grid) and a made-up GitHub. No real TVHeadend: the names and units of the fields are those of
its source code (mpegts_mux.c, mpegts_mux_dvb.c, mpegts_service.c)."""
import json
import sys
import time
from pathlib import Path

import pytest

import scan_import
from dvbgen.combine import Config, combine
from dvbgen.sources import lamedb
from test_receiver import TOKEN, FakeAPI
from test_tvheadend_client import SAT, FakeTvheadend, tvh

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts" / "checks"))
import receiver_pr  # noqa: E402

DAY = 86400
NOW = int(time.time())
up = scan_import.upload


def mux(uuid="m1", network="sat", **values):
	m = {"uuid": uuid, "network_uuid": network, "delsys": "DVB-S2", "frequency": 11229000, "symbolrate": 22000000, "polarisation": "V",
		"modulation": "PSK/8", "fec": "2/3", "rolloff": "35", "pilot": "AUTO", "stream_id": -1, "pls_mode": "ROOT", "pls_code": 1,
		"tsid": 1002, "onid": 1, "scan_result": 1, "scan_last": NOW - 5 * DAY}
	m.update(values)
	return m


def service(mux_uuid="m1", sid=5, **values):
	s = {"uuid": "s%d" % sid, "multiplex_uuid": mux_uuid, "sid": sid, "svcname": "Nieuws", "provider": "ABC", "dvb_servicetype": 25,
		"lcn": 7, "last_seen": NOW - 5 * DAY}
	s.update(values)
	return s


SAT_NET = {"uuid": "sat", "networkname": "Astra", "orbital_pos": "19.2E"}
CABLE_NET = {"uuid": "cab", "networkname": "Secret street 5"}
CABLE = mux("c1", "cab", delsys="DVB-C", frequency=330000000, symbolrate=6900000, constellation="QAM/256", tsid=8, onid=9)
ANTENNA = mux("t1", "cab", delsys="DVB-T2", frequency=474000000, plp_id=-1, tsid=3, onid=4)


def lines(result):
	return result["text"].split("\n")[2:-1]


class Tvheadend(FakeTvheadend):
	def __init__(self, password=None):
		super().__init__(password)
		self.services, self.paths = [], []

	def handle(self, path, params):
		self.paths.append(path)
		if path == "mpegts/service/grid":
			return {"entries": self.services, "total": len(self.services)}
		return super().handle(path, params)


# --- from TVHeadend to lamedb5 ---

def test_a_satellite_mux_and_its_channel():
	result = scan_import.convert([SAT_NET], [mux()], [service()], NOW)
	# FEC, modulation, roll-off and pilot are "auto": TVHeadend only repeats what it was given
	assert lines(result) == ["t:00c0abdd:03ea:0001,s:11229000:22000000:1:0:192:2:0:1:0:3:2",
		's:0005:00c0abdd:03ea:0001:25:0:0,"Nieuws",p:ABC']
	assert up.read_lcndb(result["lcn"]) == {(5, 0x00C0ABDD, 1002, 1): 7}
	assert result["scanned"] == time.strftime("%Y-%m-%d", time.gmtime(NOW - 5 * DAY)) and result["deliveries"] == {"satellite"}


@pytest.mark.parametrize("change", [{"fec": "9/10"}, {"modulation": "32APSK"}, {"rolloff": "20"}, {"pilot": "ON"}])
def test_the_values_tvheadend_was_given_do_not_go_along(change):
	assert scan_import.convert([SAT_NET], [mux(**change)], [], NOW)["text"] == scan_import.convert([SAT_NET], [mux()], [], NOW)["text"]


@pytest.mark.parametrize("change,there", [({}, True), ({"scan_result": 0}, False), ({"scan_result": 2}, False), ({"scan_result": 3}, False),
	({"scan_result": None}, False), ({"scan_last": NOW - 89 * DAY}, True), ({"scan_last": NOW - 91 * DAY}, False), ({"scan_last": 0}, False),
	({"scan_last": NOW + 3 * DAY}, False), ({"delsys": "ATSC-T"}, False), ({"delsys": None}, False), ({"network_uuid": "gone"}, False),
	({"frequency": 1229000}, False), ({"symbolrate": 0}, False), ({"polarisation": "O"}, False)])
def test_only_muxes_with_a_recent_successful_scan(change, there):
	result = scan_import.convert([SAT_NET], [mux(**change)], [service()], NOW)
	assert (len(lines(result)), len(result["notes"])) == ((2, 0) if there else (0, 1))
	assert bool(result["scanned"]) == there


def test_the_date_is_that_of_the_oldest_mux():
	result = scan_import.convert([SAT_NET], [mux(), mux("m2", frequency=11302000, scan_last=NOW - 80 * DAY)], [], NOW)
	assert result["scanned"] == time.strftime("%Y-%m-%d", time.gmtime(NOW - 80 * DAY))


@pytest.mark.parametrize("text,position", [("19.2E", 192), ("5.0W", -50), ("13E", 130), ("180.0W", -1800), ("", None), (None, None), ("200.0E", None)])
def test_orbital_position(text, position):
	assert scan_import.orbital_position(text) == position


def test_west_streams_and_networks_without_ids():
	net = dict(SAT_NET, orbital_pos="5.0W")
	result = scan_import.convert([net], [mux(stream_id=5, pls_mode="GOLD", pls_code=9, tsid=0x10000, onid=0x10000, polarisation="H")], [], NOW)
	assert lines(result) == ["t:0dde2bdd:0000:0000,s:11229000:22000000:0:0:3550:2:0:1:0:3:2,MIS/PLS:5:9:1"]


def test_one_mux_in_two_networks_and_odd_names():
	result = scan_import.convert([SAT_NET, dict(SAT_NET, uuid="two")], [mux(), mux("m2", "two")],
		[service(), service("m2"), service("m2", 6, svcname='A "B"\n', provider="X, Y", lcn=None),
		service(sid=7, last_seen=NOW - 100 * DAY)], NOW)
	assert [x[:6] for x in lines(result)] == ["t:00c0", "s:0005", "s:0006"]
	assert lines(result)[2].endswith(",\"A 'B'\",p:X; Y")


def test_the_repository_reads_every_line():
	result = scan_import.convert([SAT_NET, CABLE_NET], [mux(), CABLE, ANTENNA], [service(), service("c1", 6), service("t1", 7)], NOW)
	problems = []
	assert receiver_pr.check_lamedb(result["text"].encode(), problems, {"satellite", "cable", "terrestrial"}) == {192}
	assert problems == []


# --- the whole run ---

@pytest.fixture
def server(monkeypatch):
	monkeypatch.delenv("TVH_USER", raising=False)
	fake = Tvheadend()
	fake.networks, fake.muxes, fake.services = [SAT_NET, CABLE_NET], [mux(), CABLE, ANTENNA], [service(), service("c1", 6, provider="Kabel")]
	yield fake
	fake.close()


@pytest.fixture
def conf(tmp_path):
	path = tmp_path / "own" / "scan.conf"
	path.parent.mkdir()
	path.write_text("[upload]\nupstream = tester/dvbgen\nregion = NL\nname = tvh\n")
	(path.parent / "channellistsupdate.token").write_text(TOKEN + "\n")
	return path


def run(server, conf, *args, api=None, answer=None, monkeypatch=None):
	out = []
	if monkeypatch is not None:
		monkeypatch.setattr(up, "terminal_answer", lambda text: out.append(text) or answer)
	code = scan_import.main(["--from-tvheadend", server.url, "--config", str(conf), *args], transport=api or no_network, out=out.append,
		sleep=lambda s: None)
	return code, "\n".join(out)


def no_network(*args, **kw):
	raise AssertionError("a request to GitHub")


def uploaded(api):
	return {p: text for repo in api.repos.values() for branch in repo["branches"].values() for p, text in branch.items() if "/tvh." in p}


def test_dry_run_shows_what_goes_and_sends_and_keeps_nothing(server, conf, tmp_path):
	before = sorted(tmp_path.rglob("*"))
	code, text = run(server, conf, "--dry-run")
	assert code == 0 and "would upload" in text and '"tool": "tvheadend"' in text and "1 transponders" in text and "1 services" in text
	assert sorted(tmp_path.rglob("*")) == before
	assert server.writes == [] and set(server.paths) == {"mpegts/network/grid", "mpegts/mux/grid", "mpegts/service/grid"}
	assert "Secret" not in text and "/tmp" not in text.replace(str(tmp_path), "")


def test_save_writes_what_goes(server, conf, tmp_path):
	assert run(server, conf, "--dry-run", "--save", str(tmp_path / "s.lamedb5"))[0] == 0
	text = (tmp_path / "s.lamedb5").read_text()
	assert text.count("\nt:") == 1 and text.count("\ns:") == 1 and text.count("\nl:") == 1  # no cable without the opt-in


@pytest.mark.parametrize("answer", ["no", "", None])
def test_nothing_goes_without_a_yes(server, conf, monkeypatch, answer):
	code, text = run(server, conf, answer=answer, monkeypatch=monkeypatch)  # no_network: a request would fail
	assert code == 1 and "would upload" in text and "nothing sent" in text


def test_the_pull_request_passes_the_check(server, conf, monkeypatch):
	api = FakeAPI(user="anna")
	code, text = run(server, conf, api=api, answer="yes", monkeypatch=monkeypatch)
	assert code == 0, text
	assert "pull request opened" in text and len(api.pulls) == 1
	files = uploaded(api)
	assert sorted(p.rpartition("/")[2] for p in files) == ["tvh.json", "tvh.lamedb5"]
	problems = []
	meta = receiver_pr.check_json(next(t for p, t in files.items() if p.endswith(".json")), "tvh", "anna", problems)
	receiver_pr.check_lamedb(next(t for p, t in files.items() if p.endswith(".lamedb5")), problems)
	assert problems == [] and meta["tool"] == "tvheadend"
	assert meta["scanned"] == time.strftime("%Y-%m-%d", time.gmtime(NOW - 5 * DAY))
	assert (conf.parent / "channellistsupdate" / "upload-state.json").exists()


def test_at_most_one_upload_a_day_whatever_the_date_of_the_scan(server, conf):
	api = FakeAPI(user="anna")
	assert run(server, conf, "--yes", api=api)[0] == 0
	for age in (5, 4):  # the same oldest mux, and another
		server.muxes = [mux(scan_last=NOW - age * DAY), mux("m2", frequency=11302000 + age * 40000, tsid=9, scan_last=NOW)]
		code, text = run(server, conf, "--yes", api=api)
		assert code == 1 and "already uploaded today (" + time.strftime("%Y-%m-%d") in text
	state = conf.parent / "channellistsupdate" / "upload-state.json"
	state.write_text(state.read_text().replace("sent ", "sent 2020-01-01 "))  # another day: the scan of that date is no obstacle
	server.muxes = [mux(), mux("m2", frequency=11302000, tsid=9)]
	assert run(server, conf, "--yes", api=api)[0] == 0


SHARE = "only_satellite = no\nshare_cable = yes\ncable_provider = Kabel\n"


@pytest.mark.parametrize("settings,answer,cable", [("", "yes", False), (SHARE, "yes", True), (SHARE, None, False),
	(SHARE.replace("only_satellite = no\n", ""), "yes", False)])
def test_cable_only_with_the_settings_and_a_yes_to_the_warning(server, conf, monkeypatch, settings, answer, cable):
	conf.write_text(conf.read_text() + settings)
	api = FakeAPI(user="anna")
	code, text = run(server, conf, "--yes", api=api, answer=answer, monkeypatch=monkeypatch)
	assert code == 0, text
	assert (up.SHARE_WARNING in text) == ("only_satellite" in settings)
	files = uploaded(api)
	scan, meta = (next(t for p, t in files.items() if p.endswith(end)).decode() for end in (".lamedb5", ".json"))
	assert (",c:330000:" in scan) == ("opt_in" in meta) == cable
	assert ",t:474" not in scan and "Secret" not in scan + meta


def test_the_password_is_never_shown_or_kept(conf, tmp_path, monkeypatch, capsys):
	server = Tvheadend(password="hunter2-x")
	server.networks, server.muxes = [SAT_NET], [mux()]
	try:
		monkeypatch.setenv("TVH_PASSWORD", "hunter2-x")
		code, text = run(server, conf, "--user", "admin", "--dry-run")
		assert code == 0
		secret = tmp_path / "pw"
		secret.write_text("wrong-pw-y\n")
		wrong = run(server, conf, "--user", "admin", "--password-file", str(secret), "--dry-run")
		assert wrong[0] == 1 and "HTTP 401" in wrong[1]
		url = server.url
		server.url = url.replace("http://", "http://admin:hunter2-x@")
		refused = run(server, conf, "--dry-run")
		server.url = url
		assert refused[0] == 1 and "must not hold a user or password" in refused[1]
		secret.unlink()
	finally:
		server.close()
	shown = text + wrong[1] + refused[1] + "".join(capsys.readouterr())
	assert "hunter2" not in shown and "wrong-pw" not in shown and TOKEN not in shown
	assert not any("hunter2" in p.read_text() for p in tmp_path.rglob("*") if p.is_file())


@pytest.mark.parametrize("url", ["localhost:9981", "ftp://x", "http://", "http://x:abc", "http://x/?a=1"])
def test_a_wrong_address(conf, url):
	out = []
	assert scan_import.main(["--from-tvheadend", url, "--config", str(conf)], transport=no_network, out=out.append) == 1
	assert "must look like" in out[0]


def test_settings_of_its_own(server, conf, tmp_path):
	assert "of a receiver" in run(server, up.CONFIG)[1]
	assert "not found" in run(server, tmp_path / "none.conf")[1]
	conf.write_text(conf.read_text().replace("name = tvh\n", ""))
	assert "--name" in run(server, conf, "--dry-run")[1]
	assert run(server, conf, "--dry-run", "--name", "tvh")[0] == 0


def test_nothing_found(server, conf):
	server.muxes = [mux(scan_result=2)]
	code, text = run(server, conf, "--yes")
	assert code == 1 and "1 muxes left out: no successful scan" in text and "nothing to send" in text


# --- our own list does not come back ---

def test_our_list_put_into_tvheadend_and_scanned_changes_nothing(server, conf, tmp_path):
	"""The list goes in with channel_lists_update_tvheadend.py, TVHeadend scans it with success, and the scan comes back while the sources
	now have other values: the output is that of the sources."""
	server.networks, server.muxes, server.services = [], [], []
	(tmp_path / "Test-19.2E").write_text(SAT)
	assert tvh.main(["--tvh", server.url, "install", str(tmp_path / "Test-19.2E")]) == 0
	assert server.muxes
	for n, m in enumerate(server.muxes):
		m.update(scan_result=1, scan_last=NOW, tsid=100 + n, onid=1)
	saved = tmp_path / "tvh.lamedb5"
	assert run(server, conf, "--dry-run", "--save", str(saved))[0] == 0
	(tmp_path / "tvh.json").write_text(json.dumps({"tool": "tvheadend", "scanned": time.strftime("%Y-%m-%d")}))
	scan = lamedb.observations(str(saved), "anna/tvh")
	assert len(scan) == len(server.muxes) and all(o.presence for o in scan)
	corrected = [o.copy(source="list", presence=False, transponder=type(o.transponder)(o.transponder.frequency + 300, o.transponder.polarization,
		o.transponder.symbol_rate - 1000, 9, 1, 5)) for o in scan]
	config = Config(weights={"list": 3.0, "anna/tvh": 3.0}, groups={"anna/tvh": "receivers"}, trusted={"anna"})
	def output(found):
		return combine(found, config).satellites[0].transponders

	assert output(corrected + scan) == output(corrected)
	counted = [o.copy(presence=False) for o in scan] + [o.copy(source="bob/tvh", presence=False) for o in scan]
	config = Config(weights={"list": 1.0}, single_source_weight=1.0, groups={"anna/tvh": "receivers", "bob/tvh": "receivers"}, trusted={"anna"})
	assert output(corrected + counted) != output(corrected)  # as a measurement they would
