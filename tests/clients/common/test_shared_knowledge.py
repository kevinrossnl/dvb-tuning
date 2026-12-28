"""What every client must know the same: where the lists are, the files on the box they share, the limits of a list and the values a
list may have. Each client has them written out itself (Python 3, Python 2, shell for BusyBox), so a change in one of them fails
here. The countries and time zones: tests/clients/shell/test_lists_script.py; how far a new list may differ: test_same_decision.py."""
import importlib.util
import os
import subprocess
from pathlib import Path

import pytest

from test_receiver import PLUGIN, load
from test_update_script import SCRIPT, box, oea, run  # noqa: F401 (box: fixture)

from dvbgen import layout
from dvbgen.formats import neutrino, registry

CLIENTS = Path(__file__).resolve().parents[3] / "clients"
VDR = CLIENTS / "vdr" / "channel-lists-update-vdr.sh"
NEUTRINO = CLIENTS / "neutrino" / "channel-lists-update-neutrino.sh"

up = load("channel_lists_update_shared", str(CLIENTS / "common" / "channel_lists_update.py"))


def python_file(path):
	spec = importlib.util.spec_from_file_location(path.stem + "_shared", path)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


tvheadend = python_file(CLIENTS / "tvheadend" / "channel_lists_update_tvheadend.py")
lite = python_file(CLIENTS / "enigma2-lite" / "plugin" / "ChannelListsUpdateLite" / "logic.py")
tuninglists = load("tuninglists_shared", os.path.join(PLUGIN, "tuninglists.py"))


def shell_values(script, *names):
	"""The values a script gives these names at its start, worked out by a shell, on a box without settings of a test."""
	lines = script.read_text(encoding="utf-8").splitlines()
	found = [next(line for line in lines if line.startswith(name + "=")) for name in ("ROOT",) + names]
	env = {k: v for k, v in os.environ.items() if not k.startswith("SATUPD_")}
	r = subprocess.run(["sh", "-eu", "-c", "\n".join(found + [f'printf "%s\\n" "${name}"' for name in names])],
		capture_output=True, text=True, env=env, check=True)
	return dict(zip(names, r.stdout.splitlines()))


# --- the addresses ---

def test_every_client_reads_the_branch_of_the_same_repository():
	branch, path = up.SAT_SOURCE.split(":")
	results = f"{up.RAW_HOST}/{up.UPSTREAM}/{branch}"
	assert shell_values(SCRIPT, "DEFAULT_URL") == {"DEFAULT_URL": f"{results}/{path.rsplit('/', 1)[0]}"}
	assert path.rsplit("/", 1)[0] == up.LISTS_FOLDER
	assert shell_values(NEUTRINO, "DEFAULT_URL") == {"DEFAULT_URL": f"{results}/formats/neutrino"}
	assert shell_values(VDR, "DEFAULT_URL") == {"DEFAULT_URL": results}
	assert tvheadend.DEFAULT_URL == results


def test_the_folders_the_clients_read_are_published():
	assert {"neutrino", "vdr", "dvbv5"} <= {f.name for f in registry.FORMATS}
	for path in (up.SAT_SOURCE.split(":")[1], f"{up.LISTS_FOLDER}/{up.INDEX_NAME}", tvheadend.SUMS, "formats/vdr/SHA256SUMS",
			"formats/neutrino/SHA256SUMS"):
		assert layout.status(path) == layout.FIXED, path


# --- the files the clients of one box share ---

def test_the_script_the_plugin_and_the_lite_plugin_use_the_same_files():
	assert shell_values(SCRIPT, "CONF", "SETTINGS", "TUNERS_FILE", "INDEX_CACHE", "NAMES_FILE", "PLUGIN_LOCK") == {
		"CONF": up.LISTS_CONF, "SETTINGS": lite.SETTINGS, "TUNERS_FILE": up.TUNERS_FILE, "INDEX_CACHE": f"{up.SAT_WORKDIR}/{up.INDEX_NAME}",
		"NAMES_FILE": lite.NAMES_FILE, "PLUGIN_LOCK": up.LOCK_FILE}
	assert lite.TUNERS_FILE == up.TUNERS_FILE
	assert os.path.dirname(up.LAMEDB) == os.path.dirname(lite.SETTINGS)


def test_the_choice_of_the_lists_has_the_same_keys(box):  # noqa: F811
	assert lite.LIST_KEYS == up.LISTS_KEYS
	for key in up.LISTS_CONF_KEYS:
		r = run(box, "set", f"{key}=")
		assert r.returncode == 0, r.stdout + r.stderr
	assert run(box, "set", "REGIONS=").returncode == 2
	for choice, code in ((up.SEARCH_CHOICES[0], 0), (up.SEARCH_CHOICES[1], 0), ("none", 2)):
		assert run(box, "set", f"{up.SEARCH_KEY}={choice}").returncode == code, choice


# --- the limits ---

def test_the_sizes_a_client_accepts():
	assert shell_values(SCRIPT, "MAX_BYTES", "MERGED_BYTES", "INDEX_BYTES", "TABLE_BYTES") == {"MAX_BYTES": str(up.SAT_MAX_BYTES),
		"MERGED_BYTES": str(up.MERGED_MAX_BYTES), "INDEX_BYTES": str(up.INDEX_MAX_BYTES), "TABLE_BYTES": str(up.REGION_TABLE_MAX_BYTES)}
	assert tuninglists.MAX_BYTES == up.MERGED_MAX_BYTES


def test_the_same_boxes_are_weak():
	assert shell_values(SCRIPT, "WEAK_ARCH", "WEAK_MB") == {"WEAK_ARCH": up.BOX_WEAK_ARCHS[0], "WEAK_MB": str(up.BOX_WEAK_MEMORY_MB)}
	assert len(up.BOX_WEAK_ARCHS) == 1


def test_neutrino_has_the_limits_the_lists_are_split_by():
	assert shell_values(NEUTRINO, "MAX_CABLES", "MAX_TERRESTRIAL", "MIN_SATS") == {"MAX_CABLES": str(neutrino.MAX_CABLE),
		"MAX_TERRESTRIAL": str(neutrino.MAX_TERRESTRIAL), "MIN_SATS": str(up.SAT_MIN_SATELLITES)}


# --- the values of a list, played with the plugin and with the script ---

def satellites(count=50, **changed):
	"""A list with count satellites; changed: other values of the first one (position) and of its transponder."""
	values = {"position": 0, "frequency": 11000000, "symbol_rate": 27500000, "polarization": 0, **changed}
	first = '\t<sat name="S" position="{position}">\n\t\t<transponder frequency="{frequency}" symbol_rate="{symbol_rate}" polarization="{polarization}" />\n\t</sat>\n'
	rest = "".join(first.format(position=n, frequency=11000000, symbol_rate=27500000, polarization=0) for n in range(1, count))
	return f'<?xml version="1.0" encoding="UTF-8"?>\n<satellites>\n{first.format(**values)}{rest}</satellites>\n'


def networks(kind, count):
	f = up.NETWORK_FILES[kind]
	line = {"cables": 'frequency="306000" symbol_rate="6900000"', "terrestrial": 'centre_frequency="474000000"', "atsc": 'frequency="57000000"'}[kind]
	body = "".join(f'\t<{f["element"]} name="N{n}">\n\t\t<transponder {line} />\n\t</{f["element"]}>\n' for n in range(count))
	return f'<?xml version="1.0" encoding="UTF-8"?>\n<{f["root"]}>\n{body}</{f["root"]}>\n'


def plugin_takes(kind, text):
	try:
		up.validate_satellites(text.encode()) if kind == "satellites" else up.validate_network(text.encode(), kind)
	except up.UploadError:
		return False
	return True


def script_takes(box, kind, text):  # noqa: F811
	oea(box)
	folder = box["tmp"] / "lists"
	folder.mkdir(exist_ok=True)
	(folder / up.file_name(kind)).write_text(text)
	r = run(box, "-n", "-l", kind, "-s", str(folder))
	assert r.returncode in (0, 1) and (r.returncode == 0 or "ERROR" in r.stdout), r.stdout + r.stderr
	return r.returncode == 0


EDGES = [(name, value, True) for name, limits in (("frequency", up.SAT_BANDS), ("symbol_rate", (up.SAT_RANGES["symbol_rate"],)),
	("polarization", (up.SAT_RANGES["polarization"],)), ("position", ((-1802, 1802),))) for low, high in limits for value in (low, high)]
EDGES += [(name, value + step, False) for (name, value, _), step in zip(EDGES, [-1, 1] * len(EDGES))]


@pytest.mark.parametrize("name, value, good", EDGES, ids=[f"{n}-{v}" for n, v, _ in EDGES])
def test_a_value_at_the_edge_and_just_past_it(box, name, value, good):  # noqa: F811
	text = satellites(**{name: value})
	assert (plugin_takes("satellites", text), script_takes(box, "satellites", text)) == (good, good)


@pytest.mark.parametrize("kind, least", [("satellites", 50), ("cables", 10), ("terrestrial", 10), ("atsc", 3)])
def test_how_many_a_list_has_at_least(box, kind, least):  # noqa: F811
	make = satellites if kind == "satellites" else lambda n: networks(kind, n)
	for count, good in ((least, True), (least - 1, False)):
		assert (plugin_takes(kind, make(count)), script_takes(box, kind, make(count))) == (good, good), count
