"""The plugin's tool and channel-lists-update.sh decide the same about a new list: one table of cases, each played with both, on
the same published lists. A list of everything is compared with the one on the box. A list of chosen countries or positions is
small, so there the numbers of the whole list count, those of index.json now and at the last update."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "clients" / "common"))
import channel_lists_update as up  # noqa: E402

from dvbgen import networks, parts  # noqa: E402
from dvbgen.model import CABLE, TERRESTRIAL, CableTransponder, Network, TerrestrialTransponder  # noqa: E402

SCRIPT = ROOT / "clients" / "shell" / "channel-lists-update.sh"
TOOLS = ["python"] + [s for s in ("sh", "dash", "busybox") if shutil.which(s)]
S = up.normalize({"upstream": "org/dvb-tuning"})
CODES = {"BEL": "BE", "DEU": "DE", "NLD": "NL"}

INSTALLED, REFUSED, UNCHANGED = "installed", "refused", "unchanged"
# (what it is, the countries chosen, the lists of before, the new ones, what happens). Lists: {country: (networks, transponders of
# each)}, or a list of numbers of transponders, one per network.
CASES = [
	("one region of five less", "be", {"BEL": (5, 4), "DEU": (60, 4)}, {"BEL": (4, 4), "DEU": (60, 4)}, INSTALLED),
	("a country that grows ten times", "be", {"BEL": (3, 4), "DEU": (60, 4)}, {"BEL": (30, 4), "DEU": (60, 4)}, INSTALLED),
	("a country that loses half of its lines", "be", {"BEL": (4, 8), "DEU": (60, 4)}, {"BEL": (4, 4), "DEU": (60, 4)}, INSTALLED),
	("a run that failed: half of the regions", "be", {"BEL": (5, 4), "DEU": (60, 4)}, {"BEL": (4, 4), "DEU": (30, 4)}, REFUSED),
	("a run that failed: half of the lines", "be", {"BEL": (5, 4), "DEU": (60, 4)}, {"BEL": (5, 3), "DEU": (60, 2)}, REFUSED),
	("a run that failed: every line three times over", "be", {"BEL": (5, 4), "DEU": (60, 2)}, {"BEL": (5, 5), "DEU": (60, 8)}, REFUSED),
	("a failed run that does not touch the chosen country", "be", {"BEL": (5, 4), "DEU": (60, 4)}, {"BEL": (5, 4), "DEU": (30, 4)}, UNCHANGED),
	("whole list: a tenth of the regions less, chosen", "be", {"BEL": (10, 4), "DEU": (50, 4)}, {"BEL": (4, 4), "DEU": (50, 4)}, INSTALLED),
	("whole list: more than a tenth less, chosen", "be", {"BEL": (10, 4), "DEU": (49, 4)}, {"BEL": (3, 4), "DEU": (49, 4)}, REFUSED),
	("a chosen country without any list left", "be,de", {"BEL": (3, 4), "DEU": (60, 4)}, {"DEU": (60, 4)}, INSTALLED),
	("a run that failed, without a chosen country", "be,de", {"BEL": (3, 4), "DEU": (60, 4)}, {"DEU": (30, 4)}, REFUSED),
	("nothing left of the choice: the list of all", "be", {"BEL": (3, 4), "DEU": (60, 4)}, {"DEU": (60, 4)}, INSTALLED),
	("a run that failed, with nothing left of the choice", "be", {"BEL": (3, 4), "DEU": (60, 4)}, {"DEU": (30, 4)}, REFUSED),
	("a tenth of the regions less", "all", {"BEL": (19, 4)}, {"BEL": (17, 4)}, INSTALLED),
	("more than a tenth of the regions less", "all", {"BEL": (19, 4)}, {"BEL": (16, 4)}, REFUSED),
	("a quarter of the lines less", "all", {"BEL": [4] * 16 + [3]}, {"BEL": [3] * 16 + [2]}, INSTALLED),
	("more than a quarter of the lines less", "all", {"BEL": [4] * 16 + [3]}, {"BEL": [3] * 16 + [1]}, REFUSED),
	("twice the lines", "all", {"BEL": [2] * 16 + [1]}, {"BEL": [4] * 16 + [3]}, INSTALLED),
	("more than twice the lines", "all", {"BEL": [2] * 16 + [1]}, {"BEL": [4] * 16 + [4]}, REFUSED),
]
# (what it is, the positions chosen, the transponders of 0.0E, 1.0E, 2.0E, ... before, those after, what happens); 0: not there
SATELLITE_CASES = [
	("one of two chosen positions gone", "1.0E,2.0E", [4] * 60, [4, 0] + [4] * 58, INSTALLED),
	("a chosen position loses most of its lines", "1.0E,2.0E", [4] * 60, [4, 1] + [4] * 58, INSTALLED),
	("a chosen position grows ten times", "1.0E", [4] * 60, [4, 40] + [4] * 58, INSTALLED),
	("chosen, a run that failed: half of the positions", "1.0E,2.0E", [4] * 60, [4, 3] + [4] * 28, REFUSED),
	("chosen, a run that failed: half of the lines", "1.0E,2.0E", [4] * 60, [4, 3] + [2] * 58, REFUSED),
	("chosen, a run that failed: every line three times over", "1.0E,2.0E", [2] * 60, [6] * 60, REFUSED),
	("chosen, a run that failed and lost one of them", "1.0E,2.0E", [4] * 60, [4, 0] + [4] * 28, REFUSED),
	("chosen, a failed run that does not touch them", "1.0E,2.0E", [4] * 60, [4] * 30, UNCHANGED),
	("a range, one position gone", "0.0E-5.0E", [4] * 60, [4, 0] + [4] * 58, INSTALLED),
	("a tenth of the positions less", "all", [4] * 60, [4] * 54, INSTALLED),
	("more than a tenth of the positions less", "all", [4] * 60, [4] * 53, REFUSED),
	("a quarter of the lines less", "all", [4] * 60, [3] * 60, INSTALLED),
	("more than a quarter of the lines less", "all", [4] * 60, [3] * 59 + [2], REFUSED),
	("twice the lines", "all", [2] * 60, [4] * 60, INSTALLED),
	("more than twice the lines", "all", [2] * 60, [4] * 59 + [5], REFUSED),
]


def network_list(kind, countries):
	"""The list; its network "Default" (one line) belongs to no country."""
	def lines(n):
		return [CableTransponder(114000 + 8000 * i, 6900000) for i in range(n)] if kind == CABLE else [TerrestrialTransponder(474000000 + 8000000 * i) for i in range(n)]
	nets = [Network("XX-default", "Default", "", 5, lines(1))]
	for alpha3, what in sorted(countries.items()):
		sizes = what if isinstance(what, list) else [what[1]] * what[0]
		nets += [Network("%s-r%d" % (CODES[alpha3], n), "%s %d" % (alpha3, n), alpha3, 5, lines(size)) for n, size in enumerate(sizes)]
	return networks.write(kind, nets, header="File created on Saturday, 19th of December 2026 23:56:58 [UTC]")


def satellite_list(sizes):
	out = ['<?xml version="1.0" encoding="UTF-8"?>', "<satellites>"]
	for n, size in ((n, size) for n, size in enumerate(sizes) if size):
		out.append('\t<sat name="%s Test" flags="1" position="%d">' % (parts.position_code(10 * n).upper(), 10 * n))
		out += ['\t\t<transponder frequency="%d" symbol_rate="27500000" polarization="0" fec_inner="3" system="0" modulation="1" />' % (11000000 + 20000 * i)
			for i in range(size)]
		out.append("\t</sat>")
	return "\n".join(out + ["</satellites>", ""])


def published(root, name, text):
	"""The folder formats/enigma2 of the results with one list, its parts, index.json and SHA256SUMS."""
	folder = root / "formats" / "enigma2"
	folder.mkdir(parents=True)
	(folder / name).write_text(text, encoding="utf-8")
	parts.write(str(root), say=lambda text: None)
	files = sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())
	(folder / "SHA256SUMS").write_text("".join("%s  %s\n" % (hashlib.sha256((folder / n).read_bytes()).hexdigest(), n) for n in files))
	return folder


class Box:
	"""One box that is updated by one of the two clients; update() -> what it did."""

	def __init__(self, tool, tmp_path):
		self.tool, self.tmp = tool, tmp_path
		self.etc = tmp_path / "root" / "etc" / "enigma2"
		(self.etc / "channellistsupdate").mkdir(parents=True)
		self.log = tmp_path / "log"

	def update(self, kind, folder, choice="all", force=False, tool=None):
		return (self.python if (tool or self.tool) == "python" else self.shell)(kind, folder, choice, force)

	def python(self, kind, folder, choice, force):
		def transport(method, url, headers, body, timeout):
			path = folder / url.partition("/refs/heads/results/formats/enigma2/")[2]
			return (200, path.read_bytes()) if "/formats/enigma2/" in url and path.is_file() else (404, b"{}")
		work = self.etc / "channellistsupdate"
		context = {"conf": {"COUNTRIES": choice, "POSITIONS": choice}, "settings": up.tuner_settings(""), "tuners": None, "timezone": "", "strength": "strong",
			"temporary_all": False, "zone_tab": (), "fingerprint": "f"}
		how = {"target": str(self.etc / up.file_name(kind)), "workdir": str(work), "state_path": str(work / "state.json"), "lists": context,
			"image": str(self.tmp / "none"), "force": force, "out": lambda line: None}
		try:
			r = up.update_satellites(S, transport, changes_path=None, **how) if kind == "satellites" else \
				up.update_network(kind, S, transport, tuners={"cable", "terrestrial"}, **how)
		except up.SatellitesDeviation as e:
			self.why = str(e)
			return REFUSED
		return r["action"]

	def shell(self, kind, folder, choice, force):
		root = self.tmp / "root"
		env = dict(os.environ, SATUPD_ROOT=str(root), SATUPD_LOG=str(self.log), SATUPD_TMP=str(self.tmp), SATUPD_NIM=str(root / "none"), SATUPD_GUI="no",
			SATUPD_ARCH="armv7l", SATUPD_CONF=str(root / "none.conf"))
		shell = next(t for t in TOOLS if t != "python") if self.tool == "python" else self.tool
		(root / "usr" / "lib").mkdir(parents=True, exist_ok=True)
		(root / "usr" / "lib" / "enigma.info").write_text("distro=openatv\n")
		r = subprocess.run((["busybox", "sh"] if shell == "busybox" else [shell]) + [str(SCRIPT), "-l", kind, "-p" if kind == "satellites" else "-c", choice, "-s", str(folder)]
			+ (["-f"] if force else []), capture_output=True, text=True, env=env)
		self.why = r.stdout
		found = [w for w in (REFUSED, UNCHANGED, INSTALLED) if "%s%s" % (w, ":" if w != INSTALLED else " ") in r.stdout]
		assert len(found) == 1 and r.returncode == (1 if found == [REFUSED] else 0), r.stdout + r.stderr
		return found[0]


@pytest.fixture(params=TOOLS)
def box(request, tmp_path):
	return Box(request.param, tmp_path)


@pytest.mark.parametrize("kind", [CABLE, TERRESTRIAL])
@pytest.mark.parametrize("choice, old, new, what", [c[1:] for c in CASES], ids=[c[0] for c in CASES])
def test_a_new_list_of_networks(box, tmp_path, kind, choice, old, new, what):
	name = "cables.xml" if kind == CABLE else "terrestrial.xml"
	files = [published(tmp_path / str(i), name, network_list(kind, lists)) for i, lists in enumerate((old, new))]
	assert box.update(name[:-4], files[0], choice) == INSTALLED
	before = (box.etc / name).read_bytes()
	assert box.update(name[:-4], files[1], choice) == what
	if what == REFUSED:
		assert (box.etc / name).read_bytes() == before
		assert box.update(name[:-4], files[1], choice) == REFUSED  # nor at the next update
		assert box.update(name[:-4], files[1], choice, force=True) == INSTALLED
		assert box.update(name[:-4], files[1], choice) == UNCHANGED


@pytest.mark.parametrize("choice, old, new, what", [c[1:] for c in SATELLITE_CASES], ids=[c[0] for c in SATELLITE_CASES])
def test_a_new_list_of_satellites(box, tmp_path, choice, old, new, what):
	files = [published(tmp_path / str(i), "satellites.xml", satellite_list(sizes)) for i, sizes in enumerate((old, new))]
	assert box.update("satellites", files[0], choice) == INSTALLED and box.update("satellites", files[1], choice) == what
	if what == REFUSED:
		assert box.update("satellites", files[1], choice) == REFUSED  # nor at the next update
		assert box.update("satellites", files[1], choice, force=True) == INSTALLED


FULL, LESS, HALF = {"BEL": (5, 4), "DEU": (60, 4)}, {"BEL": (4, 4), "DEU": (60, 4)}, {"BEL": (3, 4), "DEU": (30, 4)}


@pytest.fixture
def three(tmp_path):
	return [published(tmp_path / str(i), "terrestrial.xml", network_list(TERRESTRIAL, lists)) for i, lists in enumerate((FULL, LESS, HALF))]


def test_a_failed_run_is_not_what_the_next_one_is_compared_with(box, tmp_path, three):
	"""The chosen country is the same in the failed run: nothing to install, and its numbers are not remembered."""
	failed = published(tmp_path / "failed", "terrestrial.xml", network_list(TERRESTRIAL, dict(FULL, DEU=(20, 4))))
	assert box.update("terrestrial", three[0], "be") == INSTALLED and box.update("terrestrial", failed, "be") == UNCHANGED
	assert box.update("terrestrial", three[1], "be") == INSTALLED  # not "more than twice"
	assert box.update("terrestrial", three[2], "be") == REFUSED


def test_the_reason_names_the_whole_list(box, three):
	box.update("terrestrial", three[0], "be")
	assert box.update("terrestrial", three[2], "be") == REFUSED
	assert "34 regions" in box.why and "66 at the last update" in box.why, box.why


@pytest.mark.parametrize("first, second", [("python", "sh"), ("sh", "python")])
def test_the_numbers_of_the_other_client_count(tmp_path, three, first, second):
	"""A box with both: what one of them installed is compared with the same numbers by the other."""
	box = Box("sh", tmp_path)
	assert box.update("terrestrial", three[0], "be", tool=first) == INSTALLED
	assert box.update("terrestrial", three[2], "be", tool=second) == REFUSED
	assert box.update("terrestrial", three[1], "be", tool=second) == INSTALLED


def test_without_the_numbers_of_the_last_update_nothing_is_compared(box, three):
	box.update("terrestrial", three[0], "be")
	state = box.etc / "channellistsupdate" / "state.json"
	if state.exists():
		data = json.loads(state.read_text())
		data["terrestrial"].pop("whole", None)
		state.write_text(json.dumps(data, indent=1, sort_keys=True))
	for path in box.etc.glob("*.whole"):
		path.unlink()
	assert box.update("terrestrial", three[2], "be") == INSTALLED
