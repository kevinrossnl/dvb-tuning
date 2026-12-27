"""The JSON lists on the website, with the sources of every line and the latest changes (dvbgen/tuning_site.py, dvbgen/dataset.py)."""
import hashlib
import json
from pathlib import Path

import jsonschema
import pytest
from test_site import ACCOUNT, BOX, SERVICE_NAMES, make_results

from dvbgen import dataset, layout, tuning_site
from dvbgen.model import TerrestrialTransponder

SCHEMAS = Path(__file__).resolve().parents[2] / "schemas"


def write(results, out):
	return tuning_site.write(str(results), dataset.load(str(results)), str(out))


@pytest.fixture(scope="module")
def draft(tmp_path_factory):
	base = tmp_path_factory.mktemp("json")
	write(make_results(base / "results"), base)
	return base / "json-draft"


def load(path):
	return json.loads(path.read_text(encoding="utf-8"))


def test_one_file_per_position_and_country_and_its_sources(draft):
	names = sorted(p.relative_to(draft).as_posix() for p in draft.rglob("*.json"))
	lists = ["atsc/us.json", "cables/de.json", "cables/nl.json", "satellites/13.0e.json", "satellites/177.0w.json", "satellites/19.2e.json",
		"terrestrial/de.json", "terrestrial/gb.json"]
	assert names == sorted([*lists, *(f"sources/{n}" for n in lists), "channel-plans.json", "index.json", "latest-changes.json"])


def test_the_sources_are_in_the_order_of_the_list(draft):
	for path in draft.glob("sources/*/*.json"):
		of = load(draft / path.relative_to(draft / "sources"))
		lines = load(path)
		assert [(entry["id"], [t["frequency"] for t in entry["transponders"]]) for entry in of["lists"]] == \
			[(entry["id"], [line["frequency"] for line in entry["lines"]]) for entry in lines["lists"]], path
	first = load(draft / "sources" / "satellites" / "19.2e.json")["lists"][0]
	assert first["id"] == "sat:19.2e:ku" and first["lines"][0] == {"frequency": 10744000000, "sources": ["kingofsat", "lyngsat", "oe-alliance",
		"openpli", "receiver scans (1)"], "disputed": ["fec_inner"]}
	assert load(draft / "sources" / "satellites" / "13.0e.json")["lists"][0]["lines"][0] == {"frequency": 10719000000, "sources": [], "kept": True}
	# C band: the real position names the file, the position of satellites.xml is in it
	assert load(draft / "satellites" / "177.0w.json")["lists"][0]["enigma2_position"] == -1771


def test_the_day_a_list_last_changed_at_its_sources(tmp_path):
	"""The newest exact day is in the list and the index, every day with its source in sources/; without one there is no field."""
	results = make_results(tmp_path / "results")
	data = dataset.load(str(results))
	ages = [{"dtv-scan-tables": {"date": "2016-10-31", "or_earlier": True}, "nl-ziggo": {"date": "2026-11"}},
		{"dtv-scan-tables": {"date": "2016-10-31", "or_earlier": True}}, {}]
	places = [p for found in data.places.values() for p in found if p.group in ("nl", "de", "gb")]
	for place, changed in zip(places, ages * 5):
		place.changed = changed
	tuning_site.write(str(results), data, str(tmp_path))
	base = tmp_path / "json-draft"
	schema = {n: load(SCHEMAS / f"{n}.schema.json") for n in ("tuning-list", "tuning-list-sources")}
	seen = []
	for place in places:
		path = f"{dataset.FOLDERS[place.delivery]}/{place.group}.json"
		files = load(base / path), load(base / "sources" / path)
		for name, file in zip(schema, files):
			jsonschema.validate(file, schema[name])
		at = [p for p in data.places[place.delivery] if p.group == place.group].index(place)
		one, of = (file["lists"][at] for file in files)
		index = next(e for e in load(base / "index.json")["lists"] if e["path"] == path and e["id"] == one["id"])
		assert of.get("changed", {}) == place.changed and one.get("changed") == index.get("changed")
		seen.append((len(place.changed), one.get("changed")))
	assert set(seen) == {(2, "2026-11"), (1, None), (0, None)}


def test_the_index_names_every_file_with_its_checksum(draft):
	index = load(draft / "index.json")
	listed = index["files"] + index["sources"]
	assert index["generated"] and {f["path"] for f in listed} == {p.relative_to(draft).as_posix() for p in draft.rglob("*.json")} - {"index.json", "latest-changes.json"}
	for f in listed:
		raw = (draft / f["path"]).read_bytes()
		assert f["sha256"] == hashlib.sha256(raw).hexdigest() and f["bytes"] == len(raw)


def test_a_file_only_changes_with_its_data(draft, tmp_path):
	"""Another run with the same lists: every file but the index and the changes has the same bytes."""
	write(make_results(tmp_path / "results", generated="2026-12-19 04:18 UTC"), tmp_path)
	for p in draft.rglob("*/*.json"):
		assert (tmp_path / "json-draft" / p.relative_to(draft)).read_bytes() == p.read_bytes(), p
	assert load(tmp_path / "json-draft" / "index.json")["generated"] == "2026-12-19 04:18 UTC"


def test_the_changes_name_the_files_and_the_lists(draft):
	kinds = load(draft / "latest-changes.json")["kinds"]
	(astra,) = kinds["satellites"]["files"]
	assert (astra["position"], astra["new"], astra["lists"][0]["id"], astra["lists"][0]["lines"]) == ("19.2e", 1, "sat:19.2e:ku", ["New: 10788 V (DVB-S2, 22000)"])
	assert [(f["country"], f["lists"][0]["id"]) for f in kinds["cables"]["files"]] == [("de", "de:cable:kabelnetz")] and kinds["terrestrial"]["files"] == []


def test_a_list_that_is_gone_and_many_lines():
	data = dataset.Dataset("", {"satellite": [], "cable": [], "terrestrial": []}, {"satellite": {"generated": "x",
		"satellites": [{"position": -1771, "name": "NSS", "status": "removed", "removed": 60, "lines": [str(n) for n in range(60)]}]},
		"terrestrial": {"generated": "x", "networks": [{"key": "RU-x", "name": "X", "status": "removed", "lines": []}]}})
	kinds = tuning_site.changes_file(data, {})["kinds"]
	(gone,) = kinds["satellites"]["files"]
	assert gone["gone"] is True and gone["lists"][0]["more"] == 10 and len(gone["lists"][0]["lines"]) == 50 and "id" not in gone["lists"][0]
	assert kinds["terrestrial"]["files"][0]["country"] == "ru"


def test_lists_without_ids_give_no_json(tmp_path):
	"""The results of before the IDs: the site is made without it, and an older folder does not stay."""
	results = make_results(tmp_path / "results")
	write(results, tmp_path)
	path = layout.find(str(results), "cables.xml")
	with open(path, encoding="utf-8") as f:
		text = f.read()
	with open(path, "w", encoding="utf-8") as f:
		f.write(text.replace(' id="nl:cable:ziggo"', ""))
	assert write(results, tmp_path) is None and not (tmp_path / "json-draft").exists()


def test_auto_is_no_value():
	values = dataset.terrestrial_values(TerrestrialTransponder(474000000))
	assert {k: v for k, v in values.items() if v is not None} == {"frequency": 474000000}


@pytest.mark.parametrize("hz, bandwidth, channel", [(474000000, 8000000, 21), (594000000, 8000000, 36),
	(474166667, 8000000, 21), (858000000, 8000000, 69), (177500000, 7000000, None), (594000000, 7000000, None),
	(478000000, 8000000, None), (474000000, None, None)])
def test_uhf_channel(hz, bandwidth, channel):
	assert dataset.uhf_channel(hz, bandwidth) == channel


def test_no_receiver_and_no_service_name(draft):
	text = "".join(p.read_text(encoding="utf-8") for p in draft.rglob("*.json"))
	for name in (ACCOUNT, BOX, *SERVICE_NAMES):
		assert name not in text


def test_lines_with_the_same_label_share_what_the_provenance_says():
	match = dataset._Matcher([{"network": "n", "transponder": "474 MHz", "sources": ["a"], "disputed": []},
		{"network": "n", "transponder": "474 MHz", "sources": ["b"], "disputed": ["system"]}], "network")
	line = match.line("n", "474 MHz", {})
	assert (line.sources, line.disputed, line.kept_days) == (["a", "b"], ["system"], None)
