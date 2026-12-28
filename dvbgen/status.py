"""What a line of a feed is: the optional status, note and extra fields of the feed formats (dvbgen/feed.py for satellite,
dvbgen/official/network_feed.py for cable and terrestrial).

A feed holds everything its source gives, also test signals, other networks and lines that are off the air, so nothing
has to be read again when it is needed later. The status says what a line is; without one it is normal. The lists are made
from normal lines only: the readers return those unless asked for more, so a line with a status can not reach a list by
accident. An export that wants more (Format.statuses, dvbgen/formats/registry.py) asks for it.

- "status": one of STATUSES; "note": why, in our own words (never text of the source);
- "rolloff", "pilot", "beam": as the source gives them, used by no format yet;
- "first_seen", "last_seen": ISO dates;
- "extra": anything else a source knows about the line (a flat object: text, whole numbers, true/false or short lists of
  them), for example the network and version of the table it was in. The generator never reads it.

A feed written by a newer version (its schema_version is higher than the reader knows) may have fields and statuses this
reader does not know: such fields are ignored, and a line with such a status is not normal, so it stays out.
"""
import re

NORMAL = "normal"
STATUSES = {
	NORMAL: "in use",
	"test": "a test signal",
	"data": "data only, no television or radio for the public",
	"feed": "temporary use (news and sports links)",
	"analogue": "analogue television",
	"regional": "a local or regional multiplex of another broadcaster than the source describes",
	"inactive": "not on the air, stopped, or not licensed",
	"planned": "still to come: planned, but not assigned or not built yet",
	"implausible": "values that can not be right, or that differ from the signal on the air",
	"unsupported": "a system or modulation satellites.xml has no value for; the line has the nearest one, extra the real one",
	"unlisted": "the source shows it, but leaves it out of the list it publishes",
	"stream": "the channels of one stream of a multistream transponder; the source does not say which stream",
}
STREAM = "stream"  # satellite only: the transponder has a normal line too, this one confirms channels (dvbgen/services.py)
NEWER = ("planned",)  # the statuses the first version with a status did not have (network_feed.PLANNED_VERSION)
LISTS = (NORMAL,)  # what the lists are made from
TEXT = ("rolloff", "pilot", "beam")
DATES = ("first_seen", "last_seen")
FIELDS = ("status", "note") + TEXT + DATES + ("extra",)
NOTE_MAX = 200
TEXT_MAX = 100
EXTRA_KEYS = 16
EXTRA_LIST = 32
KEY = re.compile(r"[a-z][a-z0-9_]{0,31}")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def wanted(status, statuses=LISTS):
	"""Whether a line with this status (None: normal) is asked for; statuses None: every line."""
	return statuses is None or (status or NORMAL) in statuses


def _clean(value, limit):
	return isinstance(value, str) and 0 < len(value) <= limit and all(ch >= " " and ch != "\x7f" for ch in value)


def _plain(value):
	return isinstance(value, (bool, int)) or _clean(value, TEXT_MAX)


def problem(record, newer=False):
	"""What is wrong with the fields of this module in a line of a feed (a dict), or None. newer: the feed was written by a
	newer version, so a status this version does not know is no mistake."""
	status = record.get("status")
	if "status" in record and (not isinstance(status, str) or (status not in STATUSES and not (newer and KEY.fullmatch(status)))):
		return f"status {str(status)[:40]!r} is not one of {', '.join(STATUSES)}"
	if "note" in record and not _clean(record["note"], NOTE_MAX):
		return f"note must be text of 1 to {NOTE_MAX} characters"
	for key in TEXT:
		if key in record and not _clean(record[key], TEXT_MAX):
			return f"{key} must be text of 1 to {TEXT_MAX} characters"
	for key in DATES:
		if key in record and not (isinstance(record[key], str) and DATE.fullmatch(record[key])):
			return f"{key} must be an ISO date"
	extra = record.get("extra", {})
	if not isinstance(extra, dict) or len(extra) > EXTRA_KEYS:
		return f"extra must be an object of at most {EXTRA_KEYS} keys"
	for key, value in extra.items():
		items = value if isinstance(value, list) else [value]
		if not KEY.fullmatch(key) or len(items) > EXTRA_LIST or not all(_plain(x) for x in items):
			return f"extra: {str(key)[:40]!r} must be text, a whole number, true/false or a list of at most {EXTRA_LIST} of them"
	return None


def fields_of(record):
	"""(status or None, note or None, {the other fields}) of a checked line; normal is None, so a line that says so is the
	same as one that says nothing."""
	status = record.get("status")
	return (None if status == NORMAL else status, record.get("note"),
		{k: record[k] for k in FIELDS[2:] if k in record})


def write(record, status, note, more):
	"""Adds the fields that have a value to a line of a feed."""
	if status and status != NORMAL:
		record["status"] = status
	if note:
		record["note"] = note
	for key in FIELDS[2:]:
		if (more or {}).get(key):
			record[key] = more[key]
	return record
