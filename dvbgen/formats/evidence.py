"""How well a satellite transponder is known, for a format that has room for only a few of them (Format.evidence of
dvbgen/formats/registry.py). A format gets these counts, never the names of the sources: the licence filter stays with the register,
and what a restricted list says does not count here either.
"""
import json
import os
from dataclasses import dataclass

from ..model import POL_LETTERS
from .licence import RESTRICTED

CHANNELS = frozenset({1, 2, 10, 17, 22, 25, 31, 32})  # service types of television and radio (EN 300 468, table 89)


@dataclass(frozen=True)
class Evidence:
	scanned: bool = False  # a receiver found it
	sources: int = 0  # how many sources have it; the receivers of one account are one
	channels: bool = False  # it has television or radio channels


NONE = Evidence()


def _with_channels(folder):
	"""{(position, MHz, polarization letter)} of the transponders with channels in services/satellites/*/services.json."""
	out = set()
	for group in sorted(os.listdir(folder)) if folder and os.path.isdir(folder) else ():
		path = os.path.join(folder, group, "services.json")
		if not os.path.isfile(path):
			continue
		with open(path, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
			transponders = json.load(f).get("transponders", ())
		out |= {(t["position"], round(t["frequency"] / 1000), t["polarization"]) for t in transponders
			if any(s.get("type") in CHANNELS for s in t.get("services", ()))}
	return out


def key(satellite, tp):
	return satellite.position, tp.frequency, tp.symbol_rate, POL_LETTERS[tp.polarization]


def gather(satellites, provenance=None, services=None):
	"""{key(): Evidence}. provenance: the entries of satellites-provenance.json; services: the folder services/ of the run."""
	sources = {}
	for p in provenance or ():
		letter = (p.get("transponder") or "").split()[1:2]  # "10729 V", "11013 V MIS 3"
		sources.setdefault((p.get("position"), p.get("frequency"), p.get("symbol_rate"), *letter), set()).update(set(p.get("sources") or ()) - RESTRICTED)
	channels = _with_channels(services and os.path.join(services, "satellites"))
	out = {}
	for sat in satellites:
		for tp in sat.transponders:
			names = sources.get(key(sat, tp), ())
			out[key(sat, tp)] = Evidence(any("/" in n for n in names), len({n.split("/")[0] for n in names}),
				(sat.position, round(tp.frequency / 1000), POL_LETTERS[tp.polarization]) in channels)
	return out
