"""The kinds of lists in one place (dvbgen/deliveries.py): every module reads the names, files and folders of satellite,
cable and terrestrial from it, an unknown kind is an error everywhere, and no code takes "every other kind" for
terrestrial."""
import ast
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from dvbgen import (changes, checks, combine, corrections, dataset, deliveries, history, layout, model, namespace, network_changes,
	networks, outputs, parts, plausibility, published, readmes, report, search_data,
	services, site, source_quality)
from dvbgen.formats import dvbv5, enigma2, lamedb5, networkxml, neutrino, registry, vdr
from dvbgen.official import common, compare, network_feed, vote
from dvbgen.sources import dtv_scan_tables, lamedb

ROOT = Path(__file__).resolve().parents[2]
OTHER = "isdb"  # a kind this project does not have


def test_the_kinds_and_their_names():
	assert deliveries.KEYS == ("satellite", "cable", "terrestrial", "atsc")
	assert deliveries.FOLDERS == ("satellites", "cables", "terrestrial", "atsc")
	assert deliveries.FILES == ("satellites.xml", "cables.xml", "terrestrial.xml", "atsc.xml")
	assert deliveries.NETWORK_KEYS == ("cable", "terrestrial", "atsc")
	assert deliveries.get("terrestrial").root == "locations" and deliveries.by_folder("cables").key == "cable"
	assert deliveries.by_file("cables.xml").letter == "c"
	assert deliveries.values("unit", networks=True) == {"cable": "provider", "terrestrial": "region", "atsc": "list"}


def test_every_table_has_every_kind():
	every, nets = set(deliveries.KEYS), set(deliveries.NETWORK_KEYS)
	assert model.DELIVERY_SYSTEMS == deliveries.KEYS and set(model.FOLDERS) == every
	for table in (combine.DELIVERY_RULES, outputs.OUTPUTS, outputs.ENIGMA2_PATHS, enigma2.READERS, corrections.MAKE,
			corrections.REMOVE_NEEDS, dataset.VALUES, search_data.LINE_COLUMNS,
			source_quality.TITLES):
		assert set(table) == every
	for table in (networks.VALUE_NAMES, checks.FREQUENCY_LIMITS, checks.NETWORK_INTRO, networkxml.MAKE,
			networkxml.ROOT, network_changes.FREQUENCY, history.NETWORK_FILES, site.WHAT):
		assert set(table) == nets
	for d in deliveries.DELIVERIES:
		assert outputs.OUTPUTS[d.key].filename == d.filename
		assert d.filename in layout.LISTS
		assert (d.folder in parts.KINDS) == (d.folder in layout.PART_FOLDERS) == d.parts
		assert f"{d.folder}-retention.json" in published.JSON_FILES and f"{d.folder}-changes.json" in changes.CHANGES_FILES
	for d in deliveries.NETWORKS:
		fields = networkxml.MAKE[d.key].__dataclass_fields__
		assert d.frequency_field in fields and isinstance(d.default_flags, int)
	assert set(registry.get("enigma2").deliveries) == every
	assert set(readmes.GROUP) == set(readmes.UPLOADS) == {d.key for d in deliveries.DELIVERIES if d.uploads}
	assert set(lamedb.LETTER) == {d.key for d in deliveries.NETWORKS if d.uploads}


def test_the_feeds_of_official_sources_have_their_kinds_in_every_table():
	kinds = {"cable", "terrestrial", "atsc"}
	for table in (network_feed.DELIVERIES, common.FOLDERS, common.WEIGHTS, compare.COMPARED, compare.AUTO):
		assert set(table) == kinds
	assert common.FOLDERS == {"cable": "cables", "terrestrial": "terrestrial", "atsc": "atsc"}
	assert network_feed.Line("cable", "DE-x", "X", {"frequency": 394000}).frequency == 394000
	assert network_feed.Line("terrestrial", "DE-x", "X", {"centre_frequency": 474000000}).frequency == 474000


TP = model.TerrestrialTransponder(474000000)
NET = model.Network("DE-x", "X", "DEU", 5, [TP])
REFUSED = {
	"get": lambda: deliveries.get(OTHER),
	"by_folder": lambda: deliveries.by_folder(OTHER),
	"by_file": lambda: deliveries.by_file(OTHER + ".xml"),
	"pick": lambda: deliveries.pick(OTHER, {"cable": 1}),
	"rules_for": lambda: combine.rules_for(OTHER),
	"output_for": lambda: outputs.output_for(OTHER),
	"networks.write": lambda: networks.write(OTHER, [NET]),
	"networks.value_name": lambda: networks.value_name(OTHER, "system", 1),
	"networkxml.read": lambda: networkxml.read(os.devnull, OTHER),
	"networkxml.parse_layout": lambda: networkxml.parse_layout("", OTHER),
	"namespace.of": lambda: namespace.of(OTHER, 1, 1, frequency=1),
	"network_changes": lambda: network_changes._mhz(OTHER, 1),
	"plausibility": lambda: plausibility.networks([NET], OTHER),
	"services": lambda: services._namespaces([services.Entry(OTHER, "x", 0, TP, 1, 1, [])]),
	"report.detail_name": lambda: report.detail_name(OTHER, "## A", "", ""),
	"dtv-scan-tables": lambda: dtv_scan_tables.parse_network_file("", "de-Berlin", "x", OTHER),
	"lamedb": lambda: lamedb.other_transponder("a", "474000000:0:0:0"),
	"dvbv5.export_networks": lambda: dvbv5.export_networks([NET], OTHER),
	"dvbv5.services": lambda: dvbv5._transponder_lines(OTHER, {}),
	"lamedb5": lambda: lamedb5.frontend_line(OTHER, {}),
	"lamedb5.expected": lambda: lamedb5.expected_frontend(OTHER, {}),
	"vdr.network_lines": lambda: vdr.network_lines(NET, OTHER),
	"vdr.services": lambda: vdr.service_channels({"delivery": OTHER, "transponders": [{}]}),
	"official feed": lambda: network_feed.attributes(OTHER),
	"official feed line": lambda: network_feed.Line(OTHER, "DE-x", "X", {"frequency": 1}).frequency,
	"official feed, a kind without feeds": lambda: network_feed.transponder_class("satellite"),
	"official vote": lambda: vote.markdown(OTHER, [], [], False),
	"official compare": lambda: compare._fits(TP, network_feed.Line(OTHER, "DE-x", "X", {}), OTHER),
	"neutrino": lambda: neutrino._networks_xml(OTHER, [NET], (), None, None),
}


@pytest.mark.parametrize("name", sorted(REFUSED))
def test_an_unknown_kind_is_an_error(name):
	with pytest.raises(deliveries.UnknownDelivery):
		REFUSED[name]()


def test_the_error_names_the_kind_and_the_known_ones():
	with pytest.raises(ValueError, match="'isdb' .known: satellite, cable, terrestrial, atsc"):
		deliveries.get(OTHER)


# --- the shell scripts and the workflows ------------------------------------------------------------------------------

def command(*args):
	return subprocess.run([sys.executable, "-m", "dvbgen.deliveries", *args], cwd=ROOT, capture_output=True, text=True)


def test_the_command_for_the_shell():
	assert command("folders").stdout.split() == ["satellites", "cables", "terrestrial", "atsc"]
	assert command("folders", "--networks").stdout.split() == ["cables", "terrestrial", "atsc"]
	rows = [line.split("\t") for line in command("table").stdout.splitlines()]
	assert [r[:8] for r in rows] == [
		["cable", "cables", "cable", "Cable", "cablesxml", "dtv-c", "dvb-c", "providers"],
		["terrestrial", "terrestrial", "terrestrial", "Terrestrial", "terrestrialxml", "dtv-t", "dvb-t", "regions"],
		["atsc", "atsc", "atsc", "ATSC", "atscxml", "dtv-a", "atsc", "lists"]]
	assert all(len(r) == 9 and r[8] for r in rows)
	assert command().returncode == 2 and command("folders", "--other").returncode == 2


def test_the_source_types_of_the_table_exist():
	from dvbgen.__main__ import LOADERS
	for d in deliveries.NETWORKS:
		assert d.source_type in LOADERS and d.dtv_source_type in LOADERS


SHELL = [ROOT / "scripts" / "results" / "compare.sh", ROOT / "scripts" / "checks" / "receiver_generate.sh", ROOT / ".github" / "workflows" / "results.yml",
	ROOT / ".github" / "workflows" / "receiver-uploads.yml"]


@pytest.mark.parametrize("path", SHELL, ids=lambda p: p.name)
def test_the_scripts_and_workflows_list_no_kinds_themselves(path):
	text = path.read_text(encoding="utf-8")
	assert "python3 -m dvbgen.deliveries" in text
	assert not re.search(r"for \w+ in [^;\n]*\bcables?\b[^;\n]*; do", text)
	assert not re.search(r"^\s*cables?\)", text, re.M)


# --- no silent else ---------------------------------------------------------------------------------------------------
KIND_NAMES = {"CABLE", "TERRESTRIAL", "SATELLITE"}
KIND_VALUES = {"cable", "cables", "cables.xml", "terrestrial", "terrestrial.xml"}
# Closed by design: only cable and terrestrial have an operators.json (its DELIVERIES).
CLOSED = {"scripts/cables-terrestrial/operators.py"}


def _names_a_network_kind(node):
	return isinstance(node, ast.Name) and node.id in KIND_NAMES - {"SATELLITE"} \
		or isinstance(node, ast.Constant) and node.value in KIND_VALUES


def _choice(test):
	"""True for `x == CABLE`, `x == "terrestrial"`: a choice for one network kind."""
	return isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], ast.Eq) \
		and any(_names_a_network_kind(n) for n in [test.left] + test.comparators)


def silent_choices(source):
	"""The lines with `a if kind == CABLE else b` (b another kind's value) and if/elif chains on two or more kinds that
	end in an else that does not raise."""
	found = []
	for node in ast.walk(ast.parse(source)):
		if isinstance(node, ast.IfExp) and _choice(node.test):
			found.append(node.lineno)
		if isinstance(node, ast.If) and _choice(node.test) and node.orelse:
			last = node.orelse
			while len(last) == 1 and isinstance(last[0], ast.If):
				last = last[0].orelse
			if last and not isinstance(last[-1], ast.Raise):
				found.append(node.lineno)
	return found


def test_the_check_finds_a_silent_choice():
	assert silent_choices("a = 1 if d == CABLE else 2") == [1]
	assert silent_choices("if d == 'cable':\n\ta = 1\nelse:\n\ta = 2") == [1]
	assert silent_choices("if d == 'cable':\n\ta = 1\nelif d == 'terrestrial':\n\ta = 2\nelse:\n\traise unknown(d)") == []


def test_no_module_takes_another_kind_for_terrestrial():
	allowed = {  # a choice where the else is right for every other kind
		("dvbgen/parts.py", 'name = "Search lists of every country" if kind == "cables" else "Lists of every country"'),
		("dvbgen/__main__.py", 'region_settings = regions.read(args.regions) if args.delivery == "terrestrial" else None'),
		("dvbgen/sources/dtv_scan_tables.py", 'unstated = ("plp_id",) if delivery == TERRESTRIAL and not stated_plp(v) else ()'),
		("scripts/checks/perf_budget.py", None),  # synthetic lists of the two kinds of SHAPE
	}
	found = []
	for path in sorted([*(ROOT / "dvbgen").rglob("*.py"), *(ROOT / "scripts").rglob("*.py")]):
		rel = path.relative_to(ROOT).as_posix()
		if rel in CLOSED or (rel, None) in allowed:
			continue
		source = path.read_text(encoding="utf-8")
		lines = source.splitlines()
		found += [f"{rel}:{n}: {lines[n - 1].strip()}" for n in silent_choices(source)
			if (rel, lines[n - 1].strip()) not in allowed]
	assert not found, "\n".join(found)
