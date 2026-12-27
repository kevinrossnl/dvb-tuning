#!/usr/bin/env python3
"""Fleet lists from the quarterly and annual reports at the SEC (fleet_access "sec" in curated/satellites/operators.json), for the
weekly satellites-operators workflow: inputs/fleets/<operator>.json in the format dvb-tuning-fleet-list of docs/sources/satellites.md.

Usage: satellites/sec_fleets.py [curated/satellites/operators.json] [--fleets inputs/fleets] [--cache FILE] [--new-cache FILE] [--status FILE]

For every operator with fleet_access "sec", fleet_url is the EDGAR filing list of the company (a sec.gov URL with
CIK=<number>). The script asks the official EDGAR API (https://data.sec.gov/submissions/CIK<10 digits>.json) for the
newest report (form 10-Q or 10-K, the newest report date) and fetches that document only when it is newer than the list
we already have (inputs/fleets/ or --cache, the copy in the cache branch): one request per operator a week, two a few
times a year, a pause between them, far below the limit of the SEC (10 requests per second).

The User-Agent names the project and how to reach it: in GitHub Actions "dvb-tuning (+https://github.com/<repository>;
workflow https://github.com/<repository>/actions/runs/<run id>)", from the environment of the run (GITHUB_SERVER_URL,
GITHUB_REPOSITORY, GITHUB_RUN_ID). The SEC officially asks for a name and a contact e-mail address: the environment
variable SEC_USER_AGENT (optional, a repository secret in the workflow, so the address is masked in the public logs)
overrides the default; no address is written in this repository. Outside GitHub Actions without SEC_USER_AGENT
nothing is fetched. When sec.gov or data.sec.gov
refuses the User-Agent (HTTP 403, or its page about an undeclared automated tool), nothing is overwritten: a WARNING
"SEC refused the User-Agent; set SEC_USER_AGENT with a contact e-mail", and the list we already have stays in use.

The satellite table: the first table after the heading "Satellites - Pay-TV Segment" (the fleet that carries TV; the
broadband satellites of the other segment are not read) whose header names the orbital location. Per row the
satellite name (footnote markers removed, a Roman number at the end written in digits: "EchoStar XXIII" -> "EchoStar
23") and the first cell after it that is an orbital location in degrees ("110", "61.5", "110 W", "10.25 degrees East").
West is negative. The filings give the orbital locations of this table as bare numbers: those are read as west, the
orbital locations of the TV satellites of the United States; a cell that says E or East is east. Only the satellites
of the groups "Owned..." (also "Owned by ... Deconsolidated Subsidiaries") count: "Under Construction" (not launched)
and "Leased from ..." (satellites of another operator) are left out. When there are no group rows, every row counts.

When in doubt nothing is overwritten and the status says why: no heading or no table, a satellite row without an
orbital location, no satellite at all, the same name twice, or fewer than half the satellites of the list we have.

--new-cache gets {operator: fleet list} of every operator (for the cache branch), --status the result per operator
({"operators": [{operator, status: new | unchanged | warning, detail, source}]}) for the pull request. Exit 0 also
when a filing could not be read (it is reported).
"""
import html.parser
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from dvbgen import download as limits  # noqa: E402  (https only, also after a redirect; size limits)
SUBMISSIONS = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
ARCHIVES = "https://www.sec.gov/Archives/edgar/data/{cik}/{accession}/{document}"
FORMS = ("10-Q", "10-K")  # amendments (10-Q/A, 10-K/A) often hold only a part of the report
PAUSE = 1.0  # seconds between two requests
MAX_BYTES = 30_000_000
FORMAT = "dvb-tuning-fleet-list"
HEADING = re.compile(r"Satellites\s*[-–—:]\s*Pay-TV|Pay-TV\s+Segment\s+Satellites", re.I)
FOOTNOTE = re.compile(r"(?:\s*(?:\(\d{1,2}\)|\*|†))+$")  # one marker per repetition: no nested quantifier  # NOSONAR - polynomial at worst; one table cell, whitespace collapsed by clean()
LOCATION = re.compile(r"^(\d{1,3}(?:\.\d+)?)\s*(?:°|degrees?)?\s*(W|E|West|East)?\.?$", re.I)  # NOSONAR - polynomial at worst; one table cell, whitespace collapsed by clean()
ROMAN = re.compile(r"^[IVXLC]+$")
ROMAN_VALUES = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}
BLOCK_TAGS = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6"}


def option(argv, name, default=None):
	if name not in argv:
		return default
	i = argv.index(name)
	value = argv[i + 1]
	del argv[i:i + 2]
	return value


def roman(token):
	"""The value of a Roman number written correctly ("XXIII" -> 23), else None."""
	if not ROMAN.match(token):
		return None
	total = 0
	for i, ch in enumerate(token):
		value = ROMAN_VALUES[ch]
		total += -value if i + 1 < len(token) and ROMAN_VALUES[token[i + 1]] > value else value
	return total if 0 < total < 400 and to_roman(total) == token else None


def to_roman(number):
	out = ""
	for value, text in ((100, "C"), (90, "XC"), (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
		while number >= value:
			out += text
			number -= value
	return out


def clean(text):
	return re.sub(r"\s+", " ", (text or "").replace(" ", " ").replace("​", "")).strip()


def satellite_name(text):
	"""The name of a table cell: footnote markers removed, a Roman number at the end in digits."""
	text = FOOTNOTE.sub("", clean(text)).strip()
	parts = text.split(" ")
	if len(parts) > 1 and roman(parts[-1]):
		parts[-1] = str(roman(parts[-1]))
	return " ".join(parts)


def location(text):
	"""Degrees (east positive, west negative) of a cell such as "110", "61.5 W" or "10.25 degrees East"; else None. A
	bare number is west (see the module text)."""
	m = LOCATION.match(FOOTNOTE.sub("", clean(text)).strip())
	if not m or float(m.group(1)) > 180:
		return None
	value = float(m.group(1))
	return value if (m.group(2) or "W").upper().startswith("E") else -value


class Document(html.parser.HTMLParser):
	"""The document as a list of ("text", str) outside tables and ("table", [[cell text]]) in order."""

	def __init__(self):
		super().__init__(convert_charrefs=True)
		self.items = []
		self.depth = 0
		self.rows = None
		self.cell = None
		self.text = []

	def handle_starttag(self, tag, attrs):
		if tag == "table":
			self.flush()
			self.depth += 1
			if self.depth == 1:
				self.rows = []
		elif self.depth == 1 and tag == "tr":
			self.rows.append([])
		elif self.depth == 1 and tag in ("td", "th"):
			self.cell = []
			if not self.rows:
				self.rows.append([])
		elif tag in BLOCK_TAGS:
			(self.cell if self.cell is not None else self.text).append(" ")

	def handle_endtag(self, tag):
		if tag == "table" and self.depth:
			self.depth -= 1
			if self.depth == 0:
				self.end_cell()
				self.items.append(("table", self.rows))
				self.rows = None
		elif self.depth == 1 and tag in ("td", "th"):
			self.end_cell()
		elif tag in BLOCK_TAGS and self.depth == 0:
			self.text.append(" ")

	def end_cell(self):
		if self.cell is not None and self.rows is not None:
			self.rows[-1].append(clean("".join(self.cell)))
		self.cell = None

	def handle_data(self, data):
		if self.depth:
			if self.cell is not None:
				self.cell.append(data)
		else:
			self.text.append(data)

	def flush(self):
		text = clean("".join(self.text))
		if text:
			self.items.append(("text", text))
		self.text = []

	def close(self):
		super().close()
		self.flush()


def satellite_table(document):
	"""The rows of the Pay-TV satellite table, or raise ValueError."""
	parser = Document()
	parser.feed(document)
	parser.close()
	items = parser.items
	start = next((i for i, (kind, value) in enumerate(items) if kind == "text" and HEADING.search(value)), None)
	if start is None:
		raise ValueError("no heading \"Satellites - Pay-TV Segment\" in the filing")
	tables = [value for kind, value in items[start + 1:] if kind == "table"][:3]
	for rows in tables:
		if any("orbital" in cell.lower() for row in rows for cell in row):
			return rows
	raise ValueError("no satellite table with an orbital location after the heading \"Satellites - Pay-TV Segment\"")


def parse(document):
	"""[{"name", "position"}] of the owned satellites of the Pay-TV table (sorted by name), or raise ValueError."""
	rows = satellite_table(document)
	labels = [r for r in ([c for c in row if c] for row in rows) if len(r) == 1 and r[0].endswith(":")]
	group = None if labels else "Owned"
	out = []
	for row in rows:
		cells = [c for c in row if c]
		if not cells:
			continue
		if len(cells) == 1 and cells[0].endswith(":"):
			group = cells[0]
			continue
		name = satellite_name(cells[0])
		position = next((location(c) for c in cells[1:] if location(c) is not None), None)
		looks_like_satellite = bool(re.search(r"\d", name)) and not any("orbital" in c.lower() for c in cells)
		if position is None:
			if looks_like_satellite and group and group.lower().startswith("owned"):
				raise ValueError(f"no orbital location for {name}")
			continue
		if group and group.lower().startswith("owned"):
			out.append({"name": name, "position": position})
	if not out:
		raise ValueError("no owned satellite in the satellite table")
	names = [s["name"].lower() for s in out]
	if len(names) != len(set(names)):
		raise ValueError("a satellite twice in the satellite table")
	return sorted(out, key=lambda s: (s["name"].lower(), s["name"]))


def fleet_json(fleet):
	"""The text of a fleet list: the header on the first line, the source on the second, one satellite per line."""
	head = {k: fleet[k] for k in ("format", "version", "operator", "fetched")}
	lines = [json.dumps(head, ensure_ascii=False)[:-1] + ","]
	if fleet.get("source"):
		lines.append(' "source": ' + json.dumps(fleet["source"], ensure_ascii=False) + ",")
	sats = fleet["satellites"]
	lines.append(' "satellites": [')
	lines += ["  " + json.dumps(s, ensure_ascii=False) + ("," if i + 1 < len(sats) else "") for i, s in enumerate(sats)]
	lines.append(" ]}")
	return "\n".join(lines) + "\n"


def file_name(operator):
	return re.sub(r"[^a-z0-9-]+", "-", operator.lower()).strip("-") + ".json"


def cik(url):
	m = re.search(r"[?&]CIK=(\d{1,10})\b", url or "", re.I)
	return int(m.group(1)) if m else None


class Refused(Exception):
	"""The SEC refused the User-Agent (HTTP 403 or its page about an undeclared automated tool)."""


REFUSED_TEXT = re.compile(rb"Undeclared Automated Tool|Your Request Originates from an Undeclared", re.I)


def user_agent_of(environ):
	"""SEC_USER_AGENT, else the project with the URL of the repository and of the workflow run (GitHub Actions), else
	"" (nothing is fetched)."""
	own = (environ.get("SEC_USER_AGENT") or "").strip()
	if own:
		return own
	repository = (environ.get("GITHUB_REPOSITORY") or "").strip()
	if not repository:
		return ""
	server = (environ.get("GITHUB_SERVER_URL") or "https://github.com").strip().rstrip("/")
	run = (environ.get("GITHUB_RUN_ID") or "").strip()
	return f"dvb-tuning (+{server}/{repository}" + (f"; workflow {server}/{repository}/actions/runs/{run}" if run else "") + ")"


def request(url, user_agent, opener=limits.open_https, timeout=60):
	limits.check_https(url)
	req = urllib.request.Request(url, headers={"User-Agent": user_agent, "Accept-Encoding": "gzip"})
	try:
		with opener(req, timeout=timeout) as answer:
			data = answer.read(MAX_BYTES + 1)
			if len(data) > MAX_BYTES:
				raise ValueError(f"more than {MAX_BYTES} bytes")
			if (answer.headers.get("Content-Encoding") or "").lower() == "gzip":
				data = limits.gunzip(data, MAX_BYTES)  # also at most MAX_BYTES when unpacked (no gzip bomb)
	except urllib.error.HTTPError as error:
		if error.code == 403:
			raise Refused(f"HTTP 403 from {url.split('/')[2]}") from None
		raise
	if REFUSED_TEXT.search(data[:20000]):
		raise Refused(f"page about an undeclared automated tool from {url.split('/')[2]}")
	return data


def newest_report(submissions):
	"""{form, accession, filed, period, document} of the newest 10-Q or 10-K, or None."""
	recent = (submissions.get("filings") or {}).get("recent") or {}
	keys = ("form", "accessionNumber", "filingDate", "reportDate", "primaryDocument")
	reports = [dict(zip(keys, values)) for values in zip(*(recent.get(k) or [] for k in keys))]
	reports = [r for r in reports if r["form"] in FORMS and r["primaryDocument"] and r["reportDate"]]
	if not reports:
		return None
	r = max(reports, key=lambda r: (r["reportDate"], r["filingDate"]))
	return {"form": r["form"], "accession": r["accessionNumber"], "filed": r["filingDate"], "period": r["reportDate"],
		"document": r["primaryDocument"]}


def read_fleet(path):
	try:
		with open(path, encoding="utf-8") as file:
			data = json.load(file)
	except (OSError, ValueError):
		return None
	return known(data)


def known(data):
	"""data when it is a fleet list in our format, else None."""
	return data if isinstance(data, dict) and data.get("format") == FORMAT else None


def newest(*fleets):
	"""The fleet list of the newest report (source period, then fetched)."""
	fleets = [f for f in fleets if f]
	if not fleets:
		return None
	return max(fleets, key=lambda f: (str((f.get("source") or {}).get("period") or ""), str(f.get("fetched") or "")))


def update(op, have, user_agent, opener=limits.open_https, sleep=time.sleep):
	"""(fleet list to use or None, status) for one operator."""
	source = (have or {}).get("source") or {}
	kept = ("; the fleet list of " + str(source.get("period") or (have or {}).get("fetched")) + " stays in use") if have else ""
	if not user_agent:
		return have, {"status": "warning", "detail": "no User-Agent (not in GitHub Actions and SEC_USER_AGENT is not "
			"set): nothing fetched at the SEC" + kept}
	number = cik(op.get("fleet_url"))
	if not number:
		return have, {"status": "warning", "detail": "fleet_url names no CIK of the SEC"}
	try:
		submissions = json.loads(request(SUBMISSIONS.format(cik=number), user_agent, opener))
		report = newest_report(submissions)
		if not report:
			return have, {"status": "warning", "detail": "no 10-Q or 10-K in the filings of the SEC"}
		if have and source.get("accession") == report["accession"]:
			return have, {"status": "unchanged", "detail": f"newest report {report['form']} for {report['period']} "
				"already read", "source": source}
		url = ARCHIVES.format(cik=number, accession=report["accession"].replace("-", ""), document=report["document"])
		sleep(PAUSE)
		satellites = parse(request(url, user_agent, opener).decode("utf-8", "replace"))
	except Refused as error:
		return have, {"status": "warning", "detail": f"SEC refused the User-Agent; set SEC_USER_AGENT with a contact "
			f"e-mail ({error}); nothing overwritten" + kept}
	except (OSError, ValueError, urllib.error.URLError) as error:
		return have, {"status": "warning", "detail": f"report not read, nothing overwritten: {error}"[:300] + kept}
	if have and len(satellites) * 2 < len(have.get("satellites") or []):
		return have, {"status": "warning", "detail": f"{report['form']} for {report['period']}: only {len(satellites)} "
			f"satellites (we have {len(have['satellites'])}), nothing overwritten: compare by hand"}
	new_source = {"url": url, "form": report["form"], "period": report["period"], "accession": report["accession"]}
	fleet = {"format": FORMAT, "version": 1, "operator": op["name"], "fetched": report["filed"],
		"source": new_source, "satellites": satellites}
	return fleet, {"status": "new", "detail": f"{report['form']} for {report['period']} (filed {report['filed']}): "
		f"{len(satellites)} satellites", "source": new_source}


def shown_user_agent(user_agent):
	"""The User-Agent for the log, without a contact e-mail address (the logs of a public repository are public)."""
	if not user_agent:
		return "(none)"
	return re.sub(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", "<contact e-mail>", user_agent)  # NOSONAR - polynomial at worst; one line or a short header


def main(argv, opener=limits.open_https, sleep=time.sleep, environ=os.environ):
	argv = list(argv)
	folder = option(argv, "--fleets", os.path.join(ROOT, "inputs", "fleets"))
	cache_path = option(argv, "--cache")
	new_cache = option(argv, "--new-cache")
	status_path = option(argv, "--status")
	path = argv[0] if argv else os.path.join(ROOT, "curated", "satellites", "operators.json")
	with open(path, encoding="utf-8") as file:
		operators = [o for o in json.load(file)["operators"] if o.get("fleet_access") == "sec"]
	cache = {}
	if cache_path and os.path.exists(cache_path):
		try:
			with open(cache_path, encoding="utf-8") as file:
				cache = json.load(file)
		except (OSError, ValueError):
			cache = {}
	user_agent = user_agent_of(environ)
	if operators:
		print(f"User-Agent for the SEC: {shown_user_agent(user_agent)}")
	out, rows = {}, []
	for i, op in enumerate(operators):
		target = os.path.join(folder, file_name(op["name"]))
		have = newest(read_fleet(target), known(cache.get(op["name"])) if isinstance(cache, dict) else None)
		if i:
			sleep(PAUSE)
		fleet, status = update(op, have, user_agent, opener, sleep)
		rows.append(dict(status, operator=op["name"]))
		print(f"{'WARNING ' if status['status'] == 'warning' else ''}{op['name']}: {status['status']} ({status['detail']})")
		if status["status"] == "warning" and environ.get("GITHUB_ACTIONS"):
			print(f"::warning::{op['name']}: {status['detail']}")
		if fleet:
			out[op["name"]] = fleet
			text = fleet_json(fleet)
			try:
				with open(target, encoding="utf-8") as file:
					current = file.read()
			except OSError:
				current = None
			if current != text:
				os.makedirs(folder, exist_ok=True)
				with open(target, "w", encoding="utf-8") as file:
					file.write(text)
				print(f"  wrote {target}")
	if new_cache and out:
		with open(new_cache, "w", encoding="utf-8") as file:
			file.write(json.dumps(out, indent="\t", ensure_ascii=False, sort_keys=True) + "\n")
	if status_path:
		with open(status_path, "w", encoding="utf-8") as file:
			json.dump({"operators": rows}, file, indent="\t", ensure_ascii=False)
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
