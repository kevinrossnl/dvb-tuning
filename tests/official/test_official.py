"""dvbgen/official/ (the check) and scripts/cables-terrestrial/check_official.py: the official transmitter lists (information only).
The fixtures are small invented extracts in the formats of the real files."""
import json
import os
import zipfile

from dvbgen.formats import networkxml
from dvbgen import official, report_pages, run_numbers
from dvbgen.official import common
from dvbgen.official.parsers import terrestrial_cz_ctu, terrestrial_es_mtdfp, terrestrial_fi_traficom, terrestrial_gb_ofcom
from dvbgen.model import Network, TerrestrialTransponder

M = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def xlsx(path, sheets):
	"""Minimal XLSX: sheets = {name: [rows]} with inline strings and numbers."""
	with zipfile.ZipFile(path, "w") as z:
		names = list(sheets)
		z.writestr("xl/workbook.xml", f'<workbook xmlns="{M}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
			+ "".join(f'<sheet name="{n}" sheetId="{i + 1}" r:id="rId{i + 1}"/>' for i, n in enumerate(names)) + "</sheets></workbook>")
		z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
			+ "".join(f'<Relationship Id="rId{i + 1}" Target="worksheets/sheet{i + 1}.xml"/>' for i in range(len(names))) + "</Relationships>")
		for i, n in enumerate(names):
			rows = []
			for r, row in enumerate(sheets[n], 1):
				cells = []
				for c, value in enumerate(row):
					ref = f"{chr(65 + c)}{r}"
					if value is None:
						continue
					if isinstance(value, (int, float)):
						cells.append(f'<c r="{ref}"><v>{value}</v></c>')
					else:
						cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{value}</t></is></c>')
				rows.append(f'<row r="{r}">{"".join(cells)}</row>')
			z.writestr(f"xl/worksheets/sheet{i + 1}.xml", f'<worksheet xmlns="{M}"><sheetData>{"".join(rows)}</sheetData></worksheet>')


def ods(path, rows):
	t, x = "urn:oasis:names:tc:opendocument:xmlns:table:1.0", "urn:oasis:names:tc:opendocument:xmlns:text:1.0"
	body = "".join("<table:table-row>" + "".join(f"<table:table-cell><text:p>{c}</text:p></table:table-cell>" for c in row)
		+ "</table:table-row>" for row in rows)
	with zipfile.ZipFile(path, "w") as z:
		z.writestr("content.xml", f'<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
			f'xmlns:table="{t}" xmlns:text="{x}"><office:body><office:spreadsheet><table:table>{body}</table:table>'
			"</office:spreadsheet></office:body></office:document-content>")


def official_folder(tmp_path):
	d = tmp_path / "official"
	d.mkdir()
	xlsx(d / "ofcom.xlsx", {"PSB_COM_Muxes": [["Site Name", "PSB1 Channel", "PSB1 Offset", "COM4 Channel"],
		["Winter Hill", 21, "+", 24], ["Example Relay", 39, None, None]],
		"LTVMux_NIMux_GIMux": [["Site Name", "LTVMux Channel", "LTVMux Offset"], ["Winter Hill", 45, "-"]]})
	(d / "ctu.csv").write_text('Jméno,Kanál,Polarizace,Program,Typ,N_ID,TS_ID\nPRAHA,34,H,"Vysílací síť 21",DVB-T2,0x3140,0x2111\n'
		'"BRNO HADY",40,H,"Vysílací síť 22",DVB-T2,0x3140,0x2112\n', encoding="utf-8")
	(d / "traficom.json").write_text(json.dumps({"value": [{"Municipality": "Tampere", "StationName": "Mux-A Tampere",
		"ChannelNumber": 32, "Frequency": 562000000}, {"Municipality": "Tampere", "StationName": "Mux-H Tampere",
		"ChannelNumber": 45, "Frequency": 666000000}]}), encoding="utf-8")
	(d / "es").mkdir()
	ods(d / "es" / "rge1.ods", [["Red Global de cobertura Estatal 1 (RGE1)"], ["Provincia", "Centro", "Canal", "p.r.a.", "P"],
		["Asturias", "GAMONITEIRO", "38", "1 kW", "H"]])
	(d / "index.json").write_text(json.dumps({"sources": {c: {"date": "2026-12-14T00:00:00+00:00"} for c in ("GB", "CZ", "FI", "ES")}}))
	ctu_feed(d / "ctu.json", (d / "ctu.csv").read_bytes())
	ofcom_feed(d / "ofcom.json")
	return d


def ofcom_feed(path, fetched="2026-12-18T04:37:11Z"):
	"""The Ofcom feed of the maintainers (terrestrial/gb-ofcom.json): the sites and channels of the spreadsheet above."""
	from dvbgen.official import network_feed
	from dvbgen.official.network_feed import make_line
	os.makedirs(os.path.dirname(str(path)), exist_ok=True)
	lines = [make_line("terrestrial", "GB", site, {"centre_frequency": hz}) for site, hz in
		(("Winter Hill", 474166667), ("Winter Hill", 498000000), ("Winter Hill", 665833333), ("Example Relay", 618000000))]
	network_feed.write(str(path), lines, "gb-ofcom", "terrestrial", fetched[:10], source_fetched=fetched,
		attribution=terrestrial_gb_ofcom.CHECK.attribution, terms=terrestrial_gb_ofcom.FEED.terms)


def ctu_feed(path, csv_bytes, fetched="2026-12-16T00:34:32Z"):
	"""The ČTÚ feed of the maintainers (terrestrial/cz-ctu.json), made with the parser they use."""
	from collections import Counter

	from dvbgen.official import network_feed
	os.makedirs(os.path.dirname(str(path)), exist_ok=True)
	network_feed.write(str(path), terrestrial_cz_ctu.parse(csv_bytes, Counter()), "cz-ctu", "terrestrial", fetched[:10],
		source_fetched=fetched, attribution=terrestrial_cz_ctu.ATTRIBUTION, terms=terrestrial_cz_ctu.TERMS)


def test_channel_raster():
	assert common.uhf_frequency(21) == 474000 and common.uhf_frequency(5) == 177500 and common.uhf_frequency(70) is None
	assert common.channel_of(474166) == 21 and common.channel_of(177500) == 5 and common.channel_of(100000) is None


def test_readers(tmp_path):
	d = official_folder(tmp_path)
	gb = terrestrial_gb_ofcom.read(str(d / "ofcom.xlsx"))
	assert gb["sites"]["Winter Hill"] == {21, 24, 45} and gb["channels"] == {21, 24, 39, 45}
	assert 474166 in gb["frequencies"] and 665834 in gb["frequencies"]  # offsets + and -
	# The check reads the feed of the maintainers (GitHub Actions is refused): the same sites and channels
	assert terrestrial_gb_ofcom.read(str(d / "ofcom.json"))["sites"] == {"Winter Hill": {21, 24, 45}, "Example Relay": {39}}
	assert terrestrial_cz_ctu.read(str(d / "ctu.csv"))["sites"] == {"PRAHA": {34}, "BRNO HADY": {40}}
	# the check reads the feed of the maintainers: the same sites (the feed writes them in title case) and channels
	assert terrestrial_cz_ctu.read(str(d / "ctu.json"))["sites"] == {"Praha": {34}, "Brno Hady": {40}}
	assert terrestrial_fi_traficom.read(str(d / "traficom.json"))["sites"] == {"Tampere": {32, 45}}
	assert terrestrial_es_mtdfp.read(str(d / "es"))["sites"] == {"GAMONITEIRO": {38}}


def test_check_compares_per_country_and_per_site(tmp_path):
	d = official_folder(tmp_path)
	nets = [Network("GB-winterhill", "Winter Hill (Europe DVB-T/T2)", "GBR", 5, [TerrestrialTransponder(474000000), TerrestrialTransponder(490000000)]),
		Network("FI-tampere", "Tampere", "FIN", 5, [TerrestrialTransponder(562000000), TerrestrialTransponder(666000000)]),
		Network("XX-any", "Any", "", 5, [TerrestrialTransponder(800000000)])]
	path = tmp_path / "terrestrial.xml"
	path.write_text(networkxml.format_terrestrial(nets), encoding="utf-8")
	with report_pages.collecting(tmp_path):
		result = official.check(str(path), str(d))
		rows = report_pages.collected("terrestrial", "gb")["check"].rows
		assert run_numbers.numbers("terrestrial")["official"] == sum(len(p["check"].rows) for p in report_pages.pages().values())
	winter_hill = [r for r in rows if r[0] == "Winter Hill (Europe DVB-T/T2) (GB-winterhill)"]
	assert [(r[1], r[3]) for r in winter_hill] == [("channels 24, 45", "at this site in the official list, not in the region"),
		("channel 23", "in the region, not at this site in the official list")]
	assert ["the whole country", "channel 23"] in [r[:2] for r in rows]
	gb = next(c for c in result["countries"] if c["country"] == "GB")
	assert gb["state"] == "checked" and gb["not_official"] == [23] and gb["not_ours"] == [24, 39, 45]
	assert gb["sites"] == [{"network": "Winter Hill (Europe DVB-T/T2)", "missing": [24, 45], "extra": [23]}]
	fi = next(c for c in result["countries"] if c["country"] == "FI")
	assert fi["sites"] == [{"network": "Tampere", "missing": [], "extra": []}]
	text = "\n".join(official.markdown(result))
	assert "## Official terrestrial frequencies" in text and "Contains Ofcom data (c) Ofcom" in text
	assert "Source: Traficom" in text and "Source: ČTÚ" in text and "1 with other channels" in text and "`reports/terrestrial/gb.md`" in text


def test_one_line_with_the_new_differences_since_the_previous_run(tmp_path):
	"""The report says how many differences with the official lists are new since the previous run (no issue)."""
	d = official_folder(tmp_path)
	path = tmp_path / "terrestrial.xml"
	path.write_text(networkxml.format_terrestrial([Network("GB-winterhill", "Winter Hill (Europe DVB-T/T2)", "GBR", 5,
		[TerrestrialTransponder(474000000), TerrestrialTransponder(490000000)])]), encoding="utf-8")
	previous = official.check(str(path), str(d))
	assert "No previous check to compare with" in "\n".join(official.markdown(previous))
	assert "0 new differences with the official terrestrial lists since the previous run" in "\n".join(official.markdown(previous, previous))
	path.write_text(networkxml.format_terrestrial([Network("GB-winterhill", "Winter Hill (Europe DVB-T/T2)", "GBR", 5,
		[TerrestrialTransponder(474000000), TerrestrialTransponder(490000000), TerrestrialTransponder(802000000)])]), encoding="utf-8")
	now = official.check(str(path), str(d))
	assert official.new_differences(now, previous) == sorted(official.differences(now) - official.differences(previous))
	n = len(official.new_differences(now, previous))
	assert n > 0
	assert f"- {n} new differences with the official terrestrial lists since the previous run" in "\n".join(official.markdown(now, previous))
	import subprocess
	import sys
	root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
	prev_json = tmp_path / "previous.json"
	prev_json.write_text(json.dumps(previous))
	report = tmp_path / "README.md"
	r = subprocess.run([sys.executable, os.path.join(root, "scripts", "cables-terrestrial", "check_official.py"), "check", str(path), str(d),
		"--report", str(report), "--json", str(tmp_path / "now.json"), "--previous", str(prev_json)], capture_output=True, text=True)
	assert r.returncode == 0, r.stderr
	assert f"{n} new differences" in report.read_text() and (tmp_path / "now.json").exists()


def test_missing_or_unreadable_source_is_reported_not_raised(tmp_path):
	d = official_folder(tmp_path)
	(d / "ctu.json").unlink()
	(d / "traficom.json").write_text("not json")
	path = tmp_path / "terrestrial.xml"
	path.write_text(networkxml.format_terrestrial([]), encoding="utf-8")
	result = {c["country"]: c for c in official.check(str(path), str(d))["countries"]}
	assert result["CZ"]["state"] == "not available" and result["FI"]["state"].startswith("not readable")
	assert "Not checked: the source is not available." in "\n".join(official.markdown({"countries": [result["CZ"]]}))


def test_no_official_source_is_asked_by_the_check(tmp_path):
	"""A source is asked once a week, by the workflow cables-terrestrial-sources. The check reads the feeds: those of the
	maintainers from their folder, the others from the run, and never an old copy that is still in the folder."""
	from dvbgen.official import network_feed, registry
	out, mine = tmp_path / "out", tmp_path / "mine"
	(out / "es").mkdir(parents=True)
	(out / "es" / "rge1.ods").write_text("old")
	(out / "traficom.json").write_text("{}")
	(out / "ofcom.json").write_text("{}")
	ctu_feed(mine / "terrestrial" / "cz-ctu.json", "Jméno,Kanál,N_ID,TS_ID\nPRAHA,34,0x3140,0x2111\n".encode("utf-8"))
	index = official.collect(str(out), str(mine))["sources"]
	assert index["CZ"] == {"date": "2026-12-16T00:34:32Z", "files": ["ctu.json"], "feed": "inputs/feeds/terrestrial/cz-ctu.json"}
	assert terrestrial_cz_ctu.read(str(out / "ctu.json"))["sites"] == {"Praha": {34}}
	assert "no feed of the maintainers yet" in index["GB"]["error"] and index["FI"] == {} and index["ES"] == {}
	assert sorted(p.name for p in out.iterdir()) == ["ctu.json", "index.json"]
	assert json.loads((out / "index.json").read_text())["sources"] == index
	assert "no feed of the maintainers yet" in official.collect(str(out))["sources"]["CZ"]["error"]  # no feeds folder
	assert not (out / "ctu.json").exists()
	for source in official.SOURCES.values():
		weekly = [s.feed for s in registry.WORKFLOW if s.country == source.country and s.page == source.page]
		assert source.feed or [source.workflow_feed] == weekly  # every other source of the check is a weekly feed
	# the check itself: the state and the date of the feed
	feeds = tmp_path / "feeds" / "terrestrial"
	feeds.mkdir(parents=True)
	lines = [network_feed.make_line("terrestrial", "FI", "Espoo", {"centre_frequency": 562000000}, area="Espoo")]
	network_feed.write(str(feeds / "fi-traficom.json"), lines, "fi-traficom", "terrestrial", "2026-12-22",
		source_fetched="2026-12-21T23:42:58Z")
	xml = tmp_path / "terrestrial.xml"
	xml.write_text('<locations><terrestrial name="Finland, Espoo" flags="5" countrycode="FIN">'
		'<transponder centre_frequency="562000000" system="1"/></terrestrial></locations>')
	got = {c["country"]: c for c in official.check(str(xml), str(out), str(tmp_path / "feeds"))["countries"]}
	assert got["FI"]["state"] == "checked" and got["FI"]["feed"] == "terrestrial/fi-traficom.json"
	assert got["FI"]["date"] == "2026-12-21T23:42:58Z" and got["FI"]["not_official"] == []
	assert got["ES"]["state"] == "not available"


def test_every_source_names_terms_and_attribution():
	for country, s in official.SOURCES.items():
		assert s.country == country and s.terms and s.attribution and s.page.startswith("https://")
	assert official.SOURCES["GB"].attribution == "Contains Ofcom data (c) Ofcom"


def test_the_results_run_keeps_the_check_for_the_next_run():
	root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
	compare = open(os.path.join(root, "scripts", "results", "compare.sh"), encoding="utf-8").read()
	assert '--json "$O/terrestrial-official.json" --previous "$S/previous-terrestrial-official.json"' in compare


def test_one_state_per_source_the_check_reads_ofcom_from_the_feed_and_names_every_terrestrial_feed(tmp_path):
	"""terrestrial-official.json called Ofcom "not available (refused from GitHub Actions)" while its feed, delivered
	by the maintainers, was in the output: the check reads that feed, and "feeds" has the state of every terrestrial feed."""
	from dvbgen.official import network_feed, registry
	feeds = tmp_path / "feeds"
	ofcom_feed(feeds / "terrestrial" / "gb-ofcom.json")
	ctu_feed(feeds / "terrestrial" / "cz-ctu.json", "Jméno,Kanál,N_ID,TS_ID\nPRAHA,34,0x3140,0x2111\n".encode("utf-8"))
	out = tmp_path / "official"
	index = official.collect(str(out), str(feeds))["sources"]
	assert index["GB"] == {"date": "2026-12-18T04:37:11Z", "files": ["ofcom.json"], "feed": "inputs/feeds/terrestrial/gb-ofcom.json"}
	path = tmp_path / "terrestrial.xml"
	path.write_text(networkxml.format_terrestrial([Network("GB-winterhill", "Winter Hill", "GBR", 5,
		[TerrestrialTransponder(474000000)])]), encoding="utf-8")
	result = official.check(str(path), str(out), str(feeds))
	assert result["format"] == 1 and result["about"]
	gb = next(c for c in result["countries"] if c["country"] == "GB")
	assert gb["state"] == "checked" and gb["feed"] == "inputs/feeds/terrestrial/gb-ofcom.json"
	states = {f["source"]: f for f in result["feeds"]}
	assert set(states) == {s.name for s in registry.SOURCES if s.delivery == "terrestrial"}
	assert states["gb-ofcom"]["state"] == "read" and states["gb-ofcom"]["check"] == "GB" and states["gb-ofcom"]["lines"] == 4
	assert states["cz-ctu"]["check"] == "CZ" and states["de-dvbt2hd"] == {"source": "de-dvbt2hd", "country": "DE",
		"state": "not delivered", "date": None, "lines": 0, "networks": 0, "check": None}
	assert "Terrestrial feeds of official sources in this run: 2 of " in "\n".join(official.markdown(result))
	assert official.check(str(path), str(out))["feeds"] == []  # without the folder of the feeds: no states


def test_the_check_reads_the_feed_of_the_same_list(tmp_path):
	"""Traficom is no file of the folder while its feed is in the run: the check reads the feed instead of "not available"."""
	from dvbgen.official import network_feed
	from dvbgen.official.network_feed import make_line
	d = official_folder(tmp_path)
	(d / "traficom.json").unlink()
	feeds = tmp_path / "feeds"
	(feeds / "terrestrial").mkdir(parents=True)
	network_feed.write(str(feeds / "terrestrial" / "fi-traficom.json"), [make_line("terrestrial", "FI", "Tampere",
		{"centre_frequency": 562000000})], "fi-traficom", "terrestrial", "2026-12-18", source_fetched="2026-12-18T04:00:00Z")
	path = tmp_path / "terrestrial.xml"
	path.write_text(networkxml.format_terrestrial([Network("FI-tampere", "Tampere", "FIN", 5, [TerrestrialTransponder(562000000)])]),
		encoding="utf-8")
	fi = next(c for c in official.check(str(path), str(d), str(feeds))["countries"] if c["country"] == "FI")
	assert fi["state"] == "checked" and fi["feed"] == "terrestrial/fi-traficom.json" and fi["date"] == "2026-12-18T04:00:00Z"
	assert fi["sites"] == [{"network": "Tampere", "missing": [], "extra": []}]
	assert "from the feed terrestrial/fi-traficom.json 2026-12-18" in "\n".join(official.markdown({"countries": [fi]}))
	fi = next(c for c in official.check(str(path), str(d))["countries"] if c["country"] == "FI")
	assert fi["state"] == "not available"  # without the feeds: as before
