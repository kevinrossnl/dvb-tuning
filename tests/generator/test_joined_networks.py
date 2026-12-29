"""Networks that went into another one (dvbgen/joined_networks.py, curated/cables/joined-networks.json): from the open lists to the
tuner of a box, with the feed and the entries of the repository."""
import importlib.util
import json
import shutil
from datetime import date, timedelta
from pathlib import Path

import pytest

from dvbgen import __main__ as cli, joined_networks, networks
from dvbgen.formats import networkxml
from dvbgen.model import CABLE, CableTransponder, Network
from dvbgen.official import vote

ROOT = Path(__file__).resolve().parents[2]
CURATED = ROOT / "curated" / "cables"
NEW, NEW_ID = "Vodafone Deutschland", "de:cable:vodafone"
OLD = {"Regensburg Vodafone": "DE-regensburgvodafone", "Vodafone Muenchen": "DE-vodafonemuenchen", "Hessen Unitymedia": "DE-hessenunitymedia",
	"Kabel Deutschland Hannover": "DE-kabelhannover", "Unitymedia": "DE-unitymedia", "iesy": "DE-iesy", "NRW Vodafone": "DE-nrwvodafone",
	"Kabel BW": "DE-kabelbw", "Kabel Vodafone Dresden": "DE-kabelvodafonedresden"}
OTHERS = {"Berlin", "KMS-Muenchen", "Muenchen", "Neftv"}
SCAN = networks.scan_list_name("DE")
IMAGE = {"Vodafone (KD)", "Vodafone (old)"}  # only the lists of the images had them


def module(name, *path):
	spec = importlib.util.spec_from_file_location(name, ROOT.joinpath(*path))
	found = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(found)
	return found


script = module("region_ids_joined", "scripts", "results", "region_ids.py")
rc = module("regionchoice_joined", "clients", "enigma2", "plugin", "ChannelListsUpdate", "regionchoice.py")
receiver = module("receiver_joined", "clients", "common", "channel_lists_update.py")


class Runs:
	"""Runs of cables.xml after each other, as scripts/results/compare.sh makes them, each on its own day."""

	def __init__(self, folder, monkeypatch):
		self.folder, self.patch, self.n, self.day = folder, monkeypatch, 0, date(2027, 1, 1)
		names = {e["name"]: e["key"] for e in json.loads((CURATED / "names.json").read_text(encoding="utf-8"))["networks"]}
		assert {n: names[n] for n in OLD} == OLD
		# 113 and 121 MHz: not in the new network
		self.open = networks.write(CABLE, [Network("", n, "DEU", 9, [CableTransponder(f * 1000, 6900000, modulation=3) for f in (113, 121, 346)])
			for n in sorted({*OLD, *OTHERS, SCAN})])
		folder.joinpath("feeds", "cables").mkdir(parents=True)
		self.feed = folder / "feeds" / "cables" / "de-vodafone.json"
		self.with_feed()

	def with_feed(self, there=True):
		if there:
			shutil.copy(ROOT / "inputs" / "feeds" / "cables" / "de-vodafone.json", self.feed)
		else:
			self.feed.unlink()

	def file(self, name, n=None):
		return self.folder / str(self.n if n is None else n) / name

	def run(self, joined=True, votes="on"):
		"""-> {name: Network} of cables.xml, without the one to search every channel."""
		self.n, self.day = self.n + 1, self.day + timedelta(days=1)
		self.file("").mkdir()
		self.file("open.xml").write_text(self.open, encoding="utf-8")
		day = self.day

		class Today(date):
			@classmethod
			def today(cls):
				return day
		self.patch.setattr(cli, "date", Today)
		self.patch.setenv(vote.SETTING, votes)
		before = [str(self.file(f, self.n - 1)) for f in ("cables.xml", "state.json", "cables-regions.json", "map.json")]
		out, regions, table = (str(self.file(f)) for f in ("cables.xml", "cables-regions.json", "map.json"))
		assert cli.main(["networks", "--delivery", "cable", "--source", f"cablesxml:dtv-scan-tables={self.file('open.xml')}:1",
			"--feeds", str(self.folder / "feeds"), "--names-file", str(CURATED / "names.json"), "--region-ids", str(CURATED / "region-ids.json"),
			*(["--joined", str(CURATED / "joined-networks.json")] if joined else []), "--previous", before[0], "--state", before[1],
			"--previous-regions", before[2], "--state-out", str(self.file("state.json")), "--out", out, "--regions-out", regions,
			"--report", str(self.file("report.md")), "--changes-md", str(self.file("CHANGES.md")), "--provenance", str(self.file("provenance.json"))]) == 0
		old_names = before[3] if Path(before[3]).exists() else str(CURATED / "region-map.json")
		assert script.main(["map", out, regions, table, "--ids", str(CURATED / "region-ids.json"), "--previous-regions", before[2], "--previous-map", old_names,
			"--joined", str(CURATED / "joined-networks.json") if joined else str(self.folder / "none.json")]) == 0
		assert script.main(["annotate", out, regions, table]) == 0
		return {n.name: n for n in networkxml.read(out, CABLE) if n.name != SCAN}

	def json(self, name):
		return json.loads(self.file(name).read_text(encoding="utf-8"))

	def region(self, name):
		return next(r for r in self.json("cables-regions.json")["regions"] if r["name"] == name)

	def rows(self):
		return {r["old"]: r for r in self.json("map.json")["countries"]["DE"]}

	def tuner(self, name, entry=None, table=None):
		"""What the plugin does with a tuner set to name when enigma2 has loaded the list of this run -> (name, entry, table)."""
		table = rc.build(self.json("map.json"), self.json("cables-regions.json"), table)
		new, entry = rc.decide(name, rc.list_names(str(self.file("cables.xml"))), entry, table)
		return new or name, entry, table


@pytest.fixture
def runs(tmp_path, monkeypatch):
	return Runs(tmp_path, monkeypatch)


def values(net):
	return [(t.frequency, t.symbol_rate, t.modulation) for t in net.transponders]


def test_the_entries_of_the_repository_are_the_old_names_of_vodafone_and_rekam_and_no_others():
	joined = joined_networks.read(str(CURATED / "joined-networks.json"))
	assert joined.pop("NL-rekamcaiwgouda") == "NL-deltamiddengouda"
	assert set(joined) == {*OLD.values(), "DE-vodafonekd", "DE-vodafoneold"} and set(joined.values()) == {"DE-vodafone"}


def test_the_results_run_uses_the_file():
	assert '--joined "curated/$f/joined-networks.json"' in (ROOT / "scripts" / "results" / "compare.sh").read_text(encoding="utf-8")


def test_the_old_lists_leave_and_every_old_name_leads_to_the_new_network(runs):
	first = runs.run(joined=False)
	assert set(OLD) | OTHERS | {NEW} == set(first)
	assert all(runs.tuner(n)[0] == SCAN for n in IMAGE)  # as it was
	new = values(first[NEW])
	assert len(new) == 27
	seen = {name: runs.tuner(name) for name in OLD}  # a box that has the table of before
	for _ in range(2):  # the days of the retention: whole, and nothing changes for a box
		nets = runs.run()
		assert set(nets) == set(first) and all(values(nets[n]) == values(first[n]) for n in first)
		assert all(runs.region(n)["kept"] and runs.region(n)["goes_to"] == NEW_ID for n in OLD)
		assert all(runs.tuner(n)[0] == n for n in OLD)
	for _ in range(3):  # out, and the names stay in the table
		nets = runs.run()
		assert set(nets) == OTHERS | {NEW} and values(nets[NEW]) == new
		assert {runs.region(NEW)["id"]} | {r["likely"] for n, r in runs.rows().items() if n in OLD or n in IMAGE} == {NEW_ID}
		assert set(OLD) | IMAGE <= set(runs.rows()) and not OTHERS & {n for n, r in runs.rows().items() if r["likely"] == NEW_ID}
	for name in (*OLD, *IMAGE):  # also a box that comes back now, with or without a table of before
		assert runs.tuner(name)[0] == NEW
	assert all(runs.tuner(n, entry, table)[0] == NEW for n, (_, entry, table) in seen.items())
	assert all(runs.tuner(n)[0] == n for n in OTHERS)
	# the attribute "oldnames" has them all, so the box counts none of the nine as lost
	data = runs.file("cables.xml").read_bytes()
	assert set(OLD) | IMAGE <= set(receiver.validate_network(data, "cables", min_networks=1)["old_names"])


def test_the_changes_say_where_the_old_list_went(runs):
	for joined in (False, True, True, True):
		runs.run(joined=joined)
	text = runs.file("CHANGES.md").read_text(encoding="utf-8")
	assert f"### Unitymedia\n\n- Removed from cables.xml. Now in: {NEW}." in text
	assert f"113 MHz 6900 kS/s, 121 MHz 6900 kS/s: Taken out by the maintainers: this network is part of {NEW} now." in text


@pytest.mark.parametrize("off", ["no feed", "no votes"])
def test_without_the_feed_the_old_lists_stay(runs, off):
	runs.run(joined=False)
	runs.with_feed(off != "no feed")
	for _ in range(5):
		assert set(OLD) | OTHERS <= set(runs.run(votes="on" if off == "no feed" else "off"))
		assert not any(runs.region(n).get("kept") for n in OLD)
	assert NEW not in runs.run(votes="off")


def test_the_old_lists_are_back_at_once_when_the_feed_is_gone_and_a_box_goes_back_to_its_own(runs):
	runs.run(joined=False)
	for _ in range(3):
		runs.run()
	name, entry, table = runs.tuner("Unitymedia")
	assert name == NEW
	runs.with_feed(False)
	assert set(OLD) | {NEW} <= set(runs.run())  # the new one waits for its retention
	assert runs.region("Unitymedia")["id"] == "de:cable:unitymedia"
	name, entry, table = runs.tuner(name, entry, table)
	assert name == NEW
	for _ in range(2):
		nets = runs.run()
	assert NEW not in nets and runs.tuner(name, entry, table)[0] == "Unitymedia"
	# and the feed again: the same way as the first time
	runs.with_feed()
	for _ in range(3):
		nets = runs.run()
	assert set(nets) == OTHERS | {NEW} and all(runs.tuner(n)[0] == NEW for n in (*OLD, *IMAGE))


@pytest.mark.parametrize("change", [{"key": "Unitymedia"}, {"into": "DE-iesy"}, {"evidence": ""}, {"key": "DE-iesy"}, {"note": "x"}])
def test_a_wrong_file_is_refused(change):
	entry = {"key": "DE-unitymedia", "into": "DE-vodafone", "reason": "r", "evidence": "https://example.org/"}
	good = {"about": "", "format": 1, "networks": [dict(entry, key="DE-iesy"), entry]}
	assert joined_networks.check(good) == {"DE-iesy": "DE-vodafone", "DE-unitymedia": "DE-vodafone"}
	with pytest.raises(ValueError):
		joined_networks.check(dict(good, networks=[dict(entry, key="DE-iesy"), dict(entry, **change)]))
