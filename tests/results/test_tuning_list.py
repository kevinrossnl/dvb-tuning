"""The draft of the JSON lists for receivers (dvbgen/tuning_list.py, schemas/tuning-list.schema.json, docs/data/tuning-list.md)."""
import hashlib
import json
import re
from pathlib import Path

import jsonschema
import pytest

from dvbgen import tuning_list

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = jsonschema.Draft202012Validator(json.loads((ROOT / "schemas" / "tuning-list.schema.json").read_text(encoding="utf-8")))
XML = {
	"satellites": """<satellites><sat name="19.2E Astra" flags="1" position="192">
<transponder frequency="10729000" symbol_rate="23500000" polarization="1" fec_inner="3" system="1" modulation="2" />
<transponder frequency="10744000" symbol_rate="22000000" polarization="0" fec_inner="6" system="0" modulation="1" />
<transponder frequency="11000000" symbol_rate="30000000" polarization="2" fec_inner="7" system="1" modulation="4" is_id="171" pls_mode="1" pls_code="262140" t2mi_plp_id="0" t2mi_pid="4097" /></sat></satellites>""",
	"cables": """<cables><cable name="Ziggo" flags="9" countrycode="NLD" id="nl:cable:ziggo" oldnames="UPC|Casema">
<transponder frequency="164000" symbol_rate="6900000" fec_inner="3" modulation="3" /></cable></cables>""",
	"terrestrial": """<locations><channelplan id="europe"><band first="21" last="69" frequency="474000000" step="8000000" /></channelplan>
<terrestrial name="Winter Hill (Europe DVB-T)" flags="5" countrycode="GBR" id="gb:ofcom:winterhill" channelplan="europe">
<transponder centre_frequency="522000000" bandwidth="0" constellation="1" code_rate_hp="2" code_rate_lp="0" transmission_mode="1" hierarchy_information="0" system="0" />
<transponder centre_frequency="530000000" bandwidth="0" constellation="3" /></terrestrial>
<terrestrial name="Laayoune (Europe DVB-T)" flags="5" countrycode="ESH" id="eh:haca:laayoune"><transponder centre_frequency="546000000" bandwidth="0" system="0" /></terrestrial>
<terrestrial name="Israel/Palestine (Europe DVB-T/T2)" flags="5" countrycode="ISR" id="il:palestine"><transponder centre_frequency="514000000" bandwidth="0" /></terrestrial>
</locations>""",
	"atsc": """<locations><atsc name="ATSC Test" flags="1"><transponder frequency="177000000" modulation="6" /><transponder frequency="57000000" modulation="5" system="1" /></atsc></locations>"""}


@pytest.fixture(scope="module")
def made(tmp_path_factory):
	out = tmp_path_factory.mktemp("draft")
	return tuning_list.write(XML, str(out)), out / "json-draft"


def load(path):
	return json.loads(path.read_text(encoding="utf-8"))


def test_every_file_is_a_draft_and_follows_the_schema(made):
	files = [p for p in made[1].rglob("*.json") if p.parent != made[1]]
	assert len(files) == 6
	for path in files:
		assert not [e.message for e in SCHEMA.iter_errors(load(path))], path
	for path in made[1].rglob("*.json"):
		assert load(path)["status"] == "draft" and load(path)["version"] == 0


def test_the_values_are_words_and_hz(made):
	lines = load(made[1] / "satellites" / "19.2e.json")["lists"][0]["transponders"]
	assert lines[0] == {"system": "dvb-s2", "frequency": 10729000000, "polarization": "V", "symbol_rate": 23500000, "modulation": "8psk", "fec": "3/4"}
	assert lines[2]["system"] == "dvb-s2x" and lines[2]["stream"] == 171 and lines[2]["pls"] == 262140 and lines[2]["t2mi"] == {"plp": 0, "pid": 4097}
	site = load(made[1] / "terrestrial" / "gb.json")["lists"][0]
	assert site["name"] == "Winter Hill" and site["channel_plan"] == "europe" and "fec_lp" not in site["transponders"][0]
	assert site["transponders"][1] == {"frequency": 530000000, "bandwidth": 8000000}  # DVB-T or DVB-T2: no system
	assert load(made[1] / "cables" / "nl.json")["lists"][0]["old_names"] == ["UPC", "Casema"]


def test_a_value_the_standard_does_not_have_is_left_out_and_reported(made):
	assert [(d[1], d[3], d[4]) for d in made[0]["dropped"]] == [("sat:19.2e:ku", "fec", "8/9"), ("nl:cable:ziggo", "fec", "3/4")]
	assert load(made[1] / "satellites" / "19.2e.json")["lists"][0]["transponders"][1]["frequency"] == 10744000000


@pytest.mark.parametrize(("line", "gone"), [
	({"system": "dvb-t2", "fft": "32k", "guard": "1/4"}, ["guard"]), ({"system": "dvb-t2", "fft": "16k", "guard": "1/4"}, []),
	({"system": "dvb-t2", "fft": "4k", "guard": "1/128"}, ["guard"]), ({"system": "dvb-t2", "fft": "1k", "guard": "1/32"}, ["guard"]),
	({"system": "dvb-t", "fft": "4k"}, ["fft"]), ({"system": "dvb-t", "plp": 1, "modulation": "256qam"}, ["plp", "modulation"]),
	({"system": "dvb-t2", "bandwidth": 10000000}, ["bandwidth"]), ({"bandwidth": 10000000}, ["bandwidth"])])
def test_the_terrestrial_standards(line, gone):
	assert [d[0] for d in tuning_list.check("terrestrial", dict(line))] == gone


def test_disputed_areas_follow_iso_3166(made):
	assert load(made[1] / "terrestrial" / "eh.json")["lists"][0]["id"] == "eh:haca:laayoune"
	entry = load(made[1] / "terrestrial" / "il.json")["lists"][0]
	assert entry["also_for"] == ["ps"] and entry["name"] == "Israel/Palestine"


def test_the_index_has_every_list_and_checksum(made):
	index = load(made[1] / "index.json")
	assert {e["id"] for e in index["lists"]} == {"sat:19.2e:ku", "nl:cable:ziggo", "gb:ofcom:winterhill", "eh:haca:laayoune", "il:palestine", "xx:atsc:atsctest"}
	for f in index["files"]:
		assert hashlib.sha256((made[1] / f["path"]).read_bytes()).hexdigest() == f["sha256"]


@pytest.mark.parametrize(("field", "value", "good"), [("stream", 255, True), ("stream", 256, False), ("pls", 262141, True), ("pls", 262142, False),
	("frequency", 0, False), ("frequency", -1, False), ("polarization", "X", False), ("something_new", 1, True)])
def test_the_limits_of_the_schema(made, field, value, good):
	data = load(made[1] / "satellites" / "19.2e.json")
	data["lists"][0]["transponders"][0][field] = value
	assert SCHEMA.is_valid(data) is good


def test_the_example_of_the_documentation_follows_the_schema():
	text = (ROOT / "docs" / "data" / "tuning-list.md").read_text(encoding="utf-8")
	assert "Draft, in development" in text
	SCHEMA.validate(json.loads(re.search(r"```json\n(.*?)```", text, re.S).group(1)))


def _fields(node, where=""):
	if isinstance(node, dict):
		for name, value in (node.get("properties") or {}).items() if where != "if" else ():
			yield f"{where}/{name}", value
		for key, value in node.items():
			if key not in ("allOf", "if", "then"):  # only conditions on fields that are above
				yield from _fields(value, f"{where}/{key}")
	elif isinstance(node, list):
		for value in node:
			yield from _fields(value, where)


def test_every_field_says_what_it_rests_on():
	fields = list(_fields(SCHEMA.schema))
	assert len(fields) > 60
	missing = [where for where, value in fields if not (isinstance(value, dict) and value.get("x-basis"))]
	assert not missing, "add \"x-basis\" (a standard with its clause or table, or \"own choice\"): " + ", ".join(missing)


def test_the_atsc_lists_are_in_the_file_of_their_country():
	"""atsc.xml has no country and no ID; the names say both."""
	assert [tuning_list.atsc_list(n) for n in ("United States: Texas, stations", "Mexico: Michoacán, receivable channels", "Canada: all channels, scan list",
		"South Korea: cable, scan list (8VSB)", "North America: cable HRC, scan list (QAM256)", "ATSC Terrestrial TV - 8VSB")] == [
		("US", "us:atsc:texas", "area"), ("MX", "mx:atsc:michoacan", "area"), ("CA", "ca:possible", "possible"), ("KR", "kr:atsc:cable", "search"),
		("XX", "xx:atsc:northamericacablehrcscanlistqam256", "search"), ("XX", "xx:atsc:atscterrestrialtv8vsb", "search")]
