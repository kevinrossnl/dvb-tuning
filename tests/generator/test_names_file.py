"""Own names and metadata: curated/satellites/names.json (name, order, flags per position) and
curated/cables|terrestrial/names.json (name, country, flags per network). The generator uses them first and falls back to the sources, with a line in the report."""
import json
import sys
from pathlib import Path

import pytest

from dvbgen import names, report
from dvbgen.formats import networkxml, satxml
from dvbgen.__main__ import main
from dvbgen.combine import Config, combine
from dvbgen.model import TERRESTRIAL, Network, Observation, Satellite, Transponder
from dvbgen import feed
from dvbgen.sources import satxml_source

ROOT = Path(__file__).resolve().parents[2]


def tp(freq=11700000):
	return Transponder(frequency=freq, polarization=0, symbol_rate=27500000, fec_inner=3, system=1, modulation=2)


def sat_obs(position, name, source="a"):
	return Observation(source, position, name, tp())


def sat_names(*entries):
	return {"format": 1, "satellites": [{"position": p, "name": n, "flags": f} for p, n, f in entries]}


def test_satellite_names_flags_and_order_come_from_the_file():
	o = [sat_obs(p, f"source {p}") for p in (100, 192, 282)]
	listed = names.satellites(sat_names((282, "Astra 2", 0), (192, "Astra 1", 1)))
	r = combine(o, Config(min_sources=1), listed=listed)
	assert [(s.position, s.name, s.flags) for s in r.satellites] == [(100, "source 100", 1), (282, "Astra 2", 0), (192, "Astra 1", 1)]
	assert r.unnamed == {100: "source 100"}


def test_order_puts_an_unlisted_position_before_the_first_larger_listed_one():
	assert names.order([30, 100, 192, 282], [282, 192]) == [30, 100, 282, 192]
	assert names.order([30, 300], [282, 192]) == [30, 300]
	assert names.order([30, 100, 192], [30, 192]) == [30, 100, 192]
	assert names.order([400], []) == [400]


def test_without_a_file_nothing_changes():
	o = [sat_obs(p, f"source {p}") for p in (282, 192)]
	r = combine(o, Config(min_sources=1))
	assert [(s.position, s.name, s.flags) for s in r.satellites] == [(192, "source 192", 1), (282, "source 282", 1)]
	assert r.unnamed is None


def test_report_lists_the_positions_without_an_entry():
	o = [sat_obs(p, f"source {p}") for p in (100, 192)]
	r = combine(o, Config(min_sources=1), listed=names.satellites(sat_names((192, "Astra 1", 1))))
	text = report.markdown(r)
	assert "## Satellite names not in curated/satellites/names.json (1)" in text and "| 10.0E Ku (100) | source 100 |" in text


def test_network_names_country_and_flags_come_from_the_file():
	nets = [Network("AT-ggapratteln", "GGA Pratteln", "AUT", 9, []), Network("DE-x", "X (source)", "DEU", 9, [])]
	data = {"format": 1, "networks": [{"key": "AT-ggapratteln", "name": "GGA Pratteln", "countrycode": "CHE", "flags": 5}]}
	out, missing = names.apply_networks(nets, names.networks(data))
	assert [(n.key, n.name, n.countrycode, n.flags) for n in out] == [("AT-ggapratteln", "GGA Pratteln", "CHE", 5),
		("DE-x", "X (source)", "DEU", 9)]
	assert missing == {"DE-x": "X (source)"}


@pytest.mark.parametrize("bad", [
	{"format": 2, "satellites": []},
	{"format": 1},
	{"format": 1, "satellites": [{"position": "192", "name": "x", "flags": 1}]},
	{"format": 1, "satellites": [{"position": 192, "name": "", "flags": 1}]},
	{"format": 1, "satellites": [{"position": 192, "name": "x", "flags": 1}, {"position": 192, "name": "y", "flags": 1}]},
	{"format": 1, "satellites": [{"position": 192, "name": "x", "flags": 1, "colour": "red"}]},
])
def test_a_satellite_file_that_is_wrong_is_refused(bad):
	with pytest.raises(ValueError):
		names.satellites(bad)


@pytest.mark.parametrize("bad", [
	{"format": 1, "networks": [{"key": "DE-x", "name": "X", "countrycode": "DE", "flags": 9}]},
	{"format": 1, "networks": [{"key": "dex", "name": "X", "countrycode": "DEU", "flags": 9}]},
	{"format": 1, "networks": [{"key": "DE-x", "name": "X", "countrycode": "DEU"}]},
])
def test_a_network_file_that_is_wrong_is_refused(bad):
	with pytest.raises(ValueError):
		names.networks(bad)


def test_the_files_in_the_repository_are_valid():
	for d in ("satellites", "cables", "terrestrial"):
		path = ROOT / "curated" / d / "names.json"
		data = json.loads(path.read_text(encoding="utf-8"))
		entries = names.satellites(data) if d == "satellites" else names.networks(data)
		assert len(entries) > 10, d


def test_command_line_names_file(tmp_path):
	xml = satxml.format([Satellite(192, "19.2E Astra (source)", 1, [tp()]), Satellite(130, "13.0E (source)", 1, [tp()])])
	(tmp_path / "a.xml").write_text(xml)
	(tmp_path / "names.json").write_text(json.dumps(sat_names((192, "Astra 19.2E (own)", 1))))
	out = tmp_path / "out.xml"
	main(["combine", "--source", f"a={tmp_path / 'a.xml'}:2", "--min-sources", "1", "--names-file", str(tmp_path / "names.json"),
		"--out", str(out), "--report", str(tmp_path / "r.md")])
	got = {s.position: s.name for s in satxml.read(str(out))}
	assert got == {192: "Astra 19.2E (own)", 130: "13.0E (source)"}
	assert "| 13.0E Ku (130) | 13.0E (source) |" in (tmp_path / "r.md").read_text()


def test_command_line_networks_names_file(tmp_path):
	t = '<?xml version="1.0" encoding="UTF-8"?>\n<locations>\n\t<terrestrial name="Winter Hill" flags="5" countrycode="GBR">\n\t\t<transponder centre_frequency="474000000" bandwidth="0" />\n\t</terrestrial>\n\t<terrestrial name="Crystal Palace" flags="5" countrycode="GBR">\n\t\t<transponder centre_frequency="482000000" bandwidth="0" />\n\t</terrestrial>\n</locations>\n'
	(tmp_path / "t.xml").write_text(t)
	(tmp_path / "names.json").write_text(json.dumps({"format": 1, "networks": [
		{"key": "GB-winterhill", "name": "Winter Hill (own)", "countrycode": "GBR", "flags": 1}]}))
	out, rep = tmp_path / "out.xml", tmp_path / "r.md"
	main(["networks", "--delivery", "terrestrial", "--source", f"terrestrialxml:oe-alliance={tmp_path / 't.xml'}:1.5",
		"--names-file", str(tmp_path / "names.json"), "--out", str(out), "--report", str(rep)])
	got = {n.name: n.flags for n in networkxml.read(str(out), TERRESTRIAL)}
	assert got == {"Winter Hill (own) (Europe DVB-T)": 1, "Crystal Palace (Europe DVB-T)": 5}
	assert "not in curated/terrestrial/names.json: 1" in rep.read_text() and "Crystal Palace" in rep.read_text()


def test_compare_uses_the_names_files_also_after_the_retention(tmp_path):
	sys.path.insert(0, str(ROOT / "tests"))
	from test_compare import run, workdir
	work = workdir(tmp_path)
	feed.write(str(work / "inputs" / "feeds" / "lyngsat.json"), satxml_source.observations(str(ROOT / "tests" / "data" / "oe-alliance-satellites.xml"), "lyngsat"), "lyngsat", "2026-12-12")
	run(work)
	first = satxml.read(str(work / "out" / "satellites.xml"))
	# names.json: 19.2E renamed and moved to the front, flags 3; one position left out (named in the report)
	last = max(s.position for s in first)  # not listed: no listed position is larger, so it goes at the end
	listed = [Satellite(192, "Astra 19.2E (own)", 3)] + [s for s in first if s.position not in (192, last)]
	(work / "curated" / "satellites").mkdir(parents=True, exist_ok=True)
	(work / "curated" / "satellites" / "names.json").write_text(json.dumps(sat_names(*((s.position, s.name, s.flags) for s in listed))))
	# a transponder of the previous output that no source has: kept, so the retention rewrites the file
	astra = next(s for s in first if s.position == 192)
	astra.transponders.append(Transponder(12345000, 1, 27500000, 3, 1, 2))
	(work / "open" / "previous.xml").write_text(satxml.format(first))
	text = run(work)
	out = satxml.read(str(work / "out" / "satellites.xml"))
	assert "## Kept for now (1)" in text
	assert (out[0].position, out[0].name, out[0].flags) == (192, "Astra 19.2E (own)", 3)
	assert [s.position for s in out[1:]] == sorted(s.position for s in out[1:])
	assert "- Satellite names: from curated/satellites/names.json (also order and flags), then the previous output" in text
	assert "## Satellite names not in curated/satellites/names.json (1)" in text and f" ({last}) |" in text
	assert out[-1].position == last


def test_swiss_providers_that_oe_alliance_files_under_another_country_are_under_che():
	"""GGA Pratteln (under AT in oe-alliance's cables.xml) and WWZ-ZUG (under DEU) are Swiss providers."""
	path = ROOT / "curated" / "cables" / "names.json"
	entries = {e["key"]: e for e in names.networks(json.loads(path.read_text()))}
	assert entries["AT-ggapratteln"]["countrycode"] == "CHE"
	assert entries["DE-wwzzug"]["countrycode"] == "CHE"
	assert entries["CH-ggapratteln"]["countrycode"] == "CHE"
