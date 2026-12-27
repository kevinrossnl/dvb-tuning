"""The French overseas territories, terrestrial: the decisions of the regulator (CSA, Arcom since 2022) in the Official Journal, open data of
the DILA (Licence Ouverte 2.0). Eleven lists, one per territory (their own ISO codes): GP, MQ, GF, RE, YT, PM, BL, MF, WF, PF and NC. Mainland
France is another source (terrestrial_fr_arcom.py).

curated/terrestrial/fr-overseas-assignments.json has the state on the day of its "read_to", made with the same reader (_jorf.py) from the
archive of the Official Journal. The workflow then reads only the daily files after it (dvbgen/official/journal.py) and parse() applies
the decisions found in them, in the order of their dates: a changed site, a new site, a new multiplex, a relay of a municipality, the end of a decision.
A decision that is not understood is an error (ValueError), so the previous feed stays and the run says which decision it is.

- Networks: OM1 (every site) and ROMU (the towns; DVB-T2, as its decision says), both of the operator ROM 1, and "local" (a broadcaster with a
  frequency of its own). The decisions on OM1 name no system: "DVB-T or T2" in the list.
- A channel that starts on a later day, or on a day still to be set, is kept in the feed as "planned" until then. A licence past its end
  ("until") without a decision that renews it is kept as "inactive".
- An assignment is a plan, no measurement: nothing says that a site is on air.
- The formula of the decisions allows an offset of -166 to +498 kHz and they do not say which: the lines have the middle of the channel.

One region per site, "<place>, <site>"; French Polynesia also has the archipelago as area.
"""
import json
import os
import re
from datetime import date
from difflib import SequenceMatcher

from ..common import MB, TERRESTRIAL, FeedSource, compact, left_out, terrestrial_values
from ..network_feed import make_line
from . import _jorf

FILE = "curated/terrestrial/fr-overseas-assignments.json"
URL = "https://echanges.dila.gouv.fr/OPENDATA/JORF/"
FORMAT = 1
CHANNELS = range(21, 49)  # UHF below 694 MHz
NETWORKS = ("OM1", "ROMU", "local")
CODES = tuple(code for code, _ in _jorf.TERRITORIES)
SMALL = {"de", "des", "du", "la", "le", "les", "d", "l", "et", "aux"}
ALIKE = 0.75  # how much two spellings of a site have to agree ("Kaouéni", "KAWENI")
SAME_PLACE = 0.9  # and of a place ("Puohine", "PUOHHINE")


def today():
	return date.today().isoformat()


def alike(a, b):
	return SequenceMatcher(None, a, b).ratio()


def nice(text):
	"""A name in capitals as a name: "NUKU HIVA 2" -> "Nuku Hiva". Another one only without its number."""
	text = re.sub(r"(?<!\s)\s+-(?=\w)", "-", re.sub(r"(?<!\s)\s+\d+$", "", text.strip()))
	if not text.isupper():
		return text
	return re.sub(r"[^\W\d_]+", lambda m: m.group().lower() if m.start() and m.group().lower() in SMALL else m.group().capitalize(), text)


def region_name(station):
	"""The name of the region: at most 40 letters and digits, the length of a network key."""
	place, site = station["place"], station["site"]
	if compact(place) == compact(site):
		return place
	name = f"{place}, {site}"
	return name if len(compact(name)) <= 40 else site[:40]


class State:
	"""The stations: {"territory", "place", "site", "area"?, "networks": {network: {"channel"?, "decision", "system"?, "until"?, "planned"?: [{"channel", "from"?}]}}}."""

	def __init__(self, stations=()):
		self.stations = [dict(s, networks={n: dict(v) for n, v in s["networks"].items()}) for s in stations]

	def find(self, territory, place, site, but=(), network=None):
		"""The station of a row, also when the decision spells it in another way; None when there is none. but: stations that another row of
		the same decision has, so two sites with names that are alike stay two. network: for a row that replaces another one; the only site of its place in
		that network is meant, also when it moved ("La Tontouta")."""
		key = _jorf.key(place, site)
		here = [s for s in self.stations if s["territory"] == territory and alike(_jorf.key(s["place"], s["site"])[0], key[0]) >= SAME_PLACE]
		names = {id(s): _jorf.key(s["place"], s["site"])[1] for s in here}
		exact = [s for s in here if names[id(s)] == key[1]]
		if exact:
			return exact[0]
		near = [s for s in here if key[1] and not any(s is b for b in but) and (key[1] in names[id(s)] or names[id(s)] in key[1]
			or alike(key[1], names[id(s)]) >= ALIKE)] or [s for s in here if network in s["networks"]]
		return near[0] if len(near) == 1 else None

	def _set(self, decision, network, row, add):
		number = decision["number"]
		where = f"{row['territory']} {row['place']}, {row['site']}"
		for channel in (row.get("channel"), row.get("next")):
			if channel is not None and channel not in CHANNELS:
				raise ValueError(f"decision {number}: channel {channel} at {where} is none from 21 to 48")
		station = self.find(row["territory"], row["place"], row["site"],
			[s for s in self.stations if s["networks"].get(network, {}).get("decision") == number], None if add else network)
		if station is None:
			if not add:
				raise ValueError(f"decision {number} changes a site that is not known: {where}")
			site = re.sub(rf"^{re.escape(row['place'])} ?- ?(?=\S)", "", row["site"])
			station = {"territory": row["territory"], "place": nice(row["place"]), "site": nice(site), "networks": {}}
			self.stations.append(station)
		entry = station["networks"].setdefault(network, {})
		if network not in NETWORKS:
			raise ValueError(f"decision {number}: an unknown network {network}")
		entry["decision"] = number
		entry.update({k: decision[k] for k in ("system", "until") if k in decision})
		starts = row.get("from")
		if "channel" in row and (starts is None or "next" in row or starts <= decision["today"]):
			entry["channel"] = row["channel"]
			entry.pop("planned", None)
		elif "channel" in row:
			entry["planned"] = [{"channel": row["channel"], "from": starts}]
		if "next" in row:
			if starts and starts <= decision["today"]:
				entry["channel"] = row["next"]
				entry.pop("planned", None)
			else:
				entry["planned"] = [dict({"channel": row["next"]}, **({"from": starts} if starts else {}))]

	def _drop(self, wanted):
		"""Takes out the (station, network) for which wanted is true. -> how many."""
		count = 0
		for station in self.stations:
			gone = [n for n, e in station["networks"].items() if wanted(station, n, e)]
			count += len(gone)
			for n in gone:
				del station["networks"][n]
		self.stations = [s for s in self.stations if s["networks"]]
		return count

	def apply(self, decision, day):
		"""One decision (_jorf.read_decision), as it is on day (ISO). ValueError when the list could be wrong after it."""
		decision, number, kind = dict(decision, today=day), decision["number"], decision["kind"]
		if decision.get("problem"):
			raise ValueError(f"decision {number} of the regulator ({decision['cid']}, {decision['published']}) is not understood: {decision['problem']}")
		if kind == "end":
			numbers = {e["decision"] for s in self.stations for e in s["networks"].values()}
			if decision["changes"] in numbers and not self._drop(lambda s, n, e: e["decision"] == decision["changes"] and (n == "local" or "until" in e)):
				raise ValueError(f"decision {number} ends {decision['changes']}, a decision on a whole multiplex: not understood")
			return
		rows = decision["rows"]
		if kind == "relay":
			if decision.get("changes"):  # a new annex: the end of the licence stays
				old = [e.get("until") for s in self.stations for e in s["networks"].values() if e["decision"] == decision["changes"]]
				self._drop(lambda s, n, e: e["decision"] == decision["changes"])
				decision.update({"until": old[0]} if old and old[0] else {})
			for row in rows:
				self._set(decision, row["network"], row, add=True)
			return
		if kind == "service":
			known = [self._has(row) for row in rows]
			if all(known):
				return  # the channels of a multiplex that is in the list
			if any(known):
				raise ValueError(f"decision {number}: a part of its channels is known and a part is not")
			for row in rows:
				self._set(decision, "local", row, add=True)
			return
		network = decision["network"]
		if decision["scope"] == "territories":
			there = {r["territory"] for r in rows}
			before = {s["territory"] for s in self.stations if network in s["networks"]}
			if not decision.get("changes") and before - there and len(there) > 1:
				raise ValueError(f"decision {number}: no table for {', '.join(sorted(before - there))}")
			system = {e["system"] for s in self.stations for n, e in s["networks"].items() if n == network and "system" in e}
			if len(system) == 1:
				decision.setdefault("system", system.pop())
			areas = {id(s): s for s in self.stations if s["territory"] in there}
			kept = list(areas.values())
			self._drop(lambda s, n, e: n == network and s["territory"] in there and "until" not in e)
			for s in kept:  # a station keeps its name and area when the new table has it
				if s not in self.stations and any(self._same(s, r) for r in rows):
					self.stations.append(s)
		for row in rows:
			self._set(decision, network, row, add=decision["scope"] == "territories" or decision.get("new"))
		self.stations = [s for s in self.stations if s["networks"]]

	@staticmethod
	def _same(station, row):
		return station["territory"] == row["territory"] and _jorf.key(station["place"], station["site"]) == _jorf.key(row["place"], row["site"])

	def _has(self, row):
		station = self.find(row["territory"], row["place"], row["site"])
		return station is not None and any(row.get("channel") == e.get("channel") for n, e in station["networks"].items() if n != "local")


def check(doc):
	"""ValueError for a plan file that can not be right."""
	if not isinstance(doc, dict) or doc.get("format") != FORMAT or not doc.get("stations") or not re.fullmatch(r"\d{4}-\d\d-\d\d", str(doc.get("read_to"))):
		raise ValueError("not the channel plan of the French overseas territories (format %d)" % FORMAT)
	seen = set()
	for s in doc["stations"]:
		where = f"{s['territory']} {s['place']}, {s['site']}"
		if s["territory"] not in CODES or (s["territory"], region_name(s)) in seen or not s["networks"]:
			raise ValueError(f"{where}: an unknown territory, twice, or without a network")
		seen.add((s["territory"], region_name(s)))
		for network, e in s["networks"].items():
			channels = [e[k] for k in ("channel",) if k in e] + [p["channel"] for p in e.get("planned", ())]
			if network not in NETWORKS or not channels or not set(channels) <= set(CHANNELS) or e["decision"] not in doc["decisions"]:
				raise ValueError(f"{where}: {network} with channels {channels} of decision {e['decision']}")


def lines_of(stations, day, stats):
	out = []
	for s in sorted(stations, key=lambda s: (s["territory"], region_name(s))):
		for network, e in s["networks"].items():
			def line(channel):
				return make_line(TERRESTRIAL, s["territory"], region_name(s),
					terrestrial_values(channel=channel, system=e.get("system"), country=s["territory"]), area=s.get("area"))
			now = e.get("channel")
			for p in e.get("planned", ()):
				if p.get("from") and p["from"] <= day:
					now = p["channel"]
				else:
					left_out(stats, "channels that start later: planned", "planned", line(p["channel"]),
						"assigned, but not to be used before a later day", channel=p["channel"], network=network, starts=p.get("from"))
			if now is None:
				continue
			if e.get("until") and e["until"] < day:
				left_out(stats, "channels of a licence that has ended", "inactive", line(now), "the licence has ended and no decision renews it",
					channel=now, network=network, until=e["until"])
				continue
			out.append(line(now))
	return out


def plan():
	with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", FILE), encoding="utf-8") as f:
		return json.load(f)


def parse(data, stats, day=None, doc=None):
	"""data: the decisions found in the daily files so far (journal.py: {"read_to", "kept": [...]}). -> [Line]."""
	day, doc = day or today(), doc or plan()
	check(doc)
	kept = {d["cid"]: d for d in json.loads(data)["kept"]}  # a decision that is published again: the last one counts
	state = State(doc["stations"])
	for d in sorted(kept.values(), key=lambda d: (d["published"], d["number"])):
		if d["number"] in doc["decisions"] or d["published"] <= doc["read_to"]:
			stats["decisions of before the plan, published again: nothing new"] += 1
			continue
		state.apply(d, day)
		stats["decisions after the plan"] += 1
	return lines_of(state.stations, day, stats)


FEED = FeedSource("fr-jorf", "FR", TERRESTRIAL, "Journal officiel (DILA), decisions of Arcom on digital television overseas", URL, URL, "json", 20 * MB, parse,
	"Licence Ouverte 2.0 (Etalab)", "Source: Direction de l'information légale et administrative (DILA), JORF, Licence Ouverte 2.0",
	pattern=r'href="JORF_(\d{8}-\d{6})\.tar\.gz"', max_files=45, reduce=_jorf.decisions, journal="20261108-140000", basis="plan")
