"""Lists to search every channel, made by calculation from curated/<cables|terrestrial>/scan-lists.json: nobody has to
publish them, because they only say which channels, symbol rates and modulations are possible.

- "country": "<Country>: all possible channels" (key "<CC>-allchannelsscanlist"), the list to fall back on for a box
  whose own provider or region is not in the list. It confirms no channel (networks.is_scan_list);
- every country with a channel plan (dvbgen/official/channelplan.py PLANS): that list with every channel of its plan up to the
  limit of its band (curated/terrestrial/band-limits.json). It replaces the scan list another source gives
  (without_others()): those miss channels that are in use;
- "also_for" (cable): providers of the country of which only a start frequency is known. Their own list gets the same lines, because
  a box that does not follow the network information searches nothing but the lines of the list;
- "name": a list for any country (no countrycode), with the name the boxes have in their settings.

Every line is a combination: cable frequency x symbol rate x modulation; terrestrial one line per channel.
"""
import json
import os

from ..model import CABLE, TERRESTRIAL, CableTransponder, Observation, TerrestrialTransponder

FORMAT = 1
NAME = "scan-lists"  # of the source in a run (scripts/results/compare.sh)
MODULATIONS = {"QAM16": 1, "QAM32": 2, "QAM64": 3, "QAM128": 4, "QAM256": 5, "auto": 6}
SYSTEMS = {None: None, "DVB-T": 0, "DVB-T2": 1}
FIELDS = {CABLE: {"frequencies", "symbol_rates", "modulations", "also_for"}, TERRESTRIAL: {"channels", "frequencies", "system"}}
CARRIER = 6000  # kHz: two carriers of one cable network are at least this far apart (dvbgen/plausibility.py)
MAX_LINES = 1000  # of one list: a search of more takes too long


def _runs(value, what, size):
	"""The numbers of [first, last(, step)] runs, in the order of the file."""
	out = []
	for run in value:
		if not (isinstance(run, list) and len(run) == size and all(type(n) is int and n > 0 for n in run) and run[0] <= run[1]):
			raise ValueError(f"{what}: a run is [first, last{', step' if size == 3 else ''}]")
		step = run[2] if size == 3 else 1
		if (run[1] - run[0]) % step:
			raise ValueError(f"{what}: {run} does not end on a step")
		out += range(run[0], run[1] + 1, step)
	if not out or len(set(out)) != len(out):
		raise ValueError(f"{what}: every frequency or channel once")
	return out


def _transponders(entry, delivery, what):
	if delivery == CABLE:
		if not entry.get("symbol_rates") or not entry.get("modulations") or set(entry["modulations"]) - set(MODULATIONS):
			raise ValueError(f"{what}: needs symbol_rates and modulations ({', '.join(MODULATIONS)})")
		return [CableTransponder(khz, rate * 1000, modulation=MODULATIONS[m]) for khz in _runs(entry.get("frequencies") or [], what, 3)
			for rate in entry["symbol_rates"] for m in entry["modulations"]]
	from ..official.common import terrestrial_values
	if ("channels" in entry) == ("frequencies" in entry) or entry.get("system") not in SYSTEMS:
		raise ValueError(f"{what}: needs channels or frequencies, and a system that is known")
	system = SYSTEMS[entry.get("system")]
	if "channels" in entry:
		values = [terrestrial_values(channel=n, system=system, country=entry.get("country")) for n in _runs(entry["channels"], what, 2)]
	else:
		values = [terrestrial_values(khz=n, system=system) for n in _runs(entry["frequencies"], what, 3)]
	if None in values:
		raise ValueError(f"{what}: a channel that is none")
	return [TerrestrialTransponder(**v) for v in values]


def check(data, delivery, what="scan-lists.json"):
	"""-> [(country or None, name of the list, [transponder])] of a file; ValueError when it is not in the format."""
	from .. import countries, networks
	from ..official import channelplan
	if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("lists"), list):
		raise ValueError(f"{what}: expected {{\"format\": {FORMAT}, \"lists\": [...]}}")
	out, seen = [], set()
	for n, entry in enumerate(data["lists"], 1):
		here = f"{what}: list {n}"
		if not isinstance(entry, dict) or ("country" in entry) == ("name" in entry) or not str(entry.get("note") or "").strip():
			raise ValueError(f"{here}: needs a country or a name, and a note")
		if set(entry) - {"country", "name", "note"} - FIELDS[delivery]:
			raise ValueError(f"{here}: unknown fields {', '.join(sorted(set(entry) - {'country', 'name', 'note'} - FIELDS[delivery]))}")
		country = entry.get("country")
		if country is not None and country not in countries.ALPHA3_OF:
			raise ValueError(f"{here}: {country!r} is no ISO 3166-1 alpha-2 code")
		if delivery == TERRESTRIAL and country in channelplan.PLANS:
			raise ValueError(f"{here}: {country} has a channel plan, its list is made from that")
		name = networks.scan_list_name(country) if country else entry["name"]
		providers = entry.get("also_for", {})
		if not isinstance(providers, dict) or not all(country and k.startswith(f"{country}-") and isinstance(v, str) and v.strip() for k, v in providers.items()):
			raise ValueError(f"{here}: also_for has providers of the country, {{key: name}}")
		if name in seen:
			raise ValueError(f"{here}: {name} twice")
		seen.add(name)
		lines = _transponders(entry, delivery, here)
		if len(lines) > MAX_LINES:
			raise ValueError(f"{here}: {len(lines)} lines, more than {MAX_LINES}")
		out.append((country, name, lines))
	return out


def providers_of(data):
	"""{key of a provider: (its name, the country)} of the providers that get the lines of their country (also_for), of a checked file."""
	return {key: (name, entry["country"]) for entry in data["lists"] for key, name in entry.get("also_for", {}).items()}


def planned(limits, today=None):
	"""-> [(country, name of the list, [transponder])]: every channel of the plan of a country, without a system (DVB-T or DVB-T2)."""
	from .. import networks
	from ..official import channelplan
	from ..official.common import terrestrial_values
	out = []
	for country, plan in sorted(channelplan.PLANS.items()):
		limit = limits.get(country)
		top = limit.limit_mhz * 1000 if limit is not None and limit.applies(today) else None
		channels = [n for b in sorted(plan.bands, key=lambda b: b.low) for n in range(b.first, b.last + 1)] + [n for n, _ in plan.extra]
		frequencies = sorted({plan.frequency(n) for n in channels})
		out.append((country, networks.scan_list_name(country),
			[TerrestrialTransponder(**terrestrial_values(khz=f, country=country)) for f in frequencies if top is None or f <= top]))
	return out


def without_others(observations):
	"""The observations without the scan lists that other sources give for a country with a channel plan (planned())."""
	from ..networks import SCAN_LIST_PART
	from ..official import channelplan
	keys = {f"{c}-{SCAN_LIST_PART}" for c in channelplan.PLANS}
	return [o for o in observations if o.network not in keys or o.source == NAME]


def around(observations, feeds=()):
	"""The observations without the calculated lines of a provider (also_for) on a channel that a source gives for it: the values of
	that source stand, and a calculated line gives no second one. feeds: [(path, header, lines)] of the official feeds that vote."""
	from ..networks import is_scan_list
	taken = {}
	for o in observations:
		if o.source != NAME:
			taken.setdefault(o.network, []).append(o.transponder.frequency)
	for _, _, lines in feeds:
		for line in lines:
			taken.setdefault(line.network, []).append(line.frequency)
	return [o for o in observations if o.source != NAME or is_scan_list(o.network)
		or not any(abs(o.transponder.frequency - khz) < CARRIER for khz in taken.get(o.network, ()))]


def _observations(path, source, delivery):
	from ..networks import is_scan_list, network_key
	with open(path, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
		data = json.load(f)
	lists = check(data, delivery, path)
	if delivery == TERRESTRIAL:
		from .. import bandlimits
		limits = bandlimits.read(os.path.join(os.path.dirname(path), "band-limits.json"))
		lists += planned(limits)
	out = []
	for country, name, lines in lists:
		key = network_key(country, name)
		out += [Observation(source=source, position=0, satellite=name, transponder=tp, index=len(out) + i, delivery=delivery,
			network=key, scan_list=is_scan_list(key)) for i, tp in enumerate(lines)]
	of_country = {country: lines for country, _, lines in lists if country}
	for key, (name, country) in providers_of(data).items():
		out += [Observation(source=source, position=0, satellite=name, transponder=tp, index=len(out) + i, delivery=delivery,
			network=key, scan_list=True) for i, tp in enumerate(of_country[country])]
	return out


def cable_observations(path, source):
	return _observations(path, source, CABLE)


def terrestrial_observations(path, source):
	return _observations(path, source, TERRESTRIAL)
