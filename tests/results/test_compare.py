"""scripts/results/compare.sh: the open sources, the feeds in inputs/feeds/ and the receiver scans in inputs/receivers/<account>/."""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from dvbgen import feed
from dvbgen.formats import satxml
from dvbgen.model import Observation, Transponder
from dvbgen.sources import satxml_source

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "tests" / "data"
SCAN = "eDVB services /5/\nt:00c00000:03ea:0001,s:11229000:22000000:1:2:192:2:0:1:2:0:2\n"


def workdir(tmp_path):
	work = tmp_path / "work"
	work.mkdir(parents=True)
	shutil.copytree(ROOT / "scripts", work / "scripts", ignore=shutil.ignore_patterns("__pycache__"))  # compare.sh and its helpers
	shutil.copytree(ROOT / "dvbgen", work / "dvbgen")
	plugin = work / "clients" / "enigma2" / "plugin" / "ChannelListsUpdate"
	plugin.mkdir(parents=True)
	shutil.copy(ROOT / "clients" / "enigma2" / "plugin" / "ChannelListsUpdate" / "countries.py", plugin)  # dvbgen/countries.py reads it
	open_dir = work / "open"
	open_dir.mkdir(parents=True)
	(work / "inputs" / "feeds").mkdir(parents=True)
	new = Observation("x", 192, "Astra", Transponder(12999000, 0, 27500000, 3, 1, 2))
	feed.write(str(work / "inputs" / "feeds" / "lyngsat.json"), [new], "lyngsat", "2026-12-12")
	(work / "inputs" / "receivers" / "anna").mkdir(parents=True)
	(work / "inputs" / "receivers" / "anna" / "vusolo4k.lamedb5").write_text(SCAN)
	return work


def sample_satellites(work):
	"""The satellites of a real list as the LyngSat feed, for a run that needs more than one line."""
	feed.write(str(work / "inputs" / "feeds" / "lyngsat.json"), satxml_source.observations(str(DATA / "oe-alliance-satellites.xml"), "lyngsat"),
		"lyngsat", "2026-12-12")


def dtv_cable_file(*mhz):
	"""A dvb-c file of dtv-scan-tables with these frequencies, 256-QAM."""
	return "".join(f"[{f} MHz]\n\tDELIVERY_SYSTEM = DVBC/ANNEX_A\n\tFREQUENCY = {round(f * 1000000)}\n\tSYMBOL_RATE = 6900000\n"
		"\tINNER_FEC = NONE\n\tMODULATION = QAM/256\n" for f in mhz)


def dtv_cables(work, name, *mhz):
	folder = work / "open" / "dtv-scan-tables" / "dvb-c"
	folder.mkdir(parents=True, exist_ok=True)
	(folder / name).write_text(dtv_cable_file(*mhz))


def account_id_of(login):
	"""The GitHub account id the tests give a folder (inputs/receivers/<folder>/account.json)."""
	import hashlib
	return 1000 + int(hashlib.sha256(login.lower().encode()).hexdigest()[:6], 16)


def describe(work):
	"""A description with today's scan date next to every scan that has none (a scan without a date does not count),
	and the account.json of every folder without one."""
	from datetime import date
	for scan in (work / "inputs" / "receivers").glob("*/*.lamedb5"):
		meta = scan.with_suffix(".json")
		if not meta.exists():
			meta.write_text(json.dumps({"scanned": date.today().isoformat()}))
		account = scan.parent / "account.json"
		if not account.exists():
			account.write_text(json.dumps({"id": account_id_of(scan.parent.name), "login": scan.parent.name}))


def report_of(work):
	"""The front page and the pages about the whole run, one after the other."""
	out = work / "out"
	return "\n".join(p.read_text() for p in [out / "README.md", *sorted((out / "reports").glob("*.md"))])


def run(work, **env):
	describe(work)
	r = subprocess.run(["sh", "scripts/results/compare.sh", "open", "out"], cwd=work, capture_output=True, text=True,
		env=dict(os.environ, **env))
	assert r.returncode == 0, r.stderr
	return report_of(work)


def test_compare_reads_feeds_and_receiver_folders(tmp_path):
	work = workdir(tmp_path)
	run(work)
	report = report_of(work)
	assert "- feed lyngsat: generated 2026-12-12 (weight 1.5)" in report
	assert "- Receiver scans: 1\n" in report and "| lyngsat |" in report
	for page in ("README.md", "reports/run.md", "reports/sources.md", "reports/README.md"):
		assert "anna" not in (work / "out" / page).read_text(), page
	assert "[GPL-2.0-or-later](LICENSE) for what this project makes. Files in [sources/](sources/) keep the terms of their source." in report
	assert "[SOURCES.md](SOURCES.md)" in report
	sources = (work / "out" / "SOURCES.md").read_text()
	assert "| LyngSat feed | [www.lyngsat.com](https://www.lyngsat.com) |" in sources
	assert "| 2026-12-12 (feed written) |" in sources  # the test feed has no source_fetched
	freqs = {t.frequency for s in satxml.read(str(work / "out" / "satellites.xml")) if s.position == 192 for t in s.transponders}
	assert 12999000 in freqs  # LyngSat is enough alone
	assert os.path.getsize(work / "out" / "satellites-provenance.json") > 0


def test_names_come_from_the_previous_output_first(tmp_path):
	work = workdir(tmp_path)
	sats = satxml.read(str(DATA / "oe-alliance-satellites.xml"))
	astra = next(s for s in sats if s.position == 192)
	astra.name = "Astra 19.2E (own name)"
	(work / "open" / "previous.xml").write_text(satxml.format([astra]))
	hotbird = next(s for s in sats if s.position == 130)
	feed.write(str(work / "inputs" / "feeds" / "lyngsat.json"),
		[Observation("lyngsat", 192, "Astra", t) for t in astra.transponders] + [Observation("lyngsat", 130, "Hot Bird", t) for t in hotbird.transponders], "lyngsat", "2026-12-12")
	report = run(work)
	names = {s.position: s.name for s in satxml.read(str(work / "out" / "satellites.xml"))}
	assert names[192] == "Astra 19.2E (own name)"
	assert names[130] == "Hot Bird"  # not in the previous output: the name of its source
	assert "- Satellite names: from the previous output, new positions from the heaviest source" in report
	# The changes for users since the previous output: the previous output only had 19.2E, so the other positions are new.
	data = json.loads((work / "out" / "satellites-changes.json").read_text())
	assert data["counts"]["new_satellites"] >= 1 and all(s["position"] != 192 or s["status"] != "new" for s in data["satellites"])
	assert re.match(r"Last change: [^\n]* \(this run\)\.\n\n## Satellites \(satellites.xml\)\n\n\*\*", (work / "out" / "CHANGES.md").read_text()) and "[CHANGES.md](CHANGES.md)" in report


def test_first_run_has_a_first_version_changelog(tmp_path):
	work = workdir(tmp_path)
	report = run(work)
	data = json.loads((work / "out" / "satellites-changes.json").read_text())
	assert data["first_version"] is True and re.match(r"Last change: [^\n]* \(this run\)\.\n\n## Satellites \(satellites.xml\)\n\nFirst version:",
		(work / "out" / "CHANGES.md").read_text())
	assert "First version:" in report


def test_denylisted_scans_are_left_out_but_kept(tmp_path):
	work = workdir(tmp_path)
	(work / "inputs" / "receivers" / "mallory").mkdir(parents=True)
	(work / "inputs" / "receivers" / "mallory" / "fake.lamedb5").write_text(SCAN)
	(work / "inputs" / "denylist.json").write_text(json.dumps({"accounts": {str(account_id_of("mallory")): {"login": "mallory", "since": "2026-12-12", "reason": "fake scans"}}, "receivers": {}}))
	report = run(work)
	assert "mallory" not in report and "- Receiver scans: 1, and 1 excluded" in report
	assert (work / "inputs" / "receivers" / "mallory" / "fake.lamedb5").exists()


def test_one_receiver_account_alone_adds_nothing(tmp_path):
	"""A transponder that only the receivers of one account report stays out; with a second account it goes in."""
	work = workdir(tmp_path)
	freqs = lambda: {t.frequency for s in satxml.read(str(work / "out" / "satellites.xml")) if s.position == 192 for t in s.transponders}
	unique = "eDVB services /5/\nt:00c00000:03ea:0001,s:12748000:22000000:1:2:192:2:0:1:2:0:2\n"  # in no other source
	(work / "inputs" / "receivers" / "anna" / "vusolo4k.lamedb5").write_text(unique)
	run(work)
	assert 12748000 not in freqs()
	(work / "inputs" / "receivers" / "bob").mkdir(parents=True)
	(work / "inputs" / "receivers" / "bob" / "attic.lamedb5").write_text(unique)
	run(work)
	assert 12748000 in freqs()


def test_dtv_scan_tables_is_not_read_even_when_present(tmp_path):
	"""An old cache may still hold dtv-scan-tables/: it is no satellite source (a copy of LyngSat and KingOfSat)."""
	work = workdir(tmp_path)
	d = work / "open" / "dtv-scan-tables" / "dvb-s"
	d.mkdir(parents=True)
	(d / "Astra-1N-19.2E").write_text("[CHANNEL]\n\tDELIVERY_SYSTEM = DVBS2\n\tFREQUENCY = 10714250\n\tPOLARIZATION = HORIZONTAL\n"
		"\tSYMBOL_RATE = 22000000\n\tINNER_FEC = 3/4\n\tMODULATION = PSK/8\n")
	report = run(work)
	assert "dtv" not in report


def test_a_space_in_a_receiver_path_does_not_split_it(tmp_path):
	# The pull request check only lets simple names in, but the script must not depend on that.
	work = workdir(tmp_path)
	(work / "inputs" / "receivers" / "bert jan").mkdir()
	(work / "inputs" / "receivers" / "bert jan" / "vu uno.lamedb5").write_text(SCAN)
	report = run(work)
	assert "- Receiver scans: 2\n" in report


SERVICES_SCAN = SCAN + 's:6d66:00c00000:03ea:0001:25:0:0,"Das Erste HD",p:ARD,c:000065\n'


def test_services_are_written_when_receivers_report_them(tmp_path):
	work = workdir(tmp_path)
	run(work)
	assert not (work / "out" / "services").exists()  # no source with services: the results stay as they were
	for account in ("anna", "bert"):
		(work / "inputs" / "receivers" / account).mkdir(parents=True, exist_ok=True)
		(work / "inputs" / "receivers" / account / "vusolo4k.lamedb5").write_text(SERVICES_SCAN)
	report = run(work)
	group = work / "out" / "services" / "satellites" / "19.2e"
	data = json.loads((group / "services.json").read_text())
	service = data["transponders"][0]["services"][0]
	assert (data["transponders"][0]["namespace"], service["sid"], service["name"]) == ("00c00000", 0x6D66, "Das Erste HD")
	assert service["confirmations"] == {"receiver_accounts": 2, "receivers": 2}  # no account names
	assert "anna" not in (group / "services.json").read_text()
	assert 's:6d66:00c00000:03ea:0001:25:0:0,"Das Erste HD",p:ARD\n' in (group / "lamedb5").read_text()
	assert "SERVICE_ID = 28006" in (group / "channels.dvbv5").read_text()
	assert "- Services: 1 groups in [../services/](../services/)" in report and "## Services" in report
	r = subprocess.run(["python3", "scripts/checks/services.py", "out/services"], cwd=work, capture_output=True, text=True)
	assert r.returncode == 0, r.stdout
	# the next run keeps first_seen from the previous services; RESULTS_SERVICES=off writes none
	shutil.copytree(work / "out" / "services", work / "open" / "previous-services")
	data["transponders"][0]["services"][0]["first_seen"] = "2026-01-01"
	(work / "open" / "previous-services" / "satellites" / "19.2e" / "services.json").write_text(json.dumps(data))
	run(work)
	assert json.loads((group / "services.json").read_text())["transponders"][0]["services"][0]["first_seen"] == "2026-01-01"
	run(work, RESULTS_SERVICES="off")
	assert not (work / "out" / "services").exists()


def test_cable_and_terrestrial_are_written_next_to_an_unchanged_satellites_xml(tmp_path):
	from dvbgen.formats import networkxml
	work = workdir(tmp_path)
	run(work, RESULTS_CABLE_TERRESTRIAL="off")
	before = satxml.read(str(work / "out" / "satellites.xml"))
	assert not (work / "out" / "cables.xml").exists()
	(work / "curated" / "cables").mkdir(parents=True)
	shutil.copy(ROOT / "curated" / "cables" / "operators.json", work / "curated" / "cables")
	ct_inputs(work)
	report = run(work)
	assert satxml.read(str(work / "out" / "satellites.xml")) == before
	cab = networkxml.read(str(work / "out" / "cables.xml"), "cable")
	assert [n.key for n in cab] == ["DE-kabelmusterstadt"] and len(cab[0].transponders) == 1
	assert [n.key for n in networkxml.read(str(work / "out" / "terrestrial.xml"), "terrestrial")] == ["GB-winterhill"]
	assert sorted(os.listdir(work / "out" / "sources" / "cables")) == ["README.md", "dtv-scan-tables.xml"]
	assert "## Cable (cables.xml)" in report and "## Terrestrial (terrestrial.xml)" in report
	cable = (work / "out" / "reports" / "cables.md").read_text()
	assert "Cable: not in the list of operators (1)" in cable and "| `DE-kabelmusterstadt` | Kabel Musterstadt |" in cable
	assert "[cables.xml](formats/enigma2/cables.xml)" in report and "- cables.xml: 1 transponders in 1 providers" in report
	assert (work / "out" / "cables-retention.json").exists()
	# what changed, per file: cables-changes.json / -terrestrial.json, provenance, and a section each in CHANGES.md
	assert json.loads((work / "out" / "cables-changes.json").read_text())["first_version"] is True  # no previous file
	assert json.loads((work / "out" / "terrestrial-provenance.json").read_text())[0]["network"] == "GB-winterhill"
	md = (work / "out" / "CHANGES.md").read_text()
	assert md.index("## Satellites (satellites.xml)") < md.index("## Cable (cables.xml)") < md.index("## Terrestrial (terrestrial.xml)")
	assert "First version: 1 provider, 1 transponder." in md
	assert "(satellites.xml: " in report and "; cables.xml: First version" in report


def test_trusted_accounts_and_old_scans(tmp_path):
	"""compare.sh passes curated/trusted-receivers.json to the generator and names nobody in the Run section; a scan
	whose "scanned" date is more than 90 days old is not counted and named in the report."""
	work = workdir(tmp_path)
	report = run(work)
	(work / "curated").mkdir()
	(work / "curated" / "trusted-receivers.json").write_text(json.dumps({"accounts": [{"id": account_id_of("anna"), "login": "anna"}]}))
	report = run(work)
	assert "a trusted account weighs 3" in report and "anna" not in (work / "out" / "reports" / "run.md").read_text()
	(work / "inputs" / "receivers" / "anna" / "vusolo4k.json").write_text(json.dumps({"scanned": "2020-01-01"}))
	report = run(work)
	assert "older than 90 days or has no scan date: anna/vusolo4k" in report


def test_a_second_account_that_is_not_trusted_changes_nothing_and_is_a_proposal(tmp_path):
	"""A scan of a second, not trusted test account (tests/data/receivers/) that
	reports 11229 V with 23000 kS/s where the lists have 22000 leaves satellites.xml as it was and is listed under
	"Proposals from receivers"."""
	from datetime import date
	work = workdir(tmp_path)
	(work / "curated").mkdir()
	(work / "curated" / "trusted-receivers.json").write_text(json.dumps({"accounts": [{"id": account_id_of("anna"), "login": "anna"}]}))
	xml = lambda: [l for l in (work / "out" / "satellites.xml").read_text().splitlines() if "File created on" not in l]
	run(work)
	before = xml()
	shutil.copytree(ROOT / "tests" / "data" / "receivers" / "testaccount2", work / "inputs" / "receivers" / "testaccount2")
	meta = work / "inputs" / "receivers" / "testaccount2" / "vusolo4k.json"
	meta.write_text(meta.read_text().replace('"2026-12-14"', f'"{date.today().isoformat()}"'))  # within 90 days
	report = run(work)
	assert xml() == before
	assert "## Proposals from receivers (1)" in report
	row = next(line for line in report.splitlines() if "testaccount2/vusolo4k" in line and line.startswith("| 19.2E Ku (192)"))
	assert "symbol_rate 23000" in row and "symbol_rate 22000" in row


def test_the_run_names_when_the_source_of_a_feed_was_read(tmp_path):
	"""The Run section gives source_fetched of every feed, and says so when it is long ago."""
	from datetime import date, timedelta
	work = workdir(tmp_path)
	new = Observation("x", 192, "Astra", Transponder(12999000, 0, 27500000, 3, 1, 2))
	old = (date.today() - timedelta(days=20)).isoformat()
	feed.write(str(work / "inputs" / "feeds" / "lyngsat.json"), [new], "lyngsat", "2026-12-12", source_fetched=old + "T10:00:00Z",
		schema_version=1)
	report = run(work)
	assert f"- feed lyngsat: generated 2026-12-12 (weight 1.5); source read {old} (20 days ago, older than 14 days" in report


def test_results_layout_names_every_file_by_its_delivery_system(tmp_path):
	"""File and folder names on the results branch are plural per delivery system (satellites, cables, terrestrial), with
	the type first so the files of one type stand together: sources/satellites/, services/satellites/,
	satellites-changes.json, satellites-provenance.json, satellites-retention.json, satellites-positions.md. Every file
	has a status in dvbgen/layout.py (a name of before has none)."""
	work = workdir(tmp_path)
	for account in ("anna", "bert"):
		(work / "inputs" / "receivers" / account).mkdir(parents=True, exist_ok=True)
		(work / "inputs" / "receivers" / account / "vusolo4k.lamedb5").write_text(SERVICES_SCAN)
	report = run(work)
	out = work / "out"
	for name in ("satellites-changes.json", "satellites-provenance.json", "satellites-retention.json",
			"satellites-positions.json", "satellites-positions.md"):
		assert (out / name).is_file(), name
	# compare.sh writes the top level flat; scripts/results/layout.py moves it and checks every place
	assert subprocess.run(["python3", str(ROOT / "scripts" / "results" / "layout.py"), "out"], cwd=work).returncode == 0
	report = report_of(work)
	assert "positions.md" not in report.replace("satellites-positions.md", "")  # the report links the new names only
	assert sorted(p.name for p in (out / "sources").iterdir() if p.suffix == ".xml") == []
	assert (out / "sources" / "satellites" / "lyngsat.xml").is_file()
	assert (out / "services" / "satellites" / "19.2e" / "services.json").is_file()
	assert not (out / "services" / "satellite").exists()
	assert "[sources/satellites/lyngsat.xml](../sources/satellites/lyngsat.xml)" in report
	assert "(../services/satellites/19.2e/services.json)" in report
	assert "../../provenance/satellites/19.2e.json)" in (out / "reports" / "satellites" / "19.2e.md").read_text()
	assert (out / "metadata" / "satellites-reception.json").is_file()
	assert "(satellites-reception.md)" in (out / "reports" / "README.md").read_text()
	assert "(completeness.md)" in (out / "reports" / "README.md").read_text() and "(reports/completeness.md)" in (out / "README.md").read_text()
	assert json.loads((out / "metadata" / "completeness.json").read_text())["lists"]["satellites"]["lines"] > 0
	assert (out / "reports" / "completeness.md").read_text().count("\nMade 2") == 1
	assert json.loads((out / "metadata" / "satellites-reception.json").read_text())["cells"] == []  # format 1 scans: no signal values
	r = subprocess.run(["python3", "scripts/checks/services.py", "out/services"], cwd=work, capture_output=True, text=True)
	assert r.returncode == 0, r.stdout
	# the next run reads the previous services in either layout and the retention state of before
	shutil.copytree(out / "services", work / "open" / "previous-services")
	(work / "open" / "previous-services" / "satellites").rename(work / "open" / "previous-services" / "satellite")
	run(work)
	assert (out / "services" / "satellites" / "19.2e" / "services.json").is_file()


def ct_inputs(work):
	"""A cable list and a terrestrial region of dtv-scan-tables."""
	dtv_cables(work, "de-Kabel-Musterstadt", 306)
	(work / "open" / "dtv-scan-tables" / "dvb-t").mkdir(parents=True, exist_ok=True)
	(work / "open" / "dtv-scan-tables" / "dvb-t" / "uk-WinterHill").write_text(
		"[C21]\n\tDELIVERY_SYSTEM = DVBT\n\tFREQUENCY = 474000000\n\tBANDWIDTH_HZ = 8000000\n")


def outputs(work):
	"""The XML output without the line with the run time."""
	out = {}
	for f in ("satellites.xml", "cables.xml", "terrestrial.xml"):
		p = work / "out" / f
		out[f] = "\n".join(x for x in p.read_text().splitlines() if "File created on" not in x) if p.exists() else None
	return out


def test_the_operators_lists_only_confirm(tmp_path):
	"""inputs/feeds/sat-si.json: weight 1.5, it confirms the line of KingOfSat and adds none itself."""
	work = workdir(tmp_path)
	lines = [Observation("x", 192, "Astra", Transponder(f, 0, 27500000, 3, 1, 2)) for f in (12998000, 12995000)]
	feed.write(str(work / "inputs" / "feeds" / "kingofsat.json"), lines[:1], "kingofsat", "2026-12-22")
	feed.write(str(work / "inputs" / "feeds" / "sat-si.json"), lines, "sat-si", "2026-12-22")
	report = run(work)
	text = (work / "out" / "satellites.xml").read_text()
	assert 'frequency="12995000"' not in text and "- feed sat-si: generated 2026-12-22 (weight 1.5)" in report
	assert (work / "out" / "sources" / "satellites" / "sat-si.xml").exists()
	assert "Operators' lists from the signal" in (work / "out" / "SOURCES.md").read_text()


def test_the_lines_of_the_feeds_that_are_not_for_the_lists(tmp_path):
	"""The lists are the same with and without them; they are in left-out.json."""
	out = []
	for name, extra in (("a", []), ("b", [Observation("x", 192, "Astra", Transponder(12998000, 0, 27500000, 3, 1, 2), status="test")])):
		work = workdir(tmp_path / name)
		for source in ("kingofsat", "lyngsat"):
			lines = feed.read(str(work / "inputs" / "feeds" / "lyngsat.json"))
			feed.write(str(work / "inputs" / "feeds" / f"{source}.json"), lines + extra, source, "2026-12-22")
		report = run(work)
		out.append((work / "out" / "satellites.xml").read_text().split("-->", 1)[1])
		count = json.loads((work / "out" / "left-out.json").read_text())["count"]
		assert count == ({"kingofsat": {"test": 1}, "lyngsat": {"test": 1}} if extra else {})
		assert "- Lines of the feeds that are not for the lists: " in report
	assert out[0] == out[1]


def test_the_feed_of_the_operators_lists_in_the_repository():
	"""The feed holds transponder values only (no services) and none of the NIT of 13.0E that the FastScan does not list."""
	found = feed.read(str(ROOT / "inputs" / "feeds" / "sat-si.json"))
	assert found and all(o.source == "sat-si" and not o.services and o.tsid is not None for o in found)
	assert not any(o.position == 130 and o.transponder.frequency // 1000 == 12207 for o in found)
	kept = feed.read(str(ROOT / "inputs" / "feeds" / "sat-si.json"), statuses=("test",))
	assert [(o.position, o.transponder.frequency) for o in kept] == [(130, 12207000)]
