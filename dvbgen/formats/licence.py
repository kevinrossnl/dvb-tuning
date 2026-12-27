"""The licence filter of the formats made from the lists (dvbgen/formats/registry.py).

A satellite transponder whose sources are all channel lists with a licence that does not allow free reuse (RESTRICTED:
HansSettings, CC BY-NC 4.0) is left out of every format, so the exports stay free to use under GPL-2.0-or-later; its
sources are known from satellites-provenance.json. The register applies this filter before it calls the writer of a
format: a writer never sees the provenance and can not forget the filter.
"""
from dataclasses import replace

RESTRICTED = frozenset({"settings-openpli-community"})


def _key(position, label, frequency, symbol_rate):
	return position, label, frequency, symbol_rate


def restricted_only(provenance):
	"""{(position, label, frequency, symbol rate)} of the satellite transponders whose sources are all in RESTRICTED. The
	label alone (the frequency in MHz) can be that of two transponders."""
	return {_key(p.get("position"), p.get("transponder"), p.get("frequency"), p.get("symbol_rate")) for p in provenance or []
		if p.get("sources") and set(p["sources"]) <= RESTRICTED}


def without_restricted(satellites, provenance):
	"""-> (the satellites without the transponders of restricted_only(), number left out). The satellites themselves
	are not changed; a satellite that loses all its transponders stays, empty (every writer skips those)."""
	skip = restricted_only(provenance)
	if not skip:
		return satellites, 0
	kept, left_out = [], 0
	for sat in satellites:
		tps = [tp for tp in sat.transponders if _key(sat.position, tp.label(), tp.frequency, tp.symbol_rate) not in skip
			and _key(sat.position, tp.label(), None, None) not in skip]  # a provenance of before without the values
		left_out += len(sat.transponders) - len(tps)
		kept.append(replace(sat, transponders=tps) if len(tps) != len(sat.transponders) else sat)
	return kept, left_out
