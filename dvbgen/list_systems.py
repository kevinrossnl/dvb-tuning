"""The delivery system in the terrestrial lists of a whole country: DVB-T or DVB-T2 only when an official source or a
receiver says so, else enigma2's "DVB-T or T2" (docs/how-it-works/cables-terrestrial.md, "DVB-T or DVB-T2 in the lists of a
country").

The open lists (regions.OPEN) are years old in places and many countries changed to DVB-T2 since. A scan of a whole country with
the wrong system finds nothing on that channel, while enigma2 tries both for "DVB-T or T2". So in the lists of a whole
country (is_national(): the country list and the scan list of dvbgen/regions.py and dvbgen/networks.py) a line keeps
its fixed system when

- a source other than the open lists gave it (an official feed that states the system, a lock of a receiver, a maintainers' correction), or
- the official feeds of the country state that system, and no other, on that channel (within TOLERANCE_KHZ), also when
  the line itself comes from an open list.

Every other line with a fixed system gets system -1, and the values that belong to a system (SYSTEM_VALUES: the modes and the PLP) go
back to enigma2's defaults; the frequency, bandwidth and inversion stay. Lines that then have the same frequency and
bandwidth are one line, so no frequency is lost.

A PLP other than 0 is never lost: a scan of "DVB-T or T2" asks for PLP 0 only and can miss the multiplex. A DVB-T2 line with
such a PLP stays as it is, next to the "DVB-T or T2" line of that frequency, also when there are several PLPs; a DVB-T line with
one (a mistake in a list) becomes "DVB-T or T2" with that PLP. enigma2 keeps and scans lines of one frequency with
another PLP apart (eDVBFrontendParameters::calculateDifference). A line that already was "DVB-T or T2" is only touched when such a line joins it.
Regions are not touched, except in a country where a region can have both systems and nothing says where (CHANGING): there the rule is for every region. Nor are countries that do not use DVB-T (OTHER_STANDARDS), whose lists have DVB-T only because
enigma2 has no other value.
"""
from collections import defaultdict
from dataclasses import dataclass, field, replace

from . import countries
from .model import TERRESTRIAL, TerrestrialTransponder
from .networks import country_of, is_scan_list
from .official.common import SYSTEM_DVB_T2
from .official.vote import SYSTEM_FIELDS, SYSTEMS
from .regions import COUNTRY_PART, OPEN, TOLERANCE_KHZ
from .sources.e2networks import ALL_REGIONS, ALL_REGIONS_KEYS

# The same lists under a name of before: only in the output while the retention keeps them.
FORMER_PARTS = ("all", ALL_REGIONS)
# ISDB-T, DTMB and ATSC countries.
OTHER_STANDARDS = frozenset("AR BO BR BW CA CL CN CR CU DO EC GT HK HN JP KR MO MX NI PE PH PY SV US UY VE".split())
# Countries where a region can have DVB-T and DVB-T2 and no source says where: Greece may change at any time (allowed since January 2026, no date per
# area), Iran has both next to each other and only the list for Tehran says which is which.
CHANGING = frozenset(("GR", "IR"))
AUTO = {f: getattr(TerrestrialTransponder(0), f) for f in (*SYSTEM_FIELDS[TERRESTRIAL], "plp_id", "system")}
SYSTEM_VALUES = tuple(AUTO)


def is_national(key):
	"""True for the network key of a list of a whole country that uses DVB-T."""
	cc, part = country_of(key), key.split("-", 1)[-1]
	if cc == countries.NO_COUNTRY or cc in OTHER_STANDARDS:
		return False
	return part == COUNTRY_PART or is_scan_list(key) or part in FORMER_PARTS or key in ALL_REGIONS_KEYS


def in_rule(key):
	"""True for the network key of a list the rule is for."""
	return is_national(key) or country_of(key) in CHANGING


@dataclass
class Joined:
	"""A line of a list that lost its system: the line and the lines of before it stands for."""
	line: TerrestrialTransponder
	before: list

	@property
	def open_values(self):
		"""The values nobody is named for any more."""
		return tuple(k for k in SYSTEM_VALUES if k != "plp_id" or not self.line.plp_id)


@dataclass
class Applied:
	networks: list
	lines: dict = field(default_factory=dict)  # network key -> [Joined]
	with_plp: dict = field(default_factory=dict)  # network key -> number of DVB-T2 lines that stay for their PLP
	official: dict = field(default_factory=dict)  # country -> {(kHz, system)} of the official feeds

	def joined(self, key, tp):
		"""The Joined of a line of the output, or None."""
		return next((j for j in self.lines.get(key, ()) if j.line == tp), None)


def stays(tp):
	"""A DVB-T2 line with a PLP other than 0 stays, whoever gave its system."""
	return tp.system == SYSTEM_DVB_T2 and bool(tp.plp_id)


def _slot(tp):
	return tp.centre_frequency, tp.bandwidth


def _join(tps, plp_id=0):
	"""One line without a system for lines of one frequency and bandwidth."""
	inversions = {t.inversion for t in tps}
	inversion = inversions.pop() if len(inversions) == 1 else TerrestrialTransponder(0).inversion
	return replace(tps[0], **{**AUTO, "plp_id": plp_id}, inversion=inversion)


def _strip(net, proven):
	"""-> (net without the systems nobody proves, [Joined], number of DVB-T2 lines that stay for their PLP); net itself is not changed."""
	loose = [t for t in net.transponders if t.system in SYSTEMS and not proven(t)]
	if not loose:
		return net, [], 0
	stay = [t for t in loose if stays(t)]
	out, joined = [], []
	slots = defaultdict(list)  # (frequency, bandwidth) -> the lines the "DVB-T or T2" line without a PLP stands for
	for t in net.transponders:
		if t in loose and not t.plp_id:
			slots[_slot(t)].append(t)
		elif t in loose and t not in stay:
			joined.append(Joined(_join([t], t.plp_id), [t]))
			out.append(joined[-1].line)
		else:
			out.append(t)
	open_now = {_slot(t) for t in out if t.system not in SYSTEMS and not t.plp_id}
	for t in stay:  # without another line of that frequency the "DVB-T or T2" line comes from the ones with a PLP
		if _slot(t) not in open_now and not any(x not in stay for x in slots[_slot(t)]):
			slots[_slot(t)].append(t)
	for slot, before in slots.items():
		if before:
			before += [t for t in out if t.system not in SYSTEMS and not t.plp_id and _slot(t) == slot]
			out = [t for t in out if t.system in SYSTEMS or t.plp_id or _slot(t) != slot]
			joined.append(Joined(_join(before), before))
			out.append(joined[-1].line)
	out.sort(key=lambda t: (t.centre_frequency, t.bandwidth, t.plp_id))
	return replace(net, transponders=out), joined, len(stay)


def _official(table, key, tp):
	"""Whether the official feeds of the country state the system of tp, and no other, on its channel."""
	return {s for khz, s in table.get(country_of(key), ()) if abs(khz - tp.frequency) <= TOLERANCE_KHZ} == {tp.system}


def apply(networks, result, members=None, feed_lines=()):
	"""networks: the output before the retention; result: the networks.NetworkResult with who gave which value; members: {key
	of a country list: [keys of its regions]} (regions.Regrouped.members); feed_lines: the lines of the official feeds
	(network_feed.Line). -> Applied."""
	official = defaultdict(set)
	for line in feed_lines:
		if line.values.get("system") in SYSTEMS:
			official[line.network[:2]].add((line.frequency, line.values["system"]))
	evidence = {(c.position, c.transponder.centre_frequency, c.transponder.plp_id, c.transponder.system) for c in result.clusters
		if c.included and not set(c.provenance.get("system", ())) <= set(OPEN)}
	done = Applied([], official=dict(official))
	for net in networks:
		joined, stay = [], 0
		if in_rule(net.key):
			keys = [net.key, *(members or {}).get(net.key, ())]

			def proven(t, key=net.key, keys=keys):
				return any((k, t.centre_frequency, t.plp_id, t.system) in evidence for k in keys) or _official(official, key, t)

			net, joined, stay = _strip(net, proven)
		done.networks.append(net)
		if joined:
			done.lines[net.key] = joined
		if stay:
			done.with_plp[net.key] = stay
	return done


def previous(networks, done):
	"""The networks of the previous file as the retention compares them with this run: the same rule for the lists of a whole
	country, so a line of before meets the line that stands for it now, and a line that is kept a few days has no
	system nobody proves. A line this run still has with its system stays, and so does a country list this run does not
	have (its feed is missing). The lists of the caller are not changed."""
	now = {n.key: n for n in done.networks}
	out = []
	for net in networks:
		if in_rule(net.key) and (net.key in now or not net.key.endswith("-" + COUNTRY_PART)):
			have = {(t.centre_frequency, t.plp_id, t.system) for t in now[net.key].transponders} if net.key in now else set()
			net = _strip(net, lambda t, key=net.key, have=have: (t.centre_frequency, t.plp_id, t.system) in have
				or _official(done.official, key, t))[0]
		out.append(net)
	return out


def markdown(done):
	"""The report section: per country the lines that lost their system."""
	lines = ["### Terrestrial: DVB-T or DVB-T2 in the lists of a country", "",
		"In the lists of a whole country a line has DVB-T or DVB-T2 only when an official source or a receiver says so; a system "
		"that only the open lists give is \"DVB-T or T2\" there, so a scan tries both (dvbgen/list_systems.py). Regions keep "
		"the values of their sources, except in a country that can have both in one region (" + ", ".join(sorted(CHANGING)) + "). "
		"A PLP other than 0 keeps its DVB-T2 line next to it.", ""]
	if not done.lines and not done.with_plp:
		return lines + ["None in this run.", ""]
	count = defaultdict(lambda: [0, 0, 0])
	for key, joined in done.lines.items():
		count[country_of(key)][0] += sum(t.system in SYSTEMS and not stays(t) for j in joined for t in j.before)
		count[country_of(key)][1] += len(joined)
	for key, stay in done.with_plp.items():
		count[country_of(key)][2] += stay
	lines += ["| Country | Lines without a proven system | \"DVB-T or T2\" lines for them | DVB-T2 lines that stay for their PLP |", "|---|---|---|---|"]
	lines += [f"| {countries.plugin.name(cc)} ({cc}) | {a} | {b} | {c} |" for cc, (a, b, c) in sorted(count.items())]
	return lines + [""]
