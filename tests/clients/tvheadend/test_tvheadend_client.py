"""clients/tvheadend/channel_lists_update_tvheadend.py: the dvbv5 files into TVHeadend as muxes through its API. The
conversion to TVHeadend's names (16APSK for APSK/16, which TVHeadend's own reader of these files skips), the matching
against the muxes TVHeadend has, and whole runs against a fake TVHeadend API over HTTP with a local results folder."""
import base64
import hashlib
import importlib.util
import json
import threading
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from dvbgen.formats import dvbv5

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "clients" / "tvheadend" / "channel_lists_update_tvheadend.py"
_spec = importlib.util.spec_from_file_location("channel_lists_update_tvheadend", SCRIPT)
tvh = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tvh)

# Four transponders of 19.2E as the results branch writes them: 16APSK, 32APSK (made up), 8PSK, DVB-S.
SAT = """# 19.2E Astra 1N/1P

[CHANNEL]
	DELIVERY_SYSTEM = DVBS2
	FREQUENCY = 12266000
	POLARIZATION = HORIZONTAL
	SYMBOL_RATE = 31429000
	INNER_FEC = 4/5
	MODULATION = APSK/16
	INVERSION = AUTO

[CHANNEL]
	DELIVERY_SYSTEM = DVBS2
	FREQUENCY = 12100000
	POLARIZATION = VERTICAL
	SYMBOL_RATE = 30000000
	INNER_FEC = 3/4
	MODULATION = APSK/32
	INVERSION = AUTO
	STREAM_ID = 5
	PLS_CODE = 131070
	PLS_MODE = 1

[CHANNEL]
	DELIVERY_SYSTEM = DVBS2
	FREQUENCY = 11229000
	POLARIZATION = VERTICAL
	SYMBOL_RATE = 22000000
	INNER_FEC = 2/3
	MODULATION = PSK/8
	INVERSION = AUTO

[CHANNEL]
	DELIVERY_SYSTEM = DVBS
	FREQUENCY = 11494000
	POLARIZATION = HORIZONTAL
	SYMBOL_RATE = 22000000
	INNER_FEC = 2/3
	MODULATION = QPSK
	INVERSION = AUTO
"""
CABLE = """# Example cable

[CHANNEL]
	DELIVERY_SYSTEM = DVBC/ANNEX_A
	FREQUENCY = 474000000
	SYMBOL_RATE = 6900000
	INNER_FEC = NONE
	MODULATION = QAM/256
	INVERSION = AUTO
"""
TERR = """# Example region

[CHANNEL]
	DELIVERY_SYSTEM = DVBT2
	FREQUENCY = 554000000
	BANDWIDTH_HZ = 8000000
	CODE_RATE_HP = 2/3
	CODE_RATE_LP = AUTO
	MODULATION = QAM/256
	TRANSMISSION_MODE = 32K
	GUARD_INTERVAL = 19/256
	HIERARCHY = NONE
	INVERSION = AUTO
	STREAM_ID = 1

[CHANNEL]
	DELIVERY_SYSTEM = DVBT
	FREQUENCY = 506000000
	BANDWIDTH_HZ = 1712000
	CODE_RATE_HP = 6/7
	CODE_RATE_LP = AUTO
	MODULATION = QAM/16
	TRANSMISSION_MODE = 4K
	GUARD_INTERVAL = 1/4
	HIERARCHY = AUTO
	INVERSION = AUTO
"""


# --- conversion -----------------------------------------------------------------------------------------------------

def test_apsk_gets_tvheadend_names():
	kind, confs, notes, title = tvh.convert(SAT)
	assert kind == "dvbs" and title == "19.2E Astra 1N/1P" and notes == []
	assert [c["modulation"] for c in confs] == ["16APSK", "32APSK", "PSK/8", "QPSK"]
	assert confs[0] == {"delsys": "DVB-S2", "frequency": 12266000, "polarisation": "H", "symbolrate": 31429000,
		"modulation": "16APSK", "fec": "4/5", "rolloff": "AUTO", "pilot": "AUTO", "stream_id": -1, "pls_mode": "ROOT",
		"pls_code": 1}
	assert (confs[1]["stream_id"], confs[1]["pls_mode"], confs[1]["pls_code"]) == (5, "GOLD", 131070)
	assert (confs[3]["delsys"], confs[3]["rolloff"]) == ("DVB-S", "35")


@pytest.mark.parametrize("name", sorted(set(dvbv5.MODULATION.values())))
def test_every_satellite_modulation_of_the_generator_converts(name):
	text = SAT.split("[CHANNEL]")[0] + "[CHANNEL]\n\tDELIVERY_SYSTEM = DVBS2\n\tFREQUENCY = 11000000\n" \
		"\tPOLARIZATION = VERTICAL\n\tSYMBOL_RATE = 27500000\n\tMODULATION = %s\n" % name
	notes = []
	assert tvh.mux_conf(tvh.parse_dvbv5(text)[0][0], notes)[1]["modulation"] in ("QPSK", "PSK/8", "16APSK", "32APSK",
		"QAM/16")
	assert notes == []


def test_every_value_of_the_generator_converts_or_falls_back_with_a_note():
	sat_fec = set(dvbv5.FEC_NAMES.values())
	for fec in sat_fec:
		notes = []
		block = {"_line": 1, "DELIVERY_SYSTEM": "DVBS2", "FREQUENCY": "11000000", "POLARIZATION": "V",
			"SYMBOL_RATE": "27500000", "INNER_FEC": fec}
		conf = tvh.mux_conf(block, notes)[1]
		assert conf["fec"] == fec or (conf["fec"] == "AUTO" and len(notes) == 1), fec
	for system in dvbv5.CABLE_SYSTEM.values():
		for mod in dvbv5.CABLE_MODULATION.values():
			for fec in dvbv5.CABLE_FEC_NAMES.values():
				block = {"_line": 1, "DELIVERY_SYSTEM": system, "FREQUENCY": "474000000", "MODULATION": mod,
					"INNER_FEC": fec}
				assert tvh.mux_conf(block, [])[1]["constellation"] == mod
	for system in ("DVBT", "DVBT2"):
		for bw in dvbv5.TERRESTRIAL_BANDWIDTH.values():
			for mod in dvbv5.T_MODULATION_NAMES.values():
				block = {"_line": 1, "DELIVERY_SYSTEM": system, "FREQUENCY": "554000000", "BANDWIDTH_HZ": str(bw),
					"MODULATION": mod}
				assert tvh.mux_conf(block, [])[1]["constellation"] == mod
		for table, key, field in ((dvbv5.T_FEC_NAMES, "CODE_RATE_HP", "fec_hi"), (dvbv5.T_MODE_NAMES,
				"TRANSMISSION_MODE", "transmission_mode"), (dvbv5.T_GUARD_NAMES, "GUARD_INTERVAL", "guard_interval"),
				(dvbv5.T_HIERARCHY_NAMES, "HIERARCHY", "hierarchy")):
			for value in table.values():
				notes = []
				conf = tvh.mux_conf({"_line": 1, "DELIVERY_SYSTEM": system, "FREQUENCY": "554000000", key: value},
					notes)[1]
				assert conf[field].upper() == value or (conf[field] == "AUTO" and len(notes) == 1), (key, value)


def test_cable_and_terrestrial():
	kind, confs, notes, _ = tvh.convert(CABLE)
	assert kind == "dvbc" and confs == [{"delsys": "DVB-C", "frequency": 474000000, "symbolrate": 6900000,
		"constellation": "QAM/256", "fec": "NONE"}] and notes == []
	kind, confs, notes, _ = tvh.convert(TERR)
	assert kind == "dvbt"
	assert confs[0] == {"delsys": "DVB-T2", "frequency": 554000000, "bandwidth": "8MHz", "constellation": "QAM/256",
		"transmission_mode": "32k", "guard_interval": "19/256", "hierarchy": "NONE", "fec_hi": "2/3", "fec_lo": "AUTO",
		"plp_id": 1}
	assert (confs[1]["bandwidth"], confs[1]["fec_hi"], confs[1]["transmission_mode"], confs[1]["plp_id"]) == \
		("1.712MHz", "AUTO", "AUTO", -1)
	assert len(notes) == 2 and any("6/7" in n for n in notes) and any("4K" in n for n in notes)


@pytest.mark.parametrize("change, message", [
	(("MODULATION = APSK/16", "MODULATION = APSK/128"), "MODULATION = APSK/128"),
	(("FREQUENCY = 12266000", "FREQUENCY = 12266"), "not in kHz"),
	(("POLARIZATION = HORIZONTAL", "POLARIZATION = X"), "POLARIZATION"),
	(("DELIVERY_SYSTEM = DVBS\n", "DELIVERY_SYSTEM = ISDBS\n"), "not supported"),
	(("SYMBOL_RATE = 31429000", "SYMBOL_RATE = fast"), "not a number"),
	(("INVERSION = AUTO\n\n[CHANNEL]", "INVERSION = AUTO\nnonsense\n[CHANNEL]"), "not KEY = VALUE"),
], ids=["apsk128", "units", "pol", "system", "number", "syntax"])
def test_refused(change, message):
	with pytest.raises(tvh.Refused, match=message):
		tvh.convert(SAT.replace(*change, 1))


def test_mixed_kinds_and_empty_refused():
	with pytest.raises(tvh.Refused, match="several delivery kinds"):
		tvh.convert(SAT + CABLE.split("\n", 1)[1])
	with pytest.raises(tvh.Refused, match="no \\[CHANNEL\\]"):
		tvh.convert("# nothing\n")


@pytest.mark.parametrize("name, position", [("Astra-1N-1P-19.2E", "19.2E"), ("dvb-s/Hispasat-30.0W", "30.0W"),
	("Thor-5-6-7-0.8W", "0.8W"), ("Eutelsat-7E", "7.0E"), ("nl-Example_Kabel", None)])
def test_orbital_position(name, position):
	assert tvh.orbital_position(name) == position


# --- matching -------------------------------------------------------------------------------------------------------

def test_plan_matches_near_frequencies_and_keeps_others():
	_, confs, _, _ = tvh.convert(SAT)
	existing = [
		dict(confs[0], uuid="a", frequency=12266500),  # 500 kHz off at 31 MS/s: the same, frequency corrected
		dict(confs[2], uuid="b"),  # identical
		dict(confs[1], uuid="c", stream_id=6),  # other stream: not the same
		{"uuid": "d", "frequency": 10714000, "polarisation": "H", "stream_id": -1},  # not in the file
	]
	create, update, same, extra = tvh.plan("dvbs", confs, existing)
	assert [c["frequency"] for c in create] == [12100000, 11494000]
	assert update == [("a", {"frequency": 12266000}, confs[0])]
	assert (same, extra) == (1, 2)


def test_plan_narrow_carriers_one_mhz_apart_stay_apart():
	confs = [{"frequency": 11694000, "polarisation": "V", "symbolrate": 940000, "stream_id": -1},
		{"frequency": 11695000, "polarisation": "V", "symbolrate": 285000, "stream_id": -1}]
	existing = [dict(confs[0], uuid="x")]
	create, update, same, extra = tvh.plan("dvbs", confs, existing)
	assert create == [confs[1]] and same == 1 and update == [] and extra == 0


def test_plan_two_transponders_on_one_frequency_are_not_swapped():
	# 10 satellite lists have these (another symbol rate, FEC or PLS on the same frequency); TVHeadend gives the muxes
	# in an order of its own
	a = {"frequency": 12226000, "polarisation": "V", "symbolrate": 30000000, "stream_id": 20, "fec": "5/6"}
	b = {"frequency": 12226000, "polarisation": "V", "symbolrate": 31400000, "stream_id": 20, "fec": "2/3"}
	existing = [dict(b, uuid="b"), dict(a, uuid="a")]
	assert tvh.plan("dvbs", [a, b], existing) == ([], [], 2, 0)
	# one of them has another FEC now: only that one is corrected, and it is not taken for the other
	existing[1]["fec"] = "3/4"
	assert tvh.plan("dvbs", [a, b], existing) == ([], [("a", {"fec": "5/6"}, a)], 1, 0)
	assert tvh.plan("dvbs", [b, a], existing) == ([], [("a", {"fec": "5/6"}, a)], 1, 0)
	# both changed: the mux with the fewest other values, not the first of the list
	existing[0]["fec"] = "3/4"
	assert [u[:2] for u in tvh.plan("dvbs", [a, b], existing)[1]] == [("a", {"fec": "5/6"}), ("b", {"fec": "2/3"})]


def test_plan_reports_changed_modulation():
	_, confs, _, _ = tvh.convert(SAT)
	create, update, same, _ = tvh.plan("dvbs", confs[:1], [dict(confs[0], uuid="u", modulation="AUTO")])
	assert update == [("u", {"modulation": "16APSK"}, confs[0])] and not create


# --- whole runs against a fake TVHeadend ------------------------------------------------------------------------------

class FakeTvheadend:
	"""The few API calls the helper uses, with Basic authentication when a password is set."""

	def __init__(self, password=None):
		self.password, self.networks, self.muxes, self.writes = password, [], [], []
		fake = self

		class Handler(BaseHTTPRequestHandler):
			def log_message(self, *args):
				pass

			def do_POST(self):
				if fake.password:
					want = "Basic " + base64.b64encode(("admin:" + fake.password).encode()).decode()
					if self.headers.get("Authorization") != want:
						self.send_response(401)
						self.send_header("WWW-Authenticate", 'Basic realm="tvheadend"')
						self.end_headers()
						return
				length = int(self.headers.get("Content-Length", 0))
				params = {k: v[0] for k, v in urllib.parse.parse_qs(self.rfile.read(length).decode()).items()}
				body = fake.handle(self.path[len("/api/"):], params)
				data = json.dumps(body).encode()
				self.send_response(200)
				self.send_header("Content-Type", "application/json")
				self.send_header("Content-Length", str(len(data)))
				self.end_headers()
				self.wfile.write(data)

		self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
		self.url = "http://127.0.0.1:%d" % self.server.server_address[1]
		threading.Thread(target=self.server.serve_forever, daemon=True).start()

	def handle(self, path, params):
		if path == "mpegts/network/grid":
			return {"entries": self.networks, "total": len(self.networks)}
		if path == "mpegts/mux/grid":  # as TVHeadend: the muxes of a disabled network only with hidemode=none
			off = [n["uuid"] for n in self.networks if n.get("enabled") is False and params.get("hidemode") != "none"]
			muxes = [m for m in self.muxes if m["network_uuid"] not in off]
			return {"entries": muxes, "total": len(muxes)}
		if path == "idnode/load":
			return {"entries": [{"uuid": n["uuid"], "class": n["cls"], "params": []} for n in self.networks
				if n["uuid"] == params["uuid"]]}
		self.writes.append(path)
		if path == "mpegts/network/create":
			conf = json.loads(params["conf"])
			net = dict(conf, uuid="net%d" % len(self.networks), cls=params["class"])
			self.networks.append(net)
			return {"uuid": net["uuid"]}
		if path == "mpegts/network/mux_create":
			net = next(n for n in self.networks if n["uuid"] == params["uuid"])
			mux = dict(json.loads(params["conf"]), uuid="mux%d" % len(self.muxes), network_uuid=net["uuid"],
				network=net["networkname"])
			self.muxes.append(mux)
			return {"uuid": mux["uuid"]}
		if path == "idnode/save":
			node = json.loads(params["node"])
			next(m for m in self.muxes if m["uuid"] == node["uuid"]).update(node)
			return {}
		if path == "mpegts/network/scan":
			return {}
		raise AssertionError(path)

	def close(self):
		self.server.shutdown()
		self.server.server_close()


@pytest.fixture
def fake():
	server = FakeTvheadend()
	yield server
	server.close()


@pytest.fixture
def results(tmp_path):
	"""A local copy of the results branch with formats/dvbv5/ and its SHA256SUMS."""
	root = tmp_path / "results" / "formats" / "dvbv5"
	files = {"dvb-s/Astra-1N-1P-19.2E": SAT, "dvb-c/xx-Example_Kabel": CABLE, "dvb-t/xx-Example_Region": TERR,
		"dvb-s/Astra-2E-2F-2G-28.2E": SAT.replace("19.2E", "28.2E")}
	for name, text in files.items():
		(root / name).parent.mkdir(parents=True, exist_ok=True)
		(root / name).write_text(text)
	(root / "SHA256SUMS").write_text("".join("%s  %s\n" % (hashlib.sha256(t.encode()).hexdigest(), n)
		for n, t in sorted(files.items())) + "0" * 64 + "  dvbv5.tar.gz\n")
	return tmp_path / "results"


def run(fake, results, *args):
	return tvh.main(["--tvh", fake.url, "-s", str(results)] + list(args))


def test_install_creates_network_and_all_muxes_with_apsk(fake, results, capsys):
	assert run(fake, results, "install", "19.2E") == 0
	assert fake.networks == [{"networkname": "Astra-1N-1P-19.2E", "autodiscovery": 0, "skipinitscan": False,
		"idlescan": False, "orbital_pos": "19.2E", "uuid": "net0", "cls": "dvb_network_dvbs"}]
	assert sorted(m["modulation"] for m in fake.muxes) == ["16APSK", "32APSK", "PSK/8", "QPSK"]
	out = capsys.readouterr().out
	assert "4 transponders: 4 new (2 APSK), 0 corrected, 0 unchanged, 0 other muxes kept" in out
	# a second run changes nothing
	fake.writes.clear()
	assert run(fake, results, "install", "dvb-s/Astra-1N-1P-19.2E") == 0
	assert fake.writes == []
	assert "0 new (0 APSK), 0 corrected, 4 unchanged" in capsys.readouterr().out


def test_install_corrects_and_keeps_existing(fake, results, capsys):
	fake.networks.append({"uuid": "old", "networkname": "mine", "orbital_pos": "19.2E", "cls": "dvb_network_dvbs"})
	_, confs, _, _ = tvh.convert(SAT)
	fake.muxes += [dict(confs[0], uuid="m1", network_uuid="old", network="mine", modulation="AUTO"),
		{"uuid": "m2", "network_uuid": "old", "network": "mine", "frequency": 10714000, "polarisation": "H",
		"stream_id": -1}]
	assert run(fake, results, "--network", "mine", "--scan", "install", "19.2E") == 0
	assert fake.muxes[0]["modulation"] == "16APSK" and len(fake.muxes) == 5
	assert fake.writes.count("mpegts/network/mux_create") == 3 and "mpegts/network/scan" in fake.writes
	out = capsys.readouterr().out
	assert "update 12266 H 31429: modulation=16APSK" in out and "1 corrected, 0 unchanged, 1 other muxes kept" in out


def test_cable_and_terrestrial_networks(fake, results):
	assert run(fake, results, "install", "Kabel", "Region") == 0
	assert [(n["cls"], n["networkname"]) for n in fake.networks] == [("dvb_network_dvbc", "xx-Example_Kabel"),
		("dvb_network_dvbt", "xx-Example_Region")]
	assert "orbital_pos" not in fake.networks[0] and len(fake.muxes) == 3


def test_dry_run_only_reads(fake, results, capsys):
	assert run(fake, results, "-n", "install", "19.2E") == 0
	assert fake.writes == [] and fake.networks == []
	assert "dry run: dvb-s/Astra-1N-1P-19.2E: network 'Astra-1N-1P-19.2E' (new), 4 transponders: 4 new" in \
		capsys.readouterr().out


def test_bad_file_stops_before_any_change(fake, results, tmp_path, capsys):
	bad = tmp_path / "Bad-13.0E"
	bad.write_text(SAT.replace("APSK/32", "APSK/128"))
	assert run(fake, results, "install", "19.2E", str(bad)) == 1
	assert fake.writes == [] and "APSK/128" in capsys.readouterr().err


def test_checksum_mismatch_refused(fake, results, capsys):
	(results / "formats" / "dvbv5" / "dvb-s" / "Astra-1N-1P-19.2E").write_text(SAT + "\n# changed\n")
	assert run(fake, results, "install", "19.2E") == 1
	assert "checksum" in capsys.readouterr().err and fake.writes == []


def test_ambiguous_and_unknown_names(fake, results, capsys):
	assert run(fake, results, "install", "Astra") == 1
	assert "2 lists" in capsys.readouterr().err
	assert run(fake, results, "install", "42.0E") == 1
	assert "no list" in capsys.readouterr().err


def test_position_mismatch_refused(fake, results, capsys):
	fake.networks.append({"uuid": "old", "networkname": "mine", "orbital_pos": "28.2E", "cls": "dvb_network_dvbs"})
	assert run(fake, results, "--network", "mine", "install", "19.2E") == 1
	assert "is for 28.2E" in capsys.readouterr().err and fake.writes == []


@pytest.mark.parametrize("network, name", [({"cls": "dvb_network_dvbs", "orbital_pos": "19.2E"}, "Kabel"),
	({"cls": "dvb_network_dvbc"}, "19.2E"), ({"cls": "dvb_network_dvbt"}, "Kabel")],
	ids=["cable-in-satellite", "satellite-in-cable", "cable-in-terrestrial"])
def test_a_network_of_another_kind_is_refused(fake, results, capsys, network, name):
	fake.networks.append(dict(network, uuid="old", networkname="mine"))
	for args in (["-n"], []):
		assert run(fake, results, *args, "--network", "mine", "install", name) == 1
		assert "network 'mine' is not a" in capsys.readouterr().err and fake.writes == []


def test_a_disabled_network_keeps_its_muxes(fake, results, capsys):
	assert run(fake, results, "install", "19.2E") == 0
	fake.networks[0]["enabled"] = False
	assert run(fake, results, "install", "19.2E") == 0
	assert len(fake.muxes) == 4 and "4 unchanged" in capsys.readouterr().out


def test_list(fake, results, capsys):
	assert run(fake, results, "list", "dvb-s") == 0
	assert capsys.readouterr().out.split() == ["dvb-s/Astra-1N-1P-19.2E", "dvb-s/Astra-2E-2F-2G-28.2E"]


def test_unpacked_tarball_without_sums(fake, tmp_path, capsys):
	folder = tmp_path / "dvbv5" / "dvb-s"
	folder.mkdir(parents=True)
	(folder / "Astra-1N-1P-19.2E").write_text(SAT)
	assert tvh.main(["--tvh", fake.url, "-s", str(tmp_path), "install", "19.2E"]) == 0
	assert len(fake.muxes) == 4


def test_login_with_password_from_environment(results, monkeypatch, capsys):
	server = FakeTvheadend(password="s3cret")
	try:
		monkeypatch.setenv("TVH_PASSWORD", "wrong")
		assert run(server, results, "--user", "admin", "install", "19.2E") == 1
		assert "HTTP 401" in capsys.readouterr().err
		monkeypatch.setenv("TVH_PASSWORD", "s3cret")
		assert run(server, results, "--user", "admin", "install", "19.2E") == 0
		assert len(server.muxes) == 4
		assert "s3cret" not in capsys.readouterr().out
	finally:
		server.close()


def test_unreachable(results, capsys):
	assert tvh.main(["--tvh", "http://127.0.0.1:9", "-s", str(results), "install", "19.2E"]) == 1
	assert "not reachable" in capsys.readouterr().err


def test_download_only_over_https():
	with pytest.raises(tvh.Refused, match="https"):
		tvh.fetch("http://example.invalid/x")


# --- ordinary mistakes give one line, not a traceback -----------------------------------------------------------------

def test_a_password_file_that_can_not_be_read(fake, results, tmp_path, capsys):
	latin = tmp_path / "latin1"
	latin.write_bytes(b"caf\xe9\n")
	for path in (tmp_path / "none", latin):
		assert run(fake, results, "--user", "admin", "--password-file", str(path), "install", "19.2E") == 1
		err = capsys.readouterr().err
		assert err.startswith("refused: ") and path.name in err and "caf" not in err


def test_a_file_that_is_not_utf_8(fake, results, tmp_path, capsys):
	bad = tmp_path / "Bad-13.0E"
	bad.write_bytes(SAT.encode() + b"# caf\xe9\n")
	assert run(fake, results, "install", str(bad)) == 1
	assert "refused: " in capsys.readouterr().err and fake.writes == []


def test_a_list_that_is_missing_in_the_local_copy(fake, results, capsys):
	(results / "formats" / "dvbv5" / "dvb-s" / "Astra-1N-1P-19.2E").unlink()
	assert run(fake, results, "install", "19.2E") == 1
	assert "refused: " in capsys.readouterr().err


class CutOff(BaseHTTPRequestHandler):
	"""A server that promises more bytes than it sends."""

	def log_message(self, *args):
		pass

	def do_POST(self):
		self.send_response(200)
		self.send_header("Content-Length", "1000")
		self.end_headers()
		self.wfile.write(b'{"entries": [')

	do_GET = do_POST


def test_an_answer_that_is_cut_off(results, monkeypatch, capsys):
	server = ThreadingHTTPServer(("127.0.0.1", 0), CutOff)
	threading.Thread(target=server.serve_forever, daemon=True).start()
	url = "http://127.0.0.1:%d" % server.server_address[1]
	try:
		assert tvh.main(["--tvh", url, "-s", str(results), "install", "19.2E"]) == 1
		assert "refused: TVHeadend" in capsys.readouterr().err
		opened = urllib.request.urlopen
		monkeypatch.setattr(tvh.urllib.request, "urlopen", lambda _url, timeout: opened(url, timeout=timeout))
		assert tvh.main(["-u", "https://example.invalid", "list"]) == 1
		assert "refused: download failed" in capsys.readouterr().err
	finally:
		server.shutdown()
		server.server_close()


def test_a_web_address_without_http(results, capsys):
	assert tvh.main(["--tvh", "tvheadend", "-s", str(results), "install", "19.2E"]) == 1
	assert "refused: TVHeadend" in capsys.readouterr().err
