"""The test of the plugin with the JSON lists (tuninglists.py, json_draft in the settings; docs/plugin/json-test.md)."""
import sys
from pathlib import Path
from xml.etree import ElementTree

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "clients" / "common")]
import channel_lists_update as up  # noqa: E402

from dvbgen import parts, tuning_list  # noqa: E402

T = up._load_module("tuninglists")
HEAD = '<?xml version="1.0" encoding="UTF-8"?>\n'
SAMPLES = {
	"satellites": HEAD + """<satellites>
	<sat name="19.2E Astra" flags="1" position="192">
		<transponder frequency="10729000" symbol_rate="23500000" polarization="1" fec_inner="3" system="1" modulation="2" rolloff="1" pilot="1" />
		<transponder frequency="10744000" symbol_rate="22000000" polarization="0" fec_inner="0" system="0" modulation="1" />
		<transponder frequency="11000000" symbol_rate="30000000" polarization="2" fec_inner="7" system="1" modulation="4" is_id="171" pls_mode="1" pls_code="262140" t2mi_plp_id="0" t2mi_pid="4097" />
	</sat>
	<sat name="177.0W C-band NSS 9" flags="1" position="-1771">
		<transponder frequency="3732000" symbol_rate="40410000" polarization="3" fec_inner="2" system="1" modulation="2" />
	</sat>
</satellites>
""",
	"cables": HEAD + """<cables>
	<cable name="CableBruteforce Kurz" flags="9" id="xx:cable:cablebruteforcekurz">
		<transponder frequency="73000" symbol_rate="6900000" fec_inner="0" modulation="5" />
	</cable>
	<cable name="Ziggo" flags="9" countrycode="NLD" id="nl:cable:ziggo" oldnames="UPC|Casema &amp; co">
		<transponder frequency="114000" symbol_rate="6900000" fec_inner="3" modulation="3" />
		<transponder frequency="164000" symbol_rate="6875000" fec_inner="0" modulation="5" />
	</cable>
</cables>
""",
	"terrestrial": HEAD + """<locations>
	<channelplan id="europe">
		<band first="21" last="69" frequency="474000000" step="8000000" />
	</channelplan>
	<terrestrial name="Winter Hill (Europe DVB-T)" flags="5" countrycode="GBR" id="gb:ofcom:winterhill" channelplan="europe" oldnames="Winter Hill">
		<transponder centre_frequency="522000000" bandwidth="0" constellation="1" code_rate_hp="2" guard_interval="0" transmission_mode="1" hierarchy_information="0" system="0" />
		<transponder centre_frequency="530000000" bandwidth="0" constellation="3" />
		<transponder centre_frequency="538000000" bandwidth="3" constellation="4" transmission_mode="6" guard_interval="2" plp_id="1" system="1" />
	</terrestrial>
	<terrestrial name="Scandinavia (Europe DVB-T/T2)" flags="5" countrycode="SWE" id="se:scandinavia">
		<transponder centre_frequency="514000000" bandwidth="0" constellation="3" />
	</terrestrial>
</locations>
"""}


@pytest.fixture(scope="module")
def lists(tmp_path_factory):
	"""(folder of json-draft, {path: xml of the part}, the entries of the parts) of the same lists."""
	out = tmp_path_factory.mktemp("lists")
	tuning_list.write(SAMPLES, str(out))
	entries, data = [], {}
	for kind in parts.KINDS:
		for p in parts.make_parts(SAMPLES[kind], kind):
			if p["group"] in ("country", "position"):
				path = f"{kind}/{p['code']}.xml"
				entries.append({"kind": kind, "path": path, "networks": p["networks"], "transponders": p["transponders"],
					**{k: p[k] for k in ("code", "group", "alpha3", "position")}})
				data[path] = p["data"]
	return out / "json-draft", data, entries


def read(data):
	return [(net.attrib, [t.attrib for t in net]) for net in ElementTree.fromstring(data) if net.tag != "channelplan"]


def test_a_part_from_the_json_is_the_part_of_the_xml(lists):
	"""Name, position, country, ID, old names and channel plan of every list, and the frequency of every transponder in the same
	order. A value can only be left out."""
	folder, data, entries = lists
	said = []
	made = up.json_parts({"json_draft": str(folder)}, None, entries, said.append)
	assert sorted(made) == sorted(data) and said == [f"test: {len(entries)} of the {len(entries)} parts were made from the JSON lists"]
	unknown = {"fec_inner": "0", "modulation": "0", "bandwidth": "3", "constellation": "3"}  # "auto" of enigma2
	for path, text in made.items():
		new, old = read(text), read(data[path])
		assert [dict(a, flags="") for a, _t in new] == [dict(a, flags="") for a, _t in old], path
		for (_, a), (_, b) in zip(new, old):
			assert len(a) == len(b)
			for one, other in zip(a, b):
				assert one.items() <= {**other, **{k: v for k, v in one.items() if unknown.get(k) == v}}.items(), path


def test_off_without_the_setting(lists):
	assert up.normalize({})["json_draft"] == "" and up.json_source(up.normalize({})) is None
	assert up.json_parts(up.normalize({}), None, lists[2], pytest.fail) == {}


@pytest.mark.parametrize("base", ["http://example.org/json-draft", "json-draft", "/tmp/../etc", "/nowhere", "ftp://x"])
def test_a_wrong_address_leaves_the_xml(lists, base):
	said = []
	assert up.json_parts({"json_draft": base}, None, lists[2], said.append) == {}
	assert len(said) == 1 and "the xml is used" in said[0]


@pytest.mark.parametrize("name, change", [
	("index.json", lambda t: t[:50]), ("index.json", lambda t: t.replace('"version": 0', '"version": 1')), ("index.json", lambda t: "[" * 100000),
	("cables/nl.json", lambda t: t.replace("114", "115", 1) + " "), ("index.json", lambda t: t.replace('"sha256"', '"sha1"'))])
def test_a_damaged_file_leaves_the_xml(lists, tmp_path, name, change):
	folder, _data, entries = lists
	for p in folder.rglob("*.json"):
		to = tmp_path / p.relative_to(folder)
		to.parent.mkdir(parents=True, exist_ok=True)
		text = p.read_text(encoding="utf-8")
		to.write_text(change(text) if p.relative_to(folder).as_posix() == name else text, encoding="utf-8")
	said = []
	made = up.json_parts({"json_draft": str(tmp_path)}, None, entries, said.append)
	assert "cables/nl.xml" not in made and "the xml is used" in said[0]


def test_over_https_with_the_checksum(lists):
	folder, data, entries = lists
	asked = []

	def transport(method, url, headers, body, timeout):
		asked.append(url)
		assert method == "GET" and "Authorization" not in headers
		return 200, (folder / url.split("/json-draft/", 1)[1]).read_bytes()
	s = up.normalize({"json_draft": "https://example.org/json-draft/", "token": "ghp_x"})
	assert sorted(up.json_parts(s, transport, entries, lambda text: None)) == sorted(data)
	assert asked[0] == "https://example.org/json-draft/index.json" and len(asked) == len(set(asked))


def test_what_this_version_does_not_know_is_left_out():
	"""Rule 5 of the format: an unknown field is skipped, a transponder with an unknown system or value too."""
	line = {"system": "dvb-t2", "frequency": 474000000, "bandwidth": 8000000}
	assert T.transponder("terrestrial", dict(line, new_field=1)) == T.transponder("terrestrial", line)
	assert T.transponder("terrestrial", dict(line, system="dvb-t3")) is None and T.transponder("terrestrial", dict(line, modulation="4096qam")) is None
	assert T.transponder("terrestrial", dict(line, modulation=["qpsk"])) is None
	for wrong in (True, "474", 0, -1, 4.5, None):
		with pytest.raises(T.BadJson):
			T.transponder("terrestrial", dict(line, frequency=wrong))


def test_a_part_with_fewer_transponders_is_not_used(lists):
	folder, _data, entries = lists
	entry = next(e for e in entries if e["path"] == "cables/nl.xml")
	said = []
	assert up.json_parts({"json_draft": str(folder)}, None, [dict(entry, transponders=entry["transponders"] + 1)], said.append) == {}
	assert "not as many" in said[0]


def test_a_name_can_not_break_the_xml():
	text = T.xml("cables", [{"id": "nl:x", "name": 'A"<&>\'', "transponders": [{"system": "dvb-c", "frequency": 114000000, "symbol_rate": 6875000}]}], "NLD")
	assert read(text)[0][0]["name"] == 'A"<&>\''


def test_the_words_are_those_the_lists_are_made_with():
	"""Every attribute and code of the generator (dvbgen/tuning_list.py), the other way round."""
	for kind in T.WORDS:
		for attribute, (field, words) in tuning_list.WORDS[kind].items():
			back, codes, _missing = T.WORDS[kind][field]
			assert back == attribute and {word: code for code, word in words.items()}.items() <= codes.items(), (kind, attribute)
