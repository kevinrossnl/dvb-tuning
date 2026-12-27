#!/usr/bin/env python3
"""Write curated/satellites/operators.md, a readable version of curated/satellites/operators.json (the operator fleets of the position check).

satellites/operators_md.py            writes curated/satellites/operators.md
satellites/operators_md.py --check    exits 1 when curated/satellites/operators.md is not up to date (tests and CI)
Edit curated/satellites/operators.json, never the .md: it is generated.
"""
import html
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
JSON = os.path.join(ROOT, "curated", "satellites", "operators.json")
MD = os.path.join(ROOT, "curated", "satellites", "operators.md")


def position(degrees):
	"""19.2 -> 19.2E, -30 -> 30.0W."""
	return f"{abs(degrees):.1f}{'W' if degrees < 0 else 'E'}"


def cell(text):
	return str(text).replace("|", "\\|").replace("\n", " ")


def render(data):
	operators = sorted(data["operators"], key=lambda o: o["name"].lower())
	sats = sum(len(o["satellites"]) for o in operators)
	unsure = sum(1 for o in operators for s in o["satellites"] if s.get("uncertain"))
	out = [
		"# Operator fleets",
		"",
		"Generated from [operators.json](operators.json) by `scripts/satellites/operators_md.py`; edit the JSON, not this file.",
		"Used by the position check ([how it works](../../docs/how-it-works/position-check.md)). Positions in degrees, east (E) or west (W);",
		"*uncertain*: the position is not confirmed (not on the fleet page or in a second source, or the satellite may have",
		"moved or be out of service); the column Position status gives the reason under it (`uncertain_reason`, one part per",
		"line). Orbit: \"inclined orbit 2.46°\" for an inclination above 1 degree (`inclination`, CelesTrak), information only.",
		"Dates in the tables are written with non-breaking hyphens, so GitHub does not break them in a narrow column.",
		"Other names: the aliases of a satellite, as CelesTrak, the ITU or a fleet page write them (`aliases`; used to link it",
		"to the CelesTrak objects).",
		"",
		f"{len(operators)} operators, {sats} satellites, {unsure} uncertain.",
		"",
		"## Operators",
		"",
		"| Operator | Country | Satellites | Checked | Fleet page | Fleet page access |",
		"|---|---|---:|---|---|---|",
	]
	for o in operators:
		out.append(f"| [{cell(o['name'])}](#{anchor(o['name'])}) | {o.get('country') or '–'} | {len(o['satellites'])} | "
			f"{dates(o.get('checked') or 'not yet')} | [{cell(host(o['fleet_url']))}]({o['fleet_url']}) | {access(o)} |")
	out += ["", "Country (`country`): the seat of the operator (ISO 3166-1 alpha-2), only where it is unambiguous; – where the "
		"seat and the registration differ."]
	out += ["", "Fleet page access (`fleet_access`): how the page answers automated requests. ok; Cloudflare or bot "
		"protection: blocked, the maintainers check the page by hand (fleet lists in `inputs/fleets/`); legacy TLS: the "
		"server only speaks old TLS; untrusted certificate: its certificate is not trusted (both fetched with a read-only "
		"fallback); timeout: no answer in time, checked by hand; robots.txt, by hand: the site's robots.txt does not allow automated "
		"requests, so no workflow fetches the page and the maintainers read it by hand (fleet lists in "
		"`inputs/fleets/`); script, in the action: the page is built by scripts, the "
		"weekly workflow reads its visible text with a headless browser; SEC filing, in the action: the fleet page is the "
		"operator's list of reports at the SEC, the weekly workflow reads the satellite table of the newest quarterly or "
		"annual report into a fleet list in `inputs/fleets/`."]
	out += ["", "## All satellites by position", "", "| Position | Satellite | Operator | Position status | Orbit | Other names |",
		"|---:|---|---|---|---|---|"]
	rows = [(s["position"], s["name"], o["name"], status(s), orbit(s), aliases(s)) for o in operators for s in o["satellites"]]
	for pos, name, op, state, incl, other in sorted(rows, key=lambda r: (r[0], r[1].lower())):
		out.append(f"| {position(pos)} | {cell(name)} | {cell(op)} | {state} | {incl} | {other} |")
	out += ["", LEGEND]
	for o in operators:
		out += ["", f"## {o['name']}", ""]
		out.append(f"- Country: {o.get('country') or 'not set'}")
		out.append(f"- Fleet page: {o['fleet_url']} (access: {access(o)})")
		out.append(f"- Checked: {o.get('checked') or 'not yet'}" + (f" ({o['checked_source']})" if o.get("checked_source") else ""))
		out.append(f"- Names at CelesTrak start with: {', '.join(o['object_prefixes'])}")
		out += ["", "| Position | Satellite | Position status | Orbit | Other names |", "|---:|---|---|---|---|"]
		for s in sorted(o["satellites"], key=lambda s: (s["position"], s["name"].lower())):
			out.append(f"| {position(s['position'])} | {cell(s['name'])} | {status(s)} | {orbit(s)} | {aliases(s)} |")
	return "\n".join(out) + "\n"


def status(sat):
	"""The Position status cell: "" for a confirmed position, else "*uncertain*" and every part of the
	uncertain_reason (split at "; ") on a line of its own (<br>, which GitHub renders in a table cell). The reason is
	escaped: no HTML from the data, only these <br>."""
	if not sat.get("uncertain"):
		return ""
	reason = (sat.get("uncertain_reason") or "").strip()
	parts = [dates(cell(html.escape(part.strip(), quote=False))) for part in reason.split("; ") if part.strip()]
	return "<br>".join(["*uncertain*"] + parts)


LEGEND = ("Position status: empty = confirmed; *uncertain* with the reason (`uncertain_reason`). Orbit: \"inclined orbit "
	"2.46°\" when the inclination is above 1 degree (`inclination`, with the date of the CelesTrak elements); information "
	"only, no reason for *uncertain*: the longitude holds, and operators often let a satellite swing north-south on "
	"purpose (inclined-orbit operation) to save fuel.")


def orbit(sat):
	"""The Orbit cell: "inclined orbit 2.46° (CelesTrak 2026-12-13)" for a satellite with "inclination", else ""."""
	if sat.get("inclination") is None:
		return ""
	when = f" (CelesTrak {sat['inclination_date']})" if sat.get("inclination_date") else ""
	return dates(f"inclined orbit {sat['inclination']:.2f}°{when}")


DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
NB_HYPHEN = "\u2011"  # non-breaking hyphen: GitHub does not break "2026-12-13" in a narrow table column


def dates(text):
	"""The ISO dates in a table cell with non-breaking hyphens: "2026-12-13" -> "2026\u201112\u201113"."""
	return DATE.sub(lambda m: NB_HYPHEN.join(m.groups()), str(text))


def aliases(sat):
	"""The aliases of a satellite as one cell ("" when it has none)."""
	return cell(", ".join(sat.get("aliases") or []))


# Short, for a narrow column; explained once under the table of the operators.
ACCESS = {"ok": "ok", "cloudflare": "Cloudflare, by hand", "waf": "bot protection, by hand", "legacy-tls": "legacy TLS",
	"bad-certificate": "untrusted certificate", "timeout": "timeout, by hand", "script": "script, in the action", "robots": "robots.txt, by hand",
	"sec": "SEC filing, in the action"}


def access(operator):
	value = operator.get("fleet_access", "ok")
	return ACCESS.get(value, value)


def host(url):
	return url.split("//", 1)[-1].split("/", 1)[0]


def anchor(title):
	"""GitHub's heading anchor: lower case, spaces to '-', punctuation dropped."""
	keep = "".join(c for c in title.lower() if c.isalnum() or c in " -_")
	return keep.replace(" ", "-")


def main(argv):
	with open(JSON, encoding="utf-8") as f:
		text = render(json.load(f))
	if "--check" in argv:
		current = open(MD, encoding="utf-8").read() if os.path.exists(MD) else ""
		if current != text:
			print("curated/satellites/operators.md is not up to date: run python3 scripts/satellites/operators_md.py", file=sys.stderr)
			return 1
		return 0
	with open(MD, "w", encoding="utf-8") as f:
		f.write(text)
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
