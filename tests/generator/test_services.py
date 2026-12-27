"""Services next to the transponders (dvbgen/services.py): combine, namespaces, retention, files and checks."""
import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

from dvbgen.formats import dvbv5, lamedb5
from dvbgen import feed, services
from dvbgen.__main__ import main
from dvbgen.combine import Config, combine
from dvbgen.model import Observation, Service, Transponder
from dvbgen.sources import lamedb

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "tests" / "data" / "lamedb5-services-sample"
D1, D2, D3, D4 = date(2026, 12, 14), date(2026, 12, 15), date(2026, 12, 16), date(2026, 12, 17)


def obs(source, freq=11229000, pol=1, tsid=1003, onid=1, names=(("Das Erste HD", 28006),), position=192, stored=None,
		provider="ARD", stype=25):
	o = Observation(source, position, "Astra", Transponder(freq, pol, 22000000, 2, 1, 2))
	o.tsid, o.onid, o.namespace = tsid, onid, stored
	o.services = [Service(sid, name, provider, stype) for name, sid in names]
	return o


def config(**kw):
	groups = {s: "receivers" for s in ("anna/box", "bert/box", "anna/box2")}
	weights = {"lyngsat": 1.5, "kingofsat": 1.0, "anna/box": 3, "bert/box": 3, "anna/box2": 3}
	return Config(weights=weights, groups=groups, min_sources=99, single_source_weight=2, **kw)


def build(observations, previous=None, today=D1, days=3, cfg=None):
	cfg = cfg or config()
	return services.build(combine(observations, cfg), cfg, previous, today=today, remove_after_days=days)


def only(groups):
	assert list(groups) == [("satellite", "19.2E")]
	return groups[("satellite", "19.2E")]


def test_two_feeds_confirm_a_service_one_does_not():
	data = only(build([obs("lyngsat"), obs("kingofsat")]))
	tp = data["transponders"][0]
	assert (tp["namespace"], tp["tsid"], tp["onid"], tp["position"], tp["frequency"], tp["polarization"]) == ("00c00000", 1003, 1, 192, 11229000, "V")
	s = tp["services"][0]
	assert (s["sid"], s["name"], s["provider"], s["type"]) == (28006, "Das Erste HD", "ARD", 25)
	assert s["confirmations"] == {"kingofsat": 1, "lyngsat": 1}
	assert s["first_seen"] == s["last_seen"] == "2026-12-14"
	assert data["format"] == "dvb-tuning-services" and data["version"] == 1 and data["summary"]["new"] == 1
	# one feed (1.5) is below the 2 needed, as for transponders
	assert build([obs("lyngsat"), obs("kingofsat", names=())]) == {}


def test_a_source_that_is_enough_alone_for_a_transponder_is_not_for_a_channel():
	"""Config.enough_alone puts the transponder of LyngSat in the list; its channels still need a second source."""
	cfg = config(enough_alone={"lyngsat"})
	found = combine([obs("lyngsat")], cfg)
	assert [c.included for c in found.clusters] == [True]
	assert services.build(found, cfg, None, today=D1, remove_after_days=3) == {}


def test_name_provider_type_are_voted_and_receivers_vote_as_one():
	data = only(build([obs("lyngsat", names=(("Das Erste", 28006),)), obs("kingofsat"), obs("anna/box"), obs("bert/box")]))
	s = data["transponders"][0]["services"][0]
	assert s["name"] == "Das Erste HD"  # receivers (3) + kingofsat (1) against lyngsat (1.5)
	assert s["confirmations"] == {"kingofsat": 1, "lyngsat": 1, "receiver_accounts": 2, "receivers": 2}
	assert data["summary"]["receivers"] == 2


def test_receivers_of_one_account_alone_add_nothing():
	assert build([obs("anna/box"), obs("anna/box2")]) == {}
	assert only(build([obs("anna/box"), obs("bert/box")]))


def test_ids_are_voted_and_other_ids_bring_no_services():
	o = obs("kingofsat", tsid=9, names=(("Other", 5),))
	data = only(build([obs("lyngsat"), obs("anna/box"), obs("bert/box"), o]))
	tp = data["transponders"][0]
	assert tp["tsid"] == 1003 and [s["sid"] for s in tp["services"]] == [28006]


def test_a_transponder_that_is_not_in_the_output_has_no_services():
	assert build([obs("lyngsat")]) == {}  # one feed: neither transponder nor service


def test_duplicate_ids_get_openatv_namespaces_and_receivers_decide_which_keeps_the_short_one():
	# 13.0E 10775 H and L with the same TSID/ONID, as on the test receiver
	def pair(source, short_on_l):
		h = obs(source, 10775000, 0, 0x2C24, 0x13E, position=130, names=(("H", 1),),
			stored=0x00822A17 if short_on_l else 0x00820000)
		l = obs(source, 10775000, 2, 0x2C24, 0x13E, position=130, names=(("L", 2),),
			stored=0x00820000 if short_on_l else 0x00822A17)
		return [h, l]
	got = build(pair("anna/box", True) + pair("bert/box", True))[("satellite", "13.0E")]
	ns = {tp["polarization"]: tp["namespace"] for tp in got["transponders"]}
	assert ns == {"H": "00822a17", "L": "00820000"}
	got = build(pair("lyngsat", False) + pair("kingofsat", False))[("satellite", "13.0E")]
	assert {tp["polarization"]: tp["namespace"] for tp in got["transponders"]} == {"H": "00820000", "L": "00822a17"}


def test_retention_first_seen_missing_days_and_removal():
	full = [obs("lyngsat", names=(("A", 1), ("B", 2))), obs("kingofsat", names=(("A", 1), ("B", 2)))]
	less = [obs("lyngsat", names=(("A", 1),)), obs("kingofsat", names=(("A", 1),))]
	day1 = build(full, today=D1)
	day2 = build(less, previous=day1, today=D2)
	tp = only(day2)["transponders"][0]
	assert [s["sid"] for s in tp["services"]] == [1, 2]
	assert tp["services"][0]["first_seen"] == "2026-12-14" and tp["services"][0]["last_seen"] == "2026-12-15"
	assert tp["services"][1]["missing_days"] == ["2026-12-15"] and tp["services"][1]["last_seen"] == "2026-12-14"
	assert only(day2)["summary"]["kept_missing"] == 1
	again = build(less, previous=day2, today=D2)  # a second run on the same day does not count
	assert only(again)["transponders"][0]["services"][1]["missing_days"] == ["2026-12-15"]
	day3 = build(less, previous=day2, today=D3)
	assert len(only(day3)["transponders"][0]["services"]) == 2
	day4 = build(less, previous=day3, today=D4)
	assert [s["sid"] for s in only(day4)["transponders"][0]["services"]] == [1] and only(day4)["summary"]["gone"] == 1
	back = build(full, previous=day3, today=D4)  # back before the end: the count starts again
	assert "missing_days" not in only(back)["transponders"][0]["services"][1]
	assert only(back)["transponders"][0]["services"][1]["first_seen"] == "2026-12-14"
	# a whole group that disappears stays for the days too
	assert build([], previous=day1, today=D2, days=2) and build([], previous=build([], previous=day1, today=D2), today=D3, days=2) == {}


def test_services_json_is_stable_and_one_line_per_service():
	data = only(build([obs("lyngsat", names=(("A", 2), ("B", 1))), obs("kingofsat", names=(("B", 1), ("A", 2)))]))
	text = services.dumps(data)
	assert services.loads(text) == data
	lines = text.splitlines()
	assert lines[0].startswith('{"format": "dvb-tuning-services", "version": 1')
	assert sum(1 for x in lines if x.startswith('   {"sid"')) == 2
	assert [s["sid"] for s in data["transponders"][0]["services"]] == [1, 2]
	assert text == services.dumps(only(build([obs("kingofsat", names=(("B", 1), ("A", 2))), obs("lyngsat", names=(("A", 2), ("B", 1)))])))
	with pytest.raises(ValueError):
		services.loads('{"format": "dvb-tuning-services", "version": 2}')


def test_clean_keeps_what_enigma2_reads_back():
	assert services.clean(' A\t"B"\x07 ') == "A 'B'"
	assert services.clean("X, Y", provider=True) == "X; Y" and services.clean("X, Y") == "X, Y"
	assert len(services.clean("x" * 300)) == services.NAME_MAX


def test_names_are_cleaned_in_the_output():
	data = only(build([obs("lyngsat", names=(('Say "hi"', 1),), provider="A,B"), obs("kingofsat", names=(('Say "hi"', 1),), provider="A,B")]))
	s = data["transponders"][0]["services"][0]
	assert s["name"] == "Say 'hi'" and s["provider"] == "A;B"
	assert lamedb5.compare(lamedb5.read(lamedb5.dumps(data)), data) == []


def test_channels_dvbv5():
	data = only(build([obs("lyngsat", names=(("[Test] One", 1), ("", 2))), obs("kingofsat", names=(("[Test] One", 1), ("", 2)))]))
	data["transponders"][0]["services"][0]["lcn"] = 7
	text = dvbv5.service_channels(data)
	assert text.startswith("# dvb-tuning-services v1: satellite 19.2E")
	assert "[Test One]\n\tSERVICE_ID = 1\n\tVCHANNEL = 7\n\tDELIVERY_SYSTEM = DVBS2\n\tFREQUENCY = 11229000\n" in text
	assert "[Service 2]\n\tSERVICE_ID = 2\n" in text and "POLARIZATION = VERTICAL" in text
	cable = {"delivery": "cable", "transponders": [{"frequency": 474000, "symbol_rate": 6900000, "modulation": 5,
		"services": [{"sid": 3, "name": "C"}]}]}
	assert "FREQUENCY = 474000000" in dvbv5.service_channels(cable) and "MODULATION = QAM/256" in dvbv5.service_channels(cable)
	ter = {"delivery": "terrestrial", "transponders": [{"centre_frequency": 474000000, "bandwidth": 0, "system": 1, "plp_id": 2,
		"services": [{"sid": 3, "name": "T"}]}]}
	assert all(x in dvbv5.service_channels(ter) for x in ("DELIVERY_SYSTEM = DVBT2", "BANDWIDTH_HZ = 8000000", "STREAM_ID = 2"))


def test_feed_carries_services_without_a_new_version(tmp_path):
	o = obs("lyngsat", names=(("A", 2), ("B", 1)))
	o.services[0].lcn = 101
	text = feed.dumps([o], "lyngsat", "2026-12-14")
	assert '"version": 1' in text
	back = feed.loads(text)[0]
	assert (back.tsid, back.onid) == (1003, 1) and [(s.sid, s.name, s.lcn) for s in back.services] == [(1, "B", None), (2, "A", 101)]
	plain = feed.loads(feed.dumps([Observation("x", 192, "A", Transponder(11229000, 1, 22000000))], "x", "2026-12-14"))[0]
	assert plain.tsid is None and plain.services == []
	head = '{"format": "dvb-tuning-satellite-feed", "version": 1, "source": "x", "observations": [%s]}'
	base = '{"position": 192, "satellite": "A", "frequency": 11229000, "polarization": "V", "symbol_rate": 22000000%s}'
	ok = feed.loads(head % (base % ', "tsid": 1, "onid": 2, "services": [{"sid": 5, "name": "N\\u0007 ", "provider": "P", "type": 1}]'))[0]
	assert ok.services[0].name == "N"
	assert feed.loads(head % (base % ', "tsid": 1, "onid": 2'))[0].tsid == 1
	for bad in (', "services": []', ', "tsid": 1', ', "tsid": 70000, "onid": 1',
			', "tsid": 1, "onid": 2, "services": [{"sid": 0, "name": "", "provider": "", "type": 1}]',
			', "tsid": 1, "onid": 2, "services": [{"sid": 1, "name": "", "provider": "", "type": 1, "pids": 1}]',
			', "tsid": 1, "onid": 2, "services": [{"sid": 1, "name": 5, "provider": "", "type": 1}]',
			', "tsid": 1, "onid": 2, "services": [{"sid": 1, "name": "", "provider": ""}]',
			', "tsid": 1, "onid": 2, "services": [{"sid": 1, "name": "", "provider": "", "type": 1}, {"sid": 1, "name": "", "provider": "", "type": 1}]'):
		with pytest.raises(feed.FeedError):
			feed.loads(head % (base % bad))


def test_lamedb_source_attaches_services():
	found = lamedb.observations(str(SAMPLE), "anna/box")
	assert len(found) == 235
	first = found[0]
	assert first.namespace == 0x00820000 and (first.tsid, first.onid) == (0x1CE8, 0x71)
	assert first.services and all(s.name for o in found for s in o.services)
	assert sum(len(o.services) for o in found) < 2 * 235 + 1
	t2mi = next(o for o in found if o.namespace == 0x00EBAFFD)
	assert t2mi.transponder.t2mi_plp_id == 0 and t2mi.services
	# a lamedb v4 (the channel lists) gives no services
	v4 = "eDVB services /4/\ntransponders\n00c00000:03ea:0001\n\ts 11229000:22000000:1:2:192:2:0\n/\nend\n"
	assert lamedb.parse(v4, "x")[0].services == []


def _write(tmp_path, groups):
	services.write_all(groups, str(tmp_path / "services"))
	return tmp_path / "services"


def test_written_files_pass_the_check(tmp_path, capsys):
	cfg = config()
	found = lamedb.observations(str(SAMPLE), "anna/box") + lamedb.observations(str(SAMPLE), "bert/box")
	groups = services.build(combine(found, cfg), cfg, today=D1)
	assert set(g for _, g in groups) == {"13.0E", "19.2E", "23.5E", "28.2E"}
	out = _write(tmp_path, groups)
	assert sorted(p.name for p in (out / "satellites").iterdir()) == ["13.0e", "19.2e", "23.5e", "28.2e"]  # lower case, as every path
	for g in ("13.0E", "19.2E", "23.5E", "28.2E"):
		assert sorted(p.name for p in (out / "satellites" / g.lower()).iterdir()) == ["channels.conf", "channels.dvbv5", "lamedb5",
			"services.json"]
		conf = (out / "satellites" / g.lower() / "channels.conf").read_text(encoding="utf-8")
		assert conf.startswith(f":{g}\n") and f":S{g}:" in conf  # the VDR channels (dvbgen/formats/vdr.py)
	r = subprocess.run([sys.executable, str(ROOT / "scripts" / "checks" / "services.py"), str(out)], capture_output=True, text=True)
	assert r.returncode == 0, r.stdout
	assert "4 service groups checked, 0 with problems" in r.stdout
	# every namespace is the one the test receiver stored
	stored = {(o.namespace, o.tsid, o.onid) for o in lamedb.observations(str(SAMPLE), "x")}
	for data in groups.values():
		for tp in data["transponders"]:
			assert (int(tp["namespace"], 16), tp["tsid"], tp["onid"]) in stored
	assert services.read_all(str(out)) == groups
	(out / "satellites" / "README.md").write_text("x")
	assert services.read_all(str(out)) == groups and "not readable" not in capsys.readouterr().err
	damaged = next(out.glob("satellites/*/services.json"))
	damaged.write_text("{")
	assert len(services.read_all(str(out))) == len(groups) - 1 and str(damaged) in capsys.readouterr().err
	(out / "satellites" / "19.2e" / "channels.conf").write_text("# no comments in VDR's channels.conf\n")
	r = subprocess.run([sys.executable, str(ROOT / "scripts" / "checks" / "services.py"), str(out)], capture_output=True, text=True)
	assert r.returncode == 1 and "channels.conf line 1" in r.stdout


def test_check_finds_problems(tmp_path):
	groups = build([obs("lyngsat"), obs("kingofsat")])
	out = _write(tmp_path, groups)
	check = lambda: subprocess.run([sys.executable, str(ROOT / "scripts" / "checks" / "services.py"), str(out)], capture_output=True, text=True)
	assert check().returncode == 0
	(out / "satellites" / "19.2e").rename(out / "satellites" / "19.2E")
	r = check()
	assert r.returncode == 1 and "do not match the folder satellites/19.2E" in r.stdout
	(out / "satellites" / "19.2E").rename(out / "satellites" / "19.2e")
	db = out / "satellites" / "19.2e" / "lamedb5"
	db.write_text(db.read_text().replace('"Das Erste HD"', '"Das "Erste HD"'))
	r = check()
	assert r.returncode == 1 and "enigma2 reads" in r.stdout
	data = groups[("satellite", "19.2E")]
	data["transponders"][0]["namespace"] = "00c00001"
	_write(tmp_path, groups)
	r = check()
	assert r.returncode == 1 and "not what enigma2 computes" in r.stdout
	assert subprocess.run([sys.executable, str(ROOT / "scripts" / "checks" / "services.py"), str(tmp_path / "none")]).returncode == 0


def test_check_skips_files_that_are_no_group_folders(tmp_path):
	"""A README next to the groups (services/README.md, services/<delivery>/README.md) or a delivery folder that only
	holds a README is no service group: the check passes and counts only the real groups."""
	groups = build([obs("lyngsat"), obs("kingofsat")])
	out = _write(tmp_path, groups)
	(out / "README.md").write_text("services\n")
	delivery = next(p for p in out.iterdir() if p.is_dir())
	(delivery / "README.md").write_text("groups\n")
	for empty in ("cables", "terrestrial"):
		(out / empty).mkdir()
		(out / empty / "README.md").write_text("No services yet\n")
	r = subprocess.run([sys.executable, str(ROOT / "scripts" / "checks" / "services.py"), str(out)], capture_output=True, text=True)
	assert r.returncode == 0, r.stdout
	assert "1 service groups checked, 0 with problems" in r.stdout


def test_command_line_writes_services_only_when_there_are_some(tmp_path):
	f1, f2 = tmp_path / "l.json", tmp_path / "k.json"
	feed.write(str(f1), [obs("lyngsat")], "lyngsat", "2026-12-14")
	feed.write(str(f2), [obs("kingofsat")], "kingofsat", "2026-12-14")
	out = tmp_path / "services"
	main(["combine", "--source", f"observations:lyngsat={f1}:1.5", "--source", f"observations:kingofsat={f2}",
		"--single-source-weight", "2", "--min-sources", "99", "--out", str(tmp_path / "s.xml"), "--report",
		str(tmp_path / "r.md"), "--services", str(out), "--previous-services", str(tmp_path / "nothing")])
	assert (out / "satellites" / "19.2e" / "lamedb5").is_file()
	assert "## Services" in (tmp_path / "r.md").read_text()
	plain = tmp_path / "p.json"
	feed.write(str(plain), [Observation("x", 192, "A", Transponder(11229000, 1, 22000000))], "lyngsat", "2026-12-14")
	main(["combine", "--source", f"observations:lyngsat={plain}:3", "--out", str(tmp_path / "s2.xml"), "--report",
		str(tmp_path / "r2.md"), "--services", str(tmp_path / "none")])
	assert not (tmp_path / "none").exists() and "## Services" not in (tmp_path / "r2.md").read_text()


def test_schema_file_describes_the_output():
	schema = json.loads((ROOT / "schemas" / "services.schema.json").read_text())
	data = only(build([obs("lyngsat"), obs("kingofsat")]))
	assert set(schema["required"]) <= set(data) <= set(schema["properties"])
	tp_schema = schema["properties"]["transponders"]["items"]
	service_schema = tp_schema["properties"]["services"]["items"]
	tp = data["transponders"][0]
	assert set(tp_schema["required"]) <= set(tp) <= set(tp_schema["properties"])
	assert set(service_schema["required"]) <= set(tp["services"][0]) <= set(service_schema["properties"])
	assert schema["properties"]["format"]["const"] == services.FORMAT and schema["properties"]["version"]["const"] == services.VERSION


def test_the_folder_of_a_provider_keeps_its_key_and_the_report_links_the_folder():
	assert services.folder("x", "cable", "NL-ziggo") == os.path.join("x", "cables", "NL-ziggo")
	assert "| [19.2E](services/satellites/19.2e/services.json) |" in "\n".join(services.markdown(build([obs("lyngsat"), obs("kingofsat")])))


def test_sums_include_the_services(tmp_path):
	out = tmp_path / "out"
	(out / "services" / "satellites" / "19.2e").mkdir(parents=True)
	(out / "satellites.xml").write_text("<satellites/>")
	for name in services.FILES:
		(out / "services" / "satellites" / "19.2e" / name).write_text("x")
	subprocess.run([sys.executable, str(ROOT / "scripts" / "results" / "version.py"), "sums", str(out)], check=True)
	text = (out / "SHA256SUMS").read_text()
	assert "  services/satellites/19.2e/lamedb5\n" in text and "  services/satellites/19.2e/services.json\n" in text


def test_results_workflow_checks_and_publishes_the_services():
	wf = (ROOT / ".github" / "workflows" / "results.yml").read_text()
	assert "python3 scripts/checks/services.py out/services" in wf
	assert wf.index("checks/services.py") < wf.index("Publish on the results")
	assert "RESULTS_SERVICES: ${{ vars.RESULTS_SERVICES || 'auto' }}" in wf
	assert "open/previous-services" in wf
