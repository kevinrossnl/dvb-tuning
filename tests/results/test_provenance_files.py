"""The published provenance (dvbgen/provenance.py): one file per country or position with the value, weight and sources of every
disputed field, the lines of the list once each, and the same entries again when it is read."""
import json
import re
from collections import Counter
from pathlib import Path

import jsonschema
import pytest

from dvbgen import combine, layout, networks, provenance, published
from dvbgen.formats import satxml
from dvbgen.model import (ATSC, CABLE, SATELLITE, TERRESTRIAL, AtscTransponder, CableTransponder, Network, Observation, Satellite,
	TerrestrialTransponder, Transponder)

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = jsonschema.Draft202012Validator(json.loads((ROOT / "schemas" / "provenance.schema.json").read_text(encoding="utf-8")))
RUN = {"format": 1, "generated": "2026-12-24 00:33 UTC", "commit": "0123456789" * 4, "run": "1"}
WEIGHTS = {"list-a": 1.5, "list-b": 1.0, "lyngsat": 1.5, "kingofsat": 1.0, "channels": 1.5}


def sat(source, fec=3, freq=12399000, position=-8, sr=30000000, index=0, **values):
	return Observation(source, position, "0.8W Thor", Transponder(freq, 0, sr, fec_inner=fec, system=1, modulation=2, **values), index=index)


def family_vote(**extra):
	"""Three lists with one vote say 2/3, two other sources 3/4: 1.5 against 2.5."""
	config = combine.Config(weights=dict(WEIGHTS), joint={s: "family" for s in ("list-a", "list-b", "lyngsat")}, tie_break=("lyngsat",), **extra)
	found = [sat(s, fec=2) for s in ("list-a", "list-b", "lyngsat")] + [sat(s, fec=3) for s in ("kingofsat", "channels")]
	found += [sat(s, freq=3960000, position=-9) for s in ("kingofsat", "lyngsat")]
	return combine.combine(found, config)


def results(folder, kind, text, entries):
	"""A results folder as the layout step makes it from the flat output."""
	folder.mkdir(parents=True, exist_ok=True)
	(folder / f"{kind}.xml").write_text(text, encoding="utf-8")
	(folder / "run.json").write_text(json.dumps(RUN))
	provenance.write(str(folder / provenance.file_name(kind)), entries)
	layout.apply(str(folder))
	return folder


def load(folder, path):
	data = json.loads((folder / "provenance" / path).read_text(encoding="utf-8"))
	assert [e.message for e in SCHEMA.iter_errors(data)] == []
	return data


def check(folder):
	return [f.text for f in published.check_provenance(str(folder))]


def test_a_disputed_field_has_the_weights_of_the_vote_and_the_winner_first(tmp_path):
	result = family_vote()
	entries = provenance.satellites(result)
	out = results(tmp_path / "out", "satellites", satxml.format(result.satellites), entries)
	assert [p.name for p in (out / "provenance" / "satellites").iterdir()] == ["0.8w.json"]  # Ku and C band of one position
	assert not (out / "satellites-provenance.json").exists()
	data = load(out, "satellites/0.8w.json")
	assert {k: data[k] for k in ("format", "generated", "commit", "delivery", "code")} == {"format": 1, "generated": RUN["generated"],
		"commit": RUN["commit"], "delivery": "satellite", "code": "0.8w"}
	assert sorted(s["position"] for s in data["satellites"]) == [-9, -8]
	line, = next(s for s in data["satellites"] if s["position"] == -8)["lines"]
	assert line == {"line": "12399 H 30000 DVB-S2 8PSK 3/4", "frequency": 12399000, "symbol_rate": 30000000,
		"sources": ["channels", "kingofsat", "list-a", "list-b", "lyngsat"], "disputed": {"fec_inner": [
			{"value": "3/4", "weight": 2.5, "sources": ["channels", "kingofsat"]},
			{"value": "2/3", "weight": 1.5, "sources": ["list-a", "list-b", "lyngsat"]}]}}
	assert check(out) == []


def test_a_source_that_its_copies_outvote_has_no_weight_and_a_tie_names_who_decided(tmp_path):
	config = combine.Config(weights=dict(WEIGHTS), joint={s: "family" for s in ("list-a", "list-b", "lyngsat")},
		tie_break=("lyngsat",))
	result = combine.combine([sat("list-a", 2), sat("list-b", 3), sat("lyngsat", 3), sat("channels", 4)], config)
	entry, = provenance.satellites(result)
	assert [(v["value"], v["weight"], v["sources"]) for v in entry["votes"]["fec_inner"]] == [
		("3/4", 1.5, ["list-b", "lyngsat"]), ("5/6", 1.5, ["channels"]), ("2/3", 0.0, ["list-a"])]
	out = results(tmp_path / "out", "satellites", satxml.format(result.satellites), [entry])
	assert load(out, "satellites/0.8w.json")["satellites"][0]["lines"][0]["tie_break"] == {"fec_inner": "lyngsat"}


def test_the_weights_are_those_of_the_vote_not_made_again():
	"""Another weight in the result of the vote is the weight in the entry."""
	result = family_vote()
	cluster = next(c for c in result.clusters if c.conflicts)
	cluster.conflicts["fec_inner"][0].weight = 7.123456
	assert next(e for e in provenance.satellites(result) if e["votes"])["votes"]["fec_inner"][0]["weight"] == 7.1235


def cable(source, mhz, modulation=3, key="NL-ziggo", index=0, sr=6875000):
	return Observation(source, 0, "Ziggo", CableTransponder(round(mhz * 1000), sr, modulation), delivery=CABLE, network=key, index=index)


def test_every_line_of_a_network_is_there_once_also_with_the_same_label_and_the_kept_ones(tmp_path):
	result = networks.combine([cable("a", 474, 3), cable("b", 474, 5), cable("receiver/box", 474, 5), cable("a", 482, 3, "DE-x"),
		cable("a", 474.25, 3, index=1)], CABLE, combine.Config(weights={"a": 2.0, "b": 2.5}))
	nets = {n.key: n for n in result.networks}
	# the retention keeps a line with a label another line has, and one of a network that left
	nets["NL-ziggo"].transponders.append(CableTransponder(474000, 6875000, 4))
	nets["AT-old"] = Network("AT-old", "Old", "AUT", 9, [CableTransponder(306000, 6900000, 5)])
	kept = [{"network": "NL-ziggo", "transponder": "474 MHz 6875 kS/s", "days": 1}, {"network": "AT-old", "transponder": "306 MHz 6900 kS/s", "days": 0}]
	entries = provenance.networks(result, nets.values(), kept)
	out = results(tmp_path / "out", "cables", networks.write(CABLE, list(nets.values())), entries)
	assert sorted(p.name for p in (out / "provenance" / "cables").iterdir()) == ["at.json", "de.json", "nl.json"]
	lines = [e for n in load(out, "cables/nl.json")["networks"] for e in n["lines"]]
	texts = Counter((e["line"], e.get("n", 1)) for e in lines)
	assert set(texts.values()) == {1} and len(lines) == len(nets["NL-ziggo"].transponders)
	assert {e["line"]: e["kept_days"] for e in lines if "kept_days" in e} == {"474 MHz 6875 kS/s QAM128": 1}
	assert load(out, "cables/at.json")["networks"] == [{"key": "AT-old", "name": "Old", "lines": [
		{"line": "306 MHz 6900 kS/s QAM256", "frequency": 306000, "symbol_rate": 6900000, "sources": [], "kept_days": 0}]}]
	assert check(out) == []


def test_two_lines_that_differ_below_the_mhz_are_told_apart(tmp_path):
	nets = [Network("IE-x", "X", "IRL", 9, [CableTransponder(323000, 6887000, 5), CableTransponder(323500, 6887000, 5)])]
	kept = [{"network": "IE-x", "transponder": "323 MHz 6887 kS/s", "days": 1}] * 2
	result = networks.NetworkResult(CABLE, nets, [], [])
	out = results(tmp_path / "out", "cables", networks.write(CABLE, nets), provenance.networks(result, nets, kept))
	lines = load(out, "cables/ie.json")["networks"][0]["lines"]
	assert [(e["frequency"], e.get("n")) for e in lines] == [(323000, None), (323500, 2)] and check(out) == []


SITE = {"network": "SE-a", "name": "A", "sources": ["se-x"]}
VOTES = {"system": [{"value": "DVB-T2", "weight": 2.0, "sources": ["se-x"]}, {"value": "DVB-T", "weight": 1.5, "sources": ["oe-alliance"]}]}
ENTRIES = [
	{"network": "SE-all", "name": "Sweden", "transponder": "474.167 MHz PLP 1", "line": "474.167 MHz PLP 1 8 MHz DVB-T2", "sources": ["oe-alliance", "se-x"],
		"fields": {"centre_frequency": ["oe-alliance", "se-x"], "bandwidth": ["oe-alliance"]}, "disputed": [], "votes": {},
		"from": ["SE-a", "SE-b", "SE-c"], "sites": [SITE, {"network": "SE-b", "name": "B", "sources": ["oe-alliance", "se-x"], "votes": VOTES},
			{"network": "SE-c", "name": "C", "sources": ["se-x"]}]},
	{"network": "SE-b", "name": "B", "transponder": "482 MHz", "line": "482 MHz 8 MHz DVB-T2", "sources": ["oe-alliance", "se-x"],
		"fields": {"system": ["se-x"], "bandwidth": ["oe-alliance", "se-x"]}, "disputed": ["system"], "votes": VOTES},
	{"network": "SE-b", "name": "B", "transponder": "490 MHz", "line": "490 MHz 8 MHz", "sources": [], "fields": {}, "disputed": [], "votes": {}, "kept_days": 2},
	{"network": "XX-all", "name": "All", "transponder": "482 MHz", "line": "482 MHz 8 MHz", "sources": ["a"], "fields": {"bandwidth": ["a"]}, "disputed": [], "votes": {}}]


def test_the_entries_come_back_as_they_were(tmp_path):
	"""Every reader (the website, the quality report) gets the sources, fields and disputes the run had."""
	folder = tmp_path / "terrestrial"
	assert provenance.store(str(folder), TERRESTRIAL, ENTRIES) == 2
	assert provenance.read(str(folder)) == ENTRIES
	data = json.loads((folder / "se.json").read_text())
	assert [e.message for e in SCHEMA.iter_errors(data)] == []
	line = data["networks"][0]["lines"][0]
	assert data["site_names"] == {"SE-a": "A", "SE-b": "B", "SE-c": "C"} and line["sites_disputed"] == {"SE-b": VOTES}
	assert line["sites"] == [{"sources": ["se-x"], "keys": ["SE-a", "SE-c"]}, {"sources": ["oe-alliance", "se-x"], "keys": ["SE-b"]}]
	# the sources of a field are only named where they are not all of the line, or those of the winner
	assert "system" not in data["networks"][1]["lines"][0]["fields"] and "bandwidth" not in data["networks"][1]["lines"][0]["fields"]


def test_a_receiver_of_a_cable_network_is_only_a_number_in_the_votes():
	config = combine.Config(weights={"a": 1.0, "anna/box": 3.0}, groups={"anna/box": "receivers"}, trusted={"anna"})
	result = networks.combine([cable("a", 474, 3), cable("anna/box", 474, 5)], CABLE, config)
	entry, = provenance.networks(result, result.networks)
	assert entry["votes"]["modulation"] == [{"value": "QAM256", "weight": 3.0, "sources": ["receiver scans (1)"]},
		{"value": "QAM64", "weight": 1.0, "sources": ["a"]}]
	assert "anna" not in json.dumps(entry)


@pytest.mark.parametrize("delivery, tp, text", [
	(SATELLITE, Transponder(12399000, 1, 30000000, 3, 1, 2), "12399 V 30000 DVB-S2 8PSK 3/4"),
	(SATELLITE, Transponder(12399000, 1, 30000000, 3, 1, 2, is_id=5, pls_mode=1, pls_code=121212, t2mi_plp_id=0, t2mi_pid=4096),
		"12399 V MIS 5 PLP 0 30000 DVB-S2 8PSK 3/4 PLS mode 1 PLS code 121212 T2MI PID 4096"),
	(SATELLITE, Transponder(12399000, 1, 30000000, 0, 0, 1, is_id=-1), "12399 V MIS -1 30000 DVB-S QPSK auto"),
	(CABLE, CableTransponder(474000, 6900000), "474 MHz 6900 kS/s QAM64"),
	(CABLE, CableTransponder(474000, 6900000, 5, 3, system=1), "474 MHz 6900 kS/s QAM256 FEC 3/4 system DVB-C (Annex C)"),
	(TERRESTRIAL, TerrestrialTransponder(474166667), "474.167 MHz"),
	(TERRESTRIAL, TerrestrialTransponder(474000000, 0, 2, 1, system=1, plp_id=2, guard_interval=0), "474 MHz PLP 2 8 MHz DVB-T2 QAM64 code rate HP 2/3 guard interval 1/32"),
	(ATSC, AtscTransponder(57000000, 6), "57 MHz 8VSB"),
], ids=["satellite", "satellite stream", "satellite auto", "cable", "cable other", "terrestrial", "terrestrial other", "atsc"])
def test_the_text_of_a_line_has_every_value_and_starts_with_its_label(delivery, tp, text):
	assert provenance.line_text(delivery, tp) == text
	assert provenance.label_of(delivery, text) == tp.label()


def test_the_check_refuses_files_that_do_not_fit_the_list(tmp_path):
	result = family_vote()
	out = results(tmp_path / "out", "satellites", satxml.format(result.satellites), provenance.satellites(result))
	path = out / "provenance" / "satellites" / "0.8w.json"
	good = path.read_text()
	path.write_text(good.replace("8PSK 3/4", "8PSK 5/6", 1))  # another value than the list
	assert any("do not match a line of satellites.xml" in t for t in check(out))
	path.write_text(good)
	path.rename(path.with_name("19.2e.json"))
	assert check(out) == ["provenance/satellites/19.2e.json: has lines or a head of another file"]
	(path.with_name("19.2e.json")).write_text("[]")
	assert any("not in the form of a provenance file" in t for t in check(out)) and provenance.of_results(str(out), "satellites") == []


def test_a_key_that_is_no_country_writes_no_file(tmp_path):
	with pytest.raises(ValueError, match="no country or position"):
		provenance.store(str(tmp_path / "cables"), CABLE, [{"network": "../x", "name": "X", "transponder": "474 MHz", "sources": ["a"]}])
	assert not list(tmp_path.rglob("*.json"))


def test_the_files_of_the_run_before_do_not_stay(tmp_path):
	entry = {"network": "NL-x", "name": "X", "transponder": "57 MHz", "sources": ["a"]}
	provenance.store(str(tmp_path / "atsc"), ATSC, [entry])
	provenance.store(str(tmp_path / "atsc"), ATSC, [dict(entry, network="US-x")])
	assert [p.name for p in (tmp_path / "atsc").iterdir()] == ["us.json"]


def test_a_line_of_text_per_line_of_the_list(tmp_path):
	"""So that a difference between two versions can be read."""
	provenance.store(str(tmp_path / "t"), TERRESTRIAL, ENTRIES)
	text = (tmp_path / "t" / "se.json").read_text()
	assert len(re.findall(r'^   \{"line": ', text, re.M)) == 3


def test_satellite_line_that_the_retention_keeps_gets_its_values_from_the_list(tmp_path):
	flat = tmp_path / "satellites-provenance.json"
	provenance.write(str(flat), [])
	provenance.add_kept(str(flat), [{"position": 192, "transponder": "10744 H", "days": 2}])
	text = satxml.format([Satellite(192, "19.2E Astra", 1, [Transponder(10744000, 0, 22000000, 5, 0, 1)])])
	out = results(tmp_path / "out", "satellites", text, provenance.read(str(flat)))
	assert load(out, "satellites/19.2e.json")["satellites"][0] == {"position": 192, "name": "19.2E Astra", "lines": [
		{"line": "10744 H 22000 DVB-S QPSK 7/8", "frequency": 10744000, "symbol_rate": 22000000, "sources": [], "kept_days": 2}]}
	assert check(out) == []
