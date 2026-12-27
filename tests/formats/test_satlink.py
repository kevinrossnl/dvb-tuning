"""The experimental format for the satellite meter Satlink ST-6986 (dvbgen/formats/satlink.py,
docs/data/formats/satlink.md): the bytes of user_db.bin written out by hand, what comes in, the limits, the licence filter,
the warnings of the README, and that a run goes on when the format fails. Every list here is made up."""
import shutil
import struct
import subprocess
import sys
import tarfile
from dataclasses import replace
from pathlib import Path

import pytest

from dvbgen import layout, published
from dvbgen.formats import licence, registry, satlink
from dvbgen.model import Satellite, Transponder

ROOT = Path(__file__).resolve().parents[2]
LISTS = ROOT / "tests" / "data" / "vdr"
SCRIPT = ROOT / "scripts" / "results" / "export_format.py"
FMT = registry.get("satlink")


def tp(mhz, rate=22000, polarization=0, system=1, modulation=2, **values):
	return Transponder(mhz * 1000, polarization, rate * 1000, 3, system, modulation, **values)


def sat(tenths, name, *transponders, band=""):
	label = f"{abs(tenths) / 10:.1f}{'W' if tenths < 0 else 'E'}"
	return Satellite(tenths, f"{label} {band}{name}", 1, list(transponders))


def content(*satellites):
	files, left = satlink.export(list(satellites))
	return satlink.read(files["user_db.bin"]), left, files["satellites.txt"]


def test_every_byte_of_a_small_file():
	files, left = satlink.export([sat(19, "Example 7", tp(11700, 27500, 1), tp(10800)), sat(-20, "Example 5", tp(11000))])
	lnb = "6829 1626 40970000"  # 10600 and 9750 MHz, 1210 times 32

	def name(text):
		return text.encode("utf-16-le").ljust(52, b"\0")

	body = (bytes.fromhex("0000 0000 00000000 1e14 1e14 00008001") + name("DVB-T/T2") + bytes(4)
		+ bytes.fromhex("0100 0000 0080c701 1e14 1e14 00000002") + name("DVB-C") + bytes(4)
		+ bytes.fromhex("0200 0000 00086440" + lnb) + name("Example 5") + b"\1\0\0\0"  # 2.00 degrees west
		+ bytes.fromhex("f82a 0000 f0550000 00 00 0300 00 00 0200") + bytes(24) + bytes(4)
		+ bytes.fromhex("0400 0000 00085f00" + lnb) + name("Example 7") + b"\2\0\0\0"  # 1.90 degrees east
		+ bytes.fromhex("302a 0000 f0550000 00 00 0500 00 00 0400") + bytes(24) + bytes(4)
		+ bytes.fromhex("b42d 0000 6c6b0000 00 40 0600 00 02 0400") + bytes(24) + bytes(4))  # vertical, the high band
	head = b"*^_^*DB(^o^)" + struct.pack("<7I", len(body), 68, 4, 40, 3, 200, 0) + bytes(8)
	assert files["user_db.bin"] == head + struct.pack("<I", satlink.checksum(body)) + bytes(12) + body
	assert left == {}


def test_the_checksum_is_crc32_mpeg2():
	assert satlink.checksum(b"123456789") == 0x0376E6E7  # the check value in the catalogues of CRCs


def test_a_file_there_and_back():
	satellites = [("One", -3000, [(10700, 2000, 0), (12750, 45000, 1)]), ("Two", 18000, [(11699, 22000, 1), (11700, 22000, 0)])]
	assert satlink.read(satlink.database(satellites)) == satellites


@pytest.mark.parametrize("place", [0, 12, 16, 20, 28, 36, 40, 48, 52, 64, 68, 76, 80, 130, 64 + 2 * 72, 64 + 3 * 72 + 20, -1])
def test_one_wrong_byte_is_found(place):
	data = bytearray(satlink.database([("One", 100, [(11000, 22000, 0)])]))
	data[place] ^= 1
	with pytest.raises(ValueError):
		satlink.read(bytes(data))
	for damaged in (data[:-1], data[:70], b"", data + b"\0"):
		with pytest.raises(ValueError):
			satlink.read(bytes(damaged))


def test_what_the_meter_can_not_take_is_left_out_and_counted():
	satellites, left, text = content(sat(192, "Example 1", tp(11000), tp(11001, 22100), tp(11002, polarization=2), tp(11100, polarization=3),
		tp(11200, 1999), tp(11250, 45001), tp(11300, modulation=5), tp(11350, modulation=0), tp(11400, is_id=3),
		tp(11450, is_id=-1), tp(11500, t2mi_plp_id=0, t2mi_pid=4096), tp(11600, pls_mode=1, pls_code=8),
		tp(12000, system=0, modulation=0), tp(12100, system=0, modulation=2), tp(4000), tp(20000)))
	assert satellites == [("Example 1", 1920, [(11000, 22000, 0), (11100, 22000, 1), (11450, 22000, 0), (12000, 22000, 0)])]
	assert left == {"duplicate": 2, "symbol rate": 2, "modulation": 3, "multistream": 1, "T2MI": 1, "scrambled": 1}
	assert "Transponders left out: 1 T2MI, 2 duplicate, 3 modulation, 1 multistream, 1 scrambled, 2 symbol rate\n" in text


def test_one_stream_the_meter_can_take_is_enough():
	for transponders in ([tp(11000, is_id=1), tp(11000)], [tp(11000), tp(11000, is_id=1)]):
		assert content(sat(192, "Example 1", *transponders))[:2] == ([("Example 1", 1920, [(11000, 22000, 0)])], {"duplicate": 1})


def test_only_ku_band_and_the_real_position():
	"""satellites.xml has the C and Ka band of a position 0.1 and 0.2 degree further out."""
	satellites, _, _ = content(sat(100, "Example 1", tp(4000), band="C-band "), sat(100, "Example 1", tp(11000), band="Ku-band "))
	assert satellites == [("Example 1", 1000, [(11000, 22000, 0)])]
	mixed = Satellite(-71, "7.0W C-band Example 2", 1, [tp(4000), tp(4100), tp(11000)])
	assert content(mixed)[0] == [("Example 2", -700, [(11000, 22000, 0)])]


@pytest.mark.parametrize("name, wanted", [
	("Example 1", "Example 1"),
	("Example 10-02 & Other 5", "Example 10-02"),
	("Example 1A/2B/3C/4D", "Example 1A/2B/3C"),
	("Long Example 12 West B", "Long Example 12"),
	("T\u00fcrk\u00c4lem 1", "TurkAlem 1"),
	("Averyveryverylongname", "Averyveryverylon"),
	("\u4e2d", ""),
])
def test_a_name_fits(name, wanted):
	assert satlink.short_name(name) == wanted


def test_two_satellites_never_have_the_same_name():
	satellites, _, _ = content(sat(100, "Example Number 1", tp(11000)), sat(1205, "Example Number 1", tp(11000)), sat(130, "\u4e2d", tp(11000)))
	assert [name for name, _, _ in satellites] == ["Example Number 1", "13.0E", "Example N 120.5E"]


def test_the_nearest_satellites_come_first_and_whole(monkeypatch):
	def one(tenths, count):
		return sat(tenths, f"Example {tenths}", *(tp(10700 + 20 * n) for n in range(count)))

	monkeypatch.setattr(satlink, "MODEL", replace(satlink.MODEL, max_transponders=6))
	satellites, left, text = content(one(-900, 1), one(90, 2), one(110, 3), one(300, 4), one(120, 97), sat(200, "Example 9", tp(11000, 1000)))
	assert [(position, len(keys)) for _, position, keys in satellites] == [(-9000, 1), (900, 2), (1100, 3)]  # west to east
	assert left == {"no room": 101, "symbol rate": 1}
	out = text.split("Satellites left out")[1].splitlines()[2:5]
	assert [line.split() for line in out] == [["12.0E", "Example", "120", "97", "more", "than", "96", "transponders"],
		["20.0E", "Example", "9", "0", "no", "transponder", "the", "meter", "can", "take"], ["30.0E", "Example", "300", "4", "no", "room"]]
	monkeypatch.setattr(satlink, "MODEL", replace(satlink.MODEL, max_satellites=3))
	assert [position for _, position, _ in content(one(-900, 1), one(90, 2))[0]] == [900]


def test_never_more_than_the_meter_was_seen_to_hold():
	many = [sat(n * 10, f"Example {n}", *(tp(10700 + 20 * i) for i in range(1 + n % 40))) for n in range(180)]
	files, _ = satlink.export(many)
	size, satellites, _, transponders, _, channels = struct.unpack_from("<6I", files["user_db.bin"], 16)
	assert (size, channels) == (68, 0) and satellites <= 89 and transponders <= 1669
	good = [("One", 0, [(11000, 22000, 0)])]
	satlink.database(good)
	for bad in ([(f"S{n}", n, []) for n in range(88)], [("One", 18001, [])], [("A name of 17 char", 0, [])], [("One", 0, [(10699, 22000, 0)])],
			[("One", 0, [(11000, 45001, 0)])], [("One", 0, [(11000, 22000, 0)] * 97)], [(f"S{n}", n, [(11000, 22000, 0)] * 96) for n in range(18)]):
		with pytest.raises(ValueError):
			satlink.database(bad)


def test_the_command_writes_the_same_bytes_every_time(tmp_path):
	made = []
	for run in ("a", "b"):
		out = tmp_path / run / "satlink"
		r = subprocess.run([sys.executable, str(SCRIPT), "satlink", str(LISTS / "satellites.xml"), str(out), "--provenance",
			str(LISTS / "satellites-provenance.json")], capture_output=True, text=True)
		assert r.returncode == 0, r.stderr
		assert r.stdout.startswith(f"{out}/user_db.bin with ") and "1 licence" in r.stdout
		assert registry.check_files(FMT, str(out)) == (1, [])
		registry.archive(FMT, str(out))
		made.append({p.name: p.read_bytes() for p in out.iterdir()})
	assert made[0] == made[1] and sorted(made[0]) == ["README.md", "satellites.txt", "satlink.tar.gz", "user_db.bin"]
	with tarfile.open(tmp_path / "a" / "satlink" / "satlink.tar.gz") as tar:
		assert sorted(tar.getnames()) == ["satlink/README.md", "satlink/satellites.txt", "satlink/user_db.bin"]


def test_what_only_a_restricted_list_has_is_not_in_the_file():
	satellites = [sat(192, "Example 1", tp(11000), tp(11100))]
	restricted = [{"position": 192, "transponder": satellites[0].transponders[0].label(), "sources": sorted(licence.RESTRICTED)}]
	files, left_out, _ = registry.export(FMT, {"satellite": satellites}, provenance=restricted)
	assert left_out == 1 and satlink.read(files["user_db.bin"]) == [("Example 1", 1920, [(11100, 22000, 0)])]


def test_the_readme_starts_with_the_warnings():
	text = " ".join(satlink.README.replace("**", "").split())
	start = text[:text.index("## Load it")]
	for warning in ("EXPERIMENTAL", "one Satlink ST-6986 with firmware 3.26 only", "Do not load it on another model",
			"It replaces everything", "all channels", "all settings per satellite (LNB, DiSEqC, motor)", "with other record sizes", "Make a backup of `User DB` first",
			"choose only `User DB`", "Never choose `All Code` or `Maincode`", "Keep the power and the USB stick connected",
			"the meter may not start again", "at your own risk", "not made, checked or endorsed by Satlink"):
		assert warning in start, warning
	assert satlink.README.index(satlink.WARNING) < 100
	for rest in ("DiSEqC is off", "The LNB is universal", "There are no channels", "## Go back", "Factory Setting", "HansSettings"):
		assert rest in text, rest
	for page in ("docs/users/satlink.md", "docs/data/formats/satlink.md"):  # the pages and the README give the same warning
		assert satlink.WARNING in (ROOT / page).read_text(encoding="utf-8"), page


def test_every_place_that_names_the_format_says_it_is_experimental():
	assert [f.name for f in registry.FORMATS if f.experimental] == ["satlink", "satlook"]
	assert all("experimental" in text.lower() for text in (FMT.readme, FMT.report, FMT.use))


def test_the_form_for_another_device_asks_what_the_page_says():
	form = (ROOT / ".github" / "ISSUE_TEMPLATE" / "test-another-device.yml").read_text(encoding="utf-8")
	page = (ROOT / "docs" / "users" / "satlink.md").read_text(encoding="utf-8")
	part = page[page.index("## Other receivers and meters"):]
	assert "issues/new?template=test-another-device.yml" in part and "satlink.md#other-receivers-and-meters" in form
	assert [line.split()[-1] for line in form.splitlines() if line.startswith("    id:")] == ["brand", "model", "firmware", "restore", "sizes", "more"]
	for text in (form, part):
		assert "ever load the file of the ST-6986 on another model" in text and "at your own risk" in text and "no promise" in " ".join(text.split())
	assert "Do not attach your backup" in form and "Do not post the whole backup" in part


def test_the_record_sizes_of_a_backup(tmp_path, capsys):
	good = satlink.database([("One", 100, [(11000, 22000, 0)])])
	backup = tmp_path / "user_db.bin"
	# (68, 40, 200) and, as another model has them, (72, 24, 196)
	for data, code, said in ((good, 0, "68, 40 and 200: the same"), (good[:16] + struct.pack("<6I", 72, 1, 24, 1, 196, 1) + good[40:], 1,
			"72, 24 and 196: NOT those of this format (68, 40 and 200). Do not load"), (b"x" * 99, 1, "not a User DB"), (good[:63], 1, "not a User DB")):
		backup.write_bytes(data)
		assert satlink.main([str(backup)]) == code
		assert said in "".join(capsys.readouterr())
		assert backup.read_bytes() == data
	assert satlink.main([str(tmp_path / "none")]) == 1 and satlink.main([]) == 2
	# the numbers the user page has people read
	assert (good[16], good[24], good[32]) == struct.unpack_from("<I4xI4xI", good, 16) == satlink.MODEL.sizes == (68, 40, 200)


def broken_writer(*_):
	raise RuntimeError("broken")


def broken_check(_):
	raise ValueError("broken")


@pytest.mark.parametrize("name, broken, reason", [
	("export", broken_writer, "RuntimeError: broken"),
	("export", lambda satellites: ({"README.md": "x", "user_db.bin": b"x", "satellites.txt": "x"}, {}), "ValueError: does not start"),
	("export", lambda satellites: ({"user_db.bin": None}, {}), "Error: "),
	("validate_folder", lambda directory: (1, ["user_db.bin: broken"]), "user_db.bin: broken"),
	("read", broken_check, "ValueError: broken"),
])
def test_a_run_goes_on_when_the_format_fails(tmp_path, monkeypatch, name, broken, reason):
	real = satlink.validate_folder
	monkeypatch.setattr(satlink, name, broken)
	out = tmp_path / "results"
	folder = out / "formats" / "satlink"
	summary, problems = registry.make_files(FMT, str(folder), {"satellite": [sat(192, "Example 1", tp(11000))]})
	assert summary.startswith("experimental, not made in this run (") and reason in summary and problems == []
	assert [p.name for p in folder.iterdir()] == ["README.md"] and (folder / "README.md").read_text(encoding="utf-8") == satlink.README
	monkeypatch.setattr(satlink, "validate_folder", real)
	registry.archive(FMT, str(folder))  # what the publication expects is there, and its checks pass
	assert layout.check(str(out)) == [] and published.check_layout(str(out)) == []
	assert registry.check_folder(FMT, str(folder)) == (0, [])


def test_the_command_goes_on_when_the_format_fails(tmp_path):
	"""The exit code is what stops compare.sh."""
	code = ("import sys; sys.argv = sys.argv[1:]; sys.path.insert(0, sys.argv.pop(0)); import runpy; from dvbgen.formats import satlink; "
		"satlink.export = None; runpy.run_path(sys.argv[0], run_name='__main__')")
	r = subprocess.run([sys.executable, "-c", code, str(ROOT), str(SCRIPT), "satlink", str(LISTS / "satellites.xml"), str(tmp_path / "satlink")],
		capture_output=True, text=True)
	assert r.returncode == 0 and r.stdout.startswith("experimental, not made in this run (TypeError"), r.stderr


def test_another_format_still_stops_a_run(tmp_path, monkeypatch):
	from dvbgen.formats import dvbviewer
	monkeypatch.setattr(dvbviewer, "export", broken_writer)
	with pytest.raises(RuntimeError):
		registry.make_files(registry.get("dvbviewer"), str(tmp_path / "x"), {"satellite": []})


def test_a_damaged_file_is_not_published(tmp_path):
	"""A format that fails does not stop a run, but a published folder with a wrong file does."""
	folder = tmp_path / "formats" / "satlink"
	registry.make_files(FMT, str(folder), {"satellite": [sat(192, "Example 1", tp(11000))]})
	registry.archive(FMT, str(folder))
	assert published.check_layout(str(tmp_path)) == []
	(folder / "user_db.bin").write_bytes((folder / "user_db.bin").read_bytes()[:-1])
	assert [f.level for f in published.check_layout(str(tmp_path))] == ["error"]
	shutil.copy(folder / "README.md", folder / "stray.txt")
	(folder / "satellites.txt").unlink()
	assert sorted(satlink.validate_folder(str(folder))[1])[:1] == ["stray.txt: not a file of the Satlink folder"]
	assert "user_db.bin and satellites.txt belong together" in satlink.validate_folder(str(folder))[1]
