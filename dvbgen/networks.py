"""Cable and terrestrial: combine the networks (cable providers, terrestrial regions) of several sources into one
cables.xml or terrestrial.xml (docs/how-it-works/cables-terrestrial.md, "Cable and terrestrial").

A network is "<ISO country>-<compact name>" (network_key): the country as an ISO 3166-1 alpha-2 code (dvbgen/countries.py;
NO_COUNTRY "XX" for lists meant for any country) and the name of the provider or region in lower-case ASCII letters and
digits, without the country's own names and without the system notes of the oe-alliance file ("(Europe DVB-T/T2)").
So "Winter Hill (Europe DVB-T/T2)" (oe-alliance, countrycode GBR) and dtv-scan-tables' "uk-WinterHill" are the same
network, GB-winterhill, and their lines are compared and voted together.

Within a network the lines are grouped and voted like satellite transponders (dvbgen/combine.py: cluster(), the
weighted vote, groups and derived sources), with the rules of DELIVERY_RULES (CableRules, TerrestrialRules). What
differs from satellite: a network usually has one source only (oe-alliance and dtv-scan-tables cover different
providers and regions, and these files are start frequencies for a scan, not a complete list), so one open source is
enough for a line (SINGLE_SOURCE_WEIGHT 1); receiver scans still need receivers of 2 accounts. A line that leaves stays
for REMOVE_AFTER_DAYS different days in a row, like a satellite transponder (retain()).
"""
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field, fields, replace

from . import countries, deliveries
from .formats import networkxml
from .combine import (DELIVERY_RULES, Config, _inclusion, _vote, apply_removals, cluster, correction_effects,
	expired, first_line, measured, merge_identical, name_key, rules_for)
from .model import ATSC, CABLE, FREQUENCY_LIMITS, SYMBOL_RATE_LIMITS, TERRESTRIAL, Network, within
from .official.common import compact, latin

SINGLE_SOURCE_WEIGHT = 1.0
DEFAULT_FLAGS = deliveries.values("default_flags", networks=True)  # the value most networks of the oe-alliance files have
KEY_LENGTH = 40
FILES = deliveries.values("filename", networks=True)
TITLES = deliveries.values("title", networks=True)

# Per-source files (sources/<delivery folder>/<source>.xml in the results branch) and the licences of the sources.
SOURCES = {
	"dtv-scan-tables": ("[tvheadend/dtv-scan-tables](https://github.com/tvheadend/dtv-scan-tables) (branch tvheadend), "
		"{folder}/: one file per provider or region", "GPL-2.0, the licence of that repository"),
	"channel-plan": ("[curated/atsc/plan.json](https://github.com/kevinrossnl/dvb-tuning/blob/main/curated/atsc/plan.json): the TV "
		"channels per country, each with its reference", "GPL-2.0-or-later, the licence of this project"),
	"scan-lists": ("[curated/{folder}/scan-lists.json](https://github.com/kevinrossnl/dvb-tuning/blob/main/curated/{folder}/scan-lists.json): "
		"every channel that is possible, by calculation", "GPL-2.0-or-later, the licence of this project"),
}
DTV_FOLDER = deliveries.values("dvbv5_folder", networks=True)
FOLDER = deliveries.values("folder", networks=True)

SYSTEM_NOTE = re.compile(r"[,:;]?\s*\b(?:(?:Europe|Australia|New Zealand|Aziya|Asia|Africa|China|Taiwan)\s+)?"
	r"(?:DVB-T2?(?:/T2)?|DTMB|ISDB-Tb?|ATSC)\b", re.I)


def clean_region(name):
	"""A network name without the system notes of oe-alliance's terrestrial.xml: "Cork, (Bandon, Europe DVB-T)" ->
	"Cork, (Bandon)", "Russia, Volgodonsk: DVB-T/T2" -> "Russia, Volgodonsk"."""
	text = SYSTEM_NOTE.sub("", str(name or ""))
	text = re.sub(r"\(\s*[,;:]?\s*\)", "", text)  # NOSONAR - polynomial at worst; one line or a short header
	text = re.sub(r"\(\s*[,;:]\s*", "(", text)
	return re.sub(r"\s+", " ", text).strip(" ,;:-")


# Lists of every channel of a country (dtv-scan-tables "<cc>-All", oe-alliance "All regions, <country>"): published as one region "<Country>: all
# possible channels" (key "<CC>-allchannelsscanlist"), a choice to scan the whole country. They are no confirmation
# that a channel is in use: no region of the comparison with a complete official list (dvbgen/official/complete.py),
# and counted apart in the report.
SCAN_LIST_SUFFIX = ": all possible channels"
SCAN_LIST_PART = "allchannelsscanlist"


def scan_list_name(country):
	from . import countries as cs
	return f"{cs.plugin.name(country)}{SCAN_LIST_SUFFIX}"


def is_scan_list(key):
	"""True for the network key of a country's list of every channel."""
	return str(key).split("-", 1)[-1] == SCAN_LIST_PART


# The list of a cable provider of which only the start frequency of a network scan is known (dvbgen/official/parsers/_startvalues.py): the
# name says so, as it looks like a list of all its frequencies otherwise. It is no part of the key: the network stays the same one
# when its full list comes.
START_SUFFIX = " (start frequency)"


def start_name(name):
	return f"{name}{START_SUFFIX}"


# The suffixes of before December 2026, in the feeds and lists of a run before
FORMER_SUFFIXES = {": all channels, scan list": SCAN_LIST_SUFFIX, ": all channels in use": ": channels in use"}


def current_name(name):
	"""The name of a list of a whole country as it is now."""
	return next((name[:-len(old)] + new for old, new in FORMER_SUFFIXES.items() if name.endswith(old)), name)


def network_key(country, name):
	""""<ISO country>-<compact name>"; country None or "" gives NO_COUNTRY. The name without enigma2's system notes and
	the names and codes of the country, in ASCII (official.common.compact: ß -> ss, ä -> a). An area list only leaves out the
	country in front ("Netherlands: Noord-Holland, all sites" is NL-noordhollandallsites): what follows is the name of the area."""
	from .regions import AREA_SUFFIX, COUNTRY_PART, COUNTRY_SUFFIX
	cc = country or countries.NO_COUNTRY
	name = str(name or "").removesuffix(START_SUFFIX)
	cleaned = clean_region(name)
	for suffix, part in ((SCAN_LIST_SUFFIX, SCAN_LIST_PART), (COUNTRY_SUFFIX, COUNTRY_PART)):  # their key is older than their name
		if cleaned.endswith(suffix):
			return f"{cc}-{part}"
	text = cleaned
	front = f"{countries.plugin.name(cc)}: " if cc != countries.NO_COUNTRY else None
	if front and cleaned.startswith(front) and cleaned.endswith(AREA_SUFFIX):
		text = cleaned[len(front):]
	elif cc != countries.NO_COUNTRY:
		for n in sorted(countries.names(cc) + [cc, countries.alpha3(cc)], key=len, reverse=True):
			if n:
				text = re.sub(r"(?<![\w])" + re.escape(n) + r"(?![\w])", " ", text, flags=re.I)
	# A rest that says nothing (a generic word such as "HD" or "Telecom", or a single letter) gets the country back,
	# then the system notes: "Monaco Telecom" is MC-monacotelecom, "DVB-T2 HD" DE-dvbt2hd.
	part = compact(text)
	if part == compact(AREA_SUFFIX):  # an area without Latin letters (Russia): its Latin form, so two areas never get the same key
		part = compact(latin(text))
	if _weak(part):
		part = compact(cleaned)
	if _weak(part):
		part = compact(name)
	return f"{cc}-{(part or 'unnamed')[:KEY_LENGTH]}"


GENERIC = {"hd", "uhd", "sd", "tv", "dtv", "digital", "digitaltv", "telecom", "telekom", "cable", "kabel", "cabo", "net",
	"network", "mux", "national", "nationwide"}


def _weak(part):
	return not part or part in GENERIC or len(part) < 2


def country_of(key):
	return key.split("-", 1)[0]


@dataclass
class NetworkResult:
	delivery: str
	networks: list  # model.Network, in output order
	clusters: list  # combine.Cluster (position = network key)
	sources: list
	names: dict = field(default_factory=dict)  # network key -> {source: name}
	duplicates: int = 0  # lines a source listed twice in one network with the same values
	config: object = None  # the combine.Config the lines were voted with (also used for the services)
	out_of_range: list = field(default_factory=list)  # (source, network key, label) of the lines receivable() leaves out
	corrections: list = None  # the maintainers' corrections with their "effect" in this run (None: no corrections file)


def decide(c, config, rules):
	"""Vote every field of the rules and decide whether the line goes in (as combine.decide for satellite)."""
	obs = c.observations
	values = {}
	for name in rules.FIELDS:
		# A field a source does not state is no vote, nor is a line that only shows that the transponder is there.
		stating = [o for o in measured(obs) if name not in o.unstated]
		if not stating:  # nobody states it: enigma2's default ("auto"), named for no source
			values[name] = _default(obs[0].transponder, name)
			c.provenance[name] = []
			continue
		votes = _vote(name, stating, config)
		values[name] = votes[0].value
		c.provenance[name] = sorted(votes[0].sources)
		if len(votes) > 1:
			c.conflicts[name] = votes
	c.transponder = rules.make(values)
	c.included, c.reason = _inclusion(obs, config)
	return c


def _default(tp, name):
	"""enigma2's default of field name of a transponder (the default of its model class)."""
	f = next(f for f in fields(type(tp)) if f.name == name)
	return f.default


def stated(o):
	"""The transponder of observation o with only what its source states: the fields it does not state (o.unstated)
	at enigma2's default."""
	if not o.unstated:
		return o.transponder
	return replace(o.transponder, **{k: _default(o.transponder, k) for k in o.unstated})


def _order(net):
	from .regions import rank  # A country list first in its country, then the area lists
	return (net.key.startswith(countries.NO_COUNTRY + "-") is False, net.countrycode, rank(net.name), net.name.casefold(), net.key)


order_key = _order  # the output order of the networks (for callers outside this module)


def unique_names(networks, leaving=()):
	"""enigma2 keys its transponder lists by name: a name used by several networks gets " (<country>)" (or the key).
	leaving: keys of networks that are only there until the retention drops them: such a one gets its key behind its
	name, the network that stays keeps its name (receivers choose by name)."""
	staying = {n.name for n in networks if n.key not in leaving}
	for n in networks:
		if n.key in leaving and n.name in staying:
			n.name = f"{n.name} [{n.key}]"
	count = Counter(n.name for n in networks)
	for n in networks:
		if count[n.name] > 1:
			cc = country_of(n.key)
			n.name = f"{n.name} ({cc})" if cc != countries.NO_COUNTRY else f"{n.name} ({n.key})"
	count = Counter(n.name for n in networks)
	for n in networks:
		if count[n.name] > 1:
			n.name = f"{n.name} [{n.key}]"
	return networks


def join_plp(obs, rules):
	"""Terrestrial: a line that states no PLP ("plp_id" in Observation.unstated, such as a dtv-scan-tables line
	without STREAM_ID) gets, for the grouping only, the PLP that the lines of the other sources on the same channel
	(same region, within rules.TOLERANCE_KHZ) state, when they state exactly one. It then joins their line (the other
	values are voted as for any two lines of one channel) and, being unstated, is no vote on the PLP: the stated PLP
	wins. It stays apart when the other sources state two PLPs there (no way to tell which), and when its own source
	states a PLP on that channel (it is then the other PLP of a multi-PLP channel). Two stated PLPs stay two lines.
	obs: copies (combine()); changed in place."""
	by_network = defaultdict(list)
	for o in obs:
		by_network[o.network].append(o)
	fills = []
	for o in obs:
		if "plp_id" not in o.unstated:
			continue
		near = [x for x in by_network[o.network] if x is not o and "plp_id" not in x.unstated and not x.presence
			and abs(x.transponder.frequency - o.transponder.frequency) <= rules.TOLERANCE_KHZ]
		if any(x.source == o.source for x in near):
			continue
		plps = {x.transponder.plp_id for x in near}
		if len(plps) == 1:
			fills.append((o, plps.pop()))
	for o, plp in fills:
		o.transponder = replace(o.transponder, plp_id=plp)
	return obs


def receivable(tp, delivery):
	"""False for a line no tuner receives, whatever source gives it (a unit error): a frequency or symbol rate outside the
	limits of dvbgen/model.py. In the output it would be an error that stops the publication of every list."""
	rates = SYMBOL_RATE_LIMITS.get(delivery)
	return within(tp.frequency, FREQUENCY_LIMITS[delivery]) and (rates is None or within(tp.symbol_rate, rates))


def combine(observations, delivery, config=None, single_source_weight=SINGLE_SOURCE_WEIGHT, min_sources=2):
	"""observations: Observation with delivery cable or terrestrial and a network. -> NetworkResult."""
	rules = rules_for(delivery)
	config = replace(config or Config(), single_source_weight=single_source_weight, min_sources=min_sources)
	gone = set(expired(observations, config))  # receiver scans older than config.receiver_max_age_days
	obs, seen, duplicates, out_of_range = [], set(), 0, []
	for o in observations:
		if o.source in gone:
			continue
		if o.delivery != delivery:
			raise ValueError(f"{o.source}: a {o.delivery} observation in the {delivery} networks")
		if not o.network:
			raise ValueError(f"{o.source}: a {delivery} observation without a network")
		if not receivable(o.transponder, delivery):
			out_of_range.append((o.source, o.network, o.transponder.label()))
			continue
		key = (o.source, o.network, tuple(sorted(vars(o.transponder).items())))
		if key in seen:
			duplicates += 1
			continue
		seen.add(key)
		obs.append(o.copy())
	if delivery == TERRESTRIAL:
		join_plp(obs, rules)
	clusters = merge_identical([decide(c, config, rules) for c in cluster(obs, config)], config)
	applied = correction_effects(apply_removals(clusters, config), clusters) if config.corrections is not None else None
	names, flags, by_network = defaultdict(dict), defaultdict(dict), defaultdict(list)
	for o in obs:
		if o.satellite or config.kinds.get(o.source) != "corrections":  # a correction without a name gives no name
			names[o.network].setdefault(o.source, o.satellite)
		if o.flags is not None:
			flags[o.network].setdefault(o.source, o.flags)
	for c in clusters:
		if c.included:
			by_network[c.position].append((c.transponder, first_line(c, config).index))

	def heaviest(choices):
		key = name_key(config)
		return max(choices.items(), key=lambda kv: key(kv) + (kv[0] == min(choices),))[1]

	networks = []
	for key, tps in by_network.items():
		tps = [t for t, _ in sorted(tps, key=lambda ti: (ti[0].frequency, ti[1]))]
		cc = country_of(key)
		networks.append(Network(key, heaviest(names[key]) if names[key] else key, countries.alpha3(cc),
			heaviest(flags[key]) if flags[key] else DEFAULT_FLAGS[delivery], tps))
	networks.sort(key=_order)
	unique_names(networks)
	return NetworkResult(delivery, networks, clusters, sorted({o.source for o in obs}), dict(names), duplicates, config, out_of_range, applied)


def leave_out(result, clusters):
	"""Takes the transponders of clusters (already marked not included, with their reason) out of result.networks;
	a network without transponders left goes. For the rules applied after the vote (dvbgen/bandlimits.py). -> result."""
	gone = {(c.position, id(c.transponder)) for c in clusters}
	if not gone:
		return result
	for n in result.networks:
		n.transponders = [t for t in n.transponders if (n.key, id(t)) not in gone]
	result.networks = [n for n in result.networks if n.transponders]
	return result


# --- when a line leaves (the retention of dvbgen/retention.py keep()) ---

def _present(tp, net, rules):
	return net is not None and any(rules.key(t) == rules.key(tp) and abs(t.frequency - tp.frequency) <= rules.TOLERANCE_KHZ
		for t in net.transponders)


def retain(previous, new, delivery, state=None, days=3, today=None, moved=None, hold=None, last=None):
	"""previous, new: lists of Network. A line of the previous file that is missing from the new one stays until it has
	been missing on `days` different days in a row. moved: {key: [keys]} of the networks folded into others
	(dvbgen/regions.py): a line of such a network that one of those networks has is not missing.
	hold: network keys whose lines stay without counting a day; last: the last sources of a line (both: retention.keep).
	-> (networks, new state, kept, removed). A line outside the broadcasting bands (dvbgen/checks.py FREQUENCY_LIMITS)
	is removed at once: the output check would stop every publication while it is kept."""
	from .checks import in_band
	from .network_changes import pairs
	from .retention import Lines, keep
	rules = DELIVERY_RULES[delivery]
	new_by = {n.key: n for n in new}

	def distance(a, b):
		return abs(a.frequency - b.frequency) if _present(a, Network("", "", transponders=[b]), rules) else None

	def elsewhere(net, tp):
		into = [new_by[k] for k in (moved or {}).get(net.key, []) if net.key not in new_by and k in new_by]
		return any(_present(tp, n, rules) for n in into)

	# One to one, as CHANGES.md pairs them: a remaining line near the same frequency does not hide another.
	lines = Lines("key", "network", "name", lambda a, b: pairs(a, b, delivery), distance, rules.make)
	out, new_state, kept, removed = keep(previous, new, lines, state, days, today, elsewhere,
		lambda tp: not in_band(delivery, tp.frequency), lambda net: net.key in (hold or ()), last)
	for n in out.values():
		n.transponders.sort(key=lambda t: t.frequency)
	networks = sorted((n for n in out.values() if n.transponders), key=_order)
	unique_names(networks, leaving=set(out) - set(new_by))
	return networks, new_state, kept, removed


def read_output(path, delivery, provenance=None):
	"""An output cables.xml / terrestrial.xml with the network key of every network: from <type>-provenance.json by name
	(it knows the key of every network in the output, also of a name made unique), else the key the reader computes
	from country and name. -> list of model.Network."""
	from . import provenance as prov
	nets = networkxml.read(path, delivery)
	by_name = {}
	for e in prov.read(provenance):
		if e.get("network") and e.get("name") and not e.get("in"):  # "in": a folded site (dvbgen/regions.py)
			by_name.setdefault(e["name"], e["network"])
	for n in nets:
		n.key = by_name.get(n.name, n.key)
	return plain_names(nets, delivery)


# --- per source and report ---

def networks_of(result, name):
	"""The networks of one source as it gives them (names of that source, its lines without a vote, with only the values
	it states: stated())."""
	by = defaultdict(list)
	for c in result.clusters:
		for o in c.observations:
			if o.source == name:
				by[c.position].append(o)
	out = []
	for key, obs in by.items():
		seen, tps = set(), []
		for o in sorted(obs, key=lambda o: (o.transponder.frequency, o.index)):
			tp = stated(o)
			k = tuple(sorted(vars(tp).items()))
			if k not in seen:
				seen.add(k)
				tps.append(tp)
		flags = next((o.flags for o in obs if o.flags is not None), DEFAULT_FLAGS[result.delivery])
		out.append(Network(key, obs[0].satellite, countries.alpha3(country_of(key)), flags, tps))
	out.sort(key=_order)
	return unique_names(out)


def plain_names(nets, delivery):
	"""The regions of a terrestrial.xml of this project without the words of the channel plan (channelplan.shown())."""
	from .official import channelplan
	if delivery != TERRESTRIAL:
		return nets  # the names of the other kinds have no such words
	return [replace(n, name=channelplan.plain(n.name)) for n in nets]


def shown_names(nets, delivery):
	"""The regions with the name of the published terrestrial.xml: the words of the channel plan of their country behind it."""
	from .official import channelplan
	if delivery != TERRESTRIAL:
		return nets
	return [replace(n, name=channelplan.shown(n.name, countries.alpha2(n.countrycode))) for n in nets]


def write(delivery, networks, created=None, header=None, note=None):
	return networkxml.writer(delivery)(networks, created=created, header=header, note=note)


def source_info(name, delivery, extra=None):
	"""(origin, licence) of a source of the per-source files; extra: {name: (origin, licence)} of the cable and
	terrestrial feeds that voted in this run (dvbgen/official/vote.py feed_sources)."""
	if extra and name in extra:
		return extra[name]
	origin, licence = SOURCES.get(name, (name, "the terms of that source"))
	return origin.format(file=FILES[delivery], folder=DTV_FOLDER[delivery]), licence


def write_per_source(result, directory, created=None, extra=None):
	"""sources/<cables|terrestrial>/<source>.xml for every known open source and, with extra ({name: (origin,
	licence)}), for the feeds of official sources that voted in this run. -> [(name, networks, lines)]."""
	import os
	from .formats.satxml import created_line
	from datetime import datetime, timezone
	os.makedirs(directory, exist_ok=True)  # NOSONAR - path from the caller (command line or workflow), not from external data
	written = []
	for name in result.sources:
		if name not in SOURCES and name not in (extra or {}):
			continue
		nets = networks_of(result, name)
		licence = source_info(name, result.delivery, extra)[1]
		header = (f"File created on {created_line(created or datetime.now(timezone.utc))} from the source {name} only "
			f"({FILES[result.delivery]}; licence: {licence})")
		with open(os.path.join(directory, f"{name}.xml"), "w", encoding="utf-8") as f:  # NOSONAR - name of a registered source, never a receiver
			f.write(write(result.delivery, nets, header=header))
		written.append((name, len(nets), sum(len(n.transponders) for n in nets)))
	return written


# The values of cables.xml / terrestrial.xml (and lamedb5) by name: the enums of enigma2's lib/dvb/frontendparms.h
# (eDVBFrontendParametersCable, eDVBFrontendParametersTerrestrial), for the report.
_INVERSION = {0: "off", 1: "on", 2: "auto"}
_CABLE_FEC = {0: "auto", 1: "1/2", 2: "2/3", 3: "3/4", 4: "5/6", 5: "7/8", 6: "8/9", 7: "3/5", 8: "4/5", 9: "9/10",
	10: "6/7", 15: "none"}
_TERRESTRIAL_FEC = {0: "1/2", 1: "2/3", 2: "3/4", 3: "5/6", 4: "7/8", 5: "auto", 6: "6/7", 7: "8/9", 8: "3/5", 9: "4/5"}
VALUE_NAMES = {
	CABLE: {
		"modulation": {0: "auto", 1: "QAM16", 2: "QAM32", 3: "QAM64", 4: "QAM128", 5: "QAM256"},
		"fec_inner": _CABLE_FEC,
		"inversion": _INVERSION,
		"system": {0: "DVB-C (Annex A)", 1: "DVB-C (Annex C)"},
	},
	TERRESTRIAL: {
		"bandwidth": {0: "8 MHz", 1: "7 MHz", 2: "6 MHz", 3: "auto", 4: "5 MHz", 5: "1.712 MHz", 6: "10 MHz"},
		"constellation": {0: "QPSK", 1: "QAM16", 2: "QAM64", 3: "auto", 4: "QAM256"},
		"code_rate_hp": _TERRESTRIAL_FEC,
		"code_rate_lp": _TERRESTRIAL_FEC,
		"guard_interval": {0: "1/32", 1: "1/16", 2: "1/8", 3: "1/4", 4: "auto", 5: "1/128", 6: "19/128", 7: "19/256"},
		"transmission_mode": {0: "2k", 1: "8k", 2: "auto", 3: "4k", 4: "1k", 5: "16k", 6: "32k"},
		"hierarchy_information": {0: "none", 1: "1", 2: "2", 3: "4", 4: "auto"},
		"inversion": _INVERSION,
		"system": {-1: "DVB-T/T2", 0: "DVB-T", 1: "DVB-T2"},
	},
	ATSC: {
		"modulation": {0: "auto", 1: "QAM16", 2: "QAM32", 3: "QAM64", 4: "QAM128", 5: "QAM256", 6: "8VSB", 7: "16VSB"},
		"inversion": _INVERSION,
		"system": {0: "ATSC", 1: "cable (Annex B)"},
	},
}
FIELD_NAMES = {"fec_inner": "FEC", "code_rate_hp": "code rate HP", "code_rate_lp": "code rate LP",
	"guard_interval": "guard interval", "transmission_mode": "transmission mode", "hierarchy_information": "hierarchy",
	"symbol_rate": "symbol rate", "centre_frequency": "frequency", "frequency_hz": "frequency", "plp_id": "PLP"}


def _mhz(khz):
	return f"{khz // 1000}" + (f".{khz % 1000:03d}".rstrip("0") if khz % 1000 else "") + " MHz"


def value_name(delivery, name, value):
	"""A value of cables.xml / terrestrial.xml as a reader knows it: "QAM256", "3/4", "8 MHz", "DVB-T2", "474 MHz",
	"6900 kS/s"; an unknown enum value as "<value> (unknown)"."""
	if value is None:
		return "none"
	names = deliveries.pick(delivery, VALUE_NAMES).get(name)
	if names is not None:
		return names.get(value, f"{value} (unknown)")
	if name == "frequency":
		return _mhz(value)
	if name in ("centre_frequency", "frequency_hz"):
		return _mhz(value // 1000)
	if name == "symbol_rate":
		return f"{value // 1000} kS/s" if value % 1000 == 0 else f"{value / 1000:g} kS/s"
	return str(value)


def field_name(name):
	return FIELD_NAMES.get(name, name)
