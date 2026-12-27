"""What the provider broadcasts about a transponder, read by receivers during their scan: "si" in the description of a
receiver scan (inputs/receivers/<account>/<receiver>.json). One row per transponder, only the row of the NIT with which a
transponder describes itself, with the numbers of enigma2 (clients/enigma2/plugin/ChannelListsUpdate/si.py):

	satellite    {"type": "s", "tsid", "onid", "nid", "pos", "freq" (kHz), "pol", "sr", "fec", "sys", "mod" [, "isid", "pls"]}
	cable        {"type": "c", "tsid", "onid", "nid", "freq" (kHz), "sr", "fec", "mod"}
	terrestrial  {"type": "t", "tsid", "onid", "nid", "sys" [, "freq" (Hz), "bw", "con", "hp", "lp", "gi", "tm", "hi", "plp", "t2id"]}

It is no measurement: the lock is the measurement. So it is a source of its own that only confirms (observations()), and the
same text from more receivers is one text. The text of a trusted account goes before any other; a text only accounts that are
not trusted sent needs a source outside the receivers. "si" is optional; a scan without it is read as before.
"""
from collections import defaultdict

from .model import Observation, Transponder, normalize_pls

NAME = "receiver-si"
MAX_ROWS = 5000
IDS = {"tsid": (0, 65535), "onid": (0, 65535), "nid": (0, 65535)}
# type -> (required, optional) keys with their ranges, "type" and IDS apart
KEYS = {
	"s": ({"pos": (-1800, 1802), "freq": (2500000, 31000000), "pol": (0, 3), "sr": (100000, 100000000), "fec": (0, 9), "sys": (0, 1),
		"mod": (0, 3)}, {"isid": (0, 255), "pls": (0, 262143)}),
	"c": ({"freq": (47000, 1218000), "sr": (900000, 7200000), "fec": (0, 9), "mod": (0, 5)}, {}),
	"t": ({"sys": (0, 1)}, {"freq": (47000000, 1000000000), "bw": (0, 6), "con": (0, 3), "hp": (0, 5), "lp": (0, 5), "gi": (0, 7),
		"tm": (0, 6), "hi": (0, 3), "plp": (0, 255), "t2id": (0, 65535)}),
}
DELIVERY = {"c": "cable", "t": "terrestrial"}  # only with the opt-in for it
# How far the text may lie from the line of the scan (kHz; terrestrial Hz): half the symbol rate, at least 3 MHz, as the
# plugin takes a row, and 1 MHz because the upload keeps the repository's line for the same transponder.
SLACK = 1000


def valid(row):
	"""Whether row is a dict of one of the three types with known keys and whole numbers in their ranges."""
	if not isinstance(row, dict) or not isinstance(row.get("type"), str) or row["type"] not in KEYS:
		return False
	required, optional = KEYS[row["type"]]
	ranges = {**IDS, **required, **optional}
	given = set(row) - {"type"}
	return set(IDS) | set(required) <= given <= set(ranges) and all(isinstance(row[k], int) and not isinstance(row[k], bool)
		and ranges[k][0] <= row[k] <= ranges[k][1] for k in given)


def key(row):
	"""What a transponder has only once in a scan."""
	return (row["type"], row.get("pos"), row.get("pol"), row.get("freq"), row["tsid"], row["onid"], row.get("isid"), row.get("plp"))


def _reach(row):
	"""How far (kHz) from a satellite text another frequency can still mean the same transponder: see SLACK."""
	return max(3000, row["sr"] // 2000) + SLACK


def _on(row, line):
	"""Whether the text lies on this line of the scan: ("s", position, polarization, kHz), ("c", kHz) or ("t", Hz)."""
	if row["type"] != line[0]:
		return False
	if row["type"] == "s":
		return line[1:3] == (row["pos"], row["pol"]) and abs(line[3] - row["freq"]) <= _reach(row)
	return "freq" not in row or abs(line[1] - row["freq"]) <= (1000 if row["type"] == "c" else 1000000)


def problems(rows, lines, opted):
	"""What is wrong with "si" (a list of texts). lines: the transponders of the scan (see _on); opted: the delivery
	systems the description opts in to."""
	if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_ROWS:
		return [f'"si" must be a list of 1 to {MAX_ROWS} rows']
	seen = set()
	for n, row in enumerate(rows, 1):
		if not valid(row):
			return [f'entry {n} of "si" is not a row of a transponder (type s, c or t with its known keys, whole numbers in their ranges)']
		if row["type"] in DELIVERY and DELIVERY[row["type"]] not in opted:
			return [f'entry {n} of "si": {DELIVERY[row["type"]]} is only allowed with "opt_in": ["{DELIVERY[row["type"]]}"]']
		if key(row) in seen:
			return [f'entry {n} of "si" is there twice']
		seen.add(key(row))
		if not any(_on(row, line) for line in lines):
			return [f'entry {n} of "si" is of no transponder in the .lamedb5']
	return []


def read(meta):
	"""The valid rows of a description; [] without "si"."""
	rows = meta.get("si") if isinstance(meta, dict) else None
	return [r for r in rows[:MAX_ROWS] if valid(r)] if isinstance(rows, list) else []


def transponder(row):
	"""A satellite row as a transponder of satellites.xml."""
	values = dict(frequency=row["freq"], polarization=row["pol"], symbol_rate=row["sr"], fec_inner=row["fec"], system=row["sys"],
		modulation=row["mod"])
	if "isid" in row:
		values.update(is_id=row["isid"], pls_mode=1, pls_code=row.get("pls", 0))
	return normalize_pls(Transponder(**values))


def observations(scans, trusted=frozenset(), min_accounts=2, source=NAME):
	"""One observation per transponder from the texts of all receivers. scans: [(account, date or "", rows)]. The same
	text from more receivers is one; when they differ, a text a trusted account sent goes before any other, then the
	text most accounts saw wins (of a trusted text only the trusted accounts count), then the newest. Texts are of one
	transponder when they have the same position, polarization and stream and lie as close together as a text and its line
	may (_reach()); two transponders with the same tsid and onid further apart are two. A text counts when a trusted
	account or at least min_accounts accounts sent it: one unknown account can not back up a line with a text it
	made up. Nor can more of them together: a text no trusted account sent needs a source outside the receivers
	(Observation.needs_outside)."""
	groups = defaultdict(lambda: defaultdict(dict))  # position, polarization, stream -> text -> {account: newest date}
	for account, date, rows in scans:
		for row in rows:
			if row["type"] != "s":
				continue
			accounts = groups[(row["pos"], row["pol"], row.get("isid"))][tuple(sorted(row.items()))]
			accounts[account] = max(accounts.get(account, ""), date or "")
	chosen = []
	for texts in groups.values():
		ranked = []
		for text, who in texts.items():
			known = set(who) & set(trusted)
			if known or len(who) >= min_accounts:
				counted = known or set(who)
				ranked.append((bool(known), len(counted), max(who[a] for a in counted), text))
		taken = []
		for known, _, _, text in sorted(ranked, reverse=True):
			row = dict(text)
			if any(abs(row["freq"] - t["freq"]) <= _reach(t) for t in taken):
				continue
			taken.append(row)
			chosen.append((row, not known))
	chosen.sort(key=lambda c: tuple(c[0].get(k, -1) for k in ("pos", "pol", "tsid", "onid", "isid", "freq")))
	return [Observation(source=source, position=row["pos"], satellite="", transponder=transponder(row), tsid=row["tsid"],
		onid=row["onid"], needs_outside=needs_outside) for row, needs_outside in chosen]
