"""Terrestrial: the highest broadcasting frequency per country (curated/terrestrial/band-limits.json).

The 694-790 MHz band (and earlier 790-862 MHz) was handed to mobile networks in the EU/EEA, GB and CH (Decision (EU)
2017/899). Lines of the open lists in these bands are left over from before; a receiver that scans them finds nothing.
So a line of terrestrial.xml whose centre frequency is above the limit of its country (the first channel above 694 MHz,
channel 49, has its centre at 698 MHz) is left out of the vote's result, unless an official feed of that country
(dvbgen/official/, the feeds that were read in this run, whether they vote or not) lists it in the same region (network
key, frequency within 1 MHz). A line that was in the previous output then leaves through the normal retention
(REMOVE_AFTER_DAYS different days in a row, dvbgen/networks.py retain()), so one run cannot delete it at once.

Countries the file does not list have no limit: their lines above 694 MHz are only counted in the report. The file is
kept by hand (the limit changes about once in ten years); nothing fetches it.

Channels still in use ("in_use"): a country that ended all or nearly all of its terrestrial television, or whose channels are
all known (BG, GR), while the open lists keep its frequencies of years ago (also in its scan list). A line there that only the open lists give (OPEN) on another frequency than
those of "mhz" ([]: none is left) leaves in the same way, and so does one in a region that an official feed gives without that channel (a channel of a
neighbouring region). A line of a receiver, an official feed or a correction stays: that
is newer than the list. A line of the scan list of such a country also leaves when an official feed of the country has the
channel: the list of the whole country has it, and the scan list would be a second region with the same line.
"system" in such an entry: the television of the country is in another system (ISDB-T, DTMB), which a DVB-T tuner can not receive and
terrestrial.xml has no value for. Nothing is in use there for such a tuner ("mhz" is []), so the lines of the open lists leave;
the names of its regions stay in the table of old names as gone (dvbgen/region_map.py).

Channel plan: a line that only the open lists give on a frequency that is no TV channel of its country
(dvbgen/official/channelplan.py) leaves in the same way, such as the frequencies of a cable network in a terrestrial file. Not a
line of a scan list, and not one that a receiver, an official feed or a correction gives.

Format:
	{"about": "...", "format": 1,
	 "groups": [{"name": "...", "countries": ["AT", ...], "limit_mhz": 694, "from": "YYYY-MM-DD", "reference": "...",
		"url": "https://..."}],
	 "countries": {"XX": {"limit_mhz": 694 or null, "from": "YYYY-MM-DD", "reference": "...", "url": "..."}},
	 "in_use": {"XX": {"mhz": [642], "from": "YYYY-MM-DD", "reference": "...", "url": "...", "system": "DTMB" (may be left out)}}}
An entry of "countries" replaces the values of a group for that country; "limit_mhz": null there means no limit. "in_use" may be left out.
"""
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date

from .model import TERRESTRIAL

FORMAT = 1
PATH = "curated/terrestrial/band-limits.json"
REPORT_MHZ = 694  # lines above this are counted in the report also where there is no limit
TOLERANCE_KHZ = 1000  # a feed line within 1 MHz lists the same channel (dvbgen/official/vote.py)
GROUP_FIELDS = {"name": str, "countries": list, "limit_mhz": int, "from": str, "reference": str, "url": str}
COUNTRY_FIELDS = {"limit_mhz": (int, type(None)), "from": str, "reference": str, "url": str}
IN_USE_FIELDS = {"mhz": list, "from": str, "reference": str, "url": str}
SYSTEM = "system"  # of an entry of "in_use", may be left out
OPEN = ("dtv-scan-tables",)  # the open lists (dvbgen/official/complete.py OPEN)
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass
class Limit:
	country: str
	limit_mhz: int
	since: str  # ISO date from which the limit applies
	reference: str
	url: str = ""
	group: str = ""

	def applies(self, today):
		return self.since <= (today or date.today()).isoformat()


@dataclass
class InUse:
	country: str
	mhz: tuple  # the centre frequencies still in use; (): none
	since: str  # ISO date since when the reference says so
	reference: str
	url: str = ""
	system: str = ""  # another system than DVB-T/T2 ("DTMB"): nothing in the country is for a DVB-T tuner

	def applies(self, today):
		return self.since <= (today or date.today()).isoformat()

	def has(self, khz):
		return any(abs(khz - m * 1000) <= TOLERANCE_KHZ for m in self.mhz)


class Limits(dict):
	"""{country: Limit}, and in_use: {country: InUse}."""

	def __init__(self, limits=(), in_use=()):
		super().__init__(limits)
		self.in_use = dict(in_use)

	def other_systems(self):
		"""{country: system} of the countries whose television is not DVB-T/T2."""
		return {cc: u.system for cc, u in self.in_use.items() if u.system}


def _check(entry, spec, what):
	if not isinstance(entry, dict) or set(entry) != set(spec):
		raise ValueError(f"{what}: needs exactly the fields {', '.join(spec)}")
	for name, kind in spec.items():
		kinds = kind if isinstance(kind, tuple) else (kind,)
		if type(entry[name]) not in kinds:
			raise ValueError(f"{what}: {name} has the wrong type")
	if not DATE.match(entry["from"]):
		raise ValueError(f"{what}: from must be a date YYYY-MM-DD")
	try:
		date.fromisoformat(entry["from"])
	except ValueError:
		raise ValueError(f"{what}: from is no date") from None
	if entry.get("limit_mhz") is not None and not 174 <= entry["limit_mhz"] <= 862:
		raise ValueError(f"{what}: limit_mhz outside the broadcasting bands (174-862)")
	if not entry["reference"].strip():
		raise ValueError(f"{what}: empty reference")
	if entry["url"] and not entry["url"].startswith("https://"):
		raise ValueError(f"{what}: url must be https")


def _country(code, what):
	from . import countries
	if not isinstance(code, str) or not re.fullmatch(r"[A-Z]{2}", code) or not countries.alpha3(code):
		raise ValueError(f"{what}: {code!r} is no ISO 3166-1 alpha-2 country")
	return code


def parse(data, what=PATH):
	"""The limits of a band-limits file, checked. -> Limits (only countries with a limit, or with channels in use)."""
	if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("groups"), list) \
			or not isinstance(data.get("countries"), dict) or not isinstance(data.get("in_use", {}), dict) or set(data) - {"about", "format", "groups", "countries", "in_use"}:
		raise ValueError(f"{what}: expected {{\"about\", \"format\": {FORMAT}, \"groups\": [...], \"countries\": {{...}}}}")
	out, seen = Limits(), set()
	for n, g in enumerate(data["groups"], 1):
		_check(g, GROUP_FIELDS, f"{what}: group {n}")
		for code in g["countries"]:
			_country(code, f"{what}: group {n}")
			if code in seen:
				raise ValueError(f"{what}: {code} is in two groups")
			seen.add(code)
			out[code] = Limit(code, g["limit_mhz"], g["from"], g["reference"], g["url"], g["name"])
	for code, e in data["countries"].items():
		_country(code, f"{what}: countries")
		_check(e, COUNTRY_FIELDS, f"{what}: countries: {code}")
		if e["limit_mhz"] is None:
			out.pop(code, None)
		else:
			out[code] = Limit(code, e["limit_mhz"], e["from"], e["reference"], e["url"], code)
	for code, e in data.get("in_use", {}).items():
		_country(code, f"{what}: in_use")
		system = e.get(SYSTEM, "") if isinstance(e, dict) else ""
		if isinstance(e, dict) and SYSTEM in e and (not isinstance(system, str) or not system.strip() or e.get("mhz")):
			raise ValueError(f"{what}: in_use: {code}: system must name the other system, with an empty mhz")
		_check({k: v for k, v in e.items() if k != SYSTEM} if isinstance(e, dict) else e, IN_USE_FIELDS, f"{what}: in_use: {code}")
		if not all(type(m) in (int, float) and 174 <= m <= 862 for m in e["mhz"]):
			raise ValueError(f"{what}: in_use: {code}: mhz must be centre frequencies in the broadcasting bands (174-862)")
		out.in_use[code] = InUse(code, tuple(e["mhz"]), e["from"], e["reference"], e["url"], system)
	return out


def read(path):
	"""parse() of a file; None for no path."""
	if not path:
		return None
	with open(path, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
		try:
			data = json.load(f)
		except ValueError as e:
			raise ValueError(f"{path}: not JSON ({e})") from None
	return parse(data, path)


def _country_of(key):
	return key.split("-", 1)[0]


def feed_index(feeds):
	"""{network key: [(kHz, feed source)]} of the lines of the official feeds, only where the feed's country is the
	country of the network. feeds: [(path, header, lines)] (dvbgen/official/feeds.py read_folder)."""
	from .official import registry
	out = defaultdict(list)
	by_feed = {x.feed: x for x in registry.SOURCES}
	for path, header, lines in feeds or ():
		s = by_feed.get(path) or registry.BY_NAME.get(header.get("source"))
		if s is None:
			continue
		for line in lines:
			if _country_of(line.network) == s.country:
				out[line.network].append((line.frequency, s.name))
	return out


def apply(result, limits, feeds=(), today=None):
	"""Leaves out the included lines of result (a networks.NetworkResult, terrestrial) above the limit of their country
	that no official feed of that country lists in the same region. -> {"dropped": [{"network", "name", "transponder",
	"country", "limit", "sources"}], "listed": [the same, for the lines a feed lists], "unlimited": Counter of the
	countries without a limit with lines above REPORT_MHZ, "limits": the limits that applied, "unused": [as dropped] the
	lines only the open lists give on a channel no longer in use, "no_channel": [as dropped] those on a frequency that is no TV
	channel of the country, "in_use": the entries of the countries of "unused"}."""
	from . import network_report, networks
	from .official import channelplan
	index = feed_index(feeds)
	official = defaultdict(set)  # the frequencies the official feeds of a country give, at any site
	for network, found in index.items():
		official[_country_of(network)] |= {khz for khz, _ in found}
	names = {n.key: n.name for n in result.networks}
	dropped, listed, unlimited, unused, no_channel, leave = [], [], Counter(), [], [], []
	in_use = getattr(limits, "in_use", {})
	for c in result.clusters:
		if not c.included:
			continue
		cc = _country_of(c.position)
		khz = c.transponder.frequency
		used = in_use.get(cc)
		if used and used.applies(today) and c.sources and set(c.sources) <= set(OPEN) and (not used.has(khz)
				or networks.is_scan_list(c.position) and any(abs(f - khz) <= TOLERANCE_KHZ for f in official[cc])
				or c.position in index and not any(abs(f - khz) <= TOLERANCE_KHZ for f, _ in index[c.position])):
			c.included = False
			elsewhere = used.has(khz)  # in use in the country, not in this area
			c.reason = f"{cc} broadcasts in {used.system}" if used.system else f"a channel {'not in use in this area of' if elsewhere else 'no longer in use in'} {cc} ({used.reference.split(':')[0]})"
			leave.append(c)
			unused.append({"network": c.position, "name": names.get(c.position, c.position), "transponder": c.transponder.label(),
				"country": cc, "elsewhere": elsewhere, "system": used.system, "sources": network_report.who(c.sources, result.config)})
			continue
		limit = (limits or {}).get(cc)
		plan = channelplan.PLANS.get(cc)
		if plan and c.sources and set(c.sources) <= set(OPEN) and not networks.is_scan_list(c.position) and plan.channel(khz) is None:
			c.included = False
			c.reason = f"no TV channel of {cc} has this frequency"
			leave.append(c)
			no_channel.append({"network": c.position, "name": names.get(c.position, c.position), "transponder": c.transponder.label(),
				"country": cc, "sources": network_report.who(c.sources, result.config)})
			continue
		if limit is None or not limit.applies(today):
			if khz > REPORT_MHZ * 1000:
				unlimited[cc] += 1
			continue
		if khz <= limit.limit_mhz * 1000:
			continue
		row = {"network": c.position, "name": names.get(c.position, c.position), "transponder": c.transponder.label(),
			"country": cc, "limit": limit.limit_mhz, "sources": network_report.who(c.sources, result.config)}
		feeds_listing = sorted({s for f, s in index.get(c.position, ()) if abs(f - khz) <= TOLERANCE_KHZ})
		if feeds_listing:
			listed.append({**row, "feeds": feeds_listing})
			continue
		c.included = False
		c.reason = f"above the broadcasting band of {cc} ({limit.limit_mhz} MHz, {limit.reference.split(':')[0]})"
		leave.append(c)
		dropped.append(row)
	networks.leave_out(result, leave)
	return {"dropped": dropped, "listed": listed, "unlimited": unlimited,
		"limits": {cc: limits[cc] for cc in sorted({d["country"] for d in dropped + listed})},
		"unused": unused, "no_channel": no_channel, "in_use": {cc: in_use[cc] for cc in sorted({d["country"] for d in unused})}}


def _esc(text):
	return str(text).replace("|", "\\|").replace("<", "&lt;").replace(">", "&gt;")


def markdown(found, path=PATH):
	"""Section of the report: the lines left out because they are above the band of their country (with their
	sources), the ones an official feed keeps, and the countries without a limit."""
	from . import countries, network_report
	dropped, listed, unlimited = found["dropped"], found["listed"], found["unlimited"]
	lines = [f"### Terrestrial: above the broadcasting band ({len(dropped)})", "",
		f"Lines above the highest broadcasting frequency of their country ({path}: per country the limit, the date it "
		"applies from and its reference) that no official feed of that country lists in the same region: left out of "
		"this run's result; a line of the previous terrestrial.xml stays until it has been missing on REMOVE_AFTER_DAYS "
		"different days in a row (\"kept for now\" above).", ""]
	if dropped:
		refs = {d["country"]: found["limits"][d["country"]] for d in dropped}
		for mhz in sorted({l.limit_mhz for l in refs.values()}):
			per = Counter(d["country"] for d in dropped if refs[d["country"]].limit_mhz == mhz)
			lines.append(f"Above {mhz} MHz: " + ", ".join(f"{cc} {n}" for cc, n in
				sorted(per.items(), key=lambda kv: (-kv[1], kv[0]))) + ".")
		lines.append("References: " + "; ".join(sorted({f"{l.group or l.country}: {l.reference}" for l in refs.values()})) + ".")
		lines.append("")
		lines.append(network_report.on_pages(TERRESTRIAL, "Every line with its sources"))
		lines.append("")
	else:
		lines += ["None.", ""]
	if listed:
		lines += [f"Kept because an official feed of the country lists them: {len(listed)} (" + ", ".join(
			f"{_esc(d['name'])} ({d['network']}) {d['transponder']} ({', '.join(d['feeds'])})" for d in listed[:20])
			+ (f" and {len(listed) - 20} more" if len(listed) > 20 else "") + ").", ""]
	if unlimited:
		lines += [f"Above {REPORT_MHZ} MHz in countries without a limit in {path} (reported only): {sum(unlimited.values())} ("
			+ ", ".join(f"{'any country' if cc == countries.NO_COUNTRY else cc} {n}" for cc, n in
				sorted(unlimited.items(), key=lambda kv: (-kv[1], kv[0]))) + ").", ""]
	return lines + _unused_markdown(found["unused"], found["in_use"], path) + _no_channel_markdown(found["no_channel"])


def _no_channel_markdown(rows):
	"""Section of the report: the lines only the open lists give on a frequency that is no TV channel of the country."""
	lines = [f"### Terrestrial: no TV channel ({len(rows)})", "",
		"Lines that only the open lists give on a frequency that is no TV channel of their country (docs/how-it-works/cables-terrestrial-values.md "
		"\"Channel plan\"), left out in the same way.", ""]
	if not rows:
		return lines + ["None.", ""]
	from . import network_report
	per = Counter(d["country"] for d in rows)
	return lines + [", ".join(f"{cc} {n}" for cc, n in sorted(per.items())) + ". " + network_report.on_pages(TERRESTRIAL, "Every line with its sources"), ""]


def _unused_markdown(unused, in_use, path):
	"""Section of the report: the lines only the open lists give on a channel their country no longer uses."""
	lines = [f"### Terrestrial: channels no longer in use ({len(unused)})", "",
		f"Countries that ended (nearly) all of their terrestrial television or whose channels are all known ({path} \"in_use\"): the lines that only the open lists give on "
		"another channel than those still in use, or than those an official feed gives for the region, left out in the same way.", ""]
	if not unused:
		return lines + ["None.", ""]
	from . import network_report
	for cc, u in sorted(in_use.items()):
		lines.append(f"- {cc}: {', '.join(f'{m:g} MHz' for m in u.mhz) or 'none'}{f', the television there is {u.system}' if u.system else ''} (since {u.since}, {_esc(u.reference)})")
	return lines + ["", network_report.on_pages(TERRESTRIAL, "Every line with its sources"), ""]
