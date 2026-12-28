"""The position gate (dvbgen/gate.py): backing by active objects, ITU filings and approved positions, alignment of new
positions and holding back new positions without backing in combine."""
import json
import shutil
from pathlib import Path

import pytest

from dvbgen import feed, gate, positions, report
from dvbgen.__main__ import main
from dvbgen.combine import Config, combine
from dvbgen.formats import satxml
from dvbgen.model import Observation, Satellite, Transponder

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "tests" / "data" / "positions"


def ref(objects=(), filings=(), approved=()):
	return gate.Reference(objects=list(objects), filings=list(filings), approved=list(approved))


def o(source, position, freq=11000000, pol=0):
	return Observation(source, position, f"sat {position}", Transponder(frequency=freq, polarization=pol,
		symbol_rate=27500000, fec_inner=3, system=1, modulation=2))


def two(position, freq=11000000):
	"""The same transponder from two sources: in the output without the gate."""
	return [o("a", position, freq), o("b", position, freq)]


# --- gate.Reference and anchor ---

def test_backed_by_object_filing_or_approval():
	r = ref(objects=[19.18], filings=[12.7], approved=[-61.5])
	assert r.backed(19.2) == (True, "active object at 19.2E")
	assert r.backed(12.5)[0] and "ITU filing" in r.backed(12.5)[1]
	assert r.backed(-61.5) == (True, "approved in curated/satellites/positions-allowlist.json")
	assert r.backed(45.0)[0] is False and "no active object" in r.backed(45.0)[1]
	assert r.backed(179.9 - 360 + 360)[0] is False
	assert ref(objects=[-179.95]).backed(179.9)[0]  # across 180


def test_reference_without_celestrak_is_not_active():
	assert not gate.Reference(objects=None, filings=[1.0]).active
	assert gate.load(None, None).active is False


def test_anchor_takes_the_source_position_nearest_to_the_object():
	r = ref(objects=[4.79])
	# Sources say 4.8E and 4.9E (Ku): 4.8E is nearest to the object. The momentary 4.79 is never written itself.
	assert gate.anchor(49, 11000000, r, 3, {48: 2, 49: 1}) == 48
	assert gate.anchor(48, 11000000, r, 3, {48: 2, 49: 1}) == 48
	# C band: the band step is undone for the distance and kept in the result.
	assert gate.anchor(50, 4000000, r, 3, {49: 1, 50: 1}) == 49
	# ITU as fallback, nothing near: None.
	assert gate.anchor(-299, 11000000, ref(filings=[-30.0]), 3, {-299: 1, -300: 1}) == -300
	assert gate.anchor(450, 11000000, ref(objects=[19.2]), 3, {450: 1}) is None


def test_approved_positions_and_no_data(tmp_path):
	allow = tmp_path / "allow.json"
	allow.write_text(json.dumps({"positions": [{"position": 45.0, "approved": "2026-12-13", "note": "test"}]}))
	r = gate.load(str(DATA / "celestrak-geo.json"), None, str(allow))
	assert r.active and r.filings is None and r.approved == [45.0] and "no ITU list" in r.note
	assert r.backed(45.0)[0]
	missing = gate.load_file(str(tmp_path / "missing.json"), str(allow))
	assert missing.active is False and missing.approved == [45.0] and "not available" in missing.note


def test_allowlist_file_is_valid():
	data = json.loads((ROOT / "curated" / "satellites" / "positions-allowlist.json").read_text(encoding="utf-8"))
	for entry in data["positions"]:
		assert -180 <= float(entry["position"]) <= 180 and entry.get("approved") and entry.get("note")


# --- combine ---

def test_new_position_without_object_is_held_back():
	cfg = Config(min_sources=2, position_reference=ref(objects=[19.2]), previous_positions={192})
	result = combine(two(192) + two(450), cfg)
	assert [s.position for s in result.satellites] == [192]
	assert set(result.review) == {450}
	assert result.review[450]["sources"] == ["a", "b"] and result.review[450]["transponders"] == 1
	assert "1 new positions held back" in result.gate
	text = report.markdown(result)
	assert "Position gate: on" in text and "## Positions to review (1)" in text and "| 45.0E Ku (450) | 1 | a, b |" in text


def test_position_of_the_previous_output_is_never_held_back():
	cfg = Config(min_sources=2, position_reference=ref(objects=[19.2]), previous_positions={450})
	assert [s.position for s in combine(two(450), cfg).satellites] == [450]


def test_itu_filing_or_approval_lets_a_new_position_in():
	for r in (ref(objects=[19.2], filings=[45.2]), ref(objects=[19.2], approved=[45.0])):
		result = combine(two(450), Config(min_sources=2, position_reference=r, previous_positions=set()))
		assert [s.position for s in result.satellites] == [450] and not result.review


def test_gate_is_off_without_celestrak():
	r = gate.Reference(objects=None, filings=None, note="no CelesTrak data, no ITU list")
	result = combine(two(450), Config(min_sources=2, position_reference=r, previous_positions=set()))
	assert [s.position for s in result.satellites] == [450]
	assert result.gate.startswith("off: the data of the position check is not available")
	assert "nothing was held back" in report.markdown(result)


def test_without_reference_nothing_changes():
	result = combine(two(450), Config(min_sources=2))
	assert result.gate == "" and "Position gate" not in report.markdown(result)


def test_new_position_is_aligned_to_the_object_before_the_other_reference():
	# Previous output has 19.2E; another list (second reference) has 4.9E; the object is at 4.79E. A source says 4.8E,
	# another 4.9E: both go to 4.8E (nearest the object), not to the 4.9E of the list.
	refs = [{"Ku": {192}}, {"Ku": {49}}]
	obs = two(192) + [o("a", 48), o("b", 49)]
	cfg = Config(min_sources=2, reference_positions=refs, anchor_after=1, position_reference=ref(objects=[4.79, 19.2]),
		previous_positions={192})
	result = combine(obs, cfg)
	assert [s.position for s in result.satellites] == [48, 192]
	assert result.moved == {("b", 49): 48}
	# Without the position data the old order: the 4.9E of the list.
	old = combine(obs, Config(min_sources=2, reference_positions=refs))
	assert [s.position for s in old.satellites] == [49, 192]


def test_previous_output_keeps_precedence_over_the_object():
	refs = [{"Ku": {49}}]
	cfg = Config(min_sources=2, reference_positions=refs, anchor_after=1, position_reference=ref(objects=[4.79]),
		previous_positions={49})
	result = combine([o("a", 48), o("b", 49)], cfg)
	assert [s.position for s in result.satellites] == [49]


def test_combine_command_with_gate(tmp_path):
	src = tmp_path / "a.xml"
	src.write_text((DATA / "satellites.xml").read_text())
	previous = tmp_path / "previous.xml"
	previous.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<satellites>\n</satellites>\n')
	out, rep = tmp_path / "out.xml", tmp_path / "README.md"
	args = ["combine", "--source", f"a={src}:3", "--min-sources", "1", "--single-source-weight", "1",
		"--align-to", f"file:{previous}", "--previous", str(previous), "--celestrak", str(DATA / "celestrak-geo.json"),
		"--out", str(out), "--report", str(rep)]
	assert main(args) == 0
	text = rep.read_text()
	assert "Position gate: on" in text and "## Positions to review" in text
	assert 'position="450"' not in out.read_text() and 'position="192"' in out.read_text()
	# Without CelesTrak: off, 45.0E stays.
	assert main([a for a in args if a not in ("--celestrak", str(DATA / "celestrak-geo.json"))]) == 0
	assert "Position gate: off" in rep.read_text() and 'position="450"' in out.read_text()


@pytest.mark.parametrize("kind", ["downloaded", "derived"])
def test_the_results_run_uses_the_gate_and_keeps_the_positions_of_the_previous_output(tmp_path, kind):
	"""scripts/results/compare.sh with the position lists as they were downloaded, and with only the derived lists of the cache
	branch: a new position without an object, a filing or an approval is held back, and one of the previous output stays."""
	from test_compare import run, workdir
	from test_raw_caches import ITU_ROWS
	from test_positions import write_xlsx
	work = workdir(tmp_path)
	# 19.2E: an object; 5.0W: only a filing; 45.0E: approved; 30.0W: in the previous output; 60.0E: nothing.
	# 19.3E: a tenth next to the position of the previous output
	lines = [o("lyngsat", p) for p in (193, -50, 450, -300, 600)]
	feed.write(str(work / "inputs" / "feeds" / "lyngsat.json"), lines, "lyngsat", "2026-12-12")
	(work / "open" / "previous.xml").write_text(satxml.format([Satellite(l.position, l.satellite, 1, [l.transponder]) for l in
		(o("x", -300), o("x", 192))]))
	approved = work / "curated" / "satellites" / "positions-allowlist.json"
	approved.parent.mkdir(parents=True)
	approved.write_text(json.dumps({"about": "", "positions": [{"position": 45.0, "approved": "2026-12-01", "note": "test"}]}))
	folder = work / "open" / "positions"
	folder.mkdir()
	write_xlsx(tmp_path / "itu.xlsx", ITU_ROWS)
	if kind == "downloaded":
		shutil.copy(DATA / "celestrak-geo.json", folder)
		shutil.copy(tmp_path / "itu.xlsx", folder)
	else:
		reference = positions.derive_reference(str(tmp_path / "itu.xlsx"), str(DATA / "celestrak-geo.json"), {})
		(folder / "geo-objects.json").write_text(json.dumps(reference["celestrak"]))
		(folder / "itu-filings.json").write_text(json.dumps(reference["itu"]))
	report = run(work)
	assert "Position gate: on" in report
	assert sorted(s.position for s in satxml.read(str(work / "out" / "satellites.xml"))) == [-300, -50, 192, 450]