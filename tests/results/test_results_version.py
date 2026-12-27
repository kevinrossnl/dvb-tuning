"""The checksums of the results (scripts/results/version.py)."""
import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "results" / "version.py"
spec = importlib.util.spec_from_file_location("results_version", SCRIPT)
rv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rv)


E2 = Path("formats") / "enigma2"


@pytest.fixture
def out(tmp_path):
	"""A results folder in the layout of the branch (dvbgen/layout.py)."""
	(tmp_path / "sources" / "satellites").mkdir(parents=True)
	(tmp_path / E2).mkdir(parents=True)
	(tmp_path / "metadata").mkdir()
	(tmp_path / E2 / "satellites.xml").write_text("<satellites/>\n")
	(tmp_path / "metadata" / "satellites-changes.json").write_text("{}\n")
	(tmp_path / "sources" / "satellites" / "openpli.xml").write_text("<satellites/>\n")
	(tmp_path / "README.md").write_text("report\n")
	return tmp_path


def test_sums_are_sha256sum_compatible(out):
	rv.write_sums(str(out))
	text = (out / "SHA256SUMS").read_text()
	assert [line.split("  ")[1] for line in text.splitlines()] == ["formats/enigma2/SHA256SUMS", "metadata/satellites-changes.json",
		"README.md", "sources/satellites/openpli.xml"]
	assert [line.split("  ")[1] for line in (out / E2 / "SHA256SUMS").read_text().splitlines()] == ["satellites.xml"]
	for folder in (out, out / E2):  # the receivers check what they install against the SHA256SUMS next to it
		r = subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=folder, capture_output=True, text=True)
		assert r.returncode == 0, r.stdout + r.stderr


def test_command_line(out):
	assert subprocess.run([sys.executable, str(SCRIPT), "sums", str(out)]).returncode == 0
	assert "satellites.xml" in (out / E2 / "SHA256SUMS").read_text()
	assert subprocess.run([sys.executable, str(SCRIPT), "next", str(out)], capture_output=True).returncode == 2


def parse_sums(text):
	"""{file name: checksum} of a SHA256SUMS."""
	return {line[66:]: line[:64] for line in text.splitlines()}


def test_sums_include_cable_and_terrestrial_when_published(out):
	(out / E2 / "cables.xml").write_text("<cables/>\n")
	(out / E2 / "terrestrial.xml").write_text("<locations/>\n")
	for sub in ("cables", "terrestrial"):
		(out / "sources" / sub).mkdir()
		(out / "sources" / sub / "oe-alliance.xml").write_text("x\n")
	rv.write_sums(str(out))
	names = [line.split("  ")[1] for line in (out / "SHA256SUMS").read_text().splitlines()]
	assert names == ["formats/enigma2/SHA256SUMS", "metadata/satellites-changes.json", "README.md",
		"sources/cables/oe-alliance.xml", "sources/satellites/openpli.xml", "sources/terrestrial/oe-alliance.xml"]
	assert sorted(parse_sums((out / E2 / "SHA256SUMS").read_text())) == ["cables.xml", "satellites.xml", "terrestrial.xml"]


def test_sums_cover_every_published_file(out):
	"""Every file of the results is in SHA256SUMS; the files of formats/enigma2/ and formats/dvbv5/ through the
	SHA256SUMS of their folder, which SHA256SUMS lists."""
	for name in ("provenance/satellites/19.2e.json", "provenance/cables/nl.json", "state/satellites-retention.json", "state/cables-retention.json",
			"metadata/satellites-positions.json", "reports/satellites-positions.md", "state/monitor.json", "CHANGES.md",
			"services/README.md", "services/satellites/19.2e/services.json", "services/satellites/19.2e/lamedb5",
			"formats/README.md", "formats/dvbv5/README.md", "formats/dvbv5/dvb-s/Astra-19.2E", "formats/dvbv5/dvb-c/de-Kabel",
			"formats/dvbv5/dvbv5.tar.gz"):
		(out / name).parent.mkdir(parents=True, exist_ok=True)
		(out / name).write_text(name + "\n")
	assert subprocess.run([sys.executable, str(SCRIPT), "sums", str(out)]).returncode == 0
	main = parse_sums((out / "SHA256SUMS").read_text())
	dvbv5 = parse_sums((out / "formats" / "dvbv5" / "SHA256SUMS").read_text())
	enigma2 = parse_sums((out / E2 / "SHA256SUMS").read_text())
	assert sorted(dvbv5) == ["README.md", "dvb-c/de-Kabel", "dvb-s/Astra-19.2E", "dvbv5.tar.gz"]
	published = sorted(str(p.relative_to(out)) for p in out.rglob("*") if p.is_file() and p.name != "SHA256SUMS")
	covered = set(main) | {"formats/dvbv5/" + n for n in dvbv5} | {"formats/enigma2/" + n for n in enigma2}
	for folder, names in (("provenance", ["cables/nl.json", "satellites/19.2e.json"]), ("reports", ["satellites-positions.md"])):
		own = parse_sums((out / folder / "SHA256SUMS").read_text())
		assert list(own) == names and f"{folder}/SHA256SUMS" in main and not any(f"{folder}/{n}" in main for n in names)
		covered |= {f"{folder}/{n}" for n in own}
	assert [p for p in published if p not in covered] == []
	assert "formats/dvbv5/SHA256SUMS" in main and not any(n.startswith("formats/dvbv5/") and n != "formats/dvbv5/SHA256SUMS" for n in main)
	assert list(main)[:2] == ["formats/enigma2/SHA256SUMS", "metadata/satellites-changes.json"]
	for folder in (out, out / "formats" / "dvbv5", out / E2, out / "provenance", out / "reports"):
		r = subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=folder, capture_output=True, text=True)
		assert r.returncode == 0, r.stdout + r.stderr


def test_what_the_receivers_look_up_is_in_the_part_the_shell_client_reads(out):
	"""clients/shell/channel-lists-update.sh reads the first 64 KB of SHA256SUMS (SUMS_BYTES): with thousands of files the
	lists, the changes and the tables of the region names still have to be in it."""
	from dvbgen import layout, published
	limit = int(re.search(r"^SUMS_BYTES=(\d+)$", (ROOT / "clients" / "shell" / "channel-lists-update.sh").read_text(), re.M).group(1))
	assert published.SUMS_READ == limit
	for name in layout.RECEIVER_FILES[1:]:
		(out / name).write_text("{}\n")
	for i in range(1200):  # names before "metadata/" and after it
		for folder in ("a", "sources/cables"):
			(out / folder).mkdir(parents=True, exist_ok=True)
			(out / folder / f"a-source-with-a-name-{i}.xml").write_text("x\n")
	rv.write_sums(str(out))
	text = (out / "SHA256SUMS").read_text()
	assert len(text) > 2 * limit
	assert tuple(line.split("  ")[1] for line in text.splitlines()[:len(layout.RECEIVER_FILES)]) == layout.RECEIVER_FILES
	assert not published.check_sums(str(out))
	lines = text.splitlines(True)
	(out / "SHA256SUMS").write_text("".join(lines[5:] + lines[:5]))
	assert [f.text.split(":")[1].split()[0] for f in published.check_sums(str(out))] == list(layout.RECEIVER_FILES[:5])
