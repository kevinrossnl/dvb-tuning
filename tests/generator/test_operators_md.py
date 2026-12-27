"""curated/satellites/operators.md is the readable version of curated/satellites/operators.json and must be regenerated with it."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "satellites" / "operators_md.py"


def test_operators_md_is_up_to_date():
	r = subprocess.run([sys.executable, str(SCRIPT), "--check"], capture_output=True, text=True)
	assert r.returncode == 0, r.stderr


def test_operators_md_lists_every_satellite():
	import json
	data = json.loads((ROOT / "curated" / "satellites" / "operators.json").read_text(encoding="utf-8"))
	md = (ROOT / "curated" / "satellites" / "operators.md").read_text(encoding="utf-8")
	for op in data["operators"]:
		assert f"## {op['name']}" in md
		for sat in op["satellites"]:
			assert f"| {sat['name']} |" in md


def test_positions_are_written_east_and_west():
	import importlib.util
	spec = importlib.util.spec_from_file_location("operators_md", SCRIPT)
	m = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(m)
	assert m.position(19.2) == "19.2E" and m.position(-30) == "30.0W" and m.position(0) == "0.0E"
	assert m.anchor("Intelsat (part of SES since 2025)") == "intelsat-part-of-ses-since-2025"


def test_aliases_are_shown():
	import importlib.util
	spec = importlib.util.spec_from_file_location("operators_md", SCRIPT)
	m = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(m)
	md = m.render({"operators": [{"name": "Yahsat", "fleet_url": "https://yahsat.example/", "checked": None,
		"object_prefixes": ["AL YAH", "YAHSAT"], "satellites": [
			{"name": "Al Yah 1", "aliases": ["Yahsat 1A"], "position": 52.5},
			{"name": "Al Yah 3", "position": -20.0, "uncertain": True}]}]})
	assert "| 52.5E | Al Yah 1 | Yahsat |  |  | Yahsat 1A |" in md
	assert "| 20.0W | Al Yah 3 | Yahsat | *uncertain* |  |  |" in md  # no reason (only in an older file): the word alone
	assert "| 52.5E | Al Yah 1 |  |  | Yahsat 1A |" in md
	real = (ROOT / "curated" / "satellites" / "operators.md").read_text(encoding="utf-8")
	# Independent of the satellites in the file (the weekly workflow runs this test on its proposals too).
	import json
	data = json.loads((ROOT / "curated" / "satellites" / "operators.json").read_text(encoding="utf-8"))
	with_aliases = [(o, s) for o in data["operators"] for s in o["satellites"] if s.get("aliases")]
	assert with_aliases
	for op, sat in with_aliases:
		assert f"| {sat['name']} | {op['name']} | {m.status(sat)} | {m.orbit(sat)} | {m.aliases(sat)} |" in real


def test_uncertain_reason_is_shown():
	"""The reason of an uncertain position follows "*uncertain*" in the column Position status, in the table of all
	satellites and in the table of the operator; a | in it is escaped."""
	import importlib.util
	import json
	spec = importlib.util.spec_from_file_location("operators_md", SCRIPT)
	m = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(m)
	md = m.render({"operators": [{"name": "Yahsat", "fleet_url": "https://yahsat.example/", "checked": None,
		"object_prefixes": ["AL YAH"], "satellites": [
			{"name": "Al Yah 3", "position": -20.0, "uncertain": True,
				"uncertain_reason": "CelesTrak measures 20.4W | listed at 20.0W"}]}]})
	assert "| 20.0W | Al Yah 3 | Yahsat | *uncertain*<br>CelesTrak measures 20.4W \\| listed at 20.0W |  |  |" in md
	assert "| 20.0W | Al Yah 3 | *uncertain*<br>CelesTrak measures 20.4W \\| listed at 20.0W |  |  |" in md
	# Every part of the reason on a line of its own; no HTML from the data, only the <br> of the script.
	sat = {"name": "X", "position": 1.0, "uncertain": True, "uncertain_reason": ("added from CelesTrak (2026-12-13); "
		"not yet compared with the operator's fleet page; <b>bold</b> & <script>x</script>")}
	assert m.status(sat) == ("*uncertain*<br>added from CelesTrak (2026\u201112\u201113)<br>not yet compared with the "
		"operator's fleet page<br>&lt;b&gt;bold&lt;/b&gt; &amp; &lt;script&gt;x&lt;/script&gt;")
	assert m.status({"name": "X", "position": 1.0}) == ""
	real = (ROOT / "curated" / "satellites" / "operators.md").read_text(encoding="utf-8")
	data = json.loads((ROOT / "curated" / "satellites" / "operators.json").read_text(encoding="utf-8"))
	for op in data["operators"]:
		for sat in op["satellites"]:
			if sat.get("uncertain"):
				shown = m.status(sat)
				assert shown.count("<br>") == len(sat["uncertain_reason"].split("; "))
				assert real.count(f"| {sat['name']} | {op['name']} | {shown} |") == 1
				assert f"| {sat['name']} | {shown} |" in real
	assert "*uncertain*<br>" in real  # the file shows at least one reason (independent of which satellite)
	for line in real.splitlines():  # no raw HTML in the file but the <br> in the Position status cells
		assert "<" not in line.replace("<br>", ""), line


def test_dates_do_not_break_in_the_tables():
	"""GitHub breaks "2026-12-13" at the hyphen in a narrow column: the dates in the tables have non-breaking hyphens
	(U+2011), and the column Fleet page access stays short (its values are explained once under the table)."""
	import importlib.util
	import json
	import re
	spec = importlib.util.spec_from_file_location("operators_md", SCRIPT)
	m = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(m)
	assert m.dates("checked 2026-12-13, 2026-12-01") == "checked 2026\u201112\u201113, 2026\u201112\u201101"
	assert m.dates("Intelsat 10-02, not yet") == "Intelsat 10-02, not yet"
	real = (ROOT / "curated" / "satellites" / "operators.md").read_text(encoding="utf-8")
	table = real.split("## Operators")[1].split("## All satellites")[0]
	rows = [line for line in table.splitlines() if line.startswith("| [")]
	data = json.loads((ROOT / "curated" / "satellites" / "operators.json").read_text(encoding="utf-8"))
	assert len(rows) == len(data["operators"])
	for row in rows:
		checked = row.split(" | ")[3]  # Operator | Country | Satellites | Checked
		assert checked == "not yet" or re.fullmatch("\\d{4}\u2011\\d{2}\u2011\\d{2}", checked), row
		assert len(row.split(" | ")[5].rstrip(" |")) <= 25, row  # Fleet page access: short
	for line in real.splitlines():  # no table cell with a date with ordinary hyphens
		if line.startswith("|"):
			assert not re.search(r"\d{4}-\d{2}-\d{2}", line), line
	assert "Fleet page access (`fleet_access`)" in table
	assert m.ACCESS["script"] == "script, in the action"  # read with a headless browser in the satellites-operators workflow
	assert "script, in the action: the page is built by scripts" in table
	assert m.ACCESS["robots"] == "robots.txt, by hand"
	assert "robots.txt, by hand: the site's robots.txt does not allow automated requests" in table
	assert m.ACCESS["sec"] == "SEC filing, in the action"
	assert "SEC filing, in the action: the fleet page is the operator's list of reports at the SEC" in table


def test_inclination_is_shown_apart_from_the_position_status():
	"""An inclined orbit is a column of its own ("inclined orbit 2.46°"), never *uncertain*; a legend under the table."""
	import importlib.util
	import json
	spec = importlib.util.spec_from_file_location("operators_md", SCRIPT)
	m = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(m)
	sat = {"name": "Badr-4", "position": 34.5, "inclination": 2.46, "inclination_date": "2026-12-13"}
	md = m.render({"operators": [{"name": "Arabsat", "fleet_url": "https://arabsat.example/", "checked": None,
		"object_prefixes": ["BADR"], "satellites": [sat]}]})
	assert "| 34.5E | Badr-4 | Arabsat |  | inclined orbit 2.46° (CelesTrak 2026\u201112\u201113) |  |" in md
	assert "| 34.5E | Badr-4 |  | inclined orbit 2.46° (CelesTrak 2026\u201112\u201113) |  |" in md
	assert m.LEGEND in md and "inclined-orbit operation" in m.LEGEND
	assert m.orbit({"name": "X", "position": 1.0}) == ""
	real = (ROOT / "curated" / "satellites" / "operators.md").read_text(encoding="utf-8")
	data = json.loads((ROOT / "curated" / "satellites" / "operators.json").read_text(encoding="utf-8"))
	for op in data["operators"]:
		for s in op["satellites"]:
			if s.get("inclination"):
				assert f"| {s['name']} | {op['name']} | {m.status(s)} | {m.orbit(s)} |" in real


def test_operators_json_has_no_copy_under_the_path_of_before():
	"""operators.json directly in data/ was the path of before; there is no copy any more."""
	assert (ROOT / "curated" / "satellites" / "operators.json").is_file() and not (ROOT / "data" / "operators.json").exists()


def test_country_is_shown():
	"""The country of an operator (optional "country", ISO 3166-1 alpha-2) in the table of operators and under its
	heading; an operator without one shows a dash."""
	import importlib.util
	spec = importlib.util.spec_from_file_location("operators_md", SCRIPT)
	m = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(m)
	md = m.render({"operators": [
		{"name": "Arabsat", "country": "SA", "fleet_url": "https://www.arabsat.example/the-fleet/", "fleet_access": "cloudflare",
			"checked": None, "object_prefixes": ["ARABSAT"], "satellites": [{"name": "Badr-7", "position": 26.0}]},
		{"name": "ABS", "fleet_url": "https://abs.example/", "checked": None, "object_prefixes": ["ABS"],
			"satellites": [{"name": "ABS-2", "position": 75.0}]}]})
	assert "| Operator | Country | Satellites | Checked | Fleet page | Fleet page access |" in md
	assert "| [Arabsat](#arabsat) | SA | 1 |" in md and "| [ABS](#abs) | – | 1 |" in md
	assert "- Country: SA" in md and "- Country: not set" in md
