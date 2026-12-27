"""One satellites.xml per source (dvbgen/per_source.py) and its place in scripts/results/compare.sh."""
import os
import subprocess
import sys
from pathlib import Path

from dvbgen.formats import enigma2, satxml
from dvbgen import per_source as persource
from dvbgen.combine import Config, combine
from dvbgen.model import Observation, Transponder
from dvbgen.sources import satxml_source

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_compare import run, workdir  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "tests" / "data"


def tp(freq, sr=27500000, **kw):
	return Transponder(freq, 0, sr, 3, 1, 2, **kw)


def test_only_known_sources_and_never_receivers():
	assert not persource.eligible("openpli") and persource.eligible("lyngsat") and persource.eligible("settings-openpli-community")
	assert not persource.eligible("anna/vusolo4k", {"anna/vusolo4k": "receivers"})
	assert not persource.eligible("unknown-source")


def test_file_of_a_source_has_its_own_lines_names_and_aligned_positions(tmp_path):
	found = [
		Observation("kingofsat", 192, "19.2E Astra", tp(11229000)),
		Observation("lyngsat", 191, "Astra 1KR (feed name)", tp(11229000)),  # 19.1E: aligned to 19.2E
		Observation("lyngsat", 191, "Astra 1KR (feed name)", tp(12999000)),  # only in the feed: not in the output
		Observation("lyngsat", 191, "Astra 1KR (feed name)", tp(12999000)),  # exact duplicate: once
		Observation("lyngsat", 191, "Astra 1KR (feed name)", tp(10700000, sr=0)),  # enigma2 would drop it
		Observation("anna/box", 192, "Astra", tp(11229000)),
	]
	config = Config(weights={"kingofsat": 1.5, "lyngsat": 1.5}, groups={"anna/box": "receivers"},
		kinds={"lyngsat": "observations", "anna/box": "lamedb"})
	result = combine(found, config)
	written = persource.write_all(result, str(tmp_path / "sources"), config.groups)
	assert sorted(w[0] for w in written) == ["kingofsat", "lyngsat"]
	assert not (tmp_path / "sources" / "anna").exists()
	sats = satxml.read(str(tmp_path / "sources" / "lyngsat.xml"))
	assert [(s.position, s.name) for s in sats] == [(192, "Astra 1KR (feed name)")]
	assert [t.frequency for t in sats[0].transponders] == [11229000, 12999000]
	assert dict((w[0], w[3]) for w in written)["lyngsat"] == 1  # the line with symbol rate 0


def test_every_file_passes_the_enigma2_check_and_names_its_licence(tmp_path):
	found = satxml_source.observations(str(DATA / "oe-alliance-satellites.xml"), "lyngsat") + \
		satxml_source.observations(str(DATA / "openpli-satellites.xml"), "kingofsat") + \
		[Observation("settings-openpli-community", 192, "Astra", tp(11229000))]
	result = combine(found, Config(weights={"lyngsat": 1.5}))
	persource.write_all(result, str(tmp_path))
	for name in ("lyngsat", "kingofsat", "settings-openpli-community"):
		data = (tmp_path / f"{name}.xml").read_bytes()
		reading = enigma2.read(data)
		assert reading.problems == [] and enigma2.compare(reading, satxml.parse(data.decode())) == [], name
	assert "CC BY-NC 4.0" in (tmp_path / "settings-openpli-community.xml").read_text().splitlines()[2]
	assert "the terms of kingofsat.net" in (tmp_path / "kingofsat.xml").read_text().splitlines()[2]
	# The copy keeps every satellite and transponder of the original (same writer, same layout).
	original = satxml.read(str(DATA / "oe-alliance-satellites.xml"))
	copy = satxml.read(str(tmp_path / "lyngsat.xml"))
	assert [(s.position, s.name, s.transponders) for s in copy] == [(s.position, s.name, s.transponders) for s in original if s.transponders]


def test_report_section_names_origin_and_licence():
	text = "\n".join(persource.markdown([("settings-openpli-community", 1, 2, 0), ("lyngsat", 3, 4, 0)]))
	assert "[sources/satellites/settings-openpli-community.xml](sources/satellites/settings-openpli-community.xml)" in text and "CC BY-NC 4.0" in text
	assert "the terms of lyngsat.com apply to its data" in text
	assert "CC0" not in text  # data derived from a website is not claimed as CC0


def test_compare_writes_files_per_source_but_not_per_receiver(tmp_path):
	work = workdir(tmp_path)
	report = run(work)
	out = work / "out" / "sources" / "satellites"
	assert sorted(os.listdir(out)) == ["README.md", "lyngsat.xml"]
	assert [p.name for p in (work / "out" / "sources").iterdir() if p.is_file()] == ["README.md"]  # no satellites.xml at the top
	assert "## One file per source" in report and "[sources/](sources/)" in report
	r = subprocess.run([sys.executable, str(ROOT / "scripts" / "checks" / "enigma2_parse.py"), str(out / "lyngsat.xml")],
		capture_output=True, text=True)
	assert r.returncode == 0, r.stdout
