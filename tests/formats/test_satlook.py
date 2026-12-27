"""The experimental lists for the satellite meters Satlook Micro (dvbgen/formats/satlook.py, docs/data/formats/satlook.md): the
bytes of a line written out by hand, the choice per region and per satellite, the limits, the licence filter, the warnings, and that a run goes on when
the format fails. Every list here is made up."""
import json
import re
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

from dvbgen import layout, published
from dvbgen.formats import evidence, licence, registry, satlook
from dvbgen.formats.satlook import Entry
from dvbgen.model import Satellite, Transponder

ROOT = Path(__file__).resolve().parents[2]
LISTS = ROOT / "tests" / "data" / "vdr"
SCRIPT = ROOT / "scripts" / "results" / "export_format.py"
FMT = registry.get("satlook")
EUROPE, AFRICA, ASIA, AMERICA = satlook.REGIONS
HEADER = "File created on Friday, 18th of December 2026 12:00:00 [UTC]"


def tp(mhz, rate=22000, polarization=0, fec=3, system=0, modulation=1, **values):
	return Transponder(mhz * 1000, polarization, rate * 1000, fec, system, modulation, **values)


def sat(tenths, name, *transponders, band=""):
	label = f"{abs(tenths) / 10:.1f}{'W' if tenths < 0 else 'E'}"
	return Satellite(tenths, f"{label} {band}{name}", 1, list(transponders))


def content(region, *satellites):
	files, left = satlook.export(list(satellites), HEADER)
	return *satlook.read(files[f"{region.name}.smd"]), left


def test_every_byte_of_a_line():
	files, left = satlook.export([sat(192, "Example 1", tp(12552, 22000, 1, 4), tp(11222, 27500, 0, 2))], HEADER)
	lines = files["europe.smd"].split("\r\r\n")
	free = "FF " * 23
	# name, IF 1472 and 1952 MHz, 18 and 13 V, tone off and on, 2/3 and 5/6, 27500 and 22000 times 1.024, universal LNB, MHz
	assert lines[0] == " &&<Pos:001>55 45 78 61 6D 70 31 39 45 00 FF 05 C0 01 00 01 6E 00 FF FF FF FF 01 2B D6 " + free
	assert lines[1] == " &&<Pos:002>55 45 78 61 6D 70 31 39 45 00 FF 07 A0 00 01 03 58 00 FF FF FF FF 01 31 08 " + free
	assert lines[2] == " &&<Pos:003>" + "FF " * 48
	profile = "31 39 45 00 00 00 00 00 00 01 01 01 01 01 01 FF "
	assert lines[100] == " &&<Pos:101>" + profile + "64 76 62 67 65 6E 00 00 32 30 32 36 31 32 31 38 " + "FF " * 16
	assert lines[104] == " &&<Pos:105>" + "00 " * 9 + "FF " * 39
	assert len(lines) == 106 and lines[105] == "" and len(files["europe.smd"]) == 105 * (12 + 48 * 3 + 3) and left == {}


def test_a_file_there_and_back():
	entries = [Entry("One", 10700, 2000, 0, 0, 1), Entry("Two 2 3W", 12750, 45000, 1, 5, 1), Entry("C", 3625, 27500, 1, 4, 13),
		Entry("D", 12200, 30000, 0, 2, 7), Entry("E", 12700, 20000, 1, 3, 10)]
	text = satlook.smd(entries, [("A", [1, 2, 3, 4, 5, 5]), ("B", [])], "20261218")
	assert satlook.read(text) == (entries, [("A", [1, 2, 3, 4, 5, 5]), ("B", [])], "20261218")


def test_every_symbol_rate_comes_back():
	for rate in satlook.SYMBOL_RATES:
		assert (rate * 1024 + 500) // 1000 < 65536
		assert satlook._read_entry(satlook._entry(Entry("A", 11000, rate, 0, 0, 1))).symbol_rate == rate


@pytest.mark.parametrize("place", [0, 5, 9, 12, 42, 45, 48, 54, 57, 66, 78, 81, 156, 158, 159 * 2 + 20, -1])
def test_one_wrong_character_is_found(place):
	"""Every constant, and the values that follow from another one: the frequency after the LNB, the voltage and the tone."""
	text = satlook.smd([Entry("A", 11000, 22000, 0, 0, 1)], [("P", [1])], "20261218")
	at = place % len(text)
	for wrong in ("3", "x", ""):
		if text[at] != wrong:
			with pytest.raises(ValueError):
				satlook.read(text[:at] + wrong + text[at + 1:])


def test_a_profile_never_names_an_empty_position():
	with pytest.raises(ValueError, match="empty position"):
		satlook.read(satlook.smd([Entry("A", 11000, 22000, 0, 0, 1)], [("P", [2])], "20261218"))


@pytest.mark.parametrize("entries, profiles, date", [
	([Entry("Name of 9", 11000, 22000, 0, 0, 1)], [], "20261218"), ([Entry("A", 11000, 1999, 0, 0, 1)], [], "20261218"),
	([Entry("A", 10600, 22000, 0, 0, 1)], [], "20261218"), ([Entry("A", 11000, 22000, 0, 6, 1)], [], "20261218"),
	([Entry("A", 11000, 22000, 0, 0, 1)] * 101, [], "20261218"), ([], [("A", [1])] * 6, "20261218"), ([], [("A", [100])], "20261218"),
	([], [("A", [1] * 7)], "20261218"), ([], [("Name of 9", [1])], "20261218"), ([], [], "2026-12-18"),
])
def test_what_does_not_fit_is_refused(entries, profiles, date):
	with pytest.raises(ValueError):
		satlook.smd(entries, profiles, date)


def test_what_the_meter_can_not_take_is_left_out_and_counted():
	entries, _, _, left = content(EUROPE, sat(192, "Example 1", tp(11000), tp(11002, 22100), tp(11100, system=1, modulation=2), tp(11200, 1999),
		tp(11300, 45001), tp(11400, fec=0), tp(11450, fec=6), tp(11500, modulation=2), tp(20000)))
	assert [e.frequency for e in entries] == [11000]
	assert left == {"duplicate": 1, "DVB-S2": 1, "symbol rate": 2, "FEC": 2, "modulation": 1}


def test_the_best_transponders_of_a_satellite_come_first():
	"""One of each voltage and band before a second one, slow carriers last, then the nearest to the middle of the band."""
	entries = content(EUROPE, sat(192, "Example 1", tp(10800, 5000, 1), tp(10900), tp(11300), tp(11310), tp(11650), tp(11800, 27500, 1),
		tp(12000, 27500), tp(12700, 3000, 0)))[0]
	assert [(e.frequency, e.vertical, e.high) for e in entries] == [(11300, 0, 0), (11310, 0, 0), (11800, 1, 1), (12000, 0, 1)]
	slow = content(EUROPE, sat(192, "Example 1", tp(10800, 5000, 1), tp(11300)))[0]
	assert [e.frequency for e in slow] == [10800, 11300]  # there is room, so it comes in too


def test_every_satellite_gets_one_before_another_gets_a_second():
	many = [sat(n * 10, f"S {n}", *(tp(10800 + 40 * i, polarization=i % 2) for i in range(3 + (n == 40)))) for n in range(1, 41)]
	many.append(sat(440, "Only DVB-S2", tp(11000, system=1)))
	entries, _, _, _ = content(EUROPE, *many)
	count = {n: sum(e.name == f"S{n}".ljust(5) + f"{n}E".rjust(3) for e in entries) for n in range(1, 41)}
	assert len(entries) == 100 and sum(count.values()) == 100 and set(count.values()) == {2, 3}
	assert count[40] == 3 and [n for n in count if count[n] == 3] == [*range(1, 20), 40]  # the largest first, then from the west


def picks(region, *satellites, known=None):
	found, _ = satlook.orbits(satellites, known)
	return {o.name: [(p.entry.frequency, p.also) for p in part] for o, part in satlook.choose(region, found)}


def test_a_transponder_of_one_satellite_only_comes_first():
	"""12000 is on both; the symbol rate and the FEC of the other do not matter, its voltage and 5 MHz do."""
	one = sat(192, "One", *(tp(12000 + 20 * n) for n in range(6)))
	got = picks(EUROPE, one, sat(130, "Two", tp(12005, 5000, fec=0), tp(12026), tp(12040, polarization=1), tp(12060, polarization=2),
		tp(12080, system=1)))
	assert got["One"] == [(12020, ()), (12040, ()), (12080, ()), (12100, ())]
	assert got["Two"] == [(12026, ()), (12040, ()), (12060, (192,))]  # 12005 has no FEC for the meter, but it is there


def test_what_is_not_unique_is_named():
	satellites = [sat(192, "One", tp(12000)), sat(130, "Two", tp(12000)), sat(-80, "Three", tp(12003), tp(12300))]
	files, _ = satlook.export(satellites, HEADER)
	lines = {line.split()[0]: line for line in files["satellites.txt"].split("Middle East")[0].splitlines() if line.startswith("   ")}
	assert lines["1"].endswith("Three  also: 13.0E, 19.2E") and lines["2"].endswith("  Three")
	assert lines["3"].endswith("Two  also: 8.0W, 19.2E") and "1 of them on one satellite only" in files["satellites.txt"]
	assert satlook.read(files["europe.smd"])[1] == [("8W-19E", [2, 3, 4, 4, 4, 4])]  # EasyFind takes the one of its own


def test_a_satellite_outside_the_region_or_of_another_band_does_not_count():
	assert picks(EUROPE, sat(192, "One", tp(12000)), sat(600, "Far", tp(12000)))["One"] == [(12000, ())]
	assert picks(AFRICA, sat(192, "One", tp(12000)), sat(600, "Far", tp(12000)))["One"] == [(12000, (600,))]
	# another LNB: linear and circular polarization in America
	assert picks(AMERICA, sat(-1000, "One", tp(12300)), sat(-900, "Two", tp(12300, polarization=2)))["One"] == [(12300, ())]


def test_the_best_known_transponder_wins():
	satellite = sat(192, "One", *(tp(11000 + 20 * n) for n in range(7)))
	known = {evidence.key(satellite, t): e for t, e in zip(satellite.transponders, (evidence.NONE, evidence.Evidence(sources=1),
		evidence.Evidence(sources=1, channels=True), evidence.Evidence(sources=2), evidence.Evidence(True, 1), evidence.NONE, evidence.NONE))}
	assert picks(EUROPE, satellite, known=known) == {"One": [(11020, ()), (11040, ()), (11060, ()), (11080, ())]}
	first = [p.entry.frequency for p in satlook._picks(EUROPE, *_one(EUROPE, satellite, known))]
	assert first == [11080, 11060, 11040, 11020]
	# a scan says nothing about the beams of another region
	assert [p.entry.frequency for p in satlook._picks(AFRICA, *_one(AFRICA, satellite, known))] == [11060, 11040, 11080, 11020]


def _one(region, satellite, known):
	found, _ = satlook.orbits([satellite], known)
	return found[0], satlook.Rivals(region, found)


def test_the_evidence_of_a_run(tmp_path):
	satellite = sat(192, "One", tp(11000), tp(11100, is_id=-1), tp(11200))
	provenance = [{"position": 192, "transponder": label, "frequency": mhz * 1000, "symbol_rate": 22000000, "sources": sources} for label, mhz, sources in (
		("11000 H", 11000, ["a", "user/box1", "user/box2", *licence.RESTRICTED]), ("11100 H MIS -1", 11100, ["a"]))]
	folder = tmp_path / "satellites" / "19.2e"
	folder.mkdir(parents=True)
	(folder / "services.json").write_text(json.dumps({"transponders": [
		{"position": 192, "frequency": 11100000, "polarization": "H", "services": [{"type": 12}, {"type": 25}]},
		{"position": 192, "frequency": 11200000, "polarization": "H", "services": [{"type": 12}]}]}))
	known = evidence.gather([satellite], provenance, str(tmp_path))
	assert [known[evidence.key(satellite, t)] for t in satellite.transponders] == [evidence.Evidence(True, 2, False),
		evidence.Evidence(False, 1, True), evidence.NONE]
	for services in (None, str(tmp_path / "none")):  # a run without services
		assert set(evidence.gather([satellite], None, services).values()) == {evidence.NONE}
	assert [f.name for f in registry.FORMATS if f.evidence] == ["satlook"]


def test_each_region_has_its_satellites_bands_and_lnb():
	satellites = [sat(-1000, "America", tp(12100), tp(12400, polarization=2), tp(12500, polarization=3), tp(11000)), sat(-300, "Edge", tp(12100)),
		sat(100, "Both", tp(11000), band="Ku-band "), sat(101, "Both", tp(4000), tp(3700, polarization=3), band="C-band "), sat(451, "East", tp(11000))]
	satellites[0].name, satellites[3].name = "100.0W America", "10.0E C-band Both"
	files, _ = satlook.export(satellites, HEADER)
	got = {r.name: [(e.name, e.frequency, e.lnb) for e in satlook.read(files[f"{r.name}.smd"])[0]] for r in satlook.REGIONS}
	assert got["europe"] == [("Edge 30W", 12100, 1), ("Both 10E", 11000, 1)]
	assert got["middle-east-africa"] == [("Edge 30W", 12100, 1), ("BothC10E", 3700, 13), ("BothC10E", 4000, 13), ("Both 10E", 11000, 1), ("East 45E", 11000, 1)]
	assert got["asia-pacific"] == [("East 45E", 11000, 1)]
	# 11000 MHz is below what an LNB of 10750 MHz gives the meter
	assert got["americas"] == [("Amer100W", 12100, 7), ("Amer100W", 12400, 10), ("Amer100W", 12500, 10), ("Edge 30W", 12100, 7)]


@pytest.mark.parametrize("tenths, wanted", [(192, "19E"), (235, "23E"), (48, "5E"), (-8, "1W"), (-125, "12W"), (0, "0E"), (1800, "180E"), (282, "28E")])
def test_the_place_in_a_name(tenths, wanted):
	assert satlook.place(tenths) == wanted


@pytest.mark.parametrize("name, wanted", [("T\u00fcrk\u00c4lem 1", "TurkA13E"), ("SES 4", "SES4 13E"), ("One/Two & Three", "One  13E"), ("\u4e2d", "     13E")])
def test_a_name_fits(name, wanted):
	assert satlook.short_name(satlook.Orbit(130, "Ku", name, 1, [], [])) == wanted


def test_every_satellite_is_in_a_profile_when_there_is_room():
	_, profiles, _, _ = content(EUROPE, *(sat(n * 10, f"S {n}", tp(10800 + 40 * (n + 13))) for n in range(-13, 13)))
	assert [name for name, _ in profiles] == ["13-8W", "8-3W", "3W-2E", "2-7E", "7-12E"]
	assert all(len(p) == 6 for _, p in profiles) and {n for _, p in profiles for n in p} == set(range(1, 27))


def test_the_largest_satellites_when_there_is_no_room_for_all():
	entries, profiles, _, _ = content(EUROPE, *(sat(n * 10, f"S {n}", *(tp(10800 + 40 * i) for i in range(1 + (n % 7 != 3)))) for n in range(-18, 17)))
	names = [entries[p - 1].name for _, part in profiles for p in part]
	assert len(profiles) == 5 and len(names) == len(set(names)) == 30
	assert "S3    3E" not in names  # one with fewer transponders


def test_a_profile_has_no_empty_preset():
	"""The meter puts transponder 1 in an empty one, which can be another part of the sky."""
	assert content(EUROPE, sat(130, "One", tp(11000)), sat(192, "Two", tp(11100)))[1] == [("13-19E", [1, 2, 2, 2, 2, 2])]


def test_a_profile_name_never_has_more_than_8_characters():
	for region in satlook.REGIONS:
		for west in range(region.west, region.east + 1, 7):
			for east in (west, (west + region.east) // 2, region.east):
				assert len(satlook._span([satlook.Orbit(t, "Ku", "", 1, [], []) for t in (west, east)])) <= 8


def test_the_command_writes_the_same_bytes_every_time(tmp_path):
	made = []
	for run in ("a", "b"):
		out = tmp_path / run / "satlook"
		r = subprocess.run([sys.executable, str(SCRIPT), "satlook", str(LISTS / "satellites.xml"), str(out), "--provenance",
			str(LISTS / "satellites-provenance.json")], capture_output=True, text=True)
		assert r.returncode == 0 and r.stdout.startswith(f"{out}: transponders: "), r.stderr
		count, problems = registry.check_files(FMT, str(out))
		assert count and problems == []
		registry.archive(FMT, str(out))
		made.append({p.name: p.read_bytes() for p in out.iterdir()})
	assert made[0] == made[1]
	with tarfile.open(tmp_path / "a" / "satlook" / "satlook.tar.gz") as tar:
		assert sorted(tar.getnames()) == sorted(f"satlook/{n}" for n in made[0] if n != "satlook.tar.gz")


def test_without_a_date_and_without_transponders():
	assert "31 39 37 30 30 31 30 31" in satlook.export([sat(192, "A", tp(11000))])[0]["europe.smd"]
	assert satlook.export([sat(192, "A", tp(11000, system=1))]) == ({"README.md": satlook.README}, {"DVB-S2": 1})


def test_what_only_a_restricted_list_has_is_not_in_the_files():
	satellites = [sat(192, "Example 1", tp(11000), tp(11100))]
	restricted = [{"position": 192, "transponder": satellites[0].transponders[0].label(), "sources": sorted(licence.RESTRICTED)}]
	files, left_out, _ = registry.export(FMT, {"satellite": satellites}, provenance=restricted)
	assert left_out == 1 and [e.frequency for e in satlook.read(files["europe.smd"])[0]] == [11100]
	assert "11000" not in files["satellites.txt"]


def test_the_warnings_are_the_same_everywhere():
	start = satlook.WARNING.replace("**", "").replace("\n  ", " ")
	for warning in ("EXPERIMENTAL", "Micro+, Micro G2 and Micro HD of Emitor only", "does not fit the Satlook Lite", "replaces all 100 transponders",
			"make a backup first", "at your own risk", "not made, checked or endorsed by Emitor"):
		assert warning in start, warning
	for text in (satlook.README, *((ROOT / "docs" / d / "satlook.md").read_text(encoding="utf-8") for d in ("users", "data/formats"))):
		assert satlook.WARNING in text[:1500]
	assert all("experimental" in text.lower() for text in (FMT.readme, FMT.report, FMT.use))
	page = (ROOT / "docs" / "users" / "satlook.md").read_text(encoding="utf-8")
	assert set(re.findall(r"raw/results/formats/satlook/(\S+?)\.smd", page)) == {r.name for r in satlook.REGIONS}


def broken(*_):
	raise RuntimeError("broken")


@pytest.mark.parametrize("name, wrong", [("export", broken), ("export", lambda *_: ({"README.md": "x", "europe.smd": "x", "satellites.txt": "x"}, {})),
	("validate_folder", lambda _: (1, ["europe.smd: broken"]))])
def test_a_run_goes_on_when_the_format_fails(tmp_path, monkeypatch, name, wrong):
	real = satlook.validate_folder
	monkeypatch.setattr(satlook, name, wrong)
	folder = tmp_path / "results" / "formats" / "satlook"
	summary, problems = registry.make_files(FMT, str(folder), {"satellite": [sat(192, "A", tp(11000))]})
	assert summary.startswith("experimental, not made in this run (") and problems == []
	assert [p.name for p in folder.iterdir()] == ["README.md"]
	monkeypatch.setattr(satlook, "validate_folder", real)
	registry.archive(FMT, str(folder))
	assert layout.check(str(tmp_path / "results")) == [] and published.check_layout(str(tmp_path / "results")) == []


def test_a_damaged_file_is_not_published(tmp_path):
	folder = tmp_path / "formats" / "satlook"
	registry.make_files(FMT, str(folder), {"satellite": [sat(192, "A", tp(11000))]})
	registry.archive(FMT, str(folder))
	assert published.check_layout(str(tmp_path)) == []
	data = (folder / "europe.smd").read_bytes()
	(folder / "europe.smd").write_bytes(data[:-1])
	assert [f.level for f in published.check_layout(str(tmp_path))] == ["error"]
	(folder / "europe.smd").write_bytes(data)
	(folder / "stray.smd").write_bytes(data)
	(folder / "satellites.txt").unlink()
	assert satlook.validate_folder(str(folder))[1] == ["stray.smd: not a file of the Satlook folder", "the lists and satellites.txt belong together"]
