"""Kaffeine export (dvbgen/formats/kaffeine.py, scripts/results/export_format.py kaffeine,
docs/data/formats/kaffeine.md).

tests/data/kaffeine/expected/scanfile.dvb is written by hand from Kaffeine's parser (src/dvb/dvbtransponder.cpp,
src/dvb/dvbmanager.cpp), for the lists in tests/data/vdr/; README.md there is the README of the module.
"""
import subprocess
import sys
from pathlib import Path

import pytest

from dvbgen.formats import dvbv5, kaffeine, networkxml, registry, satxml
from dvbgen.model import CableTransponder, Network, Satellite, TerrestrialTransponder, Transponder

ROOT = Path(__file__).resolve().parents[2]
LISTS = ROOT / "tests" / "data" / "vdr"
EXPECTED = ROOT / "tests" / "data" / "kaffeine" / "expected"
SCRIPT = ROOT / "scripts" / "results" / "export_format.py"
HEADER = "File created on Friday, 18th of December 2026 12:00:00 [UTC]"


def body(satellites=(), cables=None, terrestrial=None):
	"""-> (the lines after the date, what was left out)."""
	files, left = kaffeine.export({"satellite": list(satellites), "cable": cables, "terrestrial": terrestrial}, HEADER)
	return files.get("scanfile.dvb", "").splitlines()[3:], left


def test_the_command_writes_the_golden_files(tmp_path):
	out = tmp_path / "kaffeine"
	r = subprocess.run([sys.executable, str(SCRIPT), "kaffeine", str(LISTS / "satellites.xml"), str(out), "--provenance",
		str(LISTS / "satellites-provenance.json"), "--cables", str(LISTS / "cables.xml"), "--terrestrial",
		str(LISTS / "terrestrial.xml")], capture_output=True, text=True)
	assert r.returncode == 0, r.stderr
	assert r.stdout == (f"{out}/scanfile.dvb with 3 satellite, 3 cable, 4 terrestrial sections; left out: 1 annex C, "
		"1 licence, 1 multistream, 3 scrambled\n")
	assert sorted(p.name for p in out.iterdir()) == ["README.md", "scanfile.dvb"]
	for p in EXPECTED.iterdir():
		assert (out / p.name).read_bytes() == p.read_bytes(), p.name


def test_the_sections_have_the_names_of_the_dvbv5_files():
	sats = satxml.read(str(LISTS / "satellites.xml"))
	lists = {d: networkxml.read(str(LISTS / f), d) for f, d in (("cables.xml", "cable"), ("terrestrial.xml", "terrestrial"))}
	lists["satellite"] = sats
	text = registry.export(registry.get("kaffeine"), lists, header=HEADER)[0]["scanfile.dvb"]
	other = registry.export(registry.get("dvbv5"), lists)[0]
	sections = [line[1:-1] for line in text.splitlines() if line.startswith("[") and line != "[date]"]
	assert sections and set(sections) <= set(other)


def test_a_region_is_named_after_its_stable_id():
	net = Network("GB-winterhill", "Winter Hill", "GBR", 5, [TerrestrialTransponder(474000000, 0, system=0)])
	net.region_id = "gb:ofcom:winterhill"
	assert body(terrestrial=[net])[0][0] == "[dvb-t/uk-ofcom-winterhill]"
	net.name = "Another name"
	assert body(terrestrial=[net])[0][0] == "[dvb-t/uk-ofcom-winterhill]"


def test_two_networks_never_share_a_section():
	nets = [Network(f"NL-{n}", n, "NLD", 9, [CableTransponder(300000, 6900000)]) for n in ("Same", "same")]
	assert [x for x in body(cables=nets)[0] if x[0] == "["] == ["[dvb-c/nl-Same]", "[dvb-c/nl-same-2]"]


def test_values_only_dvb_t2_has():
	def lines(**values):
		net = Network("NL-x", "X", "NLD", 5, [TerrestrialTransponder(474000000, **values)])
		out, left = body(terrestrial=[net])
		return out[1:], left
	# Kaffeine's DVB-T has no QAM256, 1k/16k/32k, 1/128, 19/128, 19/256: AUTO; and no 1.7 and 10 MHz: no line
	assert lines(bandwidth=0, constellation=4, transmission_mode=6, guard_interval=5, system=0)[0] == [
		"T 474000000 8MHz AUTO AUTO AUTO AUTO AUTO AUTO"]
	assert lines(bandwidth=5, system=0) == ([], {"bandwidth": 1})
	assert lines(bandwidth=6, system=-1)[0] == ["T2 474000000 10MHz AUTO AUTO AUTO AUTO AUTO AUTO 0"]
	assert lines(bandwidth=3, system=1, plp_id=7)[0] == ["T2 474000000 AUTO AUTO AUTO AUTO AUTO AUTO AUTO 7"]


def test_what_the_format_has_no_field_for_is_left_out_and_counted():
	def sat(**values):
		return body([Satellite(192, "19.2E X", 1, [Transponder(11000000, 0, 22000000, 3, **values)])])
	assert sat(system=1, modulation=2, is_id=0) == ([], {"multistream": 1})
	assert sat(system=1, modulation=2, is_id=5, pls_mode=1, pls_code=8) == ([], {"scrambled": 1})
	assert sat(system=0, modulation=2) == ([], {"modulation": 1})
	assert sat(system=1, modulation=2, t2mi_plp_id=0, t2mi_pid=4096)[0][1:] == ["S2 11000000 H 22000000 3/4 AUTO 8PSK"]


def test_the_date_is_the_day_of_the_run():
	"""Kaffeine deletes a local scanfile.dvb that is older than the one it was installed with."""
	assert kaffeine.day(HEADER) == "2026-12-18"
	assert kaffeine.day("File created on Monday, 1st of March 2027 00:10:00 [UTC]") == "2027-03-01"
	assert kaffeine.day(None) == kaffeine.NO_DATE
	files, _ = kaffeine.export({"satellite": [Satellite(192, "19.2E X", 1, [Transponder(11000000, 0, 22000000)])]})
	assert "no date of the run" in "\n".join(kaffeine.validate(files["scanfile.dvb"]))


def test_every_value_is_accepted_by_the_check():
	sats = [Satellite(192, "19.2E X", 1, [Transponder(11000000 + 1000 * f, p, 22000000, f, s, m) for f in dvbv5.FEC.values()
		for s in (0, 1) for m in (0, 1, 2, 4, 5) for p in range(4)])]
	cables = [Network("DE-x", "X", "DEU", 9, [CableTransponder(300000 + f, 6900000, m, f)
		for f in dvbv5.CABLE_FEC_NAMES for m in dvbv5.CABLE_MODULATION])]
	terrestrial = [Network("DE-x", "X", "DEU", 5, [TerrestrialTransponder(474000000 + f, b, c, f, f, g, t, h, 2, s)
		for b in range(7) for c in range(5) for f in range(8) for g in range(8) for t in range(7) for h in (0, 4)
		for s in (0, 1)])]
	files, _ = kaffeine.export({"satellite": sats, "cable": cables, "terrestrial": terrestrial}, HEADER)
	assert kaffeine.validate(files["scanfile.dvb"]) == []


@pytest.mark.parametrize("old,new,problem", [
	("[date]", "[datum]", "[date]"),
	("2026-12-18", "18-12-2026", "date"),
	("# made", "\n# made", "line 1"),
	("[dvb-c/nl-Ziggo]", "[dvb-c/nl Ziggo]", "not a section"),
	("[dvb-c/nl-Ziggo]", "[dvb-c/be-Telenet]", "twice"),
	("C 156000000 6900000 AUTO QAM256", "C 156000000 6900000 QAM256 AUTO", "'QAM256'"),
	("C 156000000", "C 156000", "frequency 156000"),
	("C 156000000 ", "S 156000000 ", "does not belong in dvb-c"),
	("5/6 AUTO AUTO", "5/6 AUTO", "fields"),
	("8k 1/32", "8K 1/32", "'8K'"),
	("QAM64 8k", "QAM256 8k", "'QAM256'"),
	("19.2E]\nS2", "19.2]\nS2", "position"),
	("[dvb-t/nl-Ziggo]\n", "[dvb-t/nl-Leeg]\n[dvb-t/nl-Ziggo]\n", "no transponder"),
])
def test_the_check_finds_what_is_wrong(old, new, problem):
	text = (EXPECTED / "scanfile.dvb").read_text()
	if old.startswith("5/6 AUTO"):
		text, old, new = text, "9/10 AUTO AUTO", "9/10 AUTO"
	assert kaffeine.validate(text) == []
	assert old in text
	assert problem in "\n".join(kaffeine.validate(text.replace(old, new, 1)))


def test_folder_and_archive(tmp_path):
	import shutil
	import tarfile
	folder = tmp_path / "kaffeine"
	shutil.copytree(EXPECTED, folder)
	first = Path(kaffeine.archive(str(folder))).read_bytes()
	assert Path(kaffeine.archive(str(folder))).read_bytes() == first
	with tarfile.open(folder / "kaffeine.tar.gz") as tar:
		assert tar.getnames() == ["kaffeine/README.md", "kaffeine/scanfile.dvb"]
	assert kaffeine.validate_folder(str(folder)) == (1, [])
	(folder / "stray.txt").write_text("x")
	assert kaffeine.validate_folder(str(folder)) == (1, ["stray.txt: not a file of the Kaffeine folder"])


def test_readme_and_docs():
	assert (EXPECTED / "README.md").read_text(encoding="utf-8") == kaffeine.README
	doc = (ROOT / "docs" / "data" / "formats" / "kaffeine.md").read_text(encoding="utf-8")
	assert "~/.local/share/kaffeine/scanfile.dvb" in doc and "~/.local/share/kaffeine/scanfile.dvb" in kaffeine.README
