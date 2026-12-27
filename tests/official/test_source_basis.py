"""What the lines of an official source rest on (FeedSource.basis, dvbgen/official/common.py BASES): a plan, the list of the operator, or
unknown. It is in the metadata, the JSON files and the website, and changes no list."""
import json
import re
import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "results"))

from test_site import make_results  # noqa: E402

from dvbgen import dataset, layout, provenance, site, source_quality, tuning_site  # noqa: E402
from dvbgen.official import common, registry  # noqa: E402
from dvbgen.official.parsers import terrestrial_it_agcom  # noqa: E402

PLANS = {s.name for s in registry.SOURCES if s.basis == "plan"}
SENTENCE = "Lines that only it-agcom lists are according to the official plan, not confirmed on the air."


def results(folder):
	"""A results folder with a region of an official plan (Italy), one of an operator (Slovenia) and one of a register."""
	make_results(folder)
	path, prov = Path(layout.find(str(folder), "terrestrial.xml")), Path(provenance.path_of(str(folder), "terrestrial"))
	extra, entries = "", provenance.read(str(prov))
	for key, name, code, sources in (("IT-umbria", "Umbria", "ITA", ["it-agcom", "oe-alliance"]), ("SI-vzhod", "vzhod", "SVN", ["si-rtvslo"])):
		extra += (f'\t<terrestrial name="{name}" flags="5" countrycode="{code}" id="{key.lower().replace("-", ":")}">\n'
			'\t\t<transponder centre_frequency="522000000" bandwidth="0" />\n\t</terrestrial>\n')
		entries.append({"network": key, "name": name, "transponder": "522 MHz", "sources": sources, "fields": {}, "disputed": []})
	path.write_text(path.read_text(encoding="utf-8").replace("</locations>", extra + "</locations>"), encoding="utf-8")
	provenance.store(str(prov), "terrestrial", entries)
	return folder


def test_every_plan_of_the_documentation_is_one_and_no_other():
	"""docs/sources/cables-terrestrial-feeds.md: the rows that call their source a plan."""
	text = (ROOT / "docs" / "sources" / "cables-terrestrial-feeds.md").read_text(encoding="utf-8")
	rows = re.findall(r"^\| `([a-z0-9-]+)` \|(.*)$", text[text.index("| Feed | A network is | Complete |"):], re.M)
	assert PLANS == {name for name, rest in rows if re.search(r"\ba plan\b", rest)} and {"it-agcom", "fr-arcom", "tw-moda"} <= PLANS


def test_a_basis_is_a_known_word_and_a_register_of_licences_has_none():
	assert {s.basis for s in registry.SOURCES} <= {*common.BASES, None}
	assert registry.BY_NAME["si-rtvslo"].basis == registry.BY_NAME["bg-vivacom"].basis == "operator"
	assert registry.BY_NAME["gb-ofcom"].basis is None and registry.basis("oe-alliance") is None and registry.basis("it-agcom") == "plan"
	module = SimpleNamespace(__name__="x.terrestrial_it_agcom", FEED=replace(terrestrial_it_agcom.FEED, basis="guess"))
	with pytest.raises(ValueError, match="basis"):
		registry.discover([module])


def test_the_quality_report_says_what_a_source_rests_on(tmp_path):
	report, _ = source_quality.build(str(results(tmp_path / "r")), day="2026-12-23")
	rows = {r["source"]: r for kind in report["types"].values() for r in kind["sources"]}
	assert (rows["it-agcom"]["basis"], rows["si-rtvslo"]["basis"], rows[source_quality.SCANS]["basis"]) == ("plan", "operator", "measurement")
	assert "basis" not in rows["gb-ofcom"] and "basis" not in rows["oe-alliance"]


def test_the_json_file_of_a_country_says_it(tmp_path):
	folder = str(results(tmp_path / "r"))
	tuning_site.write(folder, dataset.load(folder), str(tmp_path))
	files = {cc: json.loads((tmp_path / "json-draft" / "sources" / "terrestrial" / f"{cc}.json").read_text(encoding="utf-8")) for cc in ("it", "si", "gb")}
	assert files["it"]["basis"] == {"it-agcom": "plan"} and files["si"]["basis"] == {"si-rtvslo": "operator"} and "basis" not in files["gb"]
	schema = json.loads((ROOT / "schemas" / "tuning-list-sources.schema.json").read_text(encoding="utf-8"))
	assert set(schema["properties"]["basis"]["additionalProperties"]["enum"]) == set(common.BASES)


def test_the_website_says_it_next_to_the_list(tmp_path):
	folder = results(tmp_path / "r")
	(folder / "metadata").mkdir(exist_ok=True)
	source_quality.write(str(folder), day="2026-12-23")
	site.build(str(folder), str(tmp_path / "out"), "someone/dvb-tuning")
	page = {cc: (tmp_path / "out" / "terrestrial" / f"{cc}.html").read_text(encoding="utf-8") for cc in ("it", "si")}
	assert SENTENCE in page["it"] and "official plan" not in page["si"]
	assert common.BASES["plan"] in (tmp_path / "out" / "sources" / "terrestrial-it-agcom.html").read_text(encoding="utf-8")
