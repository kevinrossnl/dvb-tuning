"""Services (channels) in a receiver upload: clients/common/channel_lists_update.py sends the s: lines (and lcndb numbers) of the
uploaded transponders without box-specific data, cable and terrestrial only with the opt-in, and the result passes
scripts/checks/receiver_pr.py (the same rules on both sides)."""
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts" / "checks"))
import receiver_pr as check_receiver_pr  # noqa: E402
from dvbgen import namespace  # noqa: E402


def load(name, path):
	spec = importlib.util.spec_from_file_location(name, path)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


up = load("channel_lists_update_services", ROOT / "clients" / "common" / "channel_lists_update.py")
SAMPLE = (ROOT / "tests" / "data" / "lamedb5-services-sample").read_text()
ALL_TUNERS = {"satellite", "cable", "terrestrial"}

# A channel list as enigma2 writes it: cached PIDs, CA IDs, flags, a placeholder without a name, a source ID.
CHANNELS = """eDVB services /5/
t:00c00000:0421:0001,s:10743750:22000000:0:4:192:2:0:1:2:0:2
t:00820000:3070:013e,s:12476000:29900000:0:3:130:2:0:1:2:2:2
t:0082b0bc:0001:ff00,s:12476000:27500000:1:3:130:2:0:1:2:2:2
t:ffff0000:0005:f001,c:314000:6875000:2:5:0:0:0
t:eeee0000:0101:f002,t:474000000:0:5:5:3:2:4:4:2:0:0:0
s:6d66:00c00000:0421:0001:25:0:0,"Das Erste HD",p:ARD,c:000065,c:0101ff,f:40
s:6d67:00c00000:0421:0001:25:0:1a,"arte HD",p:ARD,C:0d05,c:031fff
s:0110:00820000:3070:013e:0:0:0,""
s:0111:00820000:3070:013e:1:0:0,"Rai 1",p:Rai
s:0001:0082b0bc:0001:ff00:1:0:0,"Feed",p:
s:1001:ffff0000:0005:f001:1:0:0,"Cable one",p:Cablenet
s:1002:ffff0000:0005:f001:1:0:0,"Cable two",p:Cablenet,f:4
s:0101:eeee0000:0101:f002:1:0:0,"Antenna one",p:Regional TV
"""
LCNDB = "#VERSION 2\n6d66:0421:0001:c00000:-1:101:0:5:ARD:::\n1001:0005:f001:ffff0000:5:3:0:0:Cablenet:::\n"


@pytest.fixture(autouse=True)
def agreed(monkeypatch):
	"""Somebody said Yes to the warning about sharing (tests/clients/enigma2/test_share_warning.py)."""
	monkeypatch.setattr(up, "share_agreed", lambda s, delivery: True)


def settings(**kw):
	s = {"mode": "pr", "upstream": "tester/dvbgen", "token": "t", "name": "vusolo4k", "region": "NL"}
	s.update(kw)
	return up.normalize(s)


def prepared(text=CHANNELS, tuners=ALL_TUNERS, channel_text=None, lcn_text=LCNDB, **kw):
	return up.prepare_upload(settings(**kw), text, "2026-12-14", "plugin", "satbox-test", channel_text, lcn_text, tuners)


# --- what is sent -------------------------------------------------------------------------------------------------

def test_services_are_sent_by_default_without_box_data():
	r = prepared()
	lines = r["content"].splitlines()
	assert 's:6d66:00c00000:0421:0001:25:0:0,"Das Erste HD",p:ARD' in lines
	assert 's:6d67:00c00000:0421:0001:25:0:0,"arte HD",p:ARD' in lines  # source ID 1a dropped
	assert not any(",c:" in x or ",C:" in x or ",f:" in x for x in lines)
	assert not any('""' in x for x in lines)  # the placeholder without a name
	assert 's:0001:0082b0bc:0001:ff00:1:0:0,"Feed"' in lines  # full namespace (ONID ff00), no empty provider field
	assert r["services"] == 4 and r["count"] == 3
	# satellite only: cable and terrestrial stay out without the opt-in
	assert not any(x.startswith(("t:ffff", "t:eeee", "s:1001", "s:0101")) for x in lines)
	assert "l:6d66:00c00000:0421:0001:101" in lines  # the broadcast number, not the user's 5
	assert r["message"] == "Receiver vusolo4k 2026-12-14: 3 transponders and 4 services on 13.0E, 19.2E"
	assert up.upload_problems(r["content"]) == []
	desc = json.loads(r["description"])
	assert "opt_in" not in desc and "cable" not in desc


def test_services_can_be_switched_off():
	r = prepared(services=False)
	assert r["services"] == 0 and not any(x.startswith(("s:", "l:")) for x in r["content"].splitlines())
	assert r["content"] == up.filter_lamedb(CHANNELS, True, transponders_only=True)  # exactly the old upload


def test_the_scan_file_takes_the_namespace_of_the_channel_list():
	scan = ("eDVB services /5/\n"
		"t:00c0a3f7:0421:0001,s:10743000:22000000:0:4:192:2:0:1:2:0:2\n"  # the transponder check: full hash, other kHz
		"t:00c0aaaa:0000:0000,s:10900000:22000000:0:4:192:2:0:1:2:0:2\n")  # no TSID/ONID: no services
	r = prepared(scan, channel_text=CHANNELS)
	lines = r["content"].splitlines()
	assert "t:00c00000:0421:0001,s:10743000:22000000:0:4:192:2:0:1:2:0:2" in lines
	assert "t:00c0aaaa:0000:0000,s:10900000:22000000:0:4:192:2:0:1:2:0:2" in lines
	assert sum(x.startswith("s:") for x in lines) == 2 and up.upload_problems(r["content"]) == []


def test_a_namespace_enigma2_does_not_compute_leaves_the_services_out():
	text = CHANNELS.replace("t:00c00000:0421:0001", "t:00c01234:0421:0001").replace(":00c00000:0421:", ":00c01234:0421:")
	r = prepared(text)
	assert not any(x.startswith("s:6d6") for x in r["content"].splitlines())
	assert any("namespace does not fit" in n for n in r["notes"])


@pytest.mark.parametrize("line,fits", [
	("t:00c00000:0421:0001,s:10743750:22000000:0:4:192:2:0", True),
	("t:00c029f7:0421:0001,s:10743750:22000000:0:4:192:2:0", True),  # full hash: 10743 MHz, horizontal
	("t:00c0a9f7:0421:0001,s:10743750:22000000:1:4:192:2:0", True),  # vertical: bit 15
	("t:00c00000:0001:0000,s:10743750:22000000:0:4:192:2:0", False),  # ONID 0: enigma2 keeps the frequency
	("t:0dde0000:0421:0001,s:11000000:22000000:0:4:-50:2:0", True),  # 5.0W = 3550
	("t:00c00000:0421:0001,s:10743750:22000000:0:4:130:2:0", False),
	("t:ffff0000:0005:f001,c:314000:6875000:2:5:0:0:0", True),
	("t:ffff013a:0005:f001,c:314000:6875000:2:5:0:0:0", True),
	("t:ffff0001:0005:f001,c:314000:6875000:2:5:0:0:0", False),
	("t:eeee01da:0101:f002,t:474000000:0:5:5:3:2:4:4:2:0:0:0", True),
	("t:eeee0000:0101:f002,t:474000000:0:5:5:3:2:4:4:2:0:0:0", True),
])
def test_namespace_fits_agrees_with_dvbgen(line, fits):
	assert up.namespace_fits(line) is fits
	problems = []
	check_receiver_pr.check_lamedb(("eDVB services /5/\n" + line + "\n" + 's:%s:%s:%s:%s:1:0:0,"x"\n' % (
		"0001", line[2:10], line[11:15], line[16:20])).encode(), problems, set(check_receiver_pr.OPT_IN) | {"satellite"})
	assert (not any("does not fit" in p for p in problems)) is fits, problems


def test_the_real_sample_passes_both_checks():
	r = prepared(SAMPLE, share_cable=True, share_terrestrial=True, only_satellite=False,
		cable_provider="Cable provider", terrestrial_region="Terrestrial provider")
	assert r["services"] > 400 and up.upload_problems(r["content"]) == []
	problems = []
	check_receiver_pr.check_lamedb(r["content"].encode(), problems, {"satellite", "cable", "terrestrial"})
	assert problems == []


def test_lcndb_versions():
	assert up.read_lcndb("#VERSION 2\n6d66:0421:0001:c00000:-1:101:0:5:ARD:::\n") == {(0x6d66, 0xc00000, 0x421, 1): 101}
	assert up.read_lcndb("c00000:1:421:6d66:7:-1\n") == {(0x6d66, 0xc00000, 0x421, 1): 7}  # version 1
	assert up.read_lcndb("#VERSION 2\n6d66:0421:0001:c00000:-1:0:0:5:::\nbroken\n") == {}


def test_too_many_services_on_one_transponder_are_left_out():
	text = "eDVB services /5/\nt:00c00000:0421:0001,s:10743750:22000000:0:4:192:2:0\n" + "".join(
		's:%04x:00c00000:0421:0001:1:0:0,"S%d"\n' % (i, i) for i in range(1, up.MAX_SERVICES_PER_TRANSPONDER + 2))
	r = prepared(text)
	assert r["services"] == 0 and any("more than" in n for n in r["notes"])


def test_tuner_deliveries(tmp_path):
	p = tmp_path / "nim_sockets"
	p.write_text("NIM Socket 0:\n\tType: DVB-S2\n\tName: X\nNIM Socket 1:\n\tType: DVB-T2\n\tMode 0: DVB-T2\n\tMode 1: DVB-C\n")
	assert up.tuner_deliveries(str(p)) == {"satellite", "terrestrial", "cable"}
	p.write_text("NIM Socket 0:\n\tType: DVB-S2\n")
	assert up.tuner_deliveries(str(p)) == {"satellite"}
	assert up.tuner_deliveries(str(tmp_path / "missing")) == set()


# --- cable and terrestrial: the opt-in ----------------------------------------------------------------------------

def test_cable_needs_opt_in_only_satellite_off_and_a_tuner():
	assert prepared(only_satellite=False)["groups"] == {}  # no opt-in
	r = prepared(share_cable=True)  # only_satellite still on
	assert r["groups"] == {} and any("only_satellite" in n for n in r["notes"])
	r = prepared(share_cable=True, only_satellite=False, tuners={"satellite"})
	assert r["groups"] == {} and any("no cable tuner" in n for n in r["notes"])
	assert not any(x.startswith("t:ffff") for x in r["content"].splitlines())


def test_cable_opt_in_sends_cable_with_the_provider_and_country():
	r = prepared(share_cable=True, only_satellite=False)
	lines = r["content"].splitlines()
	assert "t:ffff0000:0005:f001,c:314000:6875000:2:5:0:0:0" in lines
	assert 's:1002:ffff0000:0005:f001:1:0:0,"Cable two",p:Cablenet' in lines
	assert "l:1001:ffff0000:0005:f001:3" in lines
	assert not any(x.startswith("t:eeee") for x in lines)  # terrestrial has its own opt-in
	assert r["groups"] == {"cable": "Cablenet"}  # derived: the provider of the services
	desc = json.loads(r["description"])
	assert desc["opt_in"] == ["cable"] and desc["cable"] == {"country": "NL", "provider": "Cablenet"}
	assert r["message"].endswith("; cable Cablenet")


def test_terrestrial_region_set_by_the_user_and_checked():
	r = prepared(share_terrestrial=True, only_satellite=False, terrestrial_region="Noord-Holland")
	assert r["groups"] == {"terrestrial": "Noord-Holland"}
	assert json.loads(r["description"])["terrestrial"] == {"country": "NL", "region": "Noord-Holland"}
	r = prepared(share_terrestrial=True, only_satellite=False, terrestrial_region="<a href=x>")
	assert r["groups"] == {} and any("terrestrial_region must be" in n for n in r["notes"])


def test_no_provider_name_no_cable():
	text = CHANNELS.replace(',p:Cablenet,f:4', ',p:Other')
	r = prepared(text, share_cable=True, only_satellite=False)
	assert r["groups"] == {} and any("set cable_provider" in n for n in r["notes"])
	assert not any(x.startswith("t:ffff") for x in r["content"].splitlines())


def test_dry_run_tells_what_would_be_sent(tmp_path):
	p = tmp_path / "lamedb5"
	p.write_text(CHANNELS)
	out = []
	s = settings(share_cable=True, only_satellite=False, state_file="")
	r = up.run(s, str(p), dry_run=True, out=out.append, channels=(CHANNELS, LCNDB), tuners={"satellite"})
	assert r["dry_run"] and r["services"] == 4
	assert any("cable: not sent, this box has no cable tuner" in x for x in out)
	assert any("3 transponders, 4 services, 1 channel numbers" in x for x in out)


def test_normalizing_keeps_the_ids_services_refer_to():
	new = prepared()["content"]
	old = new.replace("t:00c00000:0421:0001", "t:00c00000:0422:0001")  # an older scan: another TSID
	assert "t:00c00000:0421:0001," in up.normalize_against(new, old)
	without = prepared(services=False)["content"]
	assert "t:00c00000:0422:0001," in up.normalize_against(without, old)  # no services: as before
	assert up.normalize_against(new, new) == new


# --- the pull request check ----------------------------------------------------------------------------------------

def git(cwd, *args):
	return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path, monkeypatch):
	git(tmp_path, "init", "-q", "-b", "main")
	(tmp_path / "README.md").write_text("x\n")
	git(tmp_path, "add", ".")
	git(tmp_path, "-c", "user.name=k", "-c", "user.email=k@k", "commit", "-q", "-m", "base")
	monkeypatch.chdir(tmp_path)
	return tmp_path


def pr(repo, lamedb5, desc):
	git(repo, "checkout", "-q", "-B", "pr", "main")
	for ext, text in (("lamedb5", lamedb5), ("json", desc)):
		p = repo / "inputs" / "receivers" / "satbox-test" / ("vusolo4k." + ext)
		p.parent.mkdir(parents=True, exist_ok=True)
		p.write_text(text)
		git(repo, "add", str(p))
	git(repo, "-c", "user.name=s", "-c", "user.email=s@s", "commit", "-q", "-m", "scan")
	git(repo, "checkout", "-q", "main")
	return check_receiver_pr.check("main", "pr", "satbox-test")


def test_an_upload_with_services_passes_the_check(repo):
	r = prepared()
	assert pr(repo, r["content"], r["description"].decode()) == ([], "satbox-test/vusolo4k")


def test_an_upload_with_cable_and_terrestrial_passes_and_is_reviewed(repo):
	r = prepared(share_cable=True, share_terrestrial=True, only_satellite=False, terrestrial_region="Regional TV")
	assert set(r["groups"]) == {"cable", "terrestrial"}
	assert pr(repo, r["content"], r["description"].decode()) == ([], "satbox-test/vusolo4k")
	reasons = check_receiver_pr.review_reasons("main", "pr", "satbox-test", "satbox-test/vusolo4k")
	assert any("cable data shared by opt-in" in x for x in reasons) and any("terrestrial data" in x for x in reasons)
	git(repo, "merge", "-q", "pr")
	assert not any("opt-in" in x for x in check_receiver_pr.review_reasons("main", "pr", "satbox-test", "satbox-test/vusolo4k"))


def test_an_upload_with_a_line_without_ids_is_not_refused(repo):
	"""It does not count (dvbgen/sources/lamedb.py), and the rest of the scan does."""
	r = prepared(share_cable=True, share_terrestrial=True, only_satellite=False, terrestrial_region="Regional TV")
	for lines in ("t:ffff0000:0000:0000,c:73000:6900000:2:0:0:0:0\n", "t:eeee0000:0000:0000,t:490000000:0:5:5:3:2:4:4:2:0:0:0\n"):
		assert pr(repo, r["content"] + lines, r["description"].decode()) == ([], "satbox-test/vusolo4k")


def test_cable_without_the_opt_in_marker_is_refused(repo):
	r = prepared(share_cable=True, only_satellite=False)
	desc = json.loads(r["description"])
	del desc["opt_in"], desc["cable"]
	problems, _name = pr(repo, r["content"], json.dumps(desc))
	assert any("only accepted with the explicit opt-in" in p for p in problems)
	desc = json.loads(r["description"])
	del desc["opt_in"]
	assert any('"cable" is only allowed with' in p for p in pr(repo, r["content"], json.dumps(desc))[0])
	desc = json.loads(r["description"])
	desc["cable"]["provider"] = "Ziggo, Hoofdstraat 1"
	assert any('"provider" of "cable"' in p for p in pr(repo, r["content"], json.dumps(desc))[0])
	desc = json.loads(r["description"])
	desc["cable"]["country"] = "DE"
	assert any('"country" of "cable"' in p for p in pr(repo, r["content"], json.dumps(desc))[0])


def test_opt_in_without_lines_is_refused(repo):
	r = prepared()
	desc = json.loads(r["description"])
	desc.update(opt_in=["terrestrial"], terrestrial={"country": "NL", "region": "Utrecht"})
	assert any("has no terrestrial transponders" in p for p in pr(repo, r["content"], json.dumps(desc))[0])


@pytest.mark.parametrize("bad,plugin,check", [
	('s:6d66:00c00000:0421:0001:25:0:0,"Das Erste HD",p:ARD,c:000065', "not a service line", "no cached PIDs"),
	('s:6d66:00c00000:0421:0001:25:0:0,"Das Erste HD",f:40', "not a service line", "no cached PIDs"),
	('s:0000:00c00000:0421:0001:25:0:0,"Zero"', "service ID out of range", "service ID 0"),
	('s:6d70:00c00000:0421:0001:25:0:0," "', "no name", "needs a name"),
	('s:6d70:00c00000:9999:0001:25:0:0,"Elsewhere"', "refers to no transponder", "refers to no transponder"),
	('s:6d70:00c0abcd:0421:0001:25:0:0,"Odd"', "refers to no transponder", "refers to no transponder"),
	('s:6d66:00c00000:0421:0001:25:0:0,"Das Erste HD",p:ARD', "listed twice", "listed twice"),
	("l:9999:00c00000:0421:0001:1", "refers to no service", "refers to no service"),
	("l:6d66:00c00000:0421:0001:0", "channel number line", "channel number line"),
])
def test_bad_service_lines_are_refused(repo, bad, plugin, check):
	"""plugin, check: what the plugin says before the upload, and the check of the pull request."""
	r = prepared()
	content = r["content"] + bad + "\n"
	assert any(plugin in p for p in up.upload_problems(content)), up.upload_problems(content)
	problems, _name = pr(repo, content, r["description"].decode())
	assert any(check in p for p in problems), problems


def test_a_wrong_namespace_is_refused(repo):
	r = prepared()
	content = r["content"].replace("t:00c00000:0421:0001,s:10743750", "t:00c00000:0001:0000,s:10743750").replace(
		":00c00000:0421:0001:", ":00c00000:0001:0000:")
	problems, _name = pr(repo, content, r["description"].decode())
	assert any("does not fit its transponder" in p for p in problems)
	assert any("does not fit" in p for p in up.upload_problems(content))


def test_upload_problems_and_the_check_agree_on_valid_namespaces():
	"""Every namespace dvbgen.namespace gives is accepted by both; another value by neither."""
	for position, freq, pol, onid, tsid in ((192, 10743750, 0, 1, 1057), (130, 12476000, 1, 0xff00, 1), (-50, 11000000, 1, 0, 0)):
		pos = position % 3600
		full = namespace.satellite_hash(position, freq, pol)
		for ns, ok in ((full, True), (namespace.build(onid, tsid, full), True), ((pos << 16) | 0x1234, False)):
			line = "t:%08x:%04x:%04x,s:%d:22000000:%d:4:%d:2:0" % (ns, tsid, onid, freq, pol, position)
			assert up.namespace_fits(line) is ok, line


def test_two_transponders_with_one_channel_id_go_without_services(repo):
	"""The transponder check can lock one carrier with and without T2MI: two t: lines with the same namespace, TSID and
	ONID, of which enigma2 keeps one. Their services would point at either, so they are not sent, and the check refuses
	them."""
	scan = ("eDVB services /5/\n"
		"t:00ebaffd:0c9e:0003,s:12285000:30000000:1:2:235:2:0:1:2:2:2\n"
		"t:00ebaffd:0c9e:0003,s:12285000:30000000:1:2:235:2:0:1:2:2:2,T2MI:0:4096\n")
	channels = scan + 's:0001:00ebaffd:0c9e:0003:1:0:0,"T2MI service"\n'
	r = prepared(scan, channel_text=channels)
	assert r["services"] == 0 and any("same namespace, TSID and ONID" in n for n in r["notes"])
	content = r["content"] + 's:0001:00ebaffd:0c9e:0003:1:0:0,"T2MI service"\n'
	assert any("two transponders" in p for p in up.upload_problems(content))
	problems, _name = pr(repo, content, r["description"].decode())
	assert any("two transponders have the namespace" in p for p in problems)


def test_a_service_line_longer_than_enigma2_reads_is_left_out():
	"""The check of the repository refuses lines of more than 1023 bytes (enigma2's fgets cuts them): a name and a
	provider of 255 characters each with multi-byte letters come above that. Such a service is left out and counted;
	the upload itself goes on."""
	name, provider = "é" * 255, "中" * 255  # 510 and 765 bytes in UTF-8
	text = CHANNELS.replace('"Das Erste HD",p:ARD', '"%s",p:%s' % (name, provider))
	r = prepared(text)
	lines = r["content"].splitlines()
	assert all(len(x.encode("utf-8")) <= up.LINE_MAX for x in lines)
	assert not any(x.startswith("s:6d66:") for x in lines) and r["services"] == 3
	assert any("1 service left out: line longer than 1023 bytes" in n for n in r.get("notes", []))
	assert up.upload_problems(r["content"]) == []
