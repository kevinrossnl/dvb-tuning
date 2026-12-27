"""The command lines of small scripts run in process (their branches were only reached through compare.sh in
a copy of the repository, where coverage does not count them): scripts/checks/denylist.py,
scripts/checks/enigma2_parse.py and scripts/satellites/keep_missing.py."""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "tests" / "data"
HEAD = '<?xml version="1.0" encoding="UTF-8"?>\n<!--\n\tFile created on today\n-->\n<satellites>\n'
TP = '\t\t<transponder frequency="{f}" symbol_rate="22000000" polarization="0" fec_inner="5" system="0" modulation="1" />\n'


def script(name):
	spec = importlib.util.spec_from_file_location(name.replace("/", "_").replace("-", "_")[:-3], ROOT / "scripts" / name)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


def satellites_xml(*freqs, position=192):
	return (HEAD + f'\t<sat name="19.2E Astra" flags="1" position="{position}">\n' + "".join(TP.format(f=f) for f in freqs)
		+ "\t</sat>\n</satellites>\n")


# --- denylist.py ----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("data, why", [
	([1], "JSON object"), ({"accounts": []}, "must be objects"), ({"accounts": {"Mallory": {}}}, "no GitHub account id"),
	({"accounts": {"0": {}}}, "no GitHub account id"), ({"receivers": {"4242": {}}}, "<GitHub account id>/<receiver>"),
])
def test_the_denylist_refuses_a_wrong_file(data, why):
	deny = script("checks/denylist.py")
	with pytest.raises(ValueError, match=why.replace("/", ".")):
		deny.Denylist(data)
	assert deny.Denylist.parse("").accounts == set() and deny.Denylist.parse("  \n").receivers == set()


def test_the_denylist_filter_leaves_out_blocked_accounts_and_receivers(tmp_path, capsys):
	deny = script("checks/denylist.py")
	path = tmp_path / "denylist.json"
	path.write_text(json.dumps({"accounts": {"666": {"login": "mallory"}}, "receivers": {"4242/Attic": {"login": "anna"}}}))
	files = []
	for folder, account_id, receiver in (("mallory", 666, "box"), ("anna", 4242, "attic"), ("anna", 4242, "box"), ("bob", None, "box")):
		(tmp_path / folder).mkdir(exist_ok=True)
		if account_id:
			(tmp_path / folder / "account.json").write_text(json.dumps({"id": account_id, "login": folder}))
		files.append(str(tmp_path / folder / f"{receiver}.lamedb5"))
	(tmp_path / "bob" / "account.json").write_text('{"id": true}')  # not a valid id: unknown, so not blocked
	assert deny.main(["filter", "--denylist", str(path)] + files) == 0
	assert capsys.readouterr().out.split() == [files[2], files[3]]
	assert deny.main([]) == 2 and deny.main(["other"]) == 2
	assert deny.Denylist.load(tmp_path / "missing.json").blocked("x", "y", 1) is False


# --- enigma2_parse.py -----------------------------------------------------------------------------------------------

def test_enigma2_parse_exit_codes(tmp_path, capsys):
	parse = script("checks/enigma2_parse.py")
	good = tmp_path / "satellites.xml"
	good.write_text(satellites_xml(10714000, 10729000))
	assert parse.main([str(good)]) == 0 and "exactly as meant" in capsys.readouterr().out
	model = tmp_path / "model.xml"
	model.write_text(satellites_xml(10714000))  # the model has one transponder fewer: a difference
	assert parse.main([str(good), "--model", str(model)]) == 1 and "would not read it as meant" in capsys.readouterr().out
	broken = tmp_path / "broken.xml"
	broken.write_text("<satellites><sat")
	assert parse.main([str(broken)]) == 1
	cables = tmp_path / "cables.xml"
	cables.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<cables>\n\t<cable name="Kabel X" flags="9" countrycode="DEU">\n'
		'\t\t<transponder frequency="306000" symbol_rate="6900000" fec_inner="0" modulation="5" />\n\t</cable>\n</cables>\n')
	assert parse.main([str(cables)]) == 0
	assert parse.main([str(cables), "--model", str(tmp_path / "missing.xml")]) == 1  # a missing model: no traceback
	assert parse.main([str(good), "--model", str(tmp_path / "missing.xml")]) == 1
	assert parse.main([]) == 2


# --- keep_missing.py ------------------------------------------------------------------------------------------------

def test_keep_missing_keeps_a_missing_transponder_then_removes_it(tmp_path, capsys):
	keep = script("satellites/keep_missing.py")
	out = tmp_path / "out"
	out.mkdir()
	previous = tmp_path / "previous.xml"
	previous.write_text(satellites_xml(10714000, 10729000))
	(out / "satellites.xml").write_text(satellites_xml(10714000))
	(out / "README.md").write_text("# Report\n")
	(out / "satellites-provenance.json").write_text("[]")
	state = tmp_path / "state.json"
	for day, kept in (("2026-12-18", True), ("2026-12-19", True), ("2026-12-20", False)):
		assert keep.main(["apply", str(out), "--previous", str(previous), "--state", str(state), "--days", "3", "--today", day]) == 0
		xml = (out / "satellites.xml").read_text()
		assert ("10729000" in xml) is kept, day
		state.write_text((out / "satellites-retention.json").read_text())
		previous.write_text(xml)
		(out / "satellites.xml").write_text(satellites_xml(10714000))
	assert "removed 1 after 3 days" in capsys.readouterr().out
	assert "Kept for now" in (out / "README.md").read_text()
	prov = json.loads((out / "satellites-provenance.json").read_text())
	assert prov and prov[0]["sources"] == [] and prov[0]["kept_days"] >= 1
	(out / "satellites-changes.json").write_text("{}")
	assert keep.main(["annotate", str(out)]) == 0
	changes = json.loads((out / "satellites-changes.json").read_text())
	assert changes["remove_after_days"] == 3 and "kept" in changes
	assert keep.main([]) == 2 and keep.main(["other", str(out)]) == 2


def test_keep_missing_without_a_previous_version_keeps_nothing(tmp_path, monkeypatch):
	keep = script("satellites/keep_missing.py")
	out = tmp_path / "out"
	out.mkdir()
	(out / "satellites.xml").write_text(satellites_xml(10714000))
	monkeypatch.setenv("REMOVE_AFTER_DAYS", "5")
	assert keep.main(["apply", str(out), "--previous", str(tmp_path / "missing.xml")]) == 0
	state = json.loads((out / "satellites-retention.json").read_text())
	assert state["kept"] == [] and state["removed"] == []


# --- services.py: every rule of validate() --------------------------------------------------------------------------

def services_json():
	from dvbgen import namespace
	ns = namespace.text(namespace.satellite_hash(192, 11229000, 1))
	service = {"sid": 1, "type": 1, "name": "Das Erste", "provider": "ARD", "lcn": 1, "first_seen": "2026-12-01",
		"last_seen": "2026-12-20", "confirmations": {}}
	return {"delivery": "satellite", "group": "19.2E", "generated": "2026-12-20", "summary": {},
		"transponders": [{"namespace": ns, "tsid": 1, "onid": 1, "position": 192, "frequency": 11229000, "polarization": "V",
			"symbol_rate": 22000000, "services": [service]}]}


def change(path, value):
	data = services_json()
	target = data
	for key in path[:-1]:
		target = target[key]
	if value is KeyError:
		del target[path[-1]]
	else:
		target[path[-1]] = value
	return data


@pytest.mark.parametrize("path, value, why", [
	(("group",), "28.2E", "do not match the folder"),
	(("generated",), "20-12-2026", "generated must be a date"),
	(("summary",), KeyError, "summary is missing"),
	(("transponders",), [], "non-empty list"),
	(("transponders", 0, "namespace"), "XYZ", "8 lower-case hex"),
	(("transponders", 0, "tsid"), 70000, "tsid and onid"),
	(("transponders", 0, "polarization"), "Q", "polarization or symbol_rate"),
	(("transponders", 0, "namespace"), "00c00000", "is not what enigma2 computes"),
	(("transponders", 0, "services"), [], "services must be a non-empty list"),
	(("transponders", 0, "services", 0, "sid"), 0, "sid or type invalid"),
	(("transponders", 0, "services", 0, "name"), 'a"b', "is not stored as written"),
	(("transponders", 0, "services", 0, "lcn"), -1, "lcn invalid"),
	(("transponders", 0, "services", 0, "first_seen"), None, "first_seen must be a date"),
	(("transponders", 0, "services", 0, "confirmations"), KeyError, "confirmations missing"),
])
def test_services_json_rules(path, value, why):
	check = script("checks/services.py")
	assert check.validate(services_json(), "satellite", "19.2e") == []
	problems = check.validate(change(path, value), "satellite", "19.2e")
	assert any(why in p for p in problems), problems


def test_services_json_of_cable_and_terrestrial_namespaces_and_folder_names():
	check = script("checks/services.py")
	for delivery, group, prefix in (("cable", "DE-Kabel", "ffff"), ("terrestrial", "NL-all", "eeee")):
		data = services_json()
		data.update(delivery=delivery, group=group)
		tp = data["transponders"][0]
		tp["namespace"] = "00000001"
		assert any(f"namespace starts with {prefix}" in p for p in check.validate(data, delivery, group))
	data = services_json()
	data["group"] = "nowhere"
	assert any("is not valid" in p for p in check.validate(data, "satellite", "nowhere"))
