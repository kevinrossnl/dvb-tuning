"""Cable and terrestrial from receiver uploads (dvbgen/sources/lamedb.py with the opt-in of the description), their
services (dvbgen/services.py through the command networks), the logical channel numbers of the l: lines and the
readable report (dvbgen/networks.py). Providers, regions and channel names are invented."""
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dvbgen import __main__ as cli
from dvbgen import network_pages, network_report, networks, report_pages, services
from dvbgen.formats import networkxml
from dvbgen.combine import Config
from dvbgen.model import CABLE, SATELLITE, TERRESTRIAL, CableTransponder, Observation, TerrestrialTransponder
from dvbgen.sources import lamedb

ROOT = Path(__file__).resolve().parents[2]

SAT = ("t:00c00000:03ea:0001,s:11229000:22000000:1:2:192:2:0:1:2:0:2",
	's:6d66:00c00000:03ea:0001:25:0:0,"Beispiel Eins HD",p:Beispiel',
	"l:6d66:00c00000:03ea:0001:1")
# Cable: 346 and 354 MHz, 6900 kS/s, QAM256 (5), FEC auto, inversion as the tuner found it (1), annex A.
CAB = ("t:ffff0000:0451:22b8,c:346000:6900000:1:5:0:0:0",
	"t:ffff0000:0452:22b8,c:354000:6900000:1:5:0:0:0",
	's:0101:ffff0000:0451:22b8:1:0:0,"Musterkanal 1",p:Musterkabel',
	's:0102:ffff0000:0451:22b8:2:0:0,"Musterradio",p:Musterkabel',
	's:0201:ffff0000:0452:22b8:25:0:0,"Musterkanal 2 HD",p:Musterkabel',
	"l:0101:ffff0000:0451:22b8:1",
	"l:0201:ffff0000:0452:22b8:2")
# Terrestrial: 506 MHz DVB-T2, bandwidth 8 MHz (enum 0), code rate HP 4/5 (9: auto in terrestrial.xml), PLP -1.
TER = ("t:eeee0000:0101:20fa,t:506000000:0:9:5:4:6:7:4:0:0:1:-1",
	's:0301:eeee0000:0101:20fa:25:0:0,"Testland Regional HD",p:Testfunk',
	"l:0301:eeee0000:0101:20fa:3")
CABLE_BLOCK = {"country": "AT", "provider": "Musterkabel Nord"}
TERRESTRIAL_BLOCK = {"country": "AT", "region": "Beispieltal"}


def upload(folder, account, name="box", opt_in=("cable", "terrestrial"), lines=SAT + CAB + TER):
	"""inputs/receivers/<account>/<name>.lamedb5 and .json as the plugin writes them."""
	d = folder / account
	d.mkdir(parents=True, exist_ok=True)
	(d / f"{name}.lamedb5").write_text("eDVB services /5/\n" + "\n".join(lines) + "\n", encoding="utf-8")
	# scanned yesterday: a fixed date would pass the age limit of a scan (90 days) and make the tests fail one day
	scanned = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")
	meta = {"name": name, "contributor": account, "region": "AT", "positions": [192], "scanned": scanned,
		"tool": "plugin", "format": 1, "version": "1.0"}
	if opt_in:
		meta["opt_in"] = list(opt_in)
		if "cable" in opt_in:
			meta["cable"] = CABLE_BLOCK
		if "terrestrial" in opt_in:
			meta["terrestrial"] = TERRESTRIAL_BLOCK
	(d / f"{name}.json").write_text(json.dumps(meta), encoding="utf-8")
	return str(d / f"{name}.lamedb5")


# --- reading ---

def test_receiver_networks_needs_the_opt_in_and_a_valid_block():
	meta = {"opt_in": ["cable"], "cable": CABLE_BLOCK, "terrestrial": TERRESTRIAL_BLOCK}
	assert lamedb.receiver_networks(meta) == {CABLE: ("AT-musterkabelnord", "Musterkabel Nord")}  # terrestrial not opted in
	assert lamedb.receiver_networks({"cable": CABLE_BLOCK}) == {}
	assert lamedb.receiver_networks({"opt_in": ["cable"], "cable": {"country": "ZZ", "provider": "X"}}) == {}
	assert lamedb.receiver_networks({"opt_in": ["cable"], "cable": {"country": "AT", "provider": ""}}) == {}
	assert lamedb.receiver_networks(None) == {} and lamedb.receiver_networks({"opt_in": "cable"}) == {}


def test_the_network_key_is_the_one_of_the_open_sources():
	# "Beispielnetz (AT)" with countrycode AUT in a cables.xml and the provider "Beispielnetz" of a receiver in AT
	assert networks.network_key("AT", "Beispielnetz") == networks.network_key("AT", "Beispielnetz (AT)") == "AT-beispielnetz"
	assert networks.network_key("AT", "Musterkabel Nord") == "AT-musterkabelnord"


def test_cable_and_terrestrial_lines_are_read_only_with_the_opt_in(tmp_path, capsys):
	path = upload(tmp_path, "anna")
	found = lamedb.observations(path, "anna/box")
	by = {d: [o for o in found if o.delivery == d] for d in (SATELLITE, CABLE, TERRESTRIAL)}
	assert [len(by[d]) for d in (SATELLITE, CABLE, TERRESTRIAL)] == [1, 2, 1]
	c = by[CABLE][0]
	assert c.network == "AT-musterkabelnord" and c.satellite == "Musterkabel Nord"
	assert c.transponder == CableTransponder(346000, 6900000, modulation=5, fec_inner=0, inversion=2, system=0)
	assert (c.namespace, c.tsid, c.onid) == (0xFFFF0000, 0x451, 0x22B8)
	assert [(s.sid, s.name, s.service_type, s.lcn) for s in c.services] == [(0x101, "Musterkanal 1", 1, 1), (0x102, "Musterradio", 2, None)]
	t = by[TERRESTRIAL][0]
	assert t.network == "AT-beispieltal"
	assert t.transponder == TerrestrialTransponder(506000000, bandwidth=0, constellation=4, code_rate_hp=5, code_rate_lp=5,
		guard_interval=7, transmission_mode=6, hierarchy_information=4, inversion=2, system=1, plp_id=0)
	assert [(s.name, s.lcn) for s in t.services] == [("Testland Regional HD", 3)]
	assert [(s.name, s.lcn) for s in by[SATELLITE][0].services] == [("Beispiel Eins HD", 1)]  # l: lines for satellite too
	assert "skipped" not in capsys.readouterr().err
	# without the opt-in (or without its block) the same file gives satellite only, and says what it skipped
	path = upload(tmp_path, "bert", opt_in=None)
	assert {o.delivery for o in lamedb.observations(path, "bert/box")} == {SATELLITE}
	assert "skipped 2 cable, 1 terrestrial transponders" in capsys.readouterr().err
	path = upload(tmp_path, "carl", opt_in=("cable",))
	assert {o.delivery for o in lamedb.observations(path, "carl/box")} == {SATELLITE, CABLE}
	# a file that is no receiver upload (no account/receiver name) never reads them, description or not
	assert {o.delivery for o in lamedb.observations(upload(tmp_path, "dora"), "settings-x")} == {SATELLITE}


def test_a_line_without_ids_and_services_is_no_evidence(tmp_path, capsys):
	"""Nothing in the file shows that the tuner received anything there. The other lines of the scan count as before."""
	nothing = ("t:ffff0000:0000:0000,c:73000:6900000:2:0:0:0:0", "t:eeee0000:0000:0000,t:490000000:0:5:5:3:2:4:4:2:0:0:0")
	path = upload(tmp_path, "anna", lines=SAT + CAB + TER + nothing)
	found = lamedb.observations(path, "anna/box")
	assert [o.transponder.frequency for o in found if o.delivery == CABLE] == [346000, 354000]
	assert [o.transponder.centre_frequency for o in found if o.delivery == TERRESTRIAL] == [506000000]
	assert "1 cable, 1 terrestrial transponders without TSID, ONID and services do not count" in capsys.readouterr().err
	# one ID is enough, and so is a service; a satellite line never needed them
	partly = ("t:ffff0000:0000:0001,c:73000:6900000:2:5:0:0:0", "t:ffff0000:0002:0000,c:81000:6900000:2:5:0:0:0",
		"t:eeee0000:0000:0000,t:490000000:0:5:5:3:2:4:4:2:0:0:0", 's:0301:eeee0000:0000:0000:1:0:0,"Testland",p:Testfunk',
		"t:00c02bdd:0000:0000,s:11229000:22000000:1:2:192:2:0:1:2:0:2")
	found = lamedb.observations(upload(tmp_path, "bert", lines=partly), "bert/box")
	assert sorted(o.delivery for o in found) == [CABLE, CABLE, SATELLITE, TERRESTRIAL]


def test_a_terrestrial_bandwidth_of_auto_stays_auto():
	text = "eDVB services /5/\nt:eeee0000:0001:0001,t:474000000:3:5:5:3:2:4:4:2:0:0:0\n"
	o = lamedb.parse(text, "a/b", "b", {TERRESTRIAL: ("AT-x", "X")})[0]
	assert o.transponder.bandwidth == 3 and o.transponder.system == 0


# --- voting and services ---

def config_for(sources):
	return Config(groups={s: "receivers" for s in sources if "/" in s}, weights={s: 3 for s in sources if "/" in s})


def cable_obs(tmp_path, accounts):
	out = []
	for a in accounts:
		out += [o for o in lamedb.observations(upload(tmp_path, a), f"{a}/box") if o.delivery == CABLE]
	return out


def test_receivers_of_two_accounts_make_a_provider_with_services(tmp_path):
	obs = cable_obs(tmp_path, ["anna", "bert"])
	r = networks.combine(obs, CABLE, config_for({o.source for o in obs}))
	assert [n.key for n in r.networks] == ["AT-musterkabelnord"] and r.networks[0].countrycode == "AUT"
	assert [t.frequency for t in r.networks[0].transponders] == [346000, 354000]
	groups = services.build(r, r.config, deliveries={CABLE})
	data = groups[(CABLE, "AT-musterkabelnord")]
	assert [tp["namespace"] for tp in data["transponders"]] == ["ffff0000", "ffff0000"]
	first = data["transponders"][0]["services"]
	assert [(s["sid"], s["name"], s.get("lcn")) for s in first] == [(0x101, "Musterkanal 1", 1), (0x102, "Musterradio", None)]
	assert first[0]["confirmations"] == {"receiver_accounts": 2, "receivers": 2}


def test_receivers_of_one_account_are_not_enough_and_are_not_named(tmp_path):
	obs = cable_obs(tmp_path, ["anna"])
	obs += [o.copy(source="anna/box2") for o in obs]
	r = networks.combine(obs, CABLE, config_for({o.source for o in obs}))
	assert r.networks == [] and services.build(r, r.config, deliveries={CABLE}) == {}
	text = "\n".join(network_report.lists(r, found_services={}))
	assert "anna" not in text and "receivers (2)" in text and "receivers of 1 account only" in text
	assert "### Cable: services (0 providers)" in text


def test_receivers_and_an_open_source_vote_together(tmp_path):
	obs = cable_obs(tmp_path, ["anna"])
	open_line = Observation("oe-alliance", 0, "Musterkabel Nord", CableTransponder(346000, 6900000, modulation=3, fec_inner=15),
		delivery=CABLE, network="AT-musterkabelnord")
	cfg = config_for({o.source for o in obs})
	cfg.weights["oe-alliance"] = 1.5
	r = networks.combine(obs + [open_line], CABLE, cfg)
	assert r.networks[0].transponders[0].modulation == 3  # one account that is not trusted changes nothing
	cfg.trusted = {"anna"}
	r = networks.combine(obs + [open_line], CABLE, cfg)
	net = r.networks[0]
	assert net.name == "Musterkabel Nord" and net.transponders[0].modulation == 5  # a trusted account weighs 3
	assert [t.frequency for t in net.transponders] == [346000]  # 354 MHz: receivers of one account only
	text = "\n".join(network_report.lists(r))
	with report_pages.collecting(tmp_path):
		found = network_pages.add(network_report.Made(r, [], [], 3))
		page = report_pages.markdown("cables", "at", report_pages.collected("cables", "at"))
	assert "| modulation | **QAM256** (3, receivers (1)); QAM64 (1.5, oe-alliance) |" in page  # heaviest first
	assert "| FEC | **auto** (3, receivers (1)); none (1.5, oe-alliance) |" in page
	assert "354 MHz" not in page and found["left_out_only_receivers"] == 1  # its provider would tell where the receiver is
	assert "Sources: oe-alliance, receivers (1)" in text


# --- report ---

def test_values_by_name():
	v = networks.value_name
	assert v(CABLE, "fec_inner", 3) == "3/4" and v(CABLE, "fec_inner", 15) == "none" and v(CABLE, "modulation", 5) == "QAM256"
	assert v(CABLE, "frequency", 346000) == "346 MHz" and v(CABLE, "symbol_rate", 6875000) == "6875 kS/s"
	assert v(TERRESTRIAL, "bandwidth", 0) == "8 MHz" and v(TERRESTRIAL, "system", 1) == "DVB-T2"
	assert v(TERRESTRIAL, "system", -1) == "DVB-T/T2" and v(TERRESTRIAL, "code_rate_hp", 2) == "3/4"
	assert v(TERRESTRIAL, "centre_frequency", 474166000) == "474.166 MHz" and v(TERRESTRIAL, "guard_interval", 6) == "19/128"
	assert v(TERRESTRIAL, "constellation", 9) == "9 (unknown)" and v(TERRESTRIAL, "plp_id", 1) == "1"


def test_conflicts_are_summed_up_and_are_rows_of_the_page(tmp_path):
	obs = []
	for n in range(12):
		f = 306000 + 8000 * n
		obs += [Observation("oe-alliance", 0, "Beispielnetz", CableTransponder(f, 6900000, fec_inner=9), delivery=CABLE,
			network="AT-beispielnetz"), Observation("dtv-scan-tables", 0, "Beispielnetz", CableTransponder(f, 6900000,
			fec_inner=15, modulation=5 if n == 0 else 3), delivery=CABLE, network="AT-beispielnetz")]
	r = networks.combine(obs, CABLE, Config(weights={"oe-alliance": 1.5}))
	lines = network_report.lists(r)
	text = "\n".join(lines)
	assert "### Cable: sources disagree (12)" in text
	assert "12 transponders, 13 values: FEC 12, modulation 1." in text
	with report_pages.collecting(tmp_path):
		assert network_pages.add(network_report.Made(r, [], [], 3))["disagree"] == 13
		page = report_pages.markdown("cables", "at", report_pages.collected("cables", "at"))
	assert "## Sources disagree (13)" in page and page.count("| Beispielnetz (AT-beispielnetz) | 306 MHz") == 2
	assert "| 306 MHz 6900 kS/s | FEC | **9/10** (1.5, oe-alliance); none (1, dtv-scan-tables) |" in page


# --- command line ---

def test_command_networks_with_receivers_writes_services_and_the_satellite_output_stays(tmp_path):
	recv = tmp_path / "receivers"
	paths = {a: upload(recv, a) for a in ("anna", "bert")}
	out = tmp_path / "out"
	out.mkdir()
	report = tmp_path / "README.md"
	report.write_text("# Report\n", encoding="utf-8")
	src = [a for p in paths.items() for a in ("--source", f"lamedb:{p[0]}/box={p[1]}:3")]
	for d in ("cable", "terrestrial"):
		assert cli.main(["networks", "--delivery", d, *src, "--out", str(out / f"{d}.xml"), "--report", str(report),
			"--services", str(out / "services"), "--previous-services", str(tmp_path / "none")]) == 0
	nets = networkxml.read(str(out / "cable.xml"), CABLE)
	assert [(n.key, n.name, len(n.transponders)) for n in nets] == [("AT-musterkabelnord", "Musterkabel Nord", 2)]
	assert sorted(p.relative_to(out / "services").as_posix() for p in (out / "services").glob("*/*")) == \
		["cables/AT-musterkabelnord", "terrestrial/AT-beispieltal"]
	ter = json.loads((out / "services" / "terrestrial" / "AT-beispieltal" / "services.json").read_text(encoding="utf-8"))
	assert ter["transponders"][0]["namespace"] == "eeee0000" and ter["transponders"][0]["services"][0]["lcn"] == 3
	text = report.read_text(encoding="utf-8")
	assert "### Cable: services (1 providers)" in text and "### Terrestrial: services (1 regions)" in text
	assert "anna" not in text and "bert" not in text
	# every lamedb5 reads back as its services.json with enigma2's reader
	r = subprocess.run([sys.executable, str(ROOT / "scripts" / "checks" / "services.py"), str(out / "services")],
		capture_output=True, text=True)
	assert r.returncode == 0, r.stdout + r.stderr
	# the command combine reads only the satellite lines of the same files: the output is that of satellite-only files
	plain = tmp_path / "plain"
	plain_paths = {a: upload(plain, a, opt_in=None, lines=SAT) for a in ("anna", "bert")}
	for name, p in (("with", paths), ("without", plain_paths)):
		args = ["combine", *[a for x in p.items() for a in ("--source", f"lamedb:{x[0]}/box={x[1]}:3")],
			"--min-sources", "99", "--single-source-weight", "2", "--out", str(tmp_path / f"{name}.xml"),
			"--report", str(tmp_path / f"{name}.md"), "--services", str(tmp_path / f"{name}-services")]
		assert cli.main(args) == 0
	assert (tmp_path / "with.xml").read_text().split("\n", 3)[3] == (tmp_path / "without.xml").read_text().split("\n", 3)[3]
	assert [p.name for p in (tmp_path / "with-services").iterdir()] == ["satellites"]


def test_previous_services_of_another_delivery_system_are_left_alone(tmp_path):
	previous = {(CABLE, "AT-x"): {"transponders": [{"namespace": "ffff0000", "tsid": 1, "onid": 1, "frequency": 346000,
		"services": [{"sid": 1, "name": "A", "first_seen": "2026-12-01", "last_seen": "2026-12-01"}]}]}}
	r = networks.combine([], TERRESTRIAL)
	assert services.build(r, r.config, previous, deliveries={TERRESTRIAL}) == {}
	assert (CABLE, "AT-x") in services.build(r, r.config, previous, deliveries={CABLE})


def test_provenance_of_cable_and_terrestrial_names_no_account_or_receiver(tmp_path):
	"""A cable or terrestrial scan tells where a receiver is, so cables-provenance.json and
	terrestrial-provenance.json count the receiver scans ("receiver scans (n)") and never name an account or receiver,
	like the report."""
	from dvbgen import provenance
	obs = cable_obs(tmp_path, ["anna", "bert"])
	result = networks.combine(obs, CABLE, config_for({o.source for o in obs}))
	prov = provenance.networks(result, result.networks)
	assert prov
	text = json.dumps(prov)
	assert "anna" not in text and "bert" not in text
	assert not any("/" in s for e in prov for s in e["sources"] + [x for v in e["fields"].values() for x in v])
	assert all(e["sources"] == ["receiver scans (2)"] for e in prov)
	assert all(v == ["receiver scans (2)"] for e in prov for v in e["fields"].values())
