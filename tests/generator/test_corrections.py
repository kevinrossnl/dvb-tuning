"""Maintainers' corrections: curated/<type>/corrections.json, one correction per entry with a reason and the
evidence. "add" is a line as it should be: a vote of the source "maintainers' corrections" with a fixed weight above
all other sources together (it wins every field and confirms the line alone); "remove" leaves the matching lines out.
Both are visible in the provenance and the report."""
import json
from pathlib import Path

import pytest

from dvbgen import corrections, deliveries, gate, network_report, networks, provenance, report
from dvbgen.__main__ import main
from dvbgen.combine import Config, combine
from dvbgen.model import CABLE, SATELLITE, TERRESTRIAL, CableTransponder, Observation, Transponder

ROOT = Path(__file__).resolve().parents[2]
SOURCE = "maintainers' corrections"
ALL = {"oe-alliance": 1.5, "openpli": 1.0, "lyngsat": 1.5, "kingofsat": 1.0, "settings-openpli-community": 1.5, "anna/box": 3.0}


def tp(freq=11700000, sr=27500000, fec=3, pol=0):
	return Transponder(frequency=freq, polarization=pol, symbol_rate=sr, fec_inner=fec, system=1, modulation=2)


def line(freq=11700000, sr=27500000, fec=3, pol=0):
	return {"frequency": freq, "symbol_rate": sr, "polarization": pol, "fec_inner": fec, "system": 1, "modulation": 2}


def doc(*entries):
	return {"format": 1, "corrections": list(entries)}


def entry(action="add", transponder=None, **kw):
	e = {"action": action, "position": 192, "transponder": transponder or line(), "reason": "the operator's page",
		"evidence": "https://example.org/transponders"}
	e.update(kw)
	return e


def run(observations, data, groups=None):
	obs, entries = corrections.load(data, SATELLITE)
	weights = dict(ALL, **{SOURCE: corrections.WEIGHT})
	cfg = Config(weights=weights, min_sources=99, single_source_weight=2, groups=groups or {}, corrections=entries,
		kinds={SOURCE: "corrections"})
	return combine(observations + obs, cfg)


def test_the_weight_is_above_all_other_sources_together():
	assert corrections.WEIGHT > sum(ALL.values()) - 1.0  # oe-alliance and OpenPLi are one vote (1.5)


def test_add_wins_every_field_against_all_other_sources():
	others = [Observation(s, 192, "Astra", tp(fec=3)) for s in ALL if "/" not in s]
	r = run(others, doc(entry(transponder=line(fec=4))))
	c = next(c for c in r.clusters if c.included)
	assert c.transponder.fec_inner == 4 and c.provenance["fec_inner"] == [SOURCE]
	assert SOURCE in c.sources and "fec_inner" in c.conflicts


def test_add_confirms_a_line_alone_and_keeps_the_name_of_the_sources():
	r = run([Observation("lyngsat", 192, "Astra 19.2E", tp(freq=11000000))], doc(entry(transponder=line(freq=12000000))))
	assert [t.frequency for t in r.satellites[0].transponders] == [12000000]
	assert r.satellites[0].name == "Astra 19.2E"  # a correction without a name gives no name
	assert r.corrections[0]["effect"] == "in the output"


def test_add_stays_next_to_several_sources_with_the_other_polarization():
	others = [Observation(s, 192, "Astra", tp(pol=0)) for s in ("lyngsat", "kingofsat")]
	r = run(others, doc(entry(transponder=line(pol=1))))
	assert [t.polarization for t in r.satellites[0].transponders] == [0, 1]
	assert r.corrections[0]["effect"] == "in the output"
	assert "maintainers' correction" in r.polarization[0].why and r.polarization[0].left_out is None
	r = run(others[:1], doc(entry(transponder=line(pol=1))))  # one source against the correction: that source is wrong
	assert [t.polarization for t in r.satellites[0].transponders] == [1]


def test_add_on_a_new_position_needs_no_active_object():
	obs, entries = corrections.load(doc(entry(position=450)), SATELLITE)
	others = [Observation(s, p, "", tp()) for s in ("lyngsat", "kingofsat") for p in (192, 600)]
	cfg = Config(weights=dict(ALL, **{SOURCE: corrections.WEIGHT}), min_sources=99, single_source_weight=2, corrections=entries,
		kinds={SOURCE: "corrections"}, position_reference=gate.Reference(objects=[19.2]), previous_positions={192})
	r = combine(others + obs, cfg)
	assert [s.position for s in r.satellites] == [192, 450] and list(r.review) == [600]


def test_remove_leaves_out_every_matching_line():
	others = [Observation(s, 192, "Astra", tp()) for s in ("lyngsat", "kingofsat", "oe-alliance")]
	others += [Observation("lyngsat", 192, "Astra", tp(freq=12000000)), Observation("kingofsat", 192, "Astra", tp(freq=12000000))]
	r = run(others, doc(entry("remove", {"frequency": 11700000, "polarization": 0}, reason="switched off in 2026")))
	assert [t.frequency for s in r.satellites for t in s.transponders] == [12000000]
	gone = next(c for c in r.clusters if c.transponder.frequency == 11700000)
	assert not gone.included and gone.reason == f"removed by the {SOURCE}: switched off in 2026"
	assert r.corrections[0]["effect"] == "1 line left out"


def test_remove_matches_only_the_fields_it_gives():
	others = [Observation(s, 192, "Astra", tp(pol=p)) for s in ("lyngsat", "kingofsat") for p in (0, 1)]
	r = run(others, doc(entry("remove", {"frequency": 11700500, "polarization": 1})))  # within 1 MHz
	assert [(t.frequency, t.polarization) for s in r.satellites for t in s.transponders] == [(11700000, 0)]
	r = run(others, doc(entry("remove", {"frequency": 11700000, "polarization": 1, "symbol_rate": 30000000})))
	assert len(r.satellites[0].transponders) == 2 and r.corrections[0]["effect"] == "no line matched"


def test_report_and_provenance_show_the_corrections():
	r = run([Observation("lyngsat", 192, "Astra", tp())], doc(entry(transponder=line(fec=4))))
	text = report.markdown(r)
	assert "## Maintainers' corrections (1)" in text
	assert "| add | 19.2E Ku (192) | 11700 H 27500 DVB-S2 8PSK 5/6 | the operator's page | https://example.org/transponders | in the output |" in text
	prov = provenance.satellites(r)
	assert prov[0]["sources"] == ["lyngsat", SOURCE] and prov[0]["fields"]["fec_inner"] == [SOURCE]


def test_cable_and_terrestrial():
	data = doc({"action": "add", "network": "DE-x", "name": "Kabel X", "transponder": {"frequency": 306000, "symbol_rate": 6900000},
		"reason": "r", "evidence": "e"}, {"action": "remove", "network": "DE-y", "transponder": {"frequency": 314000},
		"reason": "r", "evidence": "e"})
	obs, entries = corrections.load(data, CABLE)
	other = [Observation("oe-alliance", 0, "Kabel Y", CableTransponder(314000, 6900000), delivery=CABLE, network="DE-y"),
		Observation("oe-alliance", 0, "Kabel Y", CableTransponder(322000, 6900000), delivery=CABLE, network="DE-y")]
	r = networks.combine(other + obs, CABLE, Config(weights={"oe-alliance": 1.5, SOURCE: corrections.WEIGHT}, corrections=entries,
		kinds={SOURCE: "corrections"}))
	assert [(n.key, n.name, [t.frequency for t in n.transponders]) for n in r.networks] == [
		("DE-x", "Kabel X", [306000]), ("DE-y", "Kabel Y", [322000])]
	assert [c["effect"] for c in r.corrections] == ["in the output", "1 line left out"]
	text = "\n".join(network_report.lists(r))
	assert "### Cable: maintainers' corrections (2)" in text


@pytest.mark.parametrize("bad", [
	{"format": 1},
	doc(entry(reason="")),
	doc(entry(evidence=" ")),
	doc(entry(action="change")),
	doc(entry(transponder={"frequency": 11700000, "polarization": 0})),  # add needs a whole line
	doc(entry("remove", {"symbol_rate": 27500000})),  # remove needs the frequency and polarization
	doc(entry(transponder=dict(line(), colour=1))),
	doc(dict(entry(), extra="x")),
	doc({k: v for k, v in entry().items() if k != "position"}),
])
def test_a_wrong_file_is_refused(bad):
	with pytest.raises(ValueError):
		corrections.load(bad, SATELLITE)


def test_the_files_in_the_repository_are_valid():
	for delivery in deliveries.DELIVERIES:
		data = json.loads((ROOT / "curated" / delivery.folder / "corrections.json").read_text(encoding="utf-8"))
		corrections.load(data, delivery.key)
		assert "about" in data, delivery.folder
	schema = json.loads((ROOT / "schemas" / "corrections.schema.json").read_text(encoding="utf-8"))
	entry_schema = schema["$defs"]["correction"]
	assert set(entry_schema["required"]) == set(corrections.REQUIRED)
	assert entry_schema["properties"]["action"]["enum"] == list(corrections.ACTIONS)


def test_command_line(tmp_path):
	xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<satellites>\n\t<sat name="19.2E Astra" flags="1" position="192">\n'
		'\t\t<transponder frequency="11700000" symbol_rate="27500000" polarization="0" fec_inner="3" system="1" modulation="2" />\n'
		'\t</sat>\n</satellites>\n')
	(tmp_path / "a.xml").write_text(xml)
	(tmp_path / "c.json").write_text(json.dumps(doc(entry(transponder=line(freq=12000000)))))
	out = tmp_path / "out.xml"
	main(["combine", "--source", f"a={tmp_path / 'a.xml'}:2", "--min-sources", "99", "--single-source-weight", "2",
		"--corrections", str(tmp_path / "c.json"), "--out", str(out), "--report", str(tmp_path / "r.md"),
		"--provenance", str(tmp_path / "p.json")])
	assert 'frequency="12000000"' in out.read_text() and 'frequency="11700000"' in out.read_text()
	assert "## Maintainers' corrections (1)" in (tmp_path / "r.md").read_text()
	assert any(SOURCE in p["sources"] for p in json.loads((tmp_path / "p.json").read_text()))


def test_compare_reads_the_corrections_of_every_type(tmp_path):
	import sys
	sys.path.insert(0, str(ROOT / "tests"))
	from test_compare import run, workdir
	work = workdir(tmp_path)
	(work / "curated" / "satellites").mkdir(parents=True)
	(work / "curated" / "satellites" / "corrections.json").write_text(json.dumps(doc(entry(transponder=line(freq=12111000)))))
	text = run(work)
	from dvbgen.formats import satxml
	out = satxml.read(str(work / "out" / "satellites.xml"))
	assert 12111000 in [t.frequency for s in out if s.position == 192 for t in s.transponders]
	assert "## Maintainers' corrections (1)" in text and "maintainers' corrections 10" in text
	prov = json.loads((work / "out" / "satellites-provenance.json").read_text())
	# the line joins oe-alliance's 12111 H and wins every field
	assert any(p["transponder"] == "12111 H" and all(SOURCE in v for v in p["fields"].values()) for p in prov)
	assert "maintainers' corrections" not in " ".join(p.name for p in (work / "out" / "sources" / "satellites").iterdir())


def test_kabeltex_leaves_cables_xml():
	"""A network that ended its television, but that the open lists still have: every line has a "remove" with its evidence."""
	with open(ROOT / "curated" / "cables" / "corrections.json", encoding="utf-8") as f:
		data = json.load(f)
	raster = [f * 1000 for f in range(272, 649, 8) if f not in (432, 504, 600)] + [652000]
	assert len(raster) == 46
	other = [Observation("oe-alliance", 0, name, CableTransponder(f, 6875000), delivery=CABLE, network=key)
		for key, name in (("NL-kabeltex", "Kabeltex"), ("NL-ziggo", "Ziggo")) for f in raster]
	obs, entries = corrections.load(data, CABLE)
	r = networks.combine(other + obs, CABLE, Config(weights={"oe-alliance": 1.5, SOURCE: corrections.WEIGHT}, corrections=entries,
		kinds={SOURCE: "corrections"}))
	assert [(n.key, len(n.transponders)) for n in r.networks] == [("NL-ziggo", 46)]
	assert all("https://" in e["evidence"] for e in entries if e["network"] == "NL-kabeltex")
