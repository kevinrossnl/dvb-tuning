"""Networks that went into another one (docs/how-it-works/cables-terrestrial-regions.md "Joined providers"): the provider was
taken over and its network has the channels of the new one, while the open lists still have the old list.

curated/cables/joined-networks.json, kept by the maintainers:

	{"about": "...", "format": 1, "networks": [{"key": "<old network key>", "into": "<network key>", "reason": "...",
	 "evidence": "https://..."}, ...]}

An entry counts only in a run in which an official feed votes and gives the new network (active()). Then the lines of
the old key, whatever source gives them, are in no list and vote on nothing (apply()); a list of the run before leaves
through the retention. Without that feed the old lists stay as they are, so a box never loses its list. The table of old names
(dvbgen/region_map.py) sends the old names to the new network under the same condition.
"""
import json
import os

from .names import KEY

FORMAT = 1
FIELDS = {"key", "into", "reason", "evidence"}


def check(data, what="curated/cables/joined-networks.json"):
	"""-> {old key: new key}, checked: every key once, and no network that itself went into another one as the new one."""
	if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("networks"), list):
		raise ValueError(f"{what}: expected {{\"format\": {FORMAT}, \"networks\": [...]}}")
	out = {}
	for e in data["networks"]:
		if not isinstance(e, dict) or set(e) != FIELDS or not all(isinstance(v, str) and v.strip() for v in e.values()):
			raise ValueError(f"{what}: {e!r}: needs {', '.join(sorted(FIELDS))}")
		if not KEY.match(e["key"]) or not KEY.match(e["into"]):
			raise ValueError(f"{what}: {e['key']!r}, {e['into']!r}: no network key (<ISO country>-<letters and digits>)")
		if e["key"] in out:
			raise ValueError(f"{what}: the key {e['key']} twice")
		out[e["key"]] = e["into"]
	chained = sorted(set(out) & set(out.values()))
	if chained:
		raise ValueError(f"{what}: {', '.join(chained)} went into another network itself")
	return out


def read(path):
	"""check() of a file; {} without one."""
	if not path or not os.path.exists(path):
		return {}
	with open(path, encoding="utf-8") as f:
		return check(json.load(f), path)


def active(joined, result, previews):
	"""The entries of joined (read()) that count in this run: their new network is in result (networks.NetworkResult) and an official
	feed that votes gives it (previews: those of vote.plan(), empty when no feed votes)."""
	given = {line.network for p in previews if p["may_vote"] for line in p["lines"]} & {n.key for n in result.networks}
	return {old: new for old, new in joined.items() if new in given}


def apply(result, joined):
	"""Takes the networks of joined (active()) out of the result of the vote, in place."""
	from .networks import leave_out
	from .removals import CORRECTED
	names = {n.key: n.name for n in result.networks}
	gone = [c for c in result.clusters if c.included and c.position in joined]
	for c in gone:
		c.included, c.reason = False, f"{CORRECTED}this network is part of {names[joined[c.position]]} now"
	leave_out(result, gone)
