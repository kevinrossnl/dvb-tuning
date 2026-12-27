"""The lists per country and per position (dvbgen/parts.py, docs/how-it-works/lists-per-country.md): every part a complete
file, the common part and the countries in the order of the index give back the full list byte for byte, index.json in
the fixed layout the shell client reads with grep and sed, the full list frozen above the limit of the receivers (the
parts stay current, the run does not stop), the brake per country of scripts/checks/previous.py, and the layout and
the published check that accept the parts."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from dvbgen import layout, networks, parts, published
from dvbgen.model import CABLE, TERRESTRIAL, CableTransponder, Network, TerrestrialTransponder

ROOT = Path(__file__).resolve().parents[2]
PREVIOUS = ROOT / "scripts" / "checks" / "previous.py"
VERSION = ROOT / "scripts" / "results" / "version.py"
CREATED = "Saturday, 19th of December 2026 23:56:58 [UTC]"


def terrestrial(per_country=None):
	"""A terrestrial.xml in the generator's layout: two regions without a country, then the countries (alpha-3 order)."""
	per_country = per_country or {"DEU": 12, "NLD": 11}
	nets = [Network("XX-default", "Default", "", 5, [TerrestrialTransponder(474000000), TerrestrialTransponder(482000000)]),
		Network("XX-europe", "Europe: DVB-T/T2", "", 5, [TerrestrialTransponder(490000000)])]
	for alpha3 in sorted(per_country):
		for n in range(per_country[alpha3]):
			nets.append(Network("%s-r%d" % (alpha3[:2], n), "%s region %d" % (alpha3, n), alpha3, 5,
				[TerrestrialTransponder(474000000 + 8000000 * (n % 30))]))
	return networks.write(TERRESTRIAL, nets, header="File created on " + CREATED)


def cables():
	nets = [Network("XX-cbf-all", "CableBruteforce All", "", 9, [CableTransponder(114000, 6900000)]),
		Network("XX-cbf-kurz", "CableBruteforce Kurz", "", 9, [CableTransponder(306000, 6900000)])]
	for alpha3, count in (("AUT", 3), ("DEU", 4), ("NLD", 2)):
		for n in range(count):
			nets.append(Network("%s-p%d" % (alpha3[:2], n), "%s provider %d" % (alpha3, n), alpha3, 9,
				[CableTransponder(113000 + 8000 * n, 6900000)]))
	return networks.write(CABLE, nets, header="File created on " + CREATED)


def satellites(positions=(-300, 130, 192, 235)):
	out = ['<?xml version="1.0" encoding="UTF-8"?>', "<!--", "\tFile created on " + CREATED, "-->", "<satellites>"]
	for pos in positions:
		out.append('\t<sat name="%s Test" flags="1" position="%d">' % (parts.position_code(pos).upper(), pos))
		out.append('\t\t<transponder frequency="11%03d000" symbol_rate="27500000" polarization="0" fec_inner="3" system="0" modulation="1" />' % (abs(pos) % 1000))
		out.append("\t</sat>")
	out.append("</satellites>")
	return "\n".join(out) + "\n"


def results(tmp_path, terr=None):
	out = tmp_path / "out"
	folder = out / "formats" / "enigma2"
	folder.mkdir(parents=True)
	(folder / "terrestrial.xml").write_text(terr or terrestrial(), encoding="utf-8")
	(folder / "cables.xml").write_text(cables(), encoding="utf-8")
	(folder / "satellites.xml").write_text(satellites(), encoding="utf-8")
	(out / "README.md").write_text("# Results\n\nWhat this run made.\n", encoding="utf-8")
	(out / "CHANGES.md").write_text("Last change: now.\n", encoding="utf-8")
	return out


def test_the_parts_give_back_the_full_list_byte_for_byte():
	for kind, text in (("terrestrial", terrestrial()), ("cables", cables()), ("satellites", satellites())):
		found = parts.make_parts(text, kind)
		assert parts.merge([p["data"] for p in found if p["group"] != "common-short"]) == text.encode()
		for p in found:  # every part a complete file of its kind
			head, blocks, tail = parts.split(p["data"].decode(), kind)
			assert head.startswith('<?xml version="1.0" encoding="UTF-8"?>') and CREATED in head and len(blocks) == p["networks"]


def test_countries_in_alpha3_order_after_the_common_part_and_the_short_search_list():
	found = parts.make_parts(cables(), "cables")
	assert [p["code"] for p in found] == ["_common", "_common-short", "at", "de", "nl"]
	short = found[1]
	assert short["names"] == ["CableBruteforce Kurz"] and short["group"] == "common-short"
	assert [p["code"] for p in parts.make_parts(terrestrial(), "terrestrial")] == ["_common", "de", "nl"]
	assert [p["code"] for p in parts.make_parts(satellites(), "satellites")] == ["30.0w", "13.0e", "19.2e", "23.5e"]


def test_an_unexpected_layout_is_refused():
	with pytest.raises(ValueError):
		parts.split('<?xml version="1.0"?>\n<locations><terrestrial name="x"/></locations>\n', "terrestrial")


def test_write_the_index_in_its_fixed_layout_and_check_it(tmp_path):
	out = results(tmp_path)
	index = parts.write(str(out), say=lambda text: None)
	folder = out / "formats" / "enigma2"
	text = (folder / "index.json").read_text(encoding="utf-8")
	assert parts.contract_problems(text) == []
	assert index["lists"]["terrestrial"]["frozen"] is False
	assert index["neighbours"]["de"] == ["at", "nl"] and index["zones"]["Europe/Amsterdam"] == "nl"
	# the shell client: one grep per kind, one sed per field
	lines = [l for l in text.splitlines() if '"kind": "terrestrial"' in l]
	assert len(lines) == 3
	paths = [re.sub(r'.*"path": "([^"]*)".*', r"\1", l) for l in lines]
	assert paths == ["terrestrial/_common.xml", "terrestrial/de.xml", "terrestrial/nl.xml"]
	nl = next(l for l in lines if '"code": "nl"' in l)
	assert re.sub(r'.*"networks": ([0-9]*).*', r"\1", nl) == "11"
	subprocess.run([sys.executable, str(VERSION), "sums", str(out)], check=True)
	sums = (folder / "SHA256SUMS").read_text()
	assert "  terrestrial/nl.xml\n" in sums and "  index.json\n" in sums and "  satellites/19.2e.xml\n" in sums
	assert parts.check(str(out)) == []
	assert layout.check(str(out)) == []
	assert [f.text for f in published.check_parts(str(out))] == []


def test_the_check_finds_a_changed_part_and_a_broken_contract(tmp_path):
	out = results(tmp_path)
	parts.write(str(out), say=lambda text: None)
	subprocess.run([sys.executable, str(VERSION), "sums", str(out)], check=True)
	folder = out / "formats" / "enigma2"
	nl = folder / "terrestrial" / "nl.xml"
	nl.write_text(nl.read_text().replace("NLD region 3", "NLD region X"))
	found = parts.check(str(out))
	assert any("terrestrial/nl.xml: checksum or size" in p for p in found)
	assert any("do not give back the current terrestrial.xml" in p for p in found)
	text = (folder / "index.json").read_text()
	(folder / "index.json").write_text(text.replace(', "path": "terrestrial/de.xml"', ',\n "path": "terrestrial/de.xml"'))
	assert parts.check(str(out))  # no longer one part per line


def test_layout_refuses_a_stray_file_among_the_parts(tmp_path):
	out = results(tmp_path)
	parts.write(str(out), say=lambda text: None)
	(out / "formats" / "enigma2" / "terrestrial" / "notes.txt").write_text("x")
	assert any("terrestrial/notes.txt" in p for p in layout.check(str(out)))


def test_a_full_list_above_the_limit_is_frozen_and_the_parts_stay_current(tmp_path, monkeypatch):
	old = terrestrial({"DEU": 12, "NLD": 11})
	new = terrestrial({"DEU": 40, "NLD": 11})
	monkeypatch.setattr(parts, "LIMIT", (len(old) + len(new)) // 2)
	out = results(tmp_path, new)
	previous = tmp_path / "open"
	previous.mkdir()
	(previous / "previous-terrestrial.xml").write_text(old, encoding="utf-8")
	said = []
	index = parts.write(str(out), str(previous), say=said.append)
	folder = out / "formats" / "enigma2"
	entry = index["lists"]["terrestrial"]
	assert (folder / "terrestrial.xml").read_text() == old  # frozen for the older clients
	assert entry["frozen"] is True and entry["frozen_created"] == CREATED and entry["networks"] == 25
	assert entry["current_networks"] == 53 and entry["current_bytes"] == len(new.encode())
	assert parts.current_list(str(out), "terrestrial") == new.encode()
	assert any("above" in s for s in said)
	assert "terrestrial.xml is frozen" in (out / "README.md").read_text().split("\n")[2]
	assert (out / "README.md").read_text().startswith("# Results\n")
	assert "terrestrial.xml is frozen" in (out / "CHANGES.md").read_text().split("\n")[0]
	subprocess.run([sys.executable, str(VERSION), "sums", str(out)], check=True)
	assert parts.check(str(out)) == []
	monkeypatch.setitem(published.LIST_LIMITS, "formats/enigma2/terrestrial.xml", parts.LIMIT)
	sizes = published.check_list_sizes(str(out))
	assert [f.level for f in sizes if "terrestrial.xml" in f.text] == ["warning"]
	# the next run: the previous version is the current one (the parts put together), the frozen file stays
	again = tmp_path / "open2"
	again.mkdir()
	assert parts.rebuild_previous(str(folder), str(again), say=lambda text: None) == ["terrestrial"]
	assert (again / "previous-terrestrial.xml").read_text() == new
	assert (again / "frozen-terrestrial.xml").read_text() == old
	assert parts.frozen_source(str(again), "terrestrial") == str(again / "frozen-terrestrial.xml")


def test_without_a_version_below_the_limit_nothing_is_frozen(tmp_path, monkeypatch):
	monkeypatch.setattr(parts, "LIMIT", 100)
	out = results(tmp_path)
	said = []
	index = parts.write(str(out), None, say=said.append)
	assert index["lists"]["terrestrial"]["frozen"] is False and any(s.startswith("error:") for s in said)


def test_a_network_new_in_the_common_part_is_reported(tmp_path):
	out = results(tmp_path, terrestrial().replace("<locations>\n", "<locations>\n" + PLAN, 1))
	parts.write(str(out), say=lambda text: None)
	previous = tmp_path / "open"
	previous.mkdir()
	parts.rebuild_previous(str(out / "formats" / "enigma2"), str(previous), say=lambda text: None)
	more = terrestrial().replace("<locations>\n", "<locations>\n" + PLAN, 1).replace('\t<terrestrial name="Default"', '\t<terrestrial name="Somewhere new" flags="5">\n'
		'\t\t<transponder centre_frequency="474000000" bandwidth="0" constellation="3" />\n\t</terrestrial>\n'
		'\t<terrestrial name="Default"')
	out2 = results(tmp_path / "b", more)
	said = []
	parts.write(str(out2), str(previous), say=said.append)
	assert any("Somewhere new is new in the common part" in s for s in said)


def test_brake_per_country():
	old = terrestrial({"DEU": 60, "NLD": 20})
	assert parts.country_losses(terrestrial({"DEU": 60, "NLD": 15}), old, "terrestrial") == [("NL", 5, 20)]
	assert parts.country_losses(terrestrial({"DEU": 60, "NLD": 16}), old, "terrestrial") == []  # 4 < 5
	assert parts.country_losses(terrestrial({"DEU": 55, "NLD": 20}), old, "terrestrial") == []  # 5 of 60 < 10 %


PLAN = '\t<channelplan id="europe">\n\t\t<channel number="21" frequency="474000000" />\n\t</channelplan>\n'


def test_the_brake_per_country_knows_the_channel_plans_and_the_names_of_before():
	"""A renamed region is no lost one, and a channel plan is no region."""
	old = terrestrial({"DEU": 60, "NLD": 20})
	new = old.replace("<locations>\n", "<locations>\n" + PLAN, 1)
	for n in range(20):
		new = new.replace(f'name="NLD region {n}"', f'name="Place {n}" oldnames="x|NLD region {n}"')
	assert parts.country_losses(new, old, "terrestrial") == [] and parts.country_losses(new, new, "terrestrial") == []
	assert parts.country_losses(new.replace("oldnames", "others"), old, "terrestrial") == [("NL", 20, 20)]


def test_previous_check_stops_a_country_that_empties_and_force_publishes(tmp_path):
	old = tmp_path / "previous-terrestrial.xml"
	new = tmp_path / "terrestrial.xml"
	old.write_text(terrestrial({"DEU": 120, "NLD": 20}), encoding="utf-8")
	new.write_text(terrestrial({"DEU": 120, "NLD": 14}), encoding="utf-8")  # 6 of 142 overall: within the 10 %
	after_launch = dict(os.environ, LAUNCH_FILE=os.devnull)  # the check as after the launch (curated/launch.json)
	r = subprocess.run([sys.executable, str(PREVIOUS), str(new), str(old)], capture_output=True, text=True, env=after_launch)
	assert r.returncode == 1 and "6 of the 20 regions of NL missing" in r.stdout
	r = subprocess.run([sys.executable, str(PREVIOUS), str(new), str(old), "--force"], capture_output=True, text=True,
		env=after_launch)
	assert r.returncode == 0


def test_previous_check_lets_a_list_above_the_limit_through_for_freezing(tmp_path):
	big = terrestrial({"DEU": 120, "NLD": 20})
	pad = "\t<!-- %s -->\n" % ("x" * 1000)
	new = tmp_path / "terrestrial.xml"
	new.write_text(big.replace("<locations>\n", "<locations>\n" + pad * 2200, 1), encoding="utf-8")
	assert new.stat().st_size > 2 * 1024 * 1024
	r = subprocess.run([sys.executable, str(PREVIOUS), str(new)], capture_output=True, text=True)
	assert r.returncode == 0, r.stdout + r.stderr
	assert "stays frozen" in r.stdout


def test_layout_script_writes_the_parts(tmp_path):
	out = results(tmp_path)
	r = subprocess.run([sys.executable, str(ROOT / "scripts" / "results" / "layout.py"), str(out), "--previous", str(tmp_path)],
		capture_output=True, text=True)
	assert r.returncode == 0, r.stderr
	assert (out / "formats" / "enigma2" / "index.json").exists() and "parts per country" in r.stdout


def test_neighbours_are_symmetric():
	near = parts.countries.plugin.NEIGHBOURS
	assert all(a in near[b] for a, bs in near.items() for b in bs)
	assert near["NL"] == ("BE", "DE") and "AX" in near["FI"]


@pytest.mark.parametrize("bad", ["../formats/x.xml", "/etc/x.xml", "terrestrial/../../x.xml", "terrestrial/de.txt",
	"terrestrial/sub/de.xml", "other/de.xml", 7])
def test_an_index_with_a_part_outside_the_lists_is_refused(bad):
	"""index.json of an earlier run (the results branch) names the files of the parts: only <kind>/<name>.xml."""
	good = {"format": parts.FORMAT, "parts": [{"kind": "terrestrial", "path": "terrestrial/de.xml"},
		{"kind": "satellites", "path": "satellites/19.2e.xml"}, {"kind": "cables", "path": "cables/_common-short.xml"}]}
	assert parts.load_index(json.dumps(good)) == good
	with pytest.raises(ValueError, match="path"):
		parts.load_index(json.dumps(dict(good, parts=good["parts"] + [{"kind": "terrestrial", "path": bad}])))
