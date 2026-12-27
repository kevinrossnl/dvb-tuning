"""The JSON Schemas (schemas/): every .json of curated/ and inputs/ has one and follows it, and so do the files of the website
and the services. The readers in dvbgen/ and scripts/ decide; the schemas are for whoever edits or reads a file."""
import copy
import json
from pathlib import Path, PurePosixPath

import jsonschema
import pytest
from test_services import build, obs, only
from test_tuning_site import draft  # noqa: F401 (the fixture)

from dvbgen import corrections, deliveries, receiver_si, services, status
from dvbgen.official import network_feed

ROOT = Path(__file__).resolve().parents[2]
SCHEMAS = {p.name[:-len(".schema.json")]: json.loads(p.read_text(encoding="utf-8")) for p in sorted((ROOT / "schemas").glob("*.schema.json"))}
OUTPUT = ("tuning-list-sources", "services", "provenance", "run", "changes", "region-list", "lists-index", "tuning-list")  # files the generator writes; the others describe files of the repository ("x-files")
DATA = sorted(p.relative_to(ROOT).as_posix() for folder in ("curated", "inputs") for p in (ROOT / folder).rglob("*.json"))


def schema_of(path):
	"""The name of the schema of a file: the one whose "x-files" has it, the longest pattern when more do. None: no schema."""
	found = [(len(pattern), name) for name, s in SCHEMAS.items() for pattern in s.get("x-files", ()) if PurePosixPath(path).match(pattern)]
	return max(found)[1] if found else None


def errors(name, data):
	"""What is wrong with data, readable: where, and what."""
	validator = jsonschema.Draft202012Validator(SCHEMAS[name])
	out = []
	for e in validator.iter_errors(data):
		causes = sorted(e.context, key=lambda c: -len(c.absolute_path)) or [e]  # of an "anyOf": the deepest one
		out.append(f"{'/'.join(map(str, causes[0].absolute_path)) or 'the file'}: {causes[0].message[:300]}")
	return out


def read(path):
	return json.loads((ROOT / path).read_text(encoding="utf-8"))


@pytest.mark.parametrize("path", DATA)
def test_every_data_file_follows_its_schema(path):
	name = schema_of(path)
	assert name, f"{path} has no schema: add it to \"x-files\" of a schema in schemas/, or add a schema (docs/maintainers/readable-data.md)"
	found = errors(name, read(path))
	assert not found, f"{path} does not follow schemas/{name}.schema.json:\n" + "\n".join(found[:20])


def test_every_schema_is_one_and_describes_a_file():
	assert set(OUTPUT) <= set(SCHEMAS) and len({s["$id"] for s in SCHEMAS.values()}) == len(SCHEMAS)
	for name, schema in SCHEMAS.items():
		jsonschema.Draft202012Validator.check_schema(schema)
		assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
		if name not in OUTPUT:
			for pattern in schema["x-files"]:
				assert "/receivers/" in pattern or any(PurePosixPath(p).match(pattern) for p in DATA), f"{name}: no file is {pattern}"


def _objects(node, where=""):
	if isinstance(node, dict):
		if isinstance(node.get("properties"), dict):
			yield where, node
		for k, v in node.items():
			yield from _objects(v, f"{where}/{k}")
	elif isinstance(node, list):
		for n, v in enumerate(node):
			yield from _objects(v, f"{where}/{n}")


def test_every_field_of_a_data_file_is_described_and_no_other_is_allowed():
	for name in set(SCHEMAS) - set(OUTPUT):
		for where, node in _objects(SCHEMAS[name]):
			if "/if" in where or "/then" in where or "/else" in where:  # a condition on fields described elsewhere
				continue
			for field, spec in node["properties"].items():
				if "$ref" not in spec:
					assert spec.get("description"), f"{name}{where}: {field} has no description"
			if "allOf" not in node or "additionalProperties" in node:  # the channel plan: every structure closes itself
				assert node.get("additionalProperties") is False, f"{name}{where}"


def _set(data, path, value):
	for key in path[:-1]:
		data = data[key]
	if value is KeyError:
		del data[path[-1]]
	else:
		data[path[-1]] = value


T = "curated/terrestrial/"
SCAN = {"name": "livingroom", "contributor": "example", "region": "NL", "positions": [192], "scanned": "2026-12-22", "tool": "plugin", "format": 2,
	"version": "1.0", "dishes": [{"size": "85-90", "positions": [192]}]}


@pytest.mark.parametrize("file, path, value", [
	(T + "be-channel-plan.json", ["channels"], []), (T + "be-channel-plan.json", ["channels", 0], "42"),
	(T + "be-channel-plan.json", ["checked"], "23-12-2026"), (T + "be-channel-plan.json", ["areas"], [{"name": "A", "channels": [21]}]),
	(T + "bg-channel-plan.json", ["areas", 0, "power"], 5), (T + "bg-channel-plan.json", ["areas", 0, "name"], KeyError),
	(T + "bg-channel-plan.json", ["system"], "DVB-T3"), (T + "hr-channel-plan.json", ["regions", 0, "channels", "M1"], 70),
	(T + "hr-channel-plan.json", ["country"], "XY"), (T + "it-channel-plan.json", ["tables", 0, "groups", 0, "national", "12"], 30),
	(T + "fr-channel-plan.json", ["sites", 0, "channels", "R3"], 30), (T + "si-channel-plan.json", ["areas", 0, "main"], KeyError),
	(T + "ge-channel-plan.json", ["areas", 0, "sites", 0, "power"], 3), (T + "band-limits.json", ["groups", 0, "limit_mhz"], 6940),
	("curated/cables/operators.json", ["countries", "AT", 0, "pages", 0, "url"], "http://example.com/"),
	("curated/cables/operators.json", ["countries", "AT", 0, "pages", 0, "access"], "fine"),
	("curated/cables/start-values.json", ["networks", 0, "symbol_rate"], KeyError),
	("curated/cables/names.json", ["networks", 0, "flags"], "9"), ("curated/terrestrial/region-ids.json", ["regions", 0, "id"], "all"),
	("curated/terrestrial/region-map.json", ["countries", "AT", 0, "kind"], "n:n"), ("curated/atsc/plan.json", ["countries", "US", "url"], KeyError),
	("curated/launch.json", ["pre_launch"], "yes"), ("inputs/feeds/cables/dk-aura.json", ["observations", 0, "centre_frequency"], 5),
	("inputs/feeds/terrestrial/lu-ilr.json", ["observations", 0, "status"], "gone"), ("inputs/fleets/measat.json", ["fetched"], KeyError),
])
def test_a_wrong_file_is_refused(file, path, value):
	data = read(file)
	assert not errors(schema_of(file), data)
	_set(data, path, value)
	assert errors(schema_of(file), data)


def test_a_file_without_a_schema_is_found():
	assert schema_of("curated/terrestrial/something-new.json") is None and schema_of("inputs/feeds/radio/xx-new.json") is None
	assert schema_of("inputs/receivers/someone/account.json") == "receiver-account" and schema_of("inputs/receivers/someone/box.json") == "receiver"
	assert schema_of(T + "xx-channel-plan.json") == "channel-plan"


def test_a_new_country_with_the_common_structure_needs_no_change():
	new = {"about": "Chad: the channels of the only site.", "format": 1, "country": "TD", "system": None, "checked": "2026-12-23",
		"sources": {"channels": "https://example.com/plan.pdf"}, "scan_list": [21, 48], "planned_note": "not built yet",
		"areas": [{"name": "A", "area": "North", "channels": [21], "planned": [30], "multiplexes": {"national": 21}, "note": "x"}]}
	assert errors("channel-plan", new) == []
	assert "transmitters" in errors("channel-plan", {**new, "transmitters": []})[0]


# --- the same values as the readers ---------------------------------------------------------------------------------------

def _line(name, kind=None):
	props = SCHEMAS[name]["properties"]["observations"]["items"].get("properties")
	return props or SCHEMAS[name]["$defs"][kind]["properties"]


def test_the_feeds_have_the_fields_and_statuses_of_the_reader():
	from dvbgen import feed
	assert set(_line("satellite-feed")) == feed.ALLOWED and _line("satellite-feed")["status"]["enum"] == list(status.STATUSES)
	for kind in network_feed.DELIVERIES:
		required, optional = network_feed.attributes(kind)
		assert set(_line("network-feed", kind)) == {"delivery", "network", "name", "tsid", "nid", "area", *required, *optional, *status.FIELDS}
		assert _line("network-feed", kind)["status"]["enum"] == list(status.STATUSES)


def test_the_receiver_description_has_the_fields_of_the_check():
	import sys
	sys.path.insert(0, str(ROOT / "scripts" / "checks"))
	import receiver_pr
	props = SCHEMAS["receiver"]["properties"]
	assert set(props) == receiver_pr.KEYS_REQUIRED | receiver_pr.KEYS_OPTIONAL
	assert set(SCHEMAS["receiver"]["required"]) == receiver_pr.KEYS_REQUIRED and set(props["tool"]["enum"]) == receiver_pr.TOOLS
	assert set(props["signal"]["items"]["properties"]) == receiver_pr.SIGNAL_KEYS
	rows = {r["properties"]["type"]["const"]: set(r["properties"]) - {"type"} for r in props["si"]["items"]["oneOf"]}
	assert rows == {t: {*receiver_si.IDS, *req, *opt} for t, (req, opt) in receiver_si.KEYS.items()}


def test_a_receiver_description_with_every_option():
	data = {**SCAN, "tuner": "Vuplus DVB-S2X", "opt_in": ["cable"], "cable": {"country": "NL", "provider": "Ziggo"},
		"signal": [{"pos": 192, "freq": 10744000, "pol": 0, "sr": 22000000, "lock": 1, "snr": 12.5, "sig": 85, "ber": 0}],
		"si": [{"type": "c", "tsid": 1, "onid": 1, "nid": 1, "freq": 474000, "sr": 6875000, "fec": 0, "mod": 5}]}
	assert errors("receiver", data) == []
	assert errors("receiver", {**data, "opt_in": ["terrestrial"]}) and errors("receiver", {**data, "format": 1})
	assert errors("receiver", SCAN) == [] and errors("receiver", {k: v for k, v in SCAN.items() if k != "dishes"})
	assert errors("receiver-account", {"id": 1, "login": "example"}) == [] and errors("receiver-account", {"id": "1", "login": "example"})
	assert errors("receiver", {**data, "si": [{**data["si"][0], "type": "s"}]})


@pytest.mark.parametrize("kind", [d.key for d in deliveries.DELIVERIES])
def test_the_corrections_have_the_fields_of_the_reader(kind):
	"""Every kind has its own frequency field, atsc frequency_hz."""
	fields = corrections._fields(kind)
	assert set(fields) <= set(SCHEMAS["corrections"]["$defs"]["correction"]["properties"]["transponder"]["properties"])
	where = {"position": 192} if corrections.WHERE[kind] == "position" else {"network": "US-allchannelsscanlist"}
	entry = {"action": "add", **where, "transponder": {k: 1 for k in fields}, "reason": "wrong", "evidence": "a scan"}
	data = {"about": "x", "format": 1, "corrections": [entry]}
	assert errors("corrections", data) == [] and corrections.check(copy.deepcopy(data), kind)
	assert errors("corrections", {**data, "corrections": [{**entry, "transponder": {"modulation": 1}}]})


# --- what the generator writes --------------------------------------------------------------------------------------------

def test_the_files_of_the_website_follow_their_schema(draft):  # noqa: F811
	files = sorted(draft.rglob("*/*.json"))
	assert files
	for p in files:
		assert errors("tuning-list-sources" if "sources" in p.parts else "tuning-list", json.loads(p.read_text(encoding="utf-8"))) == [], p.name


def test_the_services_follow_their_schema():
	data = json.loads(json.dumps(only(build([obs("lyngsat"), obs("kingofsat")]))))
	assert data["format"] == services.FORMAT and errors("services", data) == []
