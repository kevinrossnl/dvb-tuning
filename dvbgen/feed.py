"""Generic feed: the observations of one source as a JSON file.

A feed lets a source that cannot be fetched by everyone (a website that must not be loaded by every user) be processed
once, by the maintainers, and contributed as plain transponder data. The generator weighs it like any other source.

	{"format": "dvb-tuning-satellite-feed", "version": 1, "source": "lyngsat", "generated": "2026-12-12",
	 "weight_hint": 1.5,
	 "observations": [
	  {"position": 30, "satellite": "Eutelsat 3B", "frequency": 12583000, "polarization": "H", ...},
	  ...]}

Every observation is written on its own line, sorted (position, frequency, polarization, MIS, PLP, PID), so a new
version only changes the lines that changed and git stores just the differences. Values as in satellites.xml:
position in tenths of a degree (west negative, C band +1, Ka band +2), frequency in kHz, symbol rate in symbols/s;
polarization, fec, system and modulation as text ("H", "3/4", "DVB-S2", "8PSK"). Optional: is_id, pls_mode, pls_code,
t2mi_plp_id, t2mi_pid, updated (ISO date the source last changed the line), delivery ("satellite" when absent;
"cable" and "terrestrial" are refused here, their feeds have a format of their own: dvbgen/official/network_feed.py). No
URLs and no other text of the source.

Header (optional, same version; read by meta()): "source_fetched", the UTC time the
pages or lists of the source were read (ISO 8601; "generated" is the day the feed was written, which can be much
later), and "schema_version", the version of the agreement about these optional fields (SCHEMA_VERSION; a newer one is
still read, and named in the report). Both come right after "generated", on the first line. FEATURES lists what this
reader and writer know, so a writer can ask instead of trying.

Services (optional, same version: a reader that does not know them never gets them from older feeds, and older feeds
stay valid): per observation "tsid" and "onid" (0..65535) and "services", a list of
{"sid": int, "name": str, "provider": str, "type": int[, "lcn": int]} (sid 1..65535, type 0..255 as in the DVB
service descriptor, lcn optional). Services need tsid and onid. Names and providers are text of at most 255
characters; control characters are removed. The generator computes the namespace (dvbgen/namespace.py).

"source_changed" (optional, schema_version 3): the day the source itself gives as the last change of the transponder,
YYYY-MM-DD; it can be a change of a channel on it. Only for the reports: it is no "updated", so it has no weight in the vote.

A line with the status "stream" (schema_version 4) has the channels of one stream of a multistream transponder when the source
does not say which stream: with tsid, onid and services, without is_id. It only confirms channels (dvbgen/services.py).

Lines that are not normal (optional, schema_version 2): "status", "note" and the fields that no list uses yet, see
dvbgen/status.py. A feed holds everything its source gives; loads() and read() return only the normal lines unless
statuses asks for more.
"""
import json

from . import status
from .model import (DELIVERY_SYSTEMS, FEC, MODULATIONS, OPTIONAL, POL_LETTERS, POLARIZATIONS, SATELLITE, SUPPORTED_DELIVERY,
	SYSTEMS, Observation, Service, Transponder, normalize_pls)

FORMAT = "dvb-tuning-satellite-feed"
VERSION = 1
SCHEMA_VERSION = 4  # the agreement about the optional header keys and fields below; see the top of this file
STREAM_VERSION = 4  # the first version with status.STREAM: a reader of version 3 takes it from a newer version only
FEATURES = frozenset({"services", "tsid", "onid", "updated", "source_fetched", "schema_version", "status", "source_changed", "stream"})
STALE_DAYS = 14  # a source read longer ago is named in the report (the maintainers' upload is due)
NAMES = {"fec": {v: k for k, v in FEC.items()}, "system": {v: k for k, v in SYSTEMS.items()},
	"modulation": {v: k for k, v in MODULATIONS.items()}}
REQUIRED = ("position", "satellite", "frequency", "polarization", "symbol_rate")
ALLOWED = set(REQUIRED) | {"fec", "system", "modulation", "updated", "source_changed", "delivery", "tsid", "onid", "services"} | set(OPTIONAL) | set(status.FIELDS)
SERVICE_REQUIRED = ("sid", "name", "provider", "type")
SERVICE_ALLOWED = set(SERVICE_REQUIRED) | {"lcn"}
MAX_OBSERVATIONS = 200000
MAX_SERVICES = 2000  # per observation
TEXT_MAX = 255


class FeedError(ValueError):
	pass


def _key(o):
	t = o.transponder
	return (o.position, t.frequency, t.polarization, -1 if t.is_id is None else t.is_id,
		-1 if t.t2mi_plp_id is None else t.t2mi_plp_id, -1 if t.t2mi_pid is None else t.t2mi_pid, t.symbol_rate) + (
		(1, o.status, t.fec_inner, t.system, t.modulation, o.onid or 0, o.tsid or 0) if o.status else (0,))


def record(o):
	"""The line of an observation, as the feed has it."""
	t = o.transponder
	r = {"position": o.position, "satellite": o.satellite, "frequency": t.frequency,
		"polarization": POL_LETTERS[t.polarization], "symbol_rate": t.symbol_rate, "fec": NAMES["fec"].get(t.fec_inner, "auto"),
		"system": NAMES["system"].get(t.system, "DVB-S"), "modulation": NAMES["modulation"].get(t.modulation, "auto")}
	for name in OPTIONAL:
		if getattr(t, name) is not None:
			r[name] = getattr(t, name)
	if o.updated:
		r["updated"] = o.updated
	if o.source_changed:
		r["source_changed"] = o.source_changed
	if o.delivery != SATELLITE:
		r["delivery"] = o.delivery  # absent means satellite, so satellite feeds stay as they were
	if o.tsid is not None and o.onid is not None:
		r["tsid"], r["onid"] = o.tsid, o.onid
		if o.services:
			r["services"] = [_service_record(x) for x in sorted(o.services, key=lambda x: (x.sid, x.service_type))]
	return status.write(r, o.status, o.note, o.more)


def _service_record(x):
	r = {"sid": x.sid, "name": x.name, "provider": x.provider, "type": x.service_type}
	if x.lcn is not None:
		r["lcn"] = x.lcn
	return r


def dumps(observations, source, generated, weight_hint=None, source_fetched=None, schema_version=None):
	"""The feed as text: header keys first (on the first line), one observation per line from line 3 on, sorted. The
	services of an observation (tsid, onid, services) are written when it has them."""
	head = {"format": FORMAT, "version": VERSION, "source": source, "generated": generated}
	if source_fetched is not None:
		head["source_fetched"] = source_fetched
	if schema_version is not None:
		head["schema_version"] = schema_version
	if weight_hint is not None:
		head["weight_hint"] = weight_hint
	lines = [json.dumps(record(o), ensure_ascii=False, sort_keys=False) for o in sorted(observations, key=_key)]
	text = json.dumps(head, ensure_ascii=False)[:-1] + ',\n "observations": [\n'
	text += ",\n".join("  " + line for line in lines)
	return text + ("\n" if lines else "") + " ]}\n"


def write(path, observations, source, generated, weight_hint=None, source_fetched=None, schema_version=None):
	with open(path, "w", encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
		f.write(dumps(observations, source, generated, weight_hint, source_fetched, schema_version))


def _fetched_date(value):
	"""The date of a source_fetched value, or None when it is no ISO 8601 date (time)."""
	from datetime import datetime
	if not isinstance(value, str) or len(value) > 40:
		return None
	try:
		return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
	except ValueError:
		return None


def _is_day(value):
	return isinstance(value, str) and len(value) == 10 and _fetched_date(value) is not None


def _header(data):
	"""{source, generated, source_fetched, schema_version} of a parsed feed; FeedError for a wrong value."""
	version = data.get("schema_version")
	if version is not None and (not isinstance(version, int) or isinstance(version, bool) or version < 1):
		raise FeedError(f"schema_version {version!r} must be a whole number of 1 or more")
	fetched = data.get("source_fetched")
	if fetched is not None and _fetched_date(fetched) is None:
		raise FeedError(f"source_fetched {fetched!r} must be an ISO 8601 date and time (UTC)")
	return {"source": data.get("source"), "generated": data.get("generated"), "source_fetched": fetched,
		"schema_version": version}


def meta(text):
	"""The header of feed text: {"source", "generated", "source_fetched", "schema_version"} (None when absent)."""
	try:
		data = json.loads(text)
	except ValueError as e:
		raise FeedError(f"not valid JSON: {e}")
	if not isinstance(data, dict):
		raise FeedError("not a feed")
	return _header(data)


def age_note(header, today=None):
	"""A short note for the report: when the source was read and whether that is long ago (STALE_DAYS); a schema version
	newer than this reader knows is named too."""
	from datetime import date
	today = date.fromisoformat(today) if isinstance(today, str) else (today or date.today())
	when = _fetched_date(header.get("source_fetched"))
	if when is None:
		note = "date the source was read not given"
	else:
		days = (today - when).days
		note = f"source read {when.isoformat()} ({days} day{'' if days == 1 else 's'} ago"
		note += f", older than {STALE_DAYS} days: the maintainers' upload is due)" if days > STALE_DAYS else ")"
	version = header.get("schema_version")
	if version is not None and version > SCHEMA_VERSION:
		note += f"; schema_version {version} is newer than this generator knows ({SCHEMA_VERSION})"
	return note


def _int(r, key, n, low=None, high=None):
	v = r[key]
	if not isinstance(v, int) or isinstance(v, bool) or (low is not None and v < low) or (high is not None and v > high):
		raise FeedError(f"observation {n}: {key} {v!r} is not a valid whole number")
	return v


def _choice(r, key, table, n, default):
	v = r.get(key, default)
	if not isinstance(v, str) or v not in table:  # a list or object is refused, not looked up (unhashable)
		raise FeedError(f"observation {n}: {key} {v!r} is not one of {', '.join(table)}")
	return table[v]


def _text(v, what, n):
	if not isinstance(v, str) or len(v) > TEXT_MAX:
		raise FeedError(f"observation {n}: {what} must be text of at most {TEXT_MAX} characters")
	return "".join(ch for ch in v if ch >= " " and ch != "\x7f").strip()


def _services(r, n):
	"""The services of observation n -> list of Service."""
	items = r["services"]
	if not isinstance(items, list) or len(items) > MAX_SERVICES:
		raise FeedError(f"observation {n}: services must be a list of at most {MAX_SERVICES}")
	if "tsid" not in r or "onid" not in r:
		raise FeedError(f"observation {n}: services need tsid and onid")
	out, seen = [], set()
	for m, x in enumerate(items, 1):
		where = f"service {m}"
		if not isinstance(x, dict):
			raise FeedError(f"observation {n}: {where} is not an object")
		missing = [k for k in SERVICE_REQUIRED if k not in x]
		if missing:
			raise FeedError(f"observation {n}: {where}: missing {', '.join(missing)}")
		extra = set(x) - SERVICE_ALLOWED
		if extra:
			raise FeedError(f"observation {n}: {where}: unknown {', '.join(sorted(extra))}")
		sid = _int(x, "sid", n, 1, 0xFFFF)
		stype = _int(x, "type", n, 0, 0xFF)
		if (sid, stype) in seen:
			raise FeedError(f"observation {n}: service {sid} listed twice")
		seen.add((sid, stype))
		lcn = _int(x, "lcn", n, 0, 0xFFFF) if "lcn" in x and x["lcn"] is not None else None
		out.append(Service(sid=sid, name=_text(x["name"], f"{where} name", n), provider=_text(x["provider"], f"{where} provider", n),
			service_type=stype, lcn=lcn))
	return out


def _stream_problem(r, version):
	"""What is wrong with a line with the status "stream", or None."""
	if version < STREAM_VERSION:
		return f"status {status.STREAM!r} needs schema_version {STREAM_VERSION}"
	if not r.get("services"):
		return f"status {status.STREAM!r} needs services"
	if "is_id" in r or "t2mi_plp_id" in r:
		return f"status {status.STREAM!r} is for a line that does not name its stream"
	return None


def loads(text, name=None, statuses=status.LISTS):
	"""Observations from feed text; name overrides the source name. Raises FeedError on anything unexpected, also in the
	lines that are not returned. statuses: which lines (dvbgen/status.py): the normal ones, None for every line."""
	try:
		data = json.loads(text)
	except ValueError as e:
		raise FeedError(f"not valid JSON: {e}")
	if not isinstance(data, dict) or data.get("format") != FORMAT:
		raise FeedError(f'not a feed (format must be "{FORMAT}")')
	if data.get("version") != VERSION:
		raise FeedError(f"unsupported feed version {data.get('version')!r} (this generator reads version {VERSION})")
	items = data.get("observations")
	if not isinstance(items, list):
		raise FeedError("observations must be a list")
	if len(items) > MAX_OBSERVATIONS:
		raise FeedError(f"{len(items)} observations, more than {MAX_OBSERVATIONS}")
	version = _header(data)["schema_version"] or 1
	newer = version > SCHEMA_VERSION  # unknown fields of a newer version are ignored
	source = name or data.get("source")
	if not isinstance(source, str) or not source:
		raise FeedError("the feed has no source name")
	out = []
	for n, r in enumerate(items, 1):
		if not isinstance(r, dict):
			raise FeedError(f"observation {n} is not an object")
		missing = [k for k in REQUIRED if k not in r]
		if missing:
			raise FeedError(f"observation {n}: missing {', '.join(missing)}")
		extra = set(r) - ALLOWED
		if extra and not newer:
			raise FeedError(f"observation {n}: unknown {', '.join(sorted(extra))}")
		wrong = status.problem(r, newer) or (_stream_problem(r, version) if r.get("status") == status.STREAM else None)
		if wrong:
			raise FeedError(f"observation {n}: {wrong}")
		if not isinstance(r["satellite"], str) or len(r["satellite"]) > 100:
			raise FeedError(f"observation {n}: satellite must be a name")
		if "updated" in r and not isinstance(r["updated"], str):
			raise FeedError(f"observation {n}: updated must be an ISO date")
		if "source_changed" in r and not _is_day(r["source_changed"]):
			raise FeedError(f"observation {n}: source_changed must be a day (YYYY-MM-DD)")
		delivery = r.get("delivery", SATELLITE)
		if delivery not in DELIVERY_SYSTEMS:
			raise FeedError(f"observation {n}: unknown delivery {delivery!r} (one of {', '.join(DELIVERY_SYSTEMS)})")
		if delivery not in SUPPORTED_DELIVERY:
			raise FeedError(f"observation {n}: delivery {delivery!r} is not supported yet by this generator")
		tp = Transponder(frequency=_int(r, "frequency", n, 1, 100000000), polarization=_choice(r, "polarization", POLARIZATIONS, n, None),
			symbol_rate=_int(r, "symbol_rate", n, 1, 1000000000), fec_inner=_choice(r, "fec", FEC, n, "auto"),
			system=_choice(r, "system", SYSTEMS, n, "DVB-S"), modulation=_choice(r, "modulation", MODULATIONS, n, "auto"))
		for key in OPTIONAL:
			if key in r:
				setattr(tp, key, _int(r, key, n, 0))
		normalize_pls(tp)
		o = Observation(source=source, position=_int(r, "position", n, -1802, 1802), satellite=r["satellite"],
			transponder=tp, updated=r.get("updated"), source_changed=r.get("source_changed"), index=len(out), delivery=delivery)
		if "tsid" in r or "onid" in r:
			if "tsid" not in r or "onid" not in r:
				raise FeedError(f"observation {n}: tsid and onid go together")
			o.tsid, o.onid = _int(r, "tsid", n, 0, 0xFFFF), _int(r, "onid", n, 0, 0xFFFF)
		if "services" in r:
			o.services = _services(r, n)
		o.status, o.note, o.more = status.fields_of(r)
		if status.wanted(o.status, statuses):
			out.append(o)
	if not any(("pls_mode" in r or "pls_code" in r) and status.wanted(r.get("status"), statuses) for r in items):
		# a feed that gives the PLS on no line does not know it: its "no PLS" is no vote about the PLS (decide)
		for o in out:
			o.pls_known = False
	return out


def read(path, name=None, statuses=status.LISTS):
	with open(path, encoding="utf-8") as f:
		return loads(f.read(), name, statuses)
