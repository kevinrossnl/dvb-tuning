"""scripts/satellites/operators_update.py: the weekly proposals for curated/satellites/operators.json from the CelesTrak data (satellites-operators workflow)."""
import importlib.util
import json
import shutil
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "tests" / "data" / "operators-update"
TODAY = date(2026, 12, 14)


def script(name):
	spec = importlib.util.spec_from_file_location(name.replace("-", "_").replace(".py", ""), ROOT / "scripts" / name)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


ou = script("satellites/operators_update.py")


def load(name):
	return json.loads((DATA / name).read_text(encoding="utf-8"))


TV = ou.tv_positions([DATA / "tv"])


def run(state=None, ignore="operators-ignore.json", tv=TV):
	ops = load("operators.json")["operators"]
	objects = ou.read_objects(DATA / "celestrak-geo.json")
	return ops, ou.propose(ops, objects, state if state is not None else load("missing.json"), TODAY,
		load(ignore) if ignore else None, tv)


def sats(operators):
	return {s["name"]: s for op in operators for s in op["satellites"]}


def names_of(rows):
	return {r["name"] for r in rows}


def test_name_normalisation():
	assert ou.names("Astra 1KR") == ou.names("ASTRA 1KR") == {"ASTRA1KR"}
	assert ou.names("Intelsat 10-02") == ou.names("INTELSAT 10-02")
	assert ou.names("Eutelsat 7B") == ou.names("EUTELSAT 7B")
	assert ou.names("Telstar 12 Vantage") == ou.names("TELSTAR 12V")
	assert ou.names("Türksat 4A") == ou.names("TURKSAT 4A")
	assert ou.names("HELLAS-SAT 4 & SGS-1") == {"HELLASSAT4", "SGS1"}
	assert "YAHSAT1A" in ou.names("Al Yah 1 (Yahsat 1A)")
	assert "ASTRA1P" in ou.names("ASTRA 1P (SES-24)")


def test_aliases_count_as_names():
	"""A listed satellite is linked by its name and its aliases (the name itself has no second name in brackets)."""
	assert ou.sat_names({"name": "Al Yah 1", "aliases": ["Yahsat 1A"]}) == {"ALYAH1", "YAHSAT1A"}
	assert ou.sat_names({"name": "Galaxy 33", "aliases": ["G-33"]}) == {"GALAXY33", "G33"}
	assert ou.sat_names({"name": "Astra 1KR"}) == {"ASTRA1KR"}
	_, (operators, proposals, _) = run()
	assert sats(operators)["Al Yah 1"] == {"name": "Al Yah 1", "aliases": ["Yahsat 1A"], "position": 52.5}
	assert "Al Yah 1" not in names_of(proposals["out_of_service"]) and "YAHSAT 1A" not in names_of(proposals["new"])


def test_matched_within_tolerance_is_not_changed():
	original, (operators, proposals, _) = run()
	s = sats(operators)
	# Exact names, another spelling, an alias, a swing of 0.2 degree and a position across 180 degrees.
	for name, position in (("Astra 1KR", 19.2), ("Astra 1M", 19.2), ("Astra 1P", 19.2), ("Intelsat 10-02", -1.0),
			("Eutelsat 7B", 7.0), ("Al Yah 1", 52.5), ("SES-5", 180.0)):
		assert s[name]["position"] == position and "uncertain" not in s[name], name
	assert not names_of(proposals["moved"]) & {"Astra 1M", "SES-5"}
	assert sats(original)["Astra 1M"]["position"] == 19.2  # the input is not changed


def test_out_of_service_is_marked_uncertain_not_removed():
	_, (operators, proposals, state) = run()
	s = sats(operators)
	assert names_of(proposals["out_of_service"]) == {"Astra 1N", "Eutelsat 16A"}  # missing, drifting
	assert s["Astra 1N"]["uncertain"] is True and s["Eutelsat 16A"]["uncertain"] is True
	# With the reason: missing from the active objects, or an object of its name that is not in place.
	assert s["Astra 1N"]["uncertain_reason"] == ("possibly out of service: missing from CelesTrak's active objects "
		"(2026-12-14)")
	assert s["Eutelsat 16A"]["uncertain_reason"] == ("possibly out of service: not in place at CelesTrak, drifting or "
		"in an eccentric orbit (EUTELSAT 16A, elements 2026-12-13)")
	assert state["missing"]["SES|Astra 1N"] == TODAY.isoformat()


def test_removed_only_when_uncertain_and_missing_in_two_runs():
	_, (operators, proposals, state) = run()
	s = sats(operators)
	assert names_of(proposals["remove"]) == {"Astra 4A"}  # uncertain, missing since the run of a week ago
	assert "Astra 4A" not in s
	assert names_of(proposals["waiting"]) == {"Eutelsat 9B"}  # uncertain, missing for the first time
	assert s["Eutelsat 9B"]["uncertain"] is True
	assert proposals["waiting"][0]["remove_from"] == "2026-12-20"
	assert state["missing"]["Eutelsat|Eutelsat 9B"] == TODAY.isoformat()
	# A second run on the same day (by hand) does not count as the next weekly run.
	_, (_, again, _) = run(state={"missing": {"SES|Astra 4A": TODAY.isoformat()}})
	assert not again["remove"] and "Astra 4A" in names_of(again["waiting"])


def test_moved_gets_the_new_position_rounded():
	_, (operators, proposals, _) = run()
	assert [(r["name"], r["new_position"]) for r in proposals["moved"]] == [("Astra 2E", 28.5)]
	assert sats(operators)["Astra 2E"] == {"name": "Astra 2E", "position": 28.5}
	assert proposals["moved"][0]["object"]["epoch"] == "2026-12-13"


def test_inclined_orbit_is_information_only():
	"""An inclined orbit is no reason for uncertain: inclination and the date of the elements are recorded."""
	_, (operators, proposals, _) = run()
	assert names_of(proposals["inclined"]) == {"Astra 3B"}
	assert sats(operators)["Astra 3B"] == {"name": "Astra 3B", "position": 23.5, "inclination": 1.93,
		"inclination_date": "2026-12-13"}
	assert proposals["inclined"][0]["change"] == "set" and proposals["inclined"][0]["inclination"] == 1.93
	assert "Astra 1KR" not in names_of(proposals["inclined"])  # 0.9 degree: below the limit


def test_inclination_is_updated_only_for_a_real_change():
	obj = {"inclination": 1.93, "epoch": "2026-12-13"}
	sat = {"name": "Astra 3B", "position": 23.5, "inclination": 1.88, "inclination_date": "2026-11-01"}
	assert ou.inclination_change(sat, obj) is None and sat["inclination"] == 1.88  # 0.05 degree: a small swing
	assert ou.inclination_change(sat, dict(obj, inclination=2.01)) == {"change": "updated", "old_inclination": 1.88,
		"inclination": 2.01}
	assert sat == {"name": "Astra 3B", "position": 23.5, "inclination": 2.01, "inclination_date": "2026-12-13"}
	assert ou.inclination_change(sat, dict(obj, inclination=0.8))["change"] == "removed"
	assert sat == {"name": "Astra 3B", "position": 23.5}
	assert ou.inclination_change(sat, dict(obj, inclination=0.8)) is None


def test_tv_positions_from_satellites_xml_and_feeds(tmp_path):
	"""Real positions in tenths, band step undone (C one step, Ka two steps), with the sources; other files ignored."""
	assert TV == {192: {"results"}, 320: {"results"}, 606: {"results"}, 403: {"lyngsat"}}
	(tmp_path / "broken.json").write_text("{")
	(tmp_path / "notes.txt").write_text("19.2E")
	assert ou.tv_positions([tmp_path]) is None and ou.tv_positions([]) is None  # nothing readable: not available
	assert ou.tv_positions([tmp_path, DATA / "tv" / "lyngsat.json"]) == {403: {"lyngsat"}}


def test_tv_near_within_half_a_degree():
	assert ou.tv_near(TV, 31.5) == (32.0, ["results"])  # 32.1E C band in satellites.xml = 32.0E
	assert ou.tv_near(TV, 40.0) == (40.3, ["lyngsat"])  # 40.5E Ka band in the feed = 40.3E
	assert ou.tv_near(TV, 60.0) is None  # 0.6 degree away
	assert ou.tv_near({-1800: {"x"}}, 179.8) == (-180.0, ["x"])  # across 180 degrees
	assert ou.tv_near(None, 19.2) is None


def test_new_objects_are_added_as_uncertain():
	_, (operators, proposals, _) = run()
	assert [(r["operator"], r["name"], r["position"]) for r in proposals["new"]] == [("SES", "ASTRA 5B", 31.5),
		("SES", "SES-98", 40.0)]
	assert sats(operators)["ASTRA 5B"] == {"name": "ASTRA 5B", "position": 31.5, "uncertain": True,
		"uncertain_reason": "added from CelesTrak (2026-12-13); not yet compared with the operator's fleet page"}
	assert proposals["new"][0]["tv_position"] == 32.0 and proposals["new"][1]["tv_sources"] == ["lyngsat"]
	# Not new: an inclined orbit of more than 3 degrees (EUTELSAT 33F), no operator prefix (TDRS 3), an object a listed
	# satellite names (ASTRA 1P (SES-24)), an object in "objects" of the ignore file (ASTRA 1L).
	assert not names_of(proposals["new"]) & {"EUTELSAT 33F", "TDRS 3", "ASTRA 1P (SES-24)", "ASTRA 1L"}


def test_new_objects_without_tv_are_only_listed():
	"""Judged by the TV data worldwide, not by region: an object of an operator without TV known within 0.5 degree is
	not added to the file but listed; once TV is known there it is proposed by itself."""
	_, (operators, proposals, _) = run()
	assert [(r["name"], r["position"], r["tv_checked"]) for r in proposals["no_tv"]] == [("SES-99", 60.0, True)]
	assert "SES-99" not in sats(operators)
	later = {k: set(v) for k, v in TV.items()}
	later[601] = {"kingofsat"}
	_, (operators, proposals, _) = run(tv=later)
	assert "SES-99" in names_of(proposals["new"]) and not proposals["no_tv"]
	assert sats(operators)["SES-99"] == {"name": "SES-99", "position": 60.0, "uncertain": True,
		"uncertain_reason": "added from CelesTrak (2026-12-13); not yet compared with the operator's fleet page"}


def test_without_tv_data_no_object_is_added():
	_, (operators, proposals, _) = run(tv=None)
	assert not proposals["new"] and {"ASTRA 5B", "SES-98", "SES-99"} == names_of(proposals["no_tv"])
	assert not any(r["tv_checked"] for r in proposals["no_tv"])
	assert "ASTRA 5B" not in sats(operators)
	text = ou.body(proposals, tv_available=False)
	assert "could not be read in this run" in text and "No TV known at this position (3)" in text


def test_probably_renamed_becomes_an_alias():
	"""A satellite without an object in place and an unnamed object of the same operator within 0.3 degree of it are
	one proposal: the object name as an alias, no out of service and no new object for the pair."""
	ops = load("operators.json")["operators"]
	ops[0]["satellites"].append({"name": "Astra 3C", "position": 31.6})  # CelesTrak: ASTRA 5B at 31.5E
	ops[1]["satellites"].append({"name": "Eutelsat 40A", "position": 40.0, "uncertain": True})  # SES-98: other operator
	objects = ou.read_objects(DATA / "celestrak-geo.json")
	operators, proposals, state = ou.propose(ops, objects, load("missing.json"), TODAY, load("operators-ignore.json"), TV)
	assert [(r["name"], r["alias"]) for r in proposals["renamed"]] == [("Astra 3C", "ASTRA 5B")]
	assert sats(operators)["Astra 3C"] == {"name": "Astra 3C", "position": 31.6, "aliases": ["ASTRA 5B"]}
	assert "ASTRA 5B" not in names_of(proposals["new"]) and "ASTRA 5B" not in sats(operators)
	assert "Astra 3C" not in names_of(proposals["out_of_service"]) and "SES|Astra 3C" not in state["missing"]
	assert "SES-98" in names_of(proposals["new"]) and "Eutelsat 40A" in names_of(proposals["waiting"])
	assert ou.changed(proposals)
	text = ou.body(proposals)
	assert "## Probably renamed: add alias (1)" in text
	assert "| SES | Astra 3C | 31.6E | ASTRA 5B (NORAD" in text
	# The next run links the alias: nothing more for the pair.
	_, again, _ = ou.propose(operators, objects, state, TODAY, load("operators-ignore.json"), TV)
	assert not again["renamed"] and "Astra 3C" not in names_of(again["moved"] + again["out_of_service"])
	# Not for an ignored object.
	_, ignored, _ = ou.propose(ops, objects, {}, TODAY, {"objects": [{"name": "ASTRA 5B", "reason": "test"},
		{"name": "ASTRA 1L", "reason": "test"}]}, TV)
	assert not ignored["renamed"] and "Astra 3C" in names_of(ignored["out_of_service"])


def test_ignore_entries():
	entries = [{"name": "ASTRA 1L", "reason": "Ka-band broadband, no TV", "note": "2026-12-13: x"}, {"name": "SES-99", "reason": "test"}]
	assert ou.ignore_entries(entries) == [entries[0], {"name": "SES-99", "reason": "test", "note": ""}]
	assert ou.ignore_entries(None) == []
	_, (_, proposals, _) = run(tv={**TV, 600: {"x"}})
	assert "SES-99" in names_of(proposals["new"])
	ops = load("operators.json")["operators"]
	_, skipped, _ = ou.propose(ops, ou.read_objects(DATA / "celestrak-geo.json"), {}, TODAY,
		{"objects": [{"name": "SES-99", "reason": "test"}]}, {**TV, 600: {"x"}})
	assert "SES-99" not in names_of(skipped["new"])


def test_ignore_file():
	_, (operators, proposals, state) = run()
	assert names_of(proposals["kept"]) == {"Astra 1G"}
	assert "uncertain" in sats(operators)["Astra 1G"] and "SES|Astra 1G" not in state["missing"]
	_, (_, without, _) = run(ignore=None)
	# Without the exceptions: Astra 1G (missing) and ASTRA 5B at its position, Astra 1N (missing) and ASTRA 1L at its
	# position, are taken for renamed satellites.
	assert sorted((r["name"], r["alias"]) for r in without["renamed"]) == [("Astra 1G", "ASTRA 5B"),
		("Astra 1N", "ASTRA 1L")]
	assert not names_of(without["new"]) & {"ASTRA 1L", "ASTRA 5B"}


def test_no_changes_no_pull_request(tmp_path, capsys):
	"""Only satellites that are in place: nothing to propose, the file is not touched (the workflow opens no pull
	request and closes an open one)."""
	data = load("operators.json")
	keep = {"Astra 1KR", "Astra 1M", "Astra 1P", "SES-5", "Eutelsat 7B", "Intelsat 10-02", "Al Yah 1"}
	for op in data["operators"]:
		op["satellites"] = [s for s in op["satellites"] if s["name"] in keep]
	data["operators"][0]["object_prefixes"] = ["SES-"]  # no new ASTRA objects
	path = tmp_path / "operators.json"
	text = json.dumps(data, indent="\t", ensure_ascii=False) + "\n"
	path.write_text(text, encoding="utf-8")
	body = tmp_path / "body.md"
	assert ou.main(["--celestrak", str(DATA / "celestrak-geo.json"), "--operators", str(path), "--ignore",
		str(tmp_path / "none.json"), "--body", str(body), "--today", "2026-12-14"]) == 0
	assert capsys.readouterr().out.strip().endswith("unchanged")
	assert path.read_text(encoding="utf-8") == text
	ops, (_, proposals, _) = data["operators"], ou.propose(data["operators"],
		ou.read_objects(DATA / "celestrak-geo.json"), {}, TODAY)
	assert not ou.changed(proposals)


def test_main_writes_file_state_and_body(tmp_path, capsys):
	path = tmp_path / "operators.json"
	fixture = json.loads((DATA / "operators.json").read_text(encoding="utf-8"))
	fixture["operators"][0] = {"name": fixture["operators"][0]["name"], "country": "LU",
		**{k: v for k, v in fixture["operators"][0].items() if k != "name"}}
	path.write_text(json.dumps(fixture, indent="\t", ensure_ascii=False) + "\n", encoding="utf-8")
	fleet = {"summary": "4 fleet pages: 2 ok, 1 blocked, 1 warning, 0 FAIL; 1 changed since the known situation (fleet_access)",
		"operators": [
		{"name": "SES", "known": "ok", "access": "ok", "status": "ok", "fallback": None, "change": False,
			"line": "ok      SES: https://ses.example/fleet (HTTP 200; positions checked 2026-12-01)",
			"names": {"page_has_names": True, "missing_on_page": ["Astra 1N"], "not_listed": ["ASTRA 1L"]}},
		{"name": "Eutelsat", "known": "ok", "access": "cloudflare", "status": "blocked", "fallback": None, "change": True,
			"line": "blocked Eutelsat: https://eutelsat.example/fleet (blocked (Cloudflare) — checked by the maintainers by "
			"hand; HTTP 403; known: ok, now: cloudflare; positions checked never)"},
		{"name": "Intelsat", "known": "legacy-tls", "access": "legacy-tls", "status": "WARNING",
			"fallback": "fetched with legacy TLS", "change": False, "line": "WARNING Intelsat: ...",
			"names": {"page_has_names": False, "missing_on_page": [], "not_listed": []}},
		{"name": "Yahsat", "known": "cloudflare", "access": "cloudflare", "status": "blocked", "fallback": None,
			"change": False, "line": "blocked Yahsat: ..."}]}
	(tmp_path / "fleet.json").write_text(json.dumps(fleet), encoding="utf-8")
	index = tmp_path / "index.json"
	index.write_text(json.dumps({"celestrak": {"fetched": "2026-12-13T16:23:08+00:00", "file": "GROUP=geo"}}))
	assert ou.main(["--celestrak", str(DATA / "celestrak-geo.json"), "--index", str(index), "--operators", str(path),
		"--ignore", str(DATA / "operators-ignore.json"), "--state", str(DATA / "missing.json"), "--new-state",
		str(tmp_path / "state.json"), "--fleet", str(tmp_path / "fleet.json"), "--tv", str(DATA / "tv" / "results.xml"),
		"--tv", str(DATA / "tv" / "lyngsat.json"), "--fleets", str(tmp_path / "no-fleets"), "--body", str(tmp_path / "body.md"),
		"--today", "2026-12-14"]) == 0
	assert capsys.readouterr().out.strip().endswith("changed")
	data = json.loads(path.read_text(encoding="utf-8"))
	assert data["about"] == "Test fleets for tests/generator/test_operators_update.py."
	assert data["operators"][0]["checked"] == "2026-12-01" and data["operators"][1]["checked"] is None  # never set
	assert list(data["operators"][0])[:2] == ["name", "country"] and data["operators"][0]["country"] == "LU"  # kept, in place
	for op in data["operators"]:  # the schema of curated/satellites/operators.json (tests/generator/test_positions.py)
		assert set(op) <= {"name", "country", "fleet_url", "fleet_access", "checked", "checked_source", "object_prefixes",
			"satellites"}
		for sat in op["satellites"]:
			assert set(sat) <= {"name", "aliases", "position", "uncertain", "uncertain_reason", "inclination",
				"inclination_date"}
			assert sat.get("uncertain", True) is True and bool(sat.get("uncertain")) == bool(sat.get("uncertain_reason"))
	state = json.loads((tmp_path / "state.json").read_text())
	assert set(state["missing"]) == {"SES|Astra 1N", "SES|Astra 4A", "Eutelsat|Eutelsat 16A", "Eutelsat|Eutelsat 9B"}
	body = (tmp_path / "body.md").read_text()
	assert "downloaded 2026-12-13 16:23 UTC" in body and "never merged automatically" in body
	assert "CelesTrak is not always right" in body and "Intelsat 901" in body
	assert "| SES | Astra 2E | 28.2E | 28.5E | ASTRA 2E (NORAD 39285, elements 2026-12-13) | 0.05 |" in body
	assert "## New: added as uncertain (2)" in body and "| SES | ASTRA 5B | 31.5E | 32.0E (results) |" in body
	assert "<summary>No TV known at this position (1)</summary>" in body and "| SES | SES-99 | 60.0E |" in body
	assert "## Missing, already uncertain (1)" in body
	assert "| SES | Astra 3B | 23.5E | ASTRA 3B (NORAD 36581, elements 2026-12-13) | 1.93 | set |" in body
	assert "## Reason changed (1)" in body and "| Eutelsat | Eutelsat 9B | 9.0E | added from CelesTrak (2026-12-01)" in body
	# Fleet pages: only the difference from fleet_access is a finding; the rest folded away.
	assert "### Changed since the known situation (1)" in body
	assert "| Eutelsat | ok | cloudflare | blocked Eutelsat:" in body and "| Yahsat |" not in body
	assert "Intelsat: fetched with legacy TLS" in body
	assert "<summary>All fleet pages (4)</summary>" in body and "blocked Yahsat: ..." in body
	assert "| SES | Astra 1N | ASTRA 1L |" in body
	assert "| SES | Astra 1G | 31.5E | test: kept |" in body
	assert "| Intelsat | no satellite names on the page (filled in by scripts?) | - |" in body
	assert "FAIL" not in body.split("## Fleet pages")[1].split("<details>")[0]


def test_missing_celestrak_data_does_nothing(tmp_path, capsys):
	path = tmp_path / "operators.json"
	shutil.copy(DATA / "operators.json", path)
	assert ou.main(["--celestrak", str(tmp_path / "missing.json"), "--operators", str(path)]) == 2
	assert "not available" in capsys.readouterr().out
	assert path.read_text(encoding="utf-8") == (DATA / "operators.json").read_text(encoding="utf-8")


def test_operators_md_shows_the_proposals():
	_, (operators, _, _) = run()
	md = script("satellites/operators_md.py").render({"operators": operators})
	assert "| 31.5E | ASTRA 5B | SES | *uncertain*<br>added from CelesTrak (2026‑12‑13)<br>not yet compared" in md
	assert "| 28.5E | Astra 2E | SES |  |" in md
	assert "Astra 4A" not in md


def test_fleet_section_without_check_and_without_changes():
	assert "Not checked." in ou.fleet_section(None)
	rows = [{"name": "SES", "known": "ok", "access": "ok", "status": "ok", "fallback": None, "change": False,
		"line": "ok      SES: x"}]
	text = "\n".join(ou.fleet_section({"operators": rows}))
	assert "None: every page answers as known." in text and "Names on the fleet pages" not in text


def test_real_operators_file_and_ignore_file():
	"""Every entry of curated/satellites/operators-ignore.json has a name, a reason and a note starting with the date of the
	check; the real list loads."""
	ignore = json.loads((ROOT / "curated" / "satellites" / "operators-ignore.json").read_text(encoding="utf-8"))
	assert set(ignore) <= {"about", "keep", "objects"}
	for entry in ignore["keep"] + ignore["objects"]:
		assert set(entry) == {"name", "reason", "note"} and ou.names(entry["name"]), entry
		assert entry["reason"].strip() and entry["note"][:4].isdigit(), entry
	listed = {n for op in json.loads((ROOT / "curated" / "satellites" / "operators.json").read_text(encoding="utf-8"))["operators"]
		for s in op["satellites"] for n in ou.sat_names(s)}
	assert all(ou.names(e["name"]) & listed for e in ignore["keep"])  # keep only names that are in the list


# --- fleet lists of the maintainers for the blocked pages (inputs/fleets/) ---

BLOCKED = {"name": "Arabsat", "fleet_url": "https://arabsat.example/", "fleet_access": "cloudflare", "checked": None,
	"object_prefixes": ["ARABSAT", "BADR"], "satellites": [{"name": "Badr-4", "position": 34.5},
	{"name": "Badr-7", "position": 26.0}, {"name": "Arabsat 5A", "position": 30.5}]}
FLEET_LIST = {"format": "dvb-tuning-fleet-list", "version": 1, "operator": "Arabsat", "fetched": "2026-12-13",
	"satellites": [{"name": "Arabsat 5A", "position": 31.0}, {"name": "Arabsat 50"}, {"name": "Arabsat 7A"},
	{"name": "BADR-7", "position": 26.1}, {"name": "Badr 8", "position": 26.0}]}
OBJECTS = [{"name": "ARABSAT-7B (BADR-8)", "longitude": 26.02}]
FILINGS = [{"name": "ARABSAT 7A-30.5E", "longitude": 30.5}, {"name": "ARABSAT 5C-20E", "longitude": 20.0}]


def test_fleet_list_compared_like_a_fleet_page():
	"""Names both ways, a position difference above 0.3 degree, and a name of the fleet list proposed only with an
	active CelesTrak object or an ITU filing of that name ("Arabsat 50" is a text on the page, not a satellite)."""
	r = ou.compare_fleet_list(BLOCKED, dict(FLEET_LIST, file="inputs/fleets/arabsat.json"), OBJECTS, FILINGS, TODAY)
	assert r["missing"] == ["Badr-4"] and r["fetched"] == "2026-12-13" and r["outdated"] is False
	assert r["moved"] == [{"name": "Arabsat 5A", "listed": 30.5, "fleet": 31.0}]  # Badr-7: 0.1 degree, no difference
	assert [(x["name"], x["evidence"]) for x in r["proposed"]] == [("Arabsat 7A", "ITU filing ARABSAT 7A-30.5E"),
		("Badr 8", "CelesTrak ARABSAT-7B (BADR-8) at 26.0E")]
	assert r["unknown"] == [{"name": "Arabsat 50", "position": None}]
	old = ou.compare_fleet_list(BLOCKED, dict(FLEET_LIST, fetched="2026-11-01"), OBJECTS, FILINGS, TODAY)
	assert old["outdated"] is True  # 43 days
	assert ou.compare_fleet_list(BLOCKED, dict(FLEET_LIST, fetched="2026-11-14"), [], [], TODAY)["outdated"] is False
	# A fleet list from the reports at the SEC (quarterly): outdated only after 120 days.
	sec = dict(BLOCKED, fleet_access="sec")
	assert ou.compare_fleet_list(sec, dict(FLEET_LIST, fetched="2026-08-20"), [], [], TODAY)["outdated"] is False
	assert ou.compare_fleet_list(sec, dict(FLEET_LIST, fetched="2026-08-15"), [], [], TODAY)["outdated"] is True


def test_sec_fleet_lists_are_compared_and_their_status_shown():
	sec = dict(BLOCKED, name="EchoStar", fleet_access="sec")
	rows = ou.compare_fleet_lists([sec], {"EchoStar": dict(FLEET_LIST, operator="EchoStar",
		file="inputs/fleets/echostar.json")}, OBJECTS, FILINGS, TODAY)
	assert [r["file"] for r in rows] == ["inputs/fleets/echostar.json"]
	assert "120 days for a report at the SEC" in "\n".join(ou.fleet_list_section(rows))
	status = {"operators": [{"operator": "EchoStar", "status": "warning", "detail": "SEC refused the User-Agent; set "
		"SEC_USER_AGENT with a contact e-mail (HTTP 403 from data.sec.gov); nothing overwritten"}]}
	text = "\n".join(ou.sec_section(status))
	assert "### Fleet lists from the reports at the SEC" in text
	assert "- EchoStar: **WARNING**: SEC refused the User-Agent; set SEC_USER_AGENT" in text
	assert ou.sec_section(None) == [] and ou.sec_section({"operators": []}) == []


def test_fleet_lists_only_for_blocked_pages(tmp_path):
	folder = tmp_path / "fleets"
	folder.mkdir()
	(folder / "arabsat.json").write_text(json.dumps(FLEET_LIST), encoding="utf-8")
	(folder / "other.json").write_text(json.dumps({"format": "dvb-tuning-satellite-feed", "operator": "SES", "satellites": []}))
	(folder / "broken.json").write_text("{")
	fleets = ou.read_fleet_lists(folder)
	assert set(fleets) == {"Arabsat"} and fleets["Arabsat"]["file"] == "inputs/fleets/arabsat.json"
	ses = {"name": "SES", "fleet_access": "ok", "satellites": [{"name": "Astra 1KR", "position": 19.2}]}
	amos = {"name": "Spacecom (Amos)", "fleet_access": "cloudflare", "satellites": []}
	measat = {"name": "Measat", "fleet_access": "robots", "satellites": []}  # robots.txt: read by hand too
	rows = ou.compare_fleet_lists([ses, BLOCKED, amos, measat], fleets, OBJECTS, FILINGS, TODAY)
	assert [(r["operator"], r["file"]) for r in rows] == [("Arabsat", "inputs/fleets/arabsat.json"),
		("Spacecom (Amos)", None), ("Measat", None)]
	text = "\n".join(ou.fleet_list_section(rows))
	assert "| Arabsat | `inputs/fleets/arabsat.json`, fetched 2026-12-13 | Badr-4 | Arabsat 7A (ITU filing" in text
	assert "Arabsat 5A: listed 30.5E, fleet list 31.0E" in text
	assert "| Spacecom (Amos) | none in `inputs/fleets/`: compare by hand |" in text
	assert "<summary>Names on the fleet page without a known object (1)</summary>" in text
	assert "| Arabsat | Arabsat 50 | `inputs/fleets/arabsat.json`, fetched 2026-12-13 |" in text
	rows = ou.compare_fleet_lists([BLOCKED], {"Arabsat": dict(FLEET_LIST, fetched="2026-10-01",
		file="inputs/fleets/arabsat.json")}, OBJECTS, FILINGS, TODAY)
	assert "fetched 2026-10-01 (**outdated**)" in "\n".join(ou.fleet_list_section(rows))
	assert ou.fleet_list_section([]) == []


def test_real_fleet_lists_are_read():
	"""The fleet lists in the repository load, and each belongs to an operator whose page is blocked."""
	data = json.loads((ROOT / "curated" / "satellites" / "operators.json").read_text(encoding="utf-8"))
	fleets = ou.read_fleet_lists(ROOT / "inputs" / "fleets")
	access = {op["name"]: op.get("fleet_access") for op in data["operators"]}
	assert fleets and all(access.get(name) in ou.BLOCKED_ACCESS for name in fleets)
	rows = ou.compare_fleet_lists(data["operators"], fleets, [], [], TODAY)
	assert {r["operator"] for r in rows} == set(fleets)
	# The lists change with every fetch, so only what holds for any version: a name without a known object is one of
	# the names on the list (the fixed cases are in test_fleet_lists_only_for_blocked_pages).
	for r in rows:
		assert {x["name"] for x in r["unknown"]} <= {s["name"] for s in fleets[r["operator"]]["satellites"]}


def test_main_reports_the_fleet_lists(tmp_path, capsys):
	data = load("operators.json")
	data["operators"][1]["fleet_access"] = "cloudflare"
	name = data["operators"][1]["name"]
	path = tmp_path / "operators.json"
	path.write_text(json.dumps(data, indent="\t"), encoding="utf-8")
	folder = tmp_path / "fleets"
	folder.mkdir()
	(folder / "x.json").write_text(json.dumps({"format": "dvb-tuning-fleet-list", "version": 1, "operator": name,
		"fetched": "2026-12-01", "satellites": [{"name": "Eutelsat 7B", "position": 7.0}, {"name": "Eutelsat 25th"}]}))
	assert ou.main(["--celestrak", str(DATA / "celestrak-geo.json"), "--operators", str(path), "--fleets", str(folder),
		"--itu", str(tmp_path / "no-itu.xlsx"), "--body", str(tmp_path / "body.md"), "--today", "2026-12-14"]) == 0
	assert f"fleet list {name}: inputs/fleets/x.json (2026-12-01)" in capsys.readouterr().out
	body = (tmp_path / "body.md").read_text()
	assert "### Fleet lists of the blocked pages" in body and "| Eutelsat 25th |" not in body.split("<details>")[0]
	assert f"| {name} | Eutelsat 25th | `inputs/fleets/x.json`, fetched 2026-12-01 |" in body


# --- uncertain_reason ---

def test_new_object_in_an_inclined_orbit_gets_no_inclined_reason():
	obj = {"name": "NSS-9", "epoch": "2026-12-13", "inclination": 1.72}
	assert ou.new_reason(obj) == "added from CelesTrak (2026-12-13); not yet compared with the operator's fleet page"
	assert ou.new_reason(dict(obj, inclination=0.94)) == ou.new_reason(obj)


def test_reason_that_still_holds_is_not_overwritten():
	"""An uncertain satellite keeps its reason while it still describes what CelesTrak shows, also with another
	date, a reason written by hand, or any reason of a satellite in place."""
	ops = load("operators.json")["operators"]
	extra = [{"name": "Astra 3B", "position": 23.5, "uncertain": True, "inclination": 1.9, "inclination_date": "2026-11-01",
			"uncertain_reason": "CelesTrak measures 23.4E (CelesTrak 2026-11-01)"},
		{"name": "Astra 1M", "position": 19.2, "uncertain": True,
			"uncertain_reason": "added from CelesTrak (2026-12-01); not yet compared with the operator's fleet page"}]
	ops[0]["satellites"] = [s for s in ops[0]["satellites"] if s["name"] not in ("Astra 3B", "Astra 1M")] + extra
	ops[1]["satellites"][-1]["uncertain_reason"] = "out of service according to the fleet page (2026-12-01)"  # 9B
	operators, proposals, _ = ou.propose(ops, ou.read_objects(DATA / "celestrak-geo.json"), load("missing.json"), TODAY,
		load("operators-ignore.json"), TV)
	s = sats(operators)
	assert s["Astra 3B"]["uncertain_reason"] == extra[0]["uncertain_reason"]
	assert s["Astra 1M"]["uncertain_reason"] == extra[1]["uncertain_reason"]
	assert s["Eutelsat 9B"]["uncertain_reason"] == "out of service according to the fleet page (2026-12-01)"
	assert s["Astra 1G"]["uncertain_reason"] == ("not among CelesTrak's active objects, still in service according to "
		"other sources")  # kept (keep of the ignore file): untouched
	assert not proposals["reason"] and not proposals["inclined"]


def test_reason_that_no_longer_holds_is_a_proposal():
	"""A reason that does not describe the situation any more (or a missing one) is replaced, as a proposal of its own
	with the old reason; without other proposals that alone makes a pull request."""
	_, (operators, proposals, _) = run()
	s = sats(operators)
	# Eutelsat 9B was new from CelesTrak, now it is missing from the active objects.
	assert [(r["name"], r["old_reason"]) for r in proposals["reason"]] == [("Eutelsat 9B",
		"added from CelesTrak (2026-12-01); not yet compared with the operator's fleet page")]
	assert s["Eutelsat 9B"]["uncertain_reason"] == ("possibly out of service: missing from CelesTrak's active objects "
		"(2026-12-14)")
	# Already uncertain without a reason (also in an inclined orbit), or with one written by hand.
	ops = [{"name": "SES", "object_prefixes": ["SES-"], "satellites": [
		{"name": "Astra 3B", "position": 23.5, "uncertain": True},
		{"name": "Astra 2E", "position": 28.5, "uncertain": True, "uncertain_reason": "moved, 28.2E on the fleet page"},
		{"name": "Astra 1M", "position": 19.2, "uncertain": True}]}]
	operators, proposals, _ = ou.propose(ops, ou.read_objects(DATA / "celestrak-geo.json"), {}, TODAY, None, TV)
	s = sats(operators)
	assert s["Astra 3B"]["uncertain_reason"] == "position not confirmed by the fleet page or a second source"
	assert s["Astra 3B"]["inclination"] == 1.93
	assert s["Astra 2E"]["uncertain_reason"] == "moved, 28.2E on the fleet page"  # in place: kept
	assert s["Astra 1M"]["uncertain_reason"] == "position not confirmed by the fleet page or a second source"
	assert [(r["name"], r["old_reason"]) for r in proposals["reason"]] == [("Astra 3B", None), ("Astra 1M", None)]
	assert ou.changed(proposals) and names_of(proposals["inclined"]) == {"Astra 3B"}
	text = ou.body(proposals)
	assert "## Reason changed (2)" in text
	assert "| SES | Astra 3B | 23.5E | - | position not confirmed by the fleet page or a second source |" in text
	assert "## Inclined orbit (information only) (1)" in text and "| 1.93 | set |" in text
	# The next run keeps the new reasons: nothing more to propose.
	_, again, _ = ou.propose(operators, ou.read_objects(DATA / "celestrak-geo.json"), {}, TODAY, None, TV)
	assert not again["reason"] and not ou.changed(again)


def test_probably_renamed_sets_no_reason():
	ops = load("operators.json")["operators"]
	ops[0]["satellites"].append({"name": "Astra 3C", "position": 31.6})
	operators, proposals, _ = ou.propose(ops, ou.read_objects(DATA / "celestrak-geo.json"), {}, TODAY,
		load("operators-ignore.json"), TV)
	assert "Astra 3C" in names_of(proposals["renamed"])
	assert "uncertain_reason" not in sats(operators)["Astra 3C"] and "Astra 3C" not in names_of(proposals["reason"])


def test_real_operators_file_needs_no_reason_proposals():
	"""Every uncertain satellite in curated/satellites/operators.json has a reason, and an inclined orbit is none."""
	data = json.loads((ROOT / "curated" / "satellites" / "operators.json").read_text(encoding="utf-8"))
	for op in data["operators"]:
		for sat in op["satellites"]:
			reason = sat.get("uncertain_reason", "")
			assert "inclined orbit" not in reason, sat["name"]
			assert not sat.get("uncertain") or reason, sat["name"]


# --- the fleet pages count: confirmed, or a more precise reason --------------------------------------------------

FLEET_DAY = "2026-12-14"


def fleet_ops():
	ops = load("operators.json")["operators"]
	added = "added from CelesTrak (2026-12-01); not yet compared with the operator's fleet page"
	ops[0]["satellites"] = [
		{"name": "Astra 1M", "position": 19.2, "uncertain": True, "uncertain_reason": added},
		{"name": "Astra 1KR", "position": 19.2, "uncertain": True, "uncertain_reason": added},
		{"name": "Astra 2E", "position": 28.2, "uncertain": True, "uncertain_reason": added},
		{"name": "Astra 3B", "position": 23.5, "uncertain": True, "uncertain_reason": added},  # inclined orbit (1.93°)
		{"name": "SES-5", "position": 180.0, "uncertain": True, "uncertain_reason": added},
		{"name": "Astra 1P", "aliases": ["SES-24"], "position": 19.2}]
	ops[3]["satellites"][0].update(uncertain=True, uncertain_reason="position not confirmed by the fleet page or a second source")
	return ops


def fleet_json():
	return {"date": FLEET_DAY, "operators": [
		{"name": "SES", "text": "<h2>Our fleet</h2><p>ASTRA 1M</p><p>Astra 2E - 28.2&deg;E</p><p>Astra 3B</p>"
			"<p>SES-5 at 178.0&deg;E</p><p>SES-24</p>", "names": {"page_has_names": True, "missing_on_page": [], "not_listed": []},
			"line": "ok      SES"},
		{"name": "Eutelsat", "text": "<div id='app'>Loading</div>", "names": {"page_has_names": False},
			"line": "ok      Eutelsat"},
		{"name": "Yahsat", "text": None, "line": "WARNING Yahsat"}]}


FLEET_LISTS = {"Yahsat": {"format": "dvb-tuning-fleet-list", "version": 1, "operator": "Yahsat", "fetched": "2026-12-10",
	"satellites": [{"name": "Yahsat 1A", "position": 52.5}], "file": "inputs/fleets/yahsat.json"}}


def fleet_run(ops=None):
	ops = ops or fleet_ops()
	evidence = ou.fleet_evidence(ops, fleet_json(), FLEET_LISTS, TODAY)
	return ou.propose(ops, ou.read_objects(DATA / "celestrak-geo.json"), load("missing.json"), TODAY,
		load("operators-ignore.json"), TV, evidence), evidence


def test_page_finds_names_aliases_and_a_position_right_after_a_name():
	page = ou.Page("<li>ASTRA 1KR &ndash; 19.2&deg;E</li><li>Astra-1M</li><li>Hot Bird 13G 13.0 East</li>"
		"<li>Badr-8: 26.0 W</li><li>Astra 1N, Astra 1P 19.2E</li><li>SES 2025</li>")
	assert page.find({"name": "Astra 1KR"}) == (True, 19.2)
	assert page.find({"name": "Astra 1M"}) == (True, None)
	assert page.find({"name": "Badr 8"}) == (True, -26.0)
	assert page.find({"name": "Astra 1N"}) == (True, None)  # the position after Astra 1P is not taken
	assert page.find({"name": "Astra 1L"}) == (False, None)
	assert page.find({"name": "Yahsat 1B", "aliases": ["Astra 1P"]}) == (True, 19.2)
	assert page.find({"name": "SES-2025"}) == (True, None) and page.find({"name": "SES-20"}) == (False, None)


def test_fleet_page_and_celestrak_confirm_an_uncertain_satellite():
	"""On the page and the object in place within 0.3 degree, whatever its inclination: uncertain and its reason removed,
	in the section "Confirmed" with the source and the date; checked is never set."""
	(operators, proposals, _), _ = fleet_run()
	s = sats(operators)
	assert s["Astra 1M"] == {"name": "Astra 1M", "position": 19.2}
	assert s["Astra 3B"] == {"name": "Astra 3B", "position": 23.5, "inclination": 1.93, "inclination_date": "2026-12-13"}
	assert s["Al Yah 1"] == {"name": "Al Yah 1", "aliases": ["Yahsat 1A"], "position": 52.5}  # by the fleet list
	assert [(r["name"], r["kind"], r["source"], r["date"]) for r in proposals["confirmed"]] == [
		("Astra 1M", "page", "https://ses.example/fleet", FLEET_DAY),
		("Astra 3B", "page", "https://ses.example/fleet", FLEET_DAY),
		("Al Yah 1", "list", "inputs/fleets/yahsat.json", "2026-12-10")]
	assert all("checked" not in op or op["checked"] == o["checked"] for op, o in zip(operators, fleet_ops()))
	assert ou.changed(proposals)
	text = ou.body(proposals)
	assert "## Confirmed (3)" in text
	assert "| SES | Astra 1M | 19.2E | https://ses.example/fleet (2026-12-14) |" in text
	assert "| Yahsat | Al Yah 1 | 52.5E | fleet list `inputs/fleets/yahsat.json`, fetched 2026-12-10 |" in text


def test_fleet_page_makes_the_reason_more_precise():
	(operators, proposals, _), _ = fleet_run()
	s = sats(operators)
	assert s["Astra 1KR"]["uncertain_reason"] == "added from CelesTrak (2026-12-01); not on the operator's fleet page (2026-12-14)"
	# Moved by CelesTrak (28.2E -> 28.5E): on the page, but not confirmed in the run that moves it.
	assert s["Astra 2E"]["position"] == 28.5 and s["Astra 2E"]["uncertain_reason"] == ("added from CelesTrak "
		"(2026-12-01); on the fleet page (2026-12-14); CelesTrak measures 28.5E, listed at 28.2E (CelesTrak 2026-12-13)")
	assert s["SES-5"]["uncertain_reason"] == ("added from CelesTrak (2026-12-01); on the fleet page at 178.0E, listed at "
		"180.0E (2026-12-14)")
	assert s["Eutelsat 9B"]["uncertain_reason"] == ("added from CelesTrak (2026-12-01); fleet page shows no satellite names "
		"(2026-12-14); possibly out of service: missing from CelesTrak's active objects (2026-12-14)")
	assert "uncertain" not in s["Astra 1P"]  # not uncertain: nothing to confirm or explain
	assert not any(r["name"] == "Astra 1KR" for r in proposals["remove"] + proposals["out_of_service"])  # not on the page alone
	assert {r["name"] for r in proposals["reason"]} == {"Astra 1KR", "Astra 2E", "SES-5", "Eutelsat 9B"}


def test_fleet_reasons_are_not_rewritten_every_week():
	"""The next run (another date of the page, same situation) proposes nothing more."""
	(operators, proposals, _), _ = fleet_run()
	ops = json.loads(json.dumps(operators))
	evidence = ou.fleet_evidence(ops, dict(fleet_json(), date="2026-12-21"), FLEET_LISTS, TODAY)
	_, again, _ = ou.propose(ops, ou.read_objects(DATA / "celestrak-geo.json"), load("missing.json"), TODAY,
		load("operators-ignore.json"), TV, evidence)
	# Only Astra 2E, moved last time and now in place at the new position and on the page, is confirmed now.
	assert not again["reason"] and [r["name"] for r in again["confirmed"]] == ["Astra 2E"]
	assert ou.same_kind("on the fleet page at 178.0E, listed at 180.0E (2026-12-14)",
		"on the fleet page at 178.1E, listed at 180.0E (2026-12-21)")
	assert not ou.same_kind("not on the operator's fleet page (2026-12-14)", "on the fleet page (2026-12-14)")


def test_new_object_gets_what_the_fleet_page_says():
	evidence = {"SES": {"kind": "page", "source": "x", "date": FLEET_DAY, "has_names": True, "page": ou.Page("SES-98")}}
	part = ou.fleet_part(evidence["SES"], {"name": "SES-98", "position": 1.0})[0]
	assert ou.new_reason({"epoch": "2026-12-13", "inclination": 0.1}, part) == (
		"added from CelesTrak (2026-12-13); on the fleet page (2026-12-14)")
	assert ou.fleet_part(dict(evidence["SES"], kind="list", names={}), {"name": "SES-99", "position": 1.0})[0] == (
		"not on the operator's fleet page (fleet list, 2026-12-14)")


def test_without_fleet_evidence_nothing_changes():
	"""No page text and no fleet list: the reasons stay as before (the script cannot judge them)."""
	ops = fleet_ops()
	assert ou.fleet_evidence(ops, {"operators": [{"name": "SES", "text": None}]}, {}, TODAY) == {}
	operators, proposals, _ = ou.propose(ops, ou.read_objects(DATA / "celestrak-geo.json"), load("missing.json"), TODAY,
		load("operators-ignore.json"), TV, {})
	assert not proposals["confirmed"] and sats(operators)["Astra 1M"]["uncertain_reason"].startswith("added from")


def test_kept_satellite_keeps_the_reason_of_the_maintainers():
	"""A satellite in "keep" of curated/satellites/operators-ignore.json (missing at CelesTrak, in service according to other
	sources): its reason is set by hand and stays, whatever the fleet page shows."""
	ops = fleet_ops()
	hand = "not among CelesTrak's active objects, still in service according to other sources"
	next(s for o in ops for s in o["satellites"] if s["name"] == "Eutelsat 9B").update(uncertain=True, uncertain_reason=hand)
	ignore = load("operators-ignore.json")
	ignore["keep"] = list(ignore.get("keep") or []) + [{"name": "Eutelsat 9B", "reason": "in service"}]
	evidence = ou.fleet_evidence(ops, fleet_json(), FLEET_LISTS, TODAY)
	operators, proposals, _ = ou.propose(ops, ou.read_objects(DATA / "celestrak-geo.json"), load("missing.json"), TODAY,
		ignore, TV, evidence)
	assert sats(operators)["Eutelsat 9B"]["uncertain_reason"] == hand
	assert "Eutelsat 9B" in [r["name"] for r in proposals["kept"]]
	assert "Eutelsat 9B" not in [r["name"] for r in proposals["reason"] + proposals["confirmed"]]


def test_fleet_section_says_when_the_headless_browser_found_no_names():
	lines = ou.fleet_section({"operators": [
		{"name": "SES", "access": "script", "names": {"page_has_names": False}, "line": "ok      SES"},
		{"name": "Other", "access": "ok", "names": {"page_has_names": False}, "line": "ok      Other"}], "summary": "2"})
	text = "\n".join(lines)
	assert "| SES | no satellite names, also not in the headless browser" in text
	assert "| Other | no satellite names on the page (filled in by scripts?) | - |" in text


def test_main_uses_the_fleet_page_text(tmp_path, capsys):
	ops_path = tmp_path / "operators.json"
	ops_path.write_text(json.dumps(dict(load("operators.json"), operators=fleet_ops())))
	fleet = tmp_path / "fleet.json"
	fleet.write_text(json.dumps(fleet_json()))
	fleets = tmp_path / "fleets"
	fleets.mkdir()
	body_path = tmp_path / "body.md"
	assert ou.main(["--celestrak", str(DATA / "celestrak-geo.json"), "--operators", str(ops_path), "--ignore",
		str(DATA / "operators-ignore.json"), "--tv", str(DATA / "tv"), "--fleet", str(fleet), "--fleets", str(fleets),
		"--body", str(body_path), "--today", TODAY.isoformat()]) == 0
	assert "confirmed: 2" in capsys.readouterr().out
	assert "## Confirmed (2)" in body_path.read_text()
	assert "uncertain" not in sats(json.loads(ops_path.read_text())["operators"])["Astra 1M"]
