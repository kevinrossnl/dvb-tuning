"""This repository is public: raw data of LyngSat and KingOfSat is never stored here;
only the generic feeds in inputs/feeds/ arrive here."""
import json
import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAW = re.compile(r"\.(zip|html?|ini)$|(^|/)(lyngsat|kingofsat)(/|$)", re.I)
URL = re.compile(r"https?://|www\.", re.I)


def tracked_files():
	try:
		out = subprocess.run(["git", "-C", ROOT, "ls-files", "-z"], capture_output=True, check=True).stdout
	except (OSError, subprocess.CalledProcessError):
		pytest.skip("not a git checkout")
	return [p for p in out.decode("utf-8").split("\0") if p]


def test_no_raw_pages_ini_files_or_zips_are_tracked():
	raw = [p for p in tracked_files() if RAW.search(p) and not p.startswith("tests/data/")]
	assert raw == [], f"raw source data must not be stored in this repository: {raw}"


def feeds_with_urls(folder):
	"""-> (number of feeds read, names of those with a URL), subfolders too (cables/, terrestrial/, atsc/)."""
	read, found = 0, []
	for path in sorted(Path(folder).rglob("*.json")):
		text = path.read_text(encoding="utf-8")
		json.loads(text)
		read += 1
		if URL.search(text):
			found.append(path.relative_to(folder).as_posix())
	return read, found


def test_feeds_hold_no_urls_or_page_text():
	read, found = feeds_with_urls(os.path.join(ROOT, "inputs", "feeds"))
	assert read and found == [], "feeds hold transponder values only, no URLs"


def test_a_url_in_a_feed_of_a_subfolder_is_found(tmp_path):
	(tmp_path / "terrestrial").mkdir()
	(tmp_path / "terrestrial" / "xx-a.json").write_text('{"name": "https://example.org/page"}')
	(tmp_path / "good.json").write_text('{"name": "Astra"}')
	assert feeds_with_urls(tmp_path) == (2, ["terrestrial/xx-a.json"])


def test_fleet_lists_hold_only_names_and_positions():
	folder = os.path.join(ROOT, "inputs", "fleets")
	if not os.path.isdir(folder):
		pytest.skip("no fleet lists yet")
	for name in sorted(os.listdir(folder)):
		if not name.endswith(".json"):
			continue
		with open(os.path.join(folder, name), encoding="utf-8") as f:
			text = f.read()
		data = json.loads(text)
		# The only URL allowed: "source" (optional), the report at the SEC that a list was read from
		# (scripts/satellites/sec_fleets.py), on a line of its own.
		source = data.get("source")
		if source is not None:
			assert set(source) == {"url", "form", "period", "accession"}, name
			assert re.fullmatch(r"https://www\.sec\.gov/Archives/edgar/data/\d+/\d{18}/[\w.-]+", source["url"]), name
			assert source["form"] in ("10-Q", "10-K") and re.fullmatch(r"\d{4}-\d{2}-\d{2}", source["period"]), name
			assert re.fullmatch(r"\d{10}-\d{2}-\d{6}", source["accession"]), name
			text = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith('"source": '))
		assert not URL.search(text), f"inputs/fleets/{name} contains a URL"
		assert text.splitlines()[0].rstrip().endswith(","), f"inputs/fleets/{name}: the header belongs on the first line"
		assert (data.get("format"), data.get("version")) == ("dvb-tuning-fleet-list", 1), name
		assert set(data) - {"source"} == {"format", "version", "operator", "fetched", "satellites"}, name
		assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", data["fetched"]), name
		for sat in data["satellites"]:
			assert set(sat) <= {"name", "position"} and isinstance(sat["name"], str) and sat["name"], (name, sat)
			assert "position" not in sat or (isinstance(sat["position"], (int, float)) and -180 <= sat["position"] <= 180), (name, sat)


def test_the_pattern_catches_raw_data():
	for p in ("sources/lyngsat/lyngsat-pages.zip", "sources/kingofsat/kingofsat-ini.zip", "pages/Astra-19.2E.html",
		"kingofsat/192.ini", "lyngsat/index.json"):
		assert RAW.search(p), p
	for p in ("inputs/feeds/lyngsat.json", "inputs/feeds/kingofsat.json", "dvbgen/feed.py", "out/satellites.xml"):
		assert not RAW.search(p) or p.startswith("inputs/feeds/"), p
