"""dvbgen/positions.py and its scripts: the position check against ITU filings, CelesTrak objects and the operators'
fleet lists (information only)."""
import importlib.util
import io
import json
import re
import os
import shutil
import ssl
import subprocess
import urllib.error
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pytest

from dvbgen import positions as p
from dvbgen.__main__ import main
from dvbgen import feed
from dvbgen.sources import satxml_source

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "tests" / "data" / "positions"
WHEN = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)


def script(name):
	spec = importlib.util.spec_from_file_location(name.replace("-", "_"), ROOT / "scripts" / name)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


def write_xlsx(path, rows, sheet="Annex 1A GSO"):
	"""A minimal workbook like the ITU annexes: an unrelated first sheet, then `sheet`; strings shared and inline."""
	ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
	rel = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
	shared = []

	def cell(ref, value):
		if isinstance(value, (int, float)):
			return f'<c r="{ref}"><v>{value}</v></c>'
		if value.startswith("inline:"):
			return f'<c r="{ref}" t="inlineStr"><is><t>{value[7:]}</t></is></c>'
		shared.append(value)
		return f'<c r="{ref}" t="s"><v>{len(shared) - 1}</v></c>'

	body = "".join(f'<row r="{i + 1}">' + "".join(cell(f"{chr(65 + j)}{i + 1}", v) for j, v in enumerate(row)) + "</row>"
		for i, row in enumerate(rows))
	with zipfile.ZipFile(path, "w") as z:
		z.writestr("xl/workbook.xml", f'<workbook {ns} {rel}><sheets><sheet name="Other" sheetId="1" r:id="rId2"/>'
			f'<sheet name="{sheet}" sheetId="2" r:id="rId1"/></sheets></workbook>')
		z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
			'relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml"/>'
			'<Relationship Id="rId2" Target="worksheets/sheet2.xml"/></Relationships>')
		z.writestr("xl/worksheets/sheet1.xml", f"<worksheet {ns}><sheetData>{body}</sheetData></worksheet>")
		z.writestr("xl/worksheets/sheet2.xml", f'<worksheet {ns}><sheetData><row r="1"><c r="A1"><v>1</v></c></row>'
			"</sheetData></worksheet>")
		z.writestr("xl/sharedStrings.xml", f"<sst {ns}>" + "".join(f"<si><t>{s}</t></si>" for s in shared) + "</sst>")


ITU_ROWS = [["ntc_id", "adm", "ntwk_org", "sat_name", "long_nom", "ntf_rsn"],
	[1, "LUX", "", "ASTRA-19.2E", 19.2, "N"],
	[2, "F", "EUT", "inline:HOTBIRD-13E", 13, "N"],
	[3, "E", "", "HISPASAT-30W", -30, "C"],
	[4, "E", "", "HISPASAT-29.6W", -29.6, "A"],
	[5, "XX", "", "BROKEN", "", "N"]]


@pytest.fixture
def itu(tmp_path):
	path = tmp_path / "itu.xlsx"
	write_xlsx(path, ITU_ROWS)
	return str(path)


# --- band step ---

def test_band_step_is_undone():
	from dvbgen.model import Transponder
	ku, c, ka = Transponder(11000000, 0, 1), Transponder(4000000, 0, 1), Transponder(19000000, 0, 1)
	assert p.real_position(192, [ku]) == (19.2, "Ku")
	assert p.real_position(131, [c, c, ku]) == (13.0, "C")
	assert p.real_position(-301, [c]) == (-30.0, "C")
	assert p.real_position(-152, [ka]) == (-15.0, "Ka")
	assert p.real_position(70, []) == (7.0, "Ku")


def test_difference_crosses_180():
	assert p.difference(179.9, -179.9) == pytest.approx(0.2)
	assert p.difference(-5, 5) == 10


# --- ITU ---

def test_itu_annex_1a_is_read_by_sheet_name(itu):
	filings = p.itu_filings(itu)
	assert [(f["name"], f["longitude"], f["reason"]) for f in filings] == [("ASTRA-19.2E", 19.2, "N"),
		("HOTBIRD-13E", 13.0, "N"), ("HISPASAT-30W", -30.0, "C"), ("HISPASAT-29.6W", -29.6, "A")]


def test_itu_workbook_without_annex_1a(tmp_path):
	path = tmp_path / "x.xlsx"
	write_xlsx(path, ITU_ROWS, sheet="Something else")
	with pytest.raises(ValueError):
		p.itu_filings(str(path))


# --- CelesTrak ---

def test_sublongitude_of_known_satellites():
	data = {g["OBJECT_NAME"]: g for g in json.loads((DATA / "celestrak-geo.json").read_text())}
	assert p.sublongitude(data["ASTRA 1N"]) == pytest.approx(19.2, abs=0.1)
	assert p.sublongitude(data["EUTELSAT HOTBIRD 13G"]) == pytest.approx(13.0, abs=0.1)
	assert p.sublongitude(data["ASTRA 1N"], WHEN) == pytest.approx(19.2, abs=0.1)  # a day after the epoch


def test_gmst_reference_value():
	# 2000-01-01 12:00 UT: GMST 280.46 degrees (the constant of the formula)
	assert p.gmst_degrees(datetime(2000, 1, 1, 12, tzinfo=timezone.utc)) == pytest.approx(280.4606, abs=0.001)


def test_only_geostationary_objects_count():
	objects = p.celestrak_objects(str(DATA / "celestrak-geo.json"), WHEN)
	assert sorted(o["name"] for o in objects) == ["ASTRA 1N", "EUTELSAT HOTBIRD 13G"]  # TDRS 3: 12 degrees inclined
	drifting = {"ECCENTRICITY": 0.0002, "INCLINATION": 0.05, "MEAN_MOTION": 1.0057}  # 1 degree a day
	assert not p.is_geostationary(drifting)


# --- status and check ---

def test_status_logic():
	assert p.status([{"x": 1}], [], True, True) == p.OK
	assert p.status([], [{"x": 1}], True, True) == p.ITU_ONLY
	assert p.status([], [], True, True) == p.NO_OBJECT
	assert p.status([], [{"x": 1}], False, True) == p.NO_OBJECT
	assert p.status([{"x": 1}], [{"x": 1}], True, False) == p.UNKNOWN


def test_check_with_all_sources(itu):
	md, data = p.run(str(DATA / "satellites.xml"), itu, str(DATA / "celestrak-geo.json"), str(DATA / "operators.json"),
		when=WHEN)
	rows = {r["position"]: r for r in data["positions"]}
	assert rows[192]["status"] == p.OK and rows[192]["objects"][0]["name"] == "ASTRA 1N"
	assert rows[131]["real"] == 13.0 and rows[131]["status"] == p.OK  # C band, one step further out
	assert rows[131]["operators"][0]["uncertain"] is True
	assert rows[-300]["status"] == p.ITU_ONLY and len(rows[-300]["itu"]) == 2  # 30W and 29.6W, within 0.5
	assert rows[450]["status"] == p.NO_OBJECT
	assert data["summary"] == "2 OK, 1 ITU only, 1 no active object found"
	assert data["unlisted_objects"] == []
	assert "| 45.0E Ku (450) | 45.0E nothing | no active object found |" in md
	assert md.index("| 45.0E Ku (450) |") < md.index("| 19.2E Ku (192) |")  # problems first
	assert "Eutelsat: Eutelsat Hotbird 13G (uncertain)" in md
	assert "2 operators, 2 satellites; 1 of 2 lists compared with the operator's fleet page by hand (2026-12-01)" in md
	json.dumps(data)


def test_missing_sources_are_not_checked(tmp_path):
	md, data = p.run(str(DATA / "satellites.xml"), str(tmp_path / "missing.xlsx"), None, None, when=WHEN)
	assert {r["status"] for r in data["positions"]} == {p.UNKNOWN}
	assert data["sources"]["itu"] == {"checked": False, "note": "file not available"}
	assert data["sources"]["celestrak"]["checked"] is False
	assert "- ITU filings: not checked (file not available)" in md
	assert "Not checked (needs CelesTrak and the operator list)." in md
	assert all(r["itu"] is None for r in data["positions"])


def test_broken_source_file_is_not_checked(tmp_path):
	broken = tmp_path / "geo.json"
	broken.write_text("<html>error</html>")
	_, data = p.run(str(DATA / "satellites.xml"), None, str(broken), None, when=WHEN)
	assert data["sources"]["celestrak"] == {"checked": False, "note": "could not read the file: JSONDecodeError"}


def test_download_error_and_dates_from_the_index(tmp_path, itu):
	index = tmp_path / "index.json"
	index.write_text(json.dumps({"itu": {"fetched": "2026-12-01T00:00:00+00:00", "file": "SNS-ref-list-2025-annexes.xlsx"},
		"celestrak": {"error": "not downloaded: 403"}}))
	_, data = p.run(str(DATA / "satellites.xml"), itu, str(tmp_path / "none.json"), None, str(index), when=WHEN)
	assert data["sources"]["itu"]["note"] == "4 filings, SNS-ref-list-2025-annexes.xlsx, downloaded 2026-12-01"
	assert data["sources"]["celestrak"] == {"checked": False, "note": "not downloaded: 403"}


def test_objects_of_tv_operators_without_a_position():
	listed = [{"position": 192, "name": "Astra", "band": "Ku", "real": 19.2}]
	objects = [{"name": "ASTRA 1N", "norad": 1, "longitude": 19.18, "inclination": 0},
		{"name": "ASTRA 3B", "norad": 2, "longitude": 23.5, "inclination": 0},
		{"name": "SOMESAT", "norad": 3, "longitude": 60.0, "inclination": 0}]
	operators = [{"name": "SES", "object_prefixes": ["astra"], "satellites": []}]
	rows, unlisted = p.check(listed, [], objects, operators)
	assert [(o["name"], o["operator"]) for o in unlisted] == [("ASTRA 3B", "SES")]


def test_command_line(tmp_path, itu):
	out, js = tmp_path / "satellites-positions.md", tmp_path / "satellites-positions.json"
	assert main(["positions", "--satellites", str(DATA / "satellites.xml"), "--itu", itu, "--celestrak",
		str(DATA / "celestrak-geo.json"), "--operators", str(DATA / "operators.json"), "--out", str(out),
		"--json", str(js)]) == 0
	assert out.read_text().startswith("# Position check")
	assert len(json.loads(js.read_text())["positions"]) == 4


def test_operators_file_is_complete():
	data = json.loads((ROOT / "curated" / "satellites" / "operators.json").read_text(encoding="utf-8"))
	names = {o["name"].split(" (")[0] for o in data["operators"]}
	for wanted in ("SES", "Eutelsat", "Intelsat", "Hispasat", "Türksat", "Arabsat", "Nilesat", "Hellas Sat", "Yahsat",
			"Space Norway", "Spacecom", "Gazprom Space Systems", "RSCC", "Thaicom", "AsiaSat", "Measat", "ABS",
			"Star One", "Telesat", "EchoStar"):
		assert wanted in names, wanted
	# Viasat and Inmarsat carry no TV that enigma2 receivers can tune (Ka-band broadband, L-band mobile): left out.
	assert not {"Viasat", "Inmarsat"} & names
	assert not any(p.startswith(("VIASAT", "INMARSAT")) for o in data["operators"] for p in o["object_prefixes"])
	for op in data["operators"]:
		assert op["fleet_url"].startswith("https://") and op["object_prefixes"] and op["satellites"]
		assert op["checked"] is None or len(op["checked"]) == 10
		assert set(op) <= {"name", "country", "fleet_url", "fleet_access", "checked", "checked_source", "object_prefixes",
			"satellites"}
		# country (optional): the seat of the operator, ISO 3166-1 alpha-2, only where it is unambiguous
		assert "country" not in op or re.fullmatch(r"[A-Z]{2}", op["country"]), op["name"]
		assert op["fleet_access"] in ("ok", "cloudflare", "waf", "legacy-tls", "bad-certificate", "timeout", "script",
			"robots", "sec"), \
			op["name"]
		if op["checked"]:
			assert op.get("checked_source"), op["name"] + ": checked without checked_source"
		sat_names = [sat["name"] for sat in op["satellites"]]
		assert len(sat_names) == len(set(sat_names)), op["name"]
		for sat in op["satellites"]:
			assert set(sat) <= {"name", "aliases", "position", "uncertain", "uncertain_reason", "inclination",
				"inclination_date"}
			assert -180 <= sat["position"] <= 180
			# The inclination (information only, never a reason for uncertain): above 1 degree, 0.01, with the date of
			# the CelesTrak elements; both fields or neither.
			assert ("inclination" in sat) == ("inclination_date" in sat), sat["name"]
			if "inclination" in sat:
				assert isinstance(sat["inclination"], (int, float)) and 1 < sat["inclination"] < 20, sat["name"]
				assert round(sat["inclination"], 2) == sat["inclination"], sat["name"]
				assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", sat["inclination_date"]), sat["name"]
			assert "inclined orbit" not in (sat.get("uncertain_reason") or ""), sat["name"] + ": inclination as a reason"
			assert sat.get("uncertain", True) is True  # only written when true
			# Every uncertain position says why (short English text); a reason without uncertain is not allowed.
			if sat.get("uncertain"):
				reason = sat.get("uncertain_reason")
				assert isinstance(reason, str) and reason.strip() == reason and reason, sat["name"] + ": no uncertain_reason"
				assert len(reason) <= 160 and all(c.isascii() and c.isprintable() or c == "°" for c in reason), sat["name"]
			else:
				assert "uncertain_reason" not in sat, sat["name"] + ": uncertain_reason without uncertain"
			# Another name of the same satellite goes in aliases, not in brackets in the name.
			assert not set(sat["name"]) & set("()/&"), sat["name"]
			if "aliases" in sat:
				aliases = sat["aliases"]
				assert isinstance(aliases, list) and aliases, sat["name"]
				assert all(isinstance(a, str) and a.strip() and a != sat["name"] for a in aliases), sat["name"]
				assert len(aliases) == len(set(aliases)), sat["name"]


def test_operators_have_their_country():
	"""The country of an operator (its seat, ISO 3166-1 alpha-2) where it is unambiguous; left out where the seat and
	the registration differ (Intelsat, Hellas Sat, ABS)."""
	data = json.loads((ROOT / "curated" / "satellites" / "operators.json").read_text(encoding="utf-8"))
	country = {o["name"].split(" (")[0]: o.get("country") for o in data["operators"]}
	assert country["Arabsat"] == "SA" and country["Spacecom"] == "IL" and country["Measat"] == "MY"
	assert {k: country[k] for k in ("SES", "Eutelsat", "Hispasat", "Türksat", "Nilesat", "Yahsat", "Space Norway",
		"Gazprom Space Systems", "RSCC", "Thaicom", "AsiaSat", "Star One", "Telesat", "EchoStar")} == {
		"SES": "LU", "Eutelsat": "FR", "Hispasat": "ES", "Türksat": "TR", "Nilesat": "EG", "Yahsat": "AE", "Space Norway": "NO",
		"Gazprom Space Systems": "RU", "RSCC": "RU", "Thaicom": "TH", "AsiaSat": "HK", "Star One": "BR", "Telesat": "CA",
		"EchoStar": "US"}
	assert country["Intelsat"] is None and country["Hellas Sat"] is None and country["ABS"] is None
	assert "country" in data["about"]


def test_operators_without_retired_satellites():
	"""Satellites found out of service at the check of 2026-12-13 (broken up, retired, drifting, not launched, lease
	ended) stay out of the list, and the corrected positions stay corrected."""
	data = json.loads((ROOT / "curated" / "satellites" / "operators.json").read_text(encoding="utf-8"))
	sats = {sat["name"]: sat for op in data["operators"] for sat in op["satellites"]}
	for gone in ("Astra 1Q", "Intelsat 33e", "Eutelsat 16A", "Badr-6", "Amos 7", "Express AM6",
			"Express AT1", "Thaicom 4", "EchoStar 10"):
		assert gone not in sats, gone
	for name, position in (("Amos 3", 78.0), ("Eutelsat 7B", 16.0), ("Badr-5", 30.5), ("Express AT2", 56.0),
			("Measat 3a", 160.0), ("Eutelsat 7 West A", -7.3)):
		assert sats[name]["position"] == position, name
	# Not in CelesTrak's active objects, but still active according to other sources: kept, as uncertain.
	assert sats["Intelsat 901"].get("uncertain") is True
	assert sats["Intelsat 901"]["uncertain_reason"] == ("not among CelesTrak's active objects, still in service "
		"according to other sources")
	# An inclined orbit is no reason for uncertain (2026-12-13): the inclination is a field of its own; satellites that
	# were uncertain only for it (and what the fleet page showed) are confirmed, the other reasons stay.
	assert sats["Astra 3B"] == {"name": "Astra 3B", "position": 23.5, "inclination": 1.93, "inclination_date": "2026-12-13"}
	# The weekly pull requests confirm or change these reasons; only check that an inclination is kept as information.
	assert "inclined orbit" not in sats["NSS-9"].get("uncertain_reason", "") and sats["NSS-9"]["inclination"] == 1.72
	# Al Yah 3 (all Ka-band broadband at 20W, no TV) is left out, like the other broadband satellites.
	assert "Al Yah 3" not in sats
	# Badr-4 stays uncertain, not for its inclination: Arabsat's fleet list (2026-12-14) still gives 26.0E, while
	# CelesTrak measures 34.5E (2026-12-17: 34.6E), so the list keeps the measured position.
	assert sats["Badr-4"]["uncertain"] and sats["Badr-4"]["position"] == 34.5
	assert sats["Badr-4"]["uncertain_reason"].startswith("on the fleet page at 26.0E, listed at 34.5E")
	assert "inclined orbit" not in sats["Badr-4"]["uncertain_reason"]
	for name in ("Eutelsat 33F", "Eutelsat 174A", "Hispasat 72W-1", "Yamal 402", "Star One C2", "Anik F1R", "Anik F2",
			"Anik F3", "EchoStar 11"):
		assert not sats[name].get("uncertain") and sats[name]["inclination"] > 1, name
	# 2026-12-13: Astra 3C is "ASTRA 5B" at CelesTrak, Astra 2E is at 28.5E.
	assert "Astra 5B" in sats["Astra 3C"]["aliases"] and not sats["Astra 3C"].get("uncertain")
	assert sats["Astra 2E"]["position"] == 28.5
	assert sats["Al Yah 1"]["aliases"] == ["Yahsat 1A"] and sats["Hispasat 72W-1"]["aliases"] == ["Amazonas 2"]


# --- scripts ---

class Answer(io.BytesIO):
	status = 200

	def __enter__(self):
		return self

	def __exit__(self, *args):
		return False


PAGE = (b"<html><body><h1>Our fleet</h1><ul><li>Astra 1KR</li><li>ASTRA&nbsp;1M</li><li>SES-5 at 5&deg;E</li>"
	b"<li>Intelsat 10-02</li><li>Astra 5B</li><li>SES-17</li></ul><p>Results FY26, SES 2025 report, "
	b"<a href='/img/SES%2099.png'>x</a></p><script>{\"name\":\"Astra 3C\"}</script></body></html>")
FLEET = {"name": "SES", "fleet_url": "https://ses.example/fleet", "fleet_access": "ok", "checked": None,
	"object_prefixes": ["ASTRA", "SES-"], "satellites": [{"name": "Astra 1KR", "position": 19.2},
	{"name": "Astra 1M", "position": 19.2}, {"name": "SES-5", "position": 4.8}, {"name": "Astra 3C", "position": 23.5},
	{"name": "Astra 2F", "position": 28.2}]}


def fake_web(pages):
	"""An opener for scripts/satellites/check_operators.py: pages {host: callable(request, context) -> bytes or raises}."""
	calls = []

	def opener(request, timeout, context):
		calls.append((request.full_url, request.get_method(), context))
		host = request.full_url.split("/")[2]
		return Answer(pages[host](request, context))
	return opener, calls


def http_error(code, headers):
	def raise_it(request, context):
		raise urllib.error.HTTPError(request.full_url, code, "refused", headers, None)
	return raise_it


def test_check_operators_classifies_the_fleet_pages(tmp_path, capsys):
	"""ok; Cloudflare (or another bot protection): blocked, no FAIL, not worked around; an untrusted certificate: WARNING,
	the page is not used (never fetched without the certificate check); old TLS: WARNING and fetched with legacy TLS (the
	certificate still checked); no answer: FAIL. Only a difference from fleet_access is a change."""
	def bad_certificate(request, context):
		if context.verify_mode != ssl.CERT_NONE:
			raise urllib.error.URLError(ssl.SSLCertVerificationError(1, "certificate verify failed"))
		return PAGE

	def old_tls(request, context):
		if context.minimum_version != ssl.TLSVersion.TLSv1:
			raise urllib.error.URLError(ssl.SSLError(1, "[SSL: SSLV3_ALERT_HANDSHAKE_FAILURE] sslv3 alert handshake failure"))
		assert context.verify_mode == ssl.CERT_REQUIRED  # only the TLS version is relaxed
		return PAGE

	def no_tls_at_all(request, context):
		raise urllib.error.URLError(ssl.SSLError(1, "[SSL: SSLV3_ALERT_HANDSHAKE_FAILURE] sslv3 alert handshake failure"))

	def timeout(request, context):
		raise urllib.error.URLError(TimeoutError("timed out"))

	pages = {"ok.example": lambda r, c: PAGE,
		"cf.example": http_error(403, {"Server": "cloudflare", "cf-ray": "1"}),
		"challenge.example": http_error(503, {"cf-mitigated": "challenge", "Server": "cloudflare"}),
		"akamai.example": http_error(403, {"Server": "AkamaiGHost"}),
		"gone.example": http_error(404, {"Server": "nginx"}),
		"cert.example": bad_certificate, "tls.example": old_tls, "notls.example": no_tls_at_all, "slow.example": timeout,
		"known-slow.example": timeout, "back.example": lambda r, c: PAGE}
	known = {"cf.example": "cloudflare", "cert.example": "bad-certificate", "notls.example": "legacy-tls",
		"known-slow.example": "timeout", "back.example": "timeout"}
	ops = [dict(FLEET, name=host.split(".")[0], fleet_url=f"https://{host}/fleet", fleet_access=known.get(host, "ok"))
		for host in pages]
	path = tmp_path / "ops.json"
	path.write_text(json.dumps({"operators": ops}))
	opener, calls = fake_web(pages)
	out = tmp_path / "fleet.json"
	assert script("satellites/check_operators.py").main([str(path), "--json", str(out)], opener) == 1  # gone and slow: FAIL
	text = capsys.readouterr().out
	rows = {r["name"]: r for r in json.loads(out.read_text())["operators"]}
	assert {n: (r["status"], r["access"], r["change"]) for n, r in rows.items()} == {
		"ok": ("ok", "ok", False), "cf": ("blocked", "cloudflare", False), "challenge": ("blocked", "cloudflare", True),
		"akamai": ("blocked", "waf", True), "gone": ("FAIL", "unreachable", True),
		"cert": ("WARNING", "bad-certificate", False), "tls": ("WARNING", "legacy-tls", True),
		"notls": ("WARNING", "legacy-tls", False), "slow": ("FAIL", "timeout", True),
		"known-slow": ("WARNING", "timeout", False), "back": ("ok", "ok", True)}
	assert "timed out — checked by the maintainers by hand" in rows["known-slow"]["detail"]
	assert "known: timeout, now: ok" in rows["back"]["line"]  # reachable again: a finding
	assert "blocked cf: https://cf.example/fleet (blocked (Cloudflare) — checked by the maintainers by hand; HTTP 403;" in text
	assert "known: ok, now: cloudflare" in rows["challenge"]["line"] and "known" not in rows["cf"]["line"]
	assert rows["cert"]["fallback"] is None and "text" not in rows["cert"]
	assert "page not used" in rows["cert"]["detail"] and "certificate not trusted" in rows["cert"]["detail"]
	assert rows["tls"]["fallback"] == "fetched with legacy TLS" and "fetched with legacy TLS" in rows["tls"]["line"]
	assert "page not fetched" in rows["notls"]["detail"]
	assert "names" not in rows["cert"] and "names" in rows["tls"] and "names" not in rows["cf"]
	assert "FAIL    slow:" in text and "11 fleet pages: 2 ok, 3 blocked, 4 warning, 2 FAIL; 6 changed" in text
	# Never worked around: one request to a blocked page, always GET with the same User-Agent, no cookies or data.
	assert [c for c in calls if "cf.example" in c[0]] and len([c for c in calls if "cf.example" in c[0]]) == 1
	assert {m for _, m, _ in calls} == {"GET"}
	# The certificate is always checked: an untrusted one is not asked again without the check.
	assert [c[2].verify_mode for c in calls if "cert.example" in c[0]] == [ssl.CERT_REQUIRED]
	assert all(c[2].verify_mode == ssl.CERT_REQUIRED and c[2].check_hostname for c in calls)


def test_check_operators_request_has_no_cookies_or_body():
	co = script("satellites/check_operators.py")
	seen = []

	def opener(request, timeout, context):
		seen.append(request)
		return Answer(b"<p>Astra 1KR</p>")
	co.fetch("https://a.example/", opener=opener)
	(request,) = seen
	assert request.data is None and not request.has_header("Cookie") and request.get_method() == "GET"
	assert request.get_header("User-agent") == co.USER_AGENT


def test_check_operators_compares_names_on_the_page():
	"""Same normalisation as scripts/satellites/operators_update.py; names in scripts count; years, fiscal years and encoded
	links are no satellite names. Information only."""
	names = script("satellites/check_operators.py").page_names(PAGE.decode(), FLEET)
	assert names == {"page_has_names": True, "missing_on_page": ["Astra 2F"], "not_listed": ["Astra 5B", "SES-17"]}
	empty = script("satellites/check_operators.py").page_names("<div id='app'></div><script src='app.js'></script>", FLEET)
	assert empty == {"page_has_names": False, "missing_on_page": [], "not_listed": []}
	other = dict(FLEET, object_prefixes=["EUTELSAT", "INTELSAT", "THOR"],
		satellites=[{"name": "Eutelsat 7 West A", "position": -7.3}, {"name": "Telstar 12 Vantage", "position": -15.0}])
	text = ("Eutelsat 7 West A, EUTELSAT 7B, Thor 5/6/7, Telstar 12 Vantage, Intelsat 10-02, Hispasat 30W-6, "
		"this is 5 times more")
	assert script("satellites/check_operators.py").page_names(text, other) == {"page_has_names": True, "missing_on_page": [],
		"not_listed": ["EUTELSAT 7B", "Intelsat 10-02", "Thor 5"]}
	# An alias counts both ways: Astra 3C is on the page as "Astra 5B", Astra 2F not.
	aliased = dict(FLEET, satellites=FLEET["satellites"][:3] + [{"name": "Astra 3C", "aliases": ["Astra 5B"],
		"position": 23.5}, FLEET["satellites"][4]])
	assert script("satellites/check_operators.py").page_names(PAGE.decode(), aliased) == {"page_has_names": True,
		"missing_on_page": ["Astra 2F"], "not_listed": ["SES-17"]}


def test_check_operators_reads_pages_built_by_scripts_from_the_headless_browser(tmp_path, capsys):
	"""fleet_access "script": the names come from the visible text of scripts/satellites/fetch_script_pages.py (--rendered), never
	a FAIL; blocked in the action: a change to cloudflare or waf (never worked around); robots.txt or an error: WARNING;
	without --rendered only the usual GET, without names."""
	co = script("satellites/check_operators.py")
	script_op = dict(FLEET, fleet_access="script")
	ops = [dict(script_op, name=n, fleet_url=f"https://{n}.example/fleet") for n in ("read", "cf", "robots", "broken", "none")]
	path = tmp_path / "ops.json"
	path.write_text(json.dumps({"operators": ops}))
	rendered = tmp_path / "script-pages.json"
	rendered.write_text(json.dumps({"date": "2026-12-14", "pages": {
		"read": {"status": "ok", "access": "script", "detail": "HTTP 200", "text": "Our fleet\nASTRA 1KR\n19.2E\nAstra 1M\nSES-17"},
		"cf": {"status": "blocked", "access": "cloudflare", "detail": "Cloudflare, HTTP 403", "text": None},
		"robots": {"status": "robots", "access": "script", "detail": "not allowed by robots.txt", "text": None},
		"broken": {"status": "error", "access": "script", "detail": "TimeoutError: page.goto", "text": None}}}))
	opener, calls = fake_web({"none.example": lambda r, c: b"<div id='app'></div>"})
	out = tmp_path / "fleet.json"
	assert co.main([str(path), "--json", str(out), "--rendered", str(rendered)], opener) == 0  # never a FAIL
	data = json.loads(out.read_text())
	rows = {r["name"]: r for r in data["operators"]}
	assert {n: (r["status"], r["access"], r["change"]) for n, r in rows.items()} == {
		"read": ("ok", "script", False), "cf": ("blocked", "cloudflare", True), "robots": ("WARNING", "script", False),
		"broken": ("WARNING", "script", False), "none": ("ok", "script", False)}
	assert [c[0] for c in calls] == ["https://none.example/fleet"]  # only the page without a rendered text is fetched
	assert rows["read"]["names"] == {"page_has_names": True, "missing_on_page": ["SES-5", "Astra 3C", "Astra 2F"],
		"not_listed": ["SES-17"]}
	assert "ASTRA 1KR" in rows["read"]["text"] and "built by scripts, read with a headless browser" in rows["read"]["line"]
	assert "blocked in the action (Cloudflare, HTTP 403)" in rows["cf"]["detail"] and "set fleet_access to cloudflare" in rows["cf"]["detail"]
	assert "robots.txt does not allow" in rows["robots"]["detail"]
	assert "names" not in rows["none"] and "text" not in rows["none"]
	assert "not read with a headless browser in this run" in rows["none"]["detail"]
	assert data["date"] and "5 fleet pages: 2 ok, 1 blocked, 2 warning, 0 FAIL; 1 changed" in capsys.readouterr().out


def test_check_operators_never_fetches_a_page_that_robots_txt_does_not_allow(tmp_path, capsys):
	"""fleet_access "robots": a WARNING ("checked by the maintainers by hand"), no request at all, never a FAIL and no
	change; with --rendered too."""
	co = script("satellites/check_operators.py")
	ops = [dict(FLEET, name="Measat", fleet_url="https://measat.example/fleet", fleet_access="robots")]
	path = tmp_path / "ops.json"
	path.write_text(json.dumps({"operators": ops}))
	opener, calls = fake_web({})
	out = tmp_path / "fleet.json"
	assert co.main([str(path), "--json", str(out)], opener) == 0
	row = json.loads(out.read_text())["operators"][0]
	assert calls == [] and (row["status"], row["access"], row["change"]) == ("WARNING", "robots", False)
	assert "robots.txt does not allow automated requests: not fetched, checked by the maintainers by hand" in row["line"]
	assert "names" not in row and "1 warning, 0 FAIL; 0 changed" in capsys.readouterr().out
	assert "robots" in co.ACCESS


def test_check_operators_does_not_fetch_the_sec_filings(tmp_path, capsys):
	"""fleet_access "sec": read by scripts/satellites/sec_fleets.py, not fetched here; ok, no change."""
	co = script("satellites/check_operators.py")
	ops = [dict(FLEET, name="EchoStar", fleet_url="https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=1",
		fleet_access="sec")]
	path = tmp_path / "ops.json"
	path.write_text(json.dumps({"operators": ops}))
	opener, calls = fake_web({})
	out = tmp_path / "fleet.json"
	assert co.main([str(path), "--json", str(out)], opener) == 0
	row = json.loads(out.read_text())["operators"][0]
	assert calls == [] and (row["status"], row["access"], row["change"]) == ("ok", "sec", False)
	assert "SEC filing, read in the action by scripts/satellites/sec_fleets.py" in row["line"] and "names" not in row
	assert "sec" in co.ACCESS


def test_sources_cache_downloads_only_stale_sources(tmp_path):
	cached = script("satellites/positions_sources_cached.py")
	cached.MIN_GEO_OBJECTS = 0  # the test answers of CelesTrak are tiny (the minimum: test_raw_caches.py)
	calls = []

	def get(url):
		calls.append(url)
		if "itu.int" in url:
			if "2026" in url:
				raise urllib.error.HTTPError(url, 404, "not yet", {}, None)
			return b"PK fake xlsx"
		return b"[]"

	first = cached.run(str(tmp_path / "a"), None, str(tmp_path / "c1.zip"), WHEN, get)
	assert first["itu"]["file"] == "SNS-ref-list-2025-annexes.xlsx" and len(calls) == 3
	assert (tmp_path / "a" / "itu.xlsx").read_bytes() == b"PK fake xlsx"
	calls.clear()
	later = datetime(2026, 12, 15, 12, tzinfo=timezone.utc)  # 2 days: CelesTrak stale, ITU fresh
	cached.run(str(tmp_path / "b"), str(tmp_path / "c1.zip"), str(tmp_path / "c2.zip"), later, get)
	assert calls == [cached.CELESTRAK_URL]
	assert (tmp_path / "b" / "itu.xlsx").exists()


def test_sources_cache_keeps_the_old_copy_and_does_not_retry_a_refusal(tmp_path):
	cached = script("satellites/positions_sources_cached.py")
	cached.MIN_GEO_OBJECTS = 0  # the test answers of CelesTrak are tiny (the minimum: test_raw_caches.py)
	cached.run(str(tmp_path / "a"), None, str(tmp_path / "c1.zip"), WHEN, lambda url: b"PK x" if "itu" in url else b"[]")
	calls = []

	def refuse(url):
		calls.append(url)
		raise urllib.error.HTTPError(url, 403, "refused", {}, None)

	later = datetime(2026, 12, 15, 12, tzinfo=timezone.utc)
	index = cached.run(str(tmp_path / "b"), str(tmp_path / "c1.zip"), str(tmp_path / "c2.zip"), later, refuse)
	assert calls == [cached.CELESTRAK_URL]
	assert index["celestrak"]["error"] == "not downloaded: 403; using the copy of 2026-12-13"
	assert (tmp_path / "b" / "celestrak-geo.json").read_bytes() == b"[]"
	calls.clear()
	index = cached.run(str(tmp_path / "c"), str(tmp_path / "c2.zip"), None, later.replace(hour=18), refuse)
	assert calls == []  # within 24 hours of the refusal: not asked again
	assert "not tried again within 24 h" in index["celestrak"]["error"]


def test_sources_cache_without_network_never_fails(tmp_path):
	cached = script("satellites/positions_sources_cached.py")
	cached.MIN_GEO_OBJECTS = 0  # the test answers of CelesTrak are tiny (the minimum: test_raw_caches.py)

	def offline(url):
		raise urllib.error.URLError("offline")

	index = cached.run(str(tmp_path / "a"), None, None, WHEN, offline)
	assert "itu" in index and not (tmp_path / "a" / "itu.xlsx").exists()
	_, data = p.run(str(DATA / "satellites.xml"), str(tmp_path / "a" / "itu.xlsx"),
		str(tmp_path / "a" / "celestrak-geo.json"), None, str(tmp_path / "a" / "index.json"), when=WHEN)
	assert data["sources"]["itu"]["checked"] is False and "no ITU annexes found" in data["sources"]["itu"]["note"]


def test_compare_writes_the_position_check(tmp_path):
	work = tmp_path / "work"
	work.mkdir(parents=True)
	shutil.copytree(ROOT / "scripts", work / "scripts", ignore=shutil.ignore_patterns("__pycache__"))  # compare.sh and its helpers
	shutil.copytree(ROOT / "dvbgen", work / "dvbgen")
	shutil.copytree(ROOT / "curated", work / "curated")
	plugin = work / "clients" / "enigma2" / "plugin" / "ChannelListsUpdate"
	plugin.mkdir(parents=True)
	shutil.copy(ROOT / "clients" / "enigma2" / "plugin" / "ChannelListsUpdate" / "countries.py", plugin)  # for atsc.xml
	open_dir = work / "open"
	open_dir.mkdir(parents=True, exist_ok=True)
	(work / "inputs" / "feeds").mkdir(parents=True)
	feed.write(str(work / "inputs" / "feeds" / "lyngsat.json"), satxml_source.observations(str(ROOT / "tests" / "data" / "oe-alliance-satellites.xml"), "lyngsat"), "lyngsat", "2026-12-12")
	(open_dir / "positions").mkdir()
	shutil.copy(DATA / "celestrak-geo.json", open_dir / "positions" / "celestrak-geo.json")
	r = subprocess.run(["sh", "scripts/results/compare.sh", "open", "out"], cwd=work, capture_output=True, text=True,
		env=dict(os.environ))
	assert r.returncode == 0, r.stderr
	report = (work / "out" / "reports" / "run.md").read_text()
	assert "- Position check: [satellites-positions.md](satellites-positions.md) (" in report
	data = json.loads((work / "out" / "satellites-positions.json").read_text())
	assert data["sources"]["itu"]["checked"] is False and data["sources"]["celestrak"]["checked"] is True


# --- name suggestions ---

def test_name_matches():
	assert p.name_matches("19.2E Astra 1KR/1L/1M/1N/1P", "Astra 1P")
	assert p.name_matches("19.2E Astra 1KR/1L/1M/1N/1P", "ASTRA 1P (SES-24)")
	assert p.name_matches("26.0E Ku-band Badr 7/8 & Es'hail 2", "Badr-8")
	assert p.name_matches("13.0E Hot Bird 13F/13G", "EUTELSAT HOTBIRD 13F")
	assert p.name_matches("115.5E C-band ChinaSat 6E", "ZHONGXING-6E")
	assert p.name_matches("52.0E TurkmenÄlem/MonacoSat", "TURKMENALEM52E/MONACOSAT")
	assert p.name_matches("43.1W Sky Brasil 1", "INTELSAT 32E (SKY BRASIL 1)")
	assert not p.name_matches("53.0E Express AM6", "EUTELSAT 53A")
	assert not p.name_matches("16.0E Eutelsat 16D", "EUTELSAT 7B")


def test_name_suggestion_uses_the_aliases_of_the_operator_list():
	"""A satellite of an operator list matches the satellites.xml name by its name or an alias; the suggestion uses
	its name."""
	ops = [{"name": "Hispasat", "object_prefixes": ["HISPASAT", "AMAZONAS"], "satellites": [
		{"name": "Hispasat 74W-1", "aliases": ["Amazonas 4A"], "position": -74.0}]}]
	mentions = p.operator_mentions(ops)
	assert mentions == [{"operator": "Hispasat", "name": "Hispasat 74W-1", "aliases": ["Amazonas 4A"],
		"longitude": -74.0, "uncertain": False}]
	row = {"name": "74.0W Amazonas 4A", "real": -74.0, "band": "Ku", "objects": [{"name": "HISPASAT 74W-1"}],
		"operators": mentions}
	assert p.name_suggestion(row) is None
	assert p.name_suggestion(dict(row, name="74.0W Hispasat 74W-1")) is None
	row["operators"] = [dict(mentions[0], aliases=[])]
	assert p.name_suggestion(row) == "74.0W Hispasat 74W-1"
	assert p.operator_mentions([{"name": "X", "satellites": [{"name": "Y", "position": 1}]}])[0]["aliases"] == []


def test_name_suggestion_only_when_the_fleet_does_not_match():
	row = {"name": "53.0E Express AM6", "real": 53.0, "band": "Ku", "objects": [{"name": "EUTELSAT 53A"}],
		"operators": []}
	assert p.name_suggestion(row) == "53.0E EUTELSAT 53A"
	row["operators"] = [{"name": "Eutelsat 53A", "uncertain": False}]
	assert p.name_suggestion(row) == "53.0E Eutelsat 53A"
	row["band"] = "C"
	assert p.name_suggestion(row) == "53.0E C-band Eutelsat 53A"
	assert p.name_suggestion(dict(row, name="53.0E Eutelsat 53A")) is None
	assert p.name_suggestion(dict(row, objects=[])) is None  # nothing active: no suggestion


def test_name_suggestions_in_the_report(tmp_path):
	md, data = p.run(str(DATA / "satellites.xml"), None, str(DATA / "celestrak-geo.json"), str(DATA / "operators.json"))
	assert "## Name suggestions" in md
	assert all(set(s) == {"position", "name", "suggestion"} for s in data["name_suggestions"])
	md, _ = p.run(str(DATA / "satellites.xml"))
	assert "Not checked (needs CelesTrak)." in md


def test_the_band_step_and_back():
	from dvbgen import model
	for position in (192, 0, -8, -300, 1799):
		for frequency, name, step in ((4000000, "C", 1), (11000000, "Ku", 0), (20000000, "Ka", 2)):
			listed = model.band_position(position, frequency)
			assert abs(listed) == abs(position) + step
			if position:
				assert model.without_band_step(listed, name) == position
	assert model.main_band([]) == "Ku"


def test_the_band_step_is_in_one_place():
	"""Every module takes the step of a band from dvbgen/model.py BAND_STEP."""
	import re
	from pathlib import Path
	root = Path(__file__).resolve().parents[2]
	found = [p.relative_to(root).as_posix() for folder in ("dvbgen", "scripts") for p in (root / folder).rglob("*.py")
		if re.search(r'"Ka": 2\b[^0]', p.read_text(encoding="utf-8"))]
	assert found == ["dvbgen/model.py"]
