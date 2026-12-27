"""Performance budgets (docs/maintainers/performance.md): the check every receiver runs before it installs a list
(validate_satellites, validate_network) on a fixed basis stays within its time and memory budget, its deterministic
counts (bytecode instructions, tracemalloc peak) rise at most 20% against tests/data/perf-baseline.json, the limits of
the published list sizes match the clients, and the basis is fixed."""
import importlib.util
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "checks" / "perf_budget.py"


def module():
	spec = importlib.util.spec_from_file_location("perf_budget", SCRIPT)
	mod = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(mod)
	return mod


pb = module()


@pytest.fixture(scope="module")
def measured():
	return pb.measure()  # a fresh interpreter: no regular expressions compiled by other tests


def test_the_check_stays_within_its_budget(measured):
	assert sorted(measured["lists"]) == ["cables", "satellites", "terrestrial"]
	assert pb.budget_problems(measured, pb.load(pb.BUDGETS)) == []


def test_no_regression_against_the_baseline(measured):
	budgets = pb.load(pb.BUDGETS)
	problems, notes = pb.regression(measured, pb.load(pb.BASELINE), budgets["regression_limit"])
	assert not problems, "\n".join(problems) + "\nA deliberate change: python3 scripts/checks/perf_budget.py baseline --write " \
		"with every Python version of the baseline, in the same commit, with the reason"
	if measured["python"] not in pb.load(pb.BASELINE)["python"]:
		pytest.skip(notes[0])


def test_the_counts_are_deterministic(measured):
	again = pb.measure()
	for kind in measured["lists"]:
		for key in ("opcodes", "transponders", "bytes"):
			assert again["lists"][kind][key] == measured["lists"][kind][key], (kind, key)
		# the peak moves by a few hundred bytes with the hash seed (the sizes of sets and dicts): within 1%
		assert abs(again["lists"][kind]["tracemalloc_peak_kb"] - measured["lists"][kind]["tracemalloc_peak_kb"]) \
			<= measured["lists"][kind]["tracemalloc_peak_kb"] / 100, kind
		assert measured["lists"][kind]["opcodes"] > 100000  # the tracer counted (Python 3.12 needs it primed)


def test_regression_rule():
	base = {"python": {"3.12": {"satellites": {"opcodes": 1000, "tracemalloc_peak_kb": 100}}}}
	m = lambda op, kb, py="3.12": {"python": py, "lists": {"satellites": {"opcodes": op, "tracemalloc_peak_kb": kb}}}
	assert pb.regression(m(1190, 119), base, 0.2) == ([], [])
	problems, _ = pb.regression(m(1210, 100), base, 0.2)
	assert problems == ["satellites opcodes: 1000 -> 1210 (+21.0%) on Python 3.12, more than +20%"]
	problems, notes = pb.regression(m(700, 100), base, 0.2)
	assert not problems and "can be lowered" in notes[0]
	problems, notes = pb.regression(m(5000, 500, py="3.99"), base, 0.2)
	assert not problems and "no baseline for Python 3.99" in notes[0]


def test_budget_rule():
	budgets = {"cli": {"satellites": {"time_s": 1.0, "tracemalloc_peak_kb": 10}}}
	ok = {"lists": {"satellites": {"time_s": 0.5, "tracemalloc_peak_kb": 10}}}
	assert pb.budget_problems(ok, budgets) == []
	slow = {"lists": {"satellites": {"time_s": 1.5, "tracemalloc_peak_kb": 11}}}
	assert len(pb.budget_problems(slow, budgets)) == 2


def test_the_baseline_and_budgets_cover_every_list_and_ci_version():
	budgets, baseline = pb.load(pb.BUDGETS), pb.load(pb.BASELINE)
	assert set(budgets["cli"]) == set(pb.LISTS)
	assert 0 < budgets["regression_limit"] <= 0.2
	workflow = (ROOT / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8")
	versions = set(re.findall(r'python: "(3\.\d+)"', workflow))
	assert versions and versions <= set(baseline["python"]), "a Python version of tests.yml has no baseline"
	for counts in baseline["python"].values():
		assert set(counts) == set(pb.LISTS)
		for kind, v in counts.items():
			assert v["tracemalloc_peak_kb"] <= budgets["cli"][kind]["tracemalloc_peak_kb"]


def test_the_synthetic_basis_is_fixed_and_valid():
	import channel_lists_update as c
	for kind, (networks, transponders) in pb.SHAPE.items():
		data = pb.synthetic(kind)
		assert data == pb.synthetic(kind)
		info = c.validate_network(data, kind)
		assert (info["networks"], info["transponders"]) == (networks, transponders)
	assert pb.synthetic("cables", seed=1) != pb.synthetic("cables")
	assert c.validate_satellites(pb.basis()["satellites"])["transponders"] > 3000


def test_list_limits_match_the_clients():
	from dvbgen import published
	shell = (ROOT / "clients" / "shell" / "channel-lists-update.sh").read_text(encoding="utf-8")
	neutrino = (ROOT / "clients" / "neutrino" / "channel-lists-update-neutrino.sh").read_text(encoding="utf-8")
	import channel_lists_update as c
	enigma2 = int(re.search(r"^MAX_BYTES=(\d+)", shell, re.M).group(1))
	assert enigma2 == c.SAT_MAX_BYTES == c.NET_MAX_BYTES
	for rel, limit in published.LIST_LIMITS.items():
		if rel.startswith("formats/enigma2/"):
			assert limit == enigma2, rel
		else:
			assert limit == int(re.search(r"^MAX_BYTES=(\d+)", neutrino, re.M).group(1)), rel
	assert 0.5 < published.LIST_BUDGET < 1


def test_published_list_sizes(tmp_path):
	from dvbgen import published
	folder = tmp_path / "out"
	(folder / "formats" / "enigma2").mkdir(parents=True)
	limit = published.LIST_LIMITS["formats/enigma2/terrestrial.xml"]
	(folder / "formats" / "enigma2" / "satellites.xml").write_bytes(b"x" * 1000)
	(folder / "formats" / "enigma2" / "terrestrial.xml").write_bytes(b"x" * (int(limit * 0.95)))
	(folder / "formats" / "enigma2" / "cables.xml").write_bytes(b"x" * (limit + 1))
	found = published.check_list_sizes(str(folder))
	assert [(f.level, f.text.split(":")[0]) for f in found] == [("error", "formats/enigma2/cables.xml"),
		("warning", "formats/enigma2/terrestrial.xml")]
	assert "every receiver would refuse it" in found[0].text and "95.0%" in found[1].text


# --- the size of the results branch ----------------------------------------------------------------------------------

def test_every_format_of_the_register_has_a_basis():
	"""A new format is measured when it comes in (perf_budget.py results PATH --write), so its growth is seen later."""
	from dvbgen.formats import registry
	budget = pb.load(pb.BUDGETS)["results"]
	assert {f.folder for f in registry.FORMATS} <= set(budget["folders"])
	assert budget["limit"] > 1 and re.fullmatch(r"\d{4}-\d\d-\d\d", budget["measured"])
	assert all(v["files"] > 0 and v["bytes"] > 0 for v in budget["folders"].values())


def test_files_count_for_their_format_or_first_folder():
	assert pb.results_sizes([("README.md", 1), ("formats/README.md", 2), ("formats/vdr/dvb-t/nl.conf", 3), ("formats/vdr/vdr.tar.gz", 4),
		("metadata/a.json", 5)]) == {"formats/vdr": {"files": 2, "bytes": 7}, "metadata": {"files": 1, "bytes": 5}, "top level": {"files": 2, "bytes": 3}}


def test_growth_is_a_warning_and_never_a_failure(tmp_path, monkeypatch, capsys):
	budgets = tmp_path / "budgets.json"
	budgets.write_text('{"results": {"measured": "2026-12-22", "limit": 1.5, "folders": {"formats/vdr": {"files": 2, "bytes": 100}}}}')
	monkeypatch.setattr(pb, "BUDGETS", budgets)
	out = tmp_path / "out"
	(out / "formats" / "vdr").mkdir(parents=True)
	(out / "formats" / "new").mkdir()
	for i in range(3):
		(out / "formats" / "vdr" / f"{i}.conf").write_text("x" * 50)
	assert pb.main(["results", str(out)]) == 0
	assert "::warning" not in capsys.readouterr().out  # exactly at the threshold
	(out / "formats" / "vdr" / "3.conf").write_text("x")
	(out / "formats" / "new" / "a").write_text("x")
	assert pb.main(["results", str(out)]) == 0
	text = capsys.readouterr().out
	assert "::warning::results branch, formats/vdr: 4 files, more than 3" in text and "151 bytes, more than 150" in text
	assert "note: formats/new: 1 files, 1 bytes, no basis yet" in text
	assert pb.main(["results", str(out), "--write"]) == 0
	assert pb.load(budgets)["results"]["folders"]["formats/vdr"] == {"files": 4, "bytes": 151}
	assert "::warning" not in capsys.readouterr().out
