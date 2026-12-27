"""curated/cables/operators.json and curated/terrestrial/operators.json: the rules, network keys as the generator makes them, and
the section of the report with what a run has and the lists do not (docs/sources/operators.md)."""
import copy
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "cables-terrestrial" / "operators.py"
sys.path.insert(0, str(ROOT))

from dvbgen.networks import network_key  # noqa: E402


def _module():
	spec = importlib.util.spec_from_file_location("cable_terrestrial_operators", SCRIPT)
	m = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(m)
	return m


m = _module()


def _lists():
	return {d: m.load(d) for d in m.DELIVERIES}


def _entries(delivery, lists=None):
	lists = lists or _lists()
	return [(cc, e) for cc, v in lists[delivery]["countries"].items() for e in v]


def test_lists_follow_the_schema():
	lists = _lists()
	for delivery in ("cable", "terrestrial"):
		assert m.problems(delivery, lists[delivery]) == []
		assert _entries(delivery, lists)


def test_keys_are_the_keys_of_the_generator():
	"""key = network_key(country, name), the "<ISO2>-<compact name>" CableRules/TerrestrialRules group by."""
	for delivery in ("cable", "terrestrial"):
		for cc, e in _entries(delivery):
			assert e["key"] == network_key(cc, e["name"])
			for k in e.get("other_keys", []):
				assert m.KEY.match(k) and k.startswith(cc + "-")


def _bad(delivery, change):
	data = copy.deepcopy(m.load(delivery))
	change(data["countries"])
	return m.problems(delivery, data)


def test_schema_errors_are_found():
	first = lambda cs: next(iter(cs.values()))[0]  # noqa: E731
	assert any("ISO 3166-1" in p for p in _bad("cable", lambda cs: cs.update({"ZZ": cs[next(iter(cs))]})))
	assert any("ISO 3166-1" in p for p in _bad("cable", lambda cs: cs.update({"XX": cs[next(iter(cs))]})))
	assert any("used 2 times" in p for p in _bad("cable", lambda cs: next(iter(cs.values())).append(copy.deepcopy(first(cs)))))
	assert any("https" in p for p in _bad("cable", lambda cs: first(cs)["pages"][0].update(url="http://example.com/")))
	assert any("the generator makes" in p for p in _bad("cable", lambda cs: first(cs).update(key="AT-somethingelse")))
	assert any("not a network key" in p for p in _bad("cable", lambda cs: first(cs).update(other_keys=["Z-Bad Key"])))
	assert any("not a network key" in p for p in _bad("cable", lambda cs: first(cs).update(other_keys=["NL-ziggo2"])
		if next(iter(cs)) != "NL" else None))
	assert any("reachable_from_actions" in p for p in _bad("terrestrial",
		lambda cs: first(cs)["pages"][0].update(reachable_from_actions="maybe")))
	assert any("role" in p for p in _bad("terrestrial", lambda cs: first(cs).update(role="owner")))
	assert any("robots.txt" in p for p in _bad("cable", lambda cs: first(cs)["pages"][0].update(access="robots.txt",
		reachable_from_actions="unknown")))
	assert any("checked" in p for p in _bad("cable", lambda cs: first(cs)["pages"][0].update(checked="14-12-2026")))
	# how the maintainers get a page is no part of the list
	assert any("browser" in p for p in _bad("terrestrial", lambda cs: first(cs)["pages"][0].update(browser={"frequency": "monthly"})))
	# the access of a page only reachable from some countries
	assert not [p for p in _bad("terrestrial", lambda cs: first(cs)["pages"][0].update(reachable_from_actions="no", access="geo filter")) if "access" in p]


def test_what_the_workflow_reads_and_what_the_maintainers_deliver():
	"""ČTÚ (bot check from GitHub Actions) and RTRS (Russia: its sites answer only addresses of some countries) are delivered by the
	maintainers. Teracom is fetched by the workflow; never the old data address /api/ (robots.txt disallows it)."""
	pages = {e["key"]: e["pages"] for es in m.load("terrestrial")["countries"].values() for e in es}
	ctu, = pages["CZ-ctu"]
	assert ctu["reachable_from_actions"] == "no" and ctu["access"] == "bot protection"
	rtrs, = pages["RU-rtrs"]
	assert rtrs["reachable_from_actions"] == "no" and rtrs["access"] == "geo filter" and "РТРС" in rtrs["terms"]
	assert rtrs["url"] == "https://moscow.rtrs.ru/tv/efirnoe-televeshchanie/"
	teracom, = pages["SE-teracom"]
	assert teracom["reachable_from_actions"] == "yes" and "/api/" not in teracom["url"]


def test_not_listed_errors_are_found():
	def bad(change):
		data = copy.deepcopy(m.load("cable"))
		data["not_listed"] = {"NL-somethingunknown": "no official page"}
		change(data)
		return m.problems("cable", data)
	assert bad(lambda d: None) == []
	assert any("no reason" in p for p in bad(lambda d: d["not_listed"].update({"NL-somethingunknown": " "})))
	assert any("not a network key" in p for p in bad(lambda d: d["not_listed"].update({"XX-all": "any country"})))
	assert any("alphabetical" in p for p in bad(lambda d: d.update(not_listed={"NL-b": "x", "NL-a": "x"})))
	first = next(iter(m.load("cable")["countries"].values()))[0]["key"]
	assert any("also the key" in p for p in bad(lambda d: d["not_listed"].update({first: "x"}) or
		d.update(not_listed=dict(sorted(d["not_listed"].items())))))
	# terrestrial: per country (regions are recognised per country), never a country that has an entry
	terr = copy.deepcopy(m.load("terrestrial"))
	missing = next(cc for cc in ("AL", "BY", "KZ", "MD", "RS") if cc not in terr["countries"])
	terr["not_listed"] = {missing: "no official list found"}
	assert m.problems("terrestrial", terr) == []
	terr["not_listed"] = {"NL-x": "x"}
	assert any("alpha-2" in p for p in m.problems("terrestrial", terr))
	listed = next(iter(terr["countries"]))
	terr["not_listed"] = {listed: "x"}
	assert any("has an entry" in p for p in m.problems("terrestrial", terr))


def test_not_listed_and_other_keys_are_known_networks():
	"""A key by hand is one cables.xml has or had (curated/cables/region-ids.json has every one of them), and not_listed is
	never one a provider has."""
	data = m.load("cable")
	regions = json.loads((ROOT / "curated" / "cables" / "region-ids.json").read_text(encoding="utf-8"))["regions"]
	known = {k for r in regions for k in [r["key"], *r.get("former_keys", [])]}
	for k in data.get("not_listed", {}):
		assert k in known and not m.recognised("cable", k, data), k
	for cc, e in _entries("cable"):
		assert set(e.get("other_keys", [])) <= known, e["name"]


def test_every_listed_provider_is_recognised():
	lists = _lists()
	for cc, e in _entries("cable", lists):
		for k in [e["key"]] + e.get("other_keys", []):
			assert m.recognised("cable", k, lists["cable"])
	assert m.recognised("cable", "XX-cablebruteforceall", lists["cable"])  # for any country: no provider
	assert not m.recognised("cable", "NL-somethingunknown", lists["cable"])
	for cc, e in _entries("terrestrial", lists):
		assert m.recognised("terrestrial", network_key(cc, "Some Region"), lists["terrestrial"])


DATA = {"countries": {"NL": [{"name": "Ziggo", "key": "NL-ziggo", "other_keys": ["NL-upc", "NL-old"]}]},
	"not_listed": {"NL-camping": "no official page", "NL-gone": "unknown"}}


def _regions(*names, **more):
	return [{"key": k, "name": n, **more} for k, n in names]


def test_the_report_has_the_providers_the_list_does_not_have():
	regions = _regions(("NL-ziggo", "Ziggo"), ("NL-upc", "UPC"), ("NL-new", "New | <b>"), ("NL-camping", "Camping"), ("XX-all", "All")) \
		+ _regions(("NL-left", "Left"), kept=True)  # only there for the retention
	text = "\n".join(m.coverage("cable", DATA, regions))
	assert text.startswith("### Cable: not in the list of operators (1)\n")
	assert "knows 2 of the 4 providers" in text and "| `NL-new` | New \\| &lt;b&gt; |" in text
	assert "| `NL-camping` | Camping | no official page |" in text and "NL-left" not in text and "XX-all" not in text
	assert "no longer needed there (gone, or recognised now): `NL-gone`." in text and "no longer in this list: `NL-old`." in text


def test_the_report_has_the_countries_without_an_operator():
	data = {"countries": {"NL": [{"name": "Digitenne", "key": "NL-digitenne"}]}}
	regions = _regions(("NL-lopik", "Lopik"), ("DE-berlin", "Berlin"), ("DE-koeln", "Köln"))
	text = "\n".join(m.coverage("terrestrial", data, regions))
	assert text.startswith("### Terrestrial: not in the list of operators (1)\n") and "| `DE` | Germany, 2 regions |" in text
	assert "knows 1 of the 2 countries" in text


def test_the_command_line(tmp_path):
	assert subprocess.run([sys.executable, str(SCRIPT)]).returncode == 0
	path = tmp_path / "cables-regions.json"
	path.write_text(json.dumps({"regions": _regions(("NL-new", "New"))}))
	r = subprocess.run([sys.executable, str(SCRIPT), "--coverage", "cable", str(path)], capture_output=True, text=True)
	assert r.returncode == 0 and "\n### Cable: not in the list of operators (1)\n" in r.stdout
	assert subprocess.run([sys.executable, str(SCRIPT), "--snapshot"], capture_output=True).returncode == 2
