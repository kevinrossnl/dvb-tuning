"""Services (channels) next to the transponders: one services.json per group, the source of the derived lamedb5
(dvbgen/formats/lamedb5.py), channels.dvbv5 (dvbgen/formats/dvbv5.py) and channels.conf for VDR (dvbgen/formats/vdr.py). Format: docs/data/services.md, schema schemas/services.schema.json.

A group is a satellite position (satellite, "19.2E", folder "19.2e"), a provider (cable, "<ISO country>-<provider>") or a
region (terrestrial, "<ISO country>-<region>"): the network of DELIVERY_RULES in dvbgen/combine.py.

The services ride on the transponder observations (model.Observation.tsid/onid/services): a feed line with services, or
a t: line of a receiver's lamedb5 with its s: lines. combine() has already decided which observations are the same
transponder (clusters); per included cluster this module
  1. votes the TSID and ONID (weighted like every field: receivers vote as one group, dvbgen/combine.py);
  2. computes the namespace exactly as enigma2 does (dvbgen/namespace.py), per group in output order with OpenATV's
     collision rule, so two transponders with the same TSID/ONID stay apart (the one the receivers stored with the
     short namespace keeps it);
  3. per service ID: includes the service with the inclusion rule of the transponders (enough sources or weight, or
     receivers of enough accounts) and votes name, provider, type and LCN;
  4. against the previous services.json: first_seen is kept, last_seen is the day the service was last confirmed, and
     a service that is missing stays until it has been missing on REMOVE_AFTER_DAYS different days in a row (like
     dvbgen/retention.py for transponders).
Multistream: a source that does not name the stream of a channel can confirm a channel of a stream that another source names,
when the IDs fit exactly one stream (confirmed_streams).
The key of a service is (namespace, TSID, ONID, SID) within its group.
"""
import json
import os
import re
import sys
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import date

from . import deliveries
from . import namespace as ns
from .checks import degrees
from .combine import SatelliteRules, _inclusion, _vote, account, measured, silent
from .gate import real_tenths
from .model import CABLE, FEC, FOLDERS, MODULATIONS, OPTIONAL, POL_LETTERS, SATELLITE, SYSTEMS, TERRESTRIAL

FORMAT = "dvb-tuning-services"
VERSION = 1
DEFAULT_REMOVE_AFTER_DAYS = 3
NAME_MAX = 100  # characters; keeps every lamedb5 line far below enigma2's 1023 bytes
NAMES = {"fec": {v: k for k, v in FEC.items()}, "system": {v: k for k, v in SYSTEMS.items()},
	"modulation": {v: k for k, v in MODULATIONS.items()}}
STREAM_LISTS = ("lyngsat",)  # the sources whose stream numbers count in confirmed_streams()
FILES = ("services.json", "lamedb5", "channels.dvbv5", "channels.conf")


def clean(text, provider=False):
	"""A name or provider as enigma2 can store and read it back: no control characters, no '"' (it ends the name in
	lamedb5: replaced by "'"), in a provider no ',' (it ends the field: replaced by ';'), at most NAME_MAX characters,
	white space trimmed."""
	text = "".join(ch if unicodedata.category(ch)[0] != "C" else " " for ch in str(text or ""))
	text = text.replace('"', "'")
	if provider:
		text = text.replace(",", ";")
	return re.sub(r"\s+", " ", text).strip()[:NAME_MAX].strip()


def group_name(delivery, observation, transponder=None):
	"""Folder name of the group of an observation: "19.2E" (real position, band step undone), else its network."""
	if delivery == SATELLITE:
		tp = transponder or observation.transponder
		return degrees(real_tenths(observation.position, tp.frequency))
	return observation.network or "unknown"


def transponder_record(delivery, position, tp):
	"""The transponder of a services.json entry (without namespace/IDs and services)."""
	if delivery == SATELLITE:
		r = {"position": position, "frequency": tp.frequency, "polarization": POL_LETTERS[tp.polarization],
			"symbol_rate": tp.symbol_rate, "fec": NAMES["fec"].get(tp.fec_inner, "auto"),
			"system": NAMES["system"].get(tp.system, "DVB-S"), "modulation": NAMES["modulation"].get(tp.modulation, "auto")}
		for name in OPTIONAL:
			if getattr(tp, name) is not None:
				r[name] = getattr(tp, name)
		return r
	from dataclasses import asdict
	return asdict(tp)  # cable / terrestrial: the enigma2 values of model.CableTransponder / TerrestrialTransponder


def _ids_vote(obs, config, present=()):
	"""The (TSID, ONID) of obs. present: the observations that only show that the transponder is there (Observation.presence):
	they help one of the IDs of obs; other IDs would leave the transponder without channels."""
	with_ids = [o for o in obs if o.tsid is not None and o.onid is not None]
	if not with_ids:
		return None
	given = {(o.tsid, o.onid) for o in with_ids}
	with_ids += [o for o in present if (o.tsid, o.onid) in given]
	votes = _vote("ids", with_ids, config, get=lambda o: (o.tsid, o.onid))
	return votes[0].value


def _confirmations(obs, config):
	out = {}
	receivers, accounts = 0, set()
	for o in obs:
		if config.groups.get(o.source):
			receivers += 1
			accounts.add(account(o.source, config))
		else:
			out[o.source] = out.get(o.source, 0) + 1
	if receivers:
		out["receivers"] = receivers
		out["receiver_accounts"] = len(accounts)
	return dict(sorted(out.items()))


@dataclass
class Entry:
	delivery: str
	group: str
	position: int
	transponder: object
	tsid: int
	onid: int
	observations: list
	stored: list = field(default_factory=list)  # namespaces the receivers stored
	namespace: int = None
	services: list = field(default_factory=list)  # service dicts


def _service(sid, obs, config):
	"""-> service dict or None when its sources are not enough."""
	# Config.enough_alone is about transponders: a channel needs its weight, also from such a source
	included, _ = _inclusion(obs, replace(config, enough_alone=set()))
	if not included:
		return None
	pick = lambda name, get: _vote(name, obs, config, get=get)[0].value
	name = clean(pick("name", lambda o: o._service.name))
	provider = clean(pick("provider", lambda o: o._service.provider), provider=True)
	stype = pick("service_type", lambda o: o._service.service_type)
	with_lcn = [o for o in obs if o._service.lcn is not None]
	out = {"sid": sid, "name": name, "provider": provider, "type": stype}
	if with_lcn:
		out["lcn"] = _vote("lcn", with_lcn, config, get=lambda o: o._service.lcn)[0].value
	out["confirmations"] = _confirmations(obs, config)
	return out


class _Seen:
	"""An observation with one of its services (for the vote)."""
	__slots__ = ("source", "updated", "_service")

	def __init__(self, o, service):
		self.source, self.updated, self._service = o.source, o.updated, service


def confirmed_streams(result, config, lines):
	"""lines: observations with the status "stream" (dvbgen/status.py), the channels of a multistream transponder whose source
	does not name the stream. Such a line belongs to the one line of STREAM_LISTS on the same carrier with the same TSID and
	ONID; with two of them, or with T2MI, it says nothing. Only the channels that line has are kept: this confirms, it never
	adds. -> {id(cluster): [observation]}, at most one per source."""
	named = defaultdict(list)
	for c in result.clusters if lines else ():
		for o in c.observations:
			if o.source in STREAM_LISTS and o.tsid is not None:
				named[(c.position, o.tsid, o.onid)].append((c, o))
	out = defaultdict(dict)
	for line in lines:
		tp = line.transponder
		position = result.moved.get((line.source, line.position), line.position)
		fits = [(c, o) for c, o in named[(position, line.tsid, line.onid)] if o.transponder.polarization == tp.polarization
			and SatelliteRules.distance(o.transponder, tp, config) is not None]
		if len(fits) != 1:
			continue
		c, o = fits[0]
		if o.source == line.source or o.transponder.is_id is None or o.transponder.t2mi_plp_id is not None:
			continue
		sids = {s.sid for s in o.services}
		kept = out[id(c)].setdefault(line.source, line.copy(services=[]))
		have = {s.sid for s in kept.services}
		kept.services += [s for s in line.services if s.sid in sids - have]
	return {key: list(sources.values()) for key, sources in out.items()}


def entries(result, config, streams=()):
	"""The transponders with services of a combine() result. streams: see confirmed_streams(). -> list of Entry, in output
	order per group."""
	out = []
	confirming = confirmed_streams(result, config, streams)
	for c in result.clusters:
		if not c.included or c.transponder is None:
			continue
		# One account that is not trusted has no say here either: no IDs, LCN, stored namespace or confirmation.
		# Nor does a line that only shows that the transponder is there, apart from its IDs.
		quiet = silent(measured(c.observations), config)
		obs = [o for o in measured(c.observations) if o.source not in quiet]
		if not any(o.tsid is not None or o.services for o in obs):
			continue
		quiet = silent(c.observations, config)
		ids = _ids_vote(obs, config, [o for o in c.observations if o.presence and o.source not in quiet])
		if ids is None:
			continue
		tsid, onid = ids
		delivery = obs[0].delivery
		same = [o for o in obs if (o.tsid, o.onid) == ids]
		e = Entry(delivery, group_name(delivery, obs[0], c.transponder), c.position, c.transponder, tsid, onid, same,
			stored=[o.namespace for o in same if o.namespace is not None and config.groups.get(o.source)])
		by_sid = defaultdict(list)
		for o in same + [o for o in confirming.get(id(c), ()) if (o.tsid, o.onid) == ids]:
			for s in o.services:
				by_sid[s.sid].append(_Seen(o, s))
		for sid in sorted(by_sid):
			s = _service(sid, by_sid[sid], config)
			if s:
				e.services.append(s)
		if e.services:
			out.append(e)
	_namespaces(out)
	return out


def _order(e):
	tp = e.transponder
	if e.delivery == SATELLITE:
		return (e.position, tp.frequency, tp.polarization, -1 if tp.is_id is None else tp.is_id,
			-1 if tp.t2mi_plp_id is None else tp.t2mi_plp_id)
	return (getattr(tp, "frequency", None) or getattr(tp, "centre_frequency", 0), 0, 0, 0, 0)


def _namespaces(items):
	"""Set Entry.namespace. Satellite: per group, the transponders that the receivers stored with the short namespace
	first, then those without a stream, then in output order (position, frequency, polarization), through namespace.assign
	(OpenATV's collision rule). A transponder enigma2 would take for the same channel as an earlier one ("same") is
	dropped, and a stream whose namespace and IDs an earlier transponder has already."""
	by_group = defaultdict(list)
	for e in items:
		by_group[(e.delivery, e.group)].append(e)
	drop = set()
	for (delivery, _), group in by_group.items():
		if delivery == CABLE:
			for e in group:
				e.namespace = ns.cable(e.transponder.frequency, e.onid, e.tsid)
			continue
		if delivery == TERRESTRIAL:
			for e in group:
				e.namespace = ns.terrestrial(e.transponder.centre_frequency, e.onid, e.tsid)
			continue
		if delivery != SATELLITE:
			raise deliveries.unknown(delivery)

		def short_stored(e):
			short = ns.satellite(e.position, e.transponder.frequency, e.transponder.polarization, e.onid, e.tsid)
			return sum(1 for s in e.stored if s == short)
		group.sort(key=lambda e: (-short_stored(e), e.transponder.is_id is not None, _order(e)))
		assigned = ns.assign([(e.position, e.transponder, e.onid, e.tsid) for e in group])
		taken = set()
		for e, (value, state) in zip(group, assigned):
			e.namespace = value
			key = (value, e.tsid, e.onid)
			if state == "same" or (key in taken and e.transponder.is_id is not None):
				drop.add(id(e))
			taken.add(key)
	items[:] = [e for e in items if id(e) not in drop]
	items.sort(key=lambda e: (e.delivery, e.group, _order(e)))


def _key(tp, s):
	return (tp["namespace"], tp["tsid"], tp["onid"], s["sid"])


def build(result, config, previous=None, today=None, remove_after_days=DEFAULT_REMOVE_AFTER_DAYS, deliveries=None, streams=()):
	"""-> {(delivery, group): services.json dict}. previous: {(delivery, group): services.json dict} of the previous run.
	deliveries: the delivery systems this run decides (satellite in the command combine, cable or terrestrial in the
	command networks); the previous groups of other delivery systems are left alone (None: all). streams: see
	confirmed_streams()."""
	today = (today or date.today()).isoformat()
	previous = {k: v for k, v in (previous or {}).items() if deliveries is None or k[0] in deliveries}
	current = defaultdict(list)
	for e in entries(result, config, streams):
		tp = {"namespace": ns.text(e.namespace), "tsid": e.tsid, "onid": e.onid}
		tp.update(transponder_record(e.delivery, e.position, e.transponder))
		tp["services"] = e.services
		current[(e.delivery, e.group)].append(tp)
	out = {}
	for key in sorted(set(current) | set(previous)):
		delivery, group = key
		data = merge(current.get(key, []), previous.get(key), today, remove_after_days)
		data = {"format": FORMAT, "version": VERSION, "delivery": delivery, "group": group, "generated": today,
			"summary": data["summary"], "transponders": data["transponders"]}
		if data["transponders"]:
			out[key] = data
	return out


def _transponder_key(tp):
	return (tp["namespace"], tp["tsid"], tp["onid"])


def merge(new_transponders, previous, today, days):
	"""first_seen/last_seen and the missing days from the previous services.json; services missing on `days`
	different days in a row leave. -> {"summary", "transponders"}."""
	before = {}
	before_tp = {}
	for tp in (previous or {}).get("transponders", []):
		before_tp[_transponder_key(tp)] = tp
		for s in tp.get("services", []):
			before[_key(tp, s)] = s
	transponders = {}
	new = gone = 0
	for tp in new_transponders:
		tp = dict(tp)
		services = []
		for s in tp["services"]:
			old = before.get(_key(tp, s))
			s = dict(s)
			s["first_seen"] = (old or {}).get("first_seen") or today
			s["last_seen"] = today
			if old is None:
				new += 1
			services.append(s)
		tp["services"] = services
		transponders[_transponder_key(tp)] = tp
	confirmed = {_key(tp, s) for tp in transponders.values() for s in tp["services"]}
	for key, old in before.items():
		if key in confirmed:
			continue
		missing = list(old.get("missing_days", []))
		if today not in missing:
			missing.append(today)
		if len(missing) >= max(days, 1):
			gone += 1
			continue
		tkey = key[:3]
		if tkey not in transponders:
			tp = {k: v for k, v in before_tp[tkey].items() if k != "services"}
			tp["services"] = []
			transponders[tkey] = tp
		kept = dict(old)
		kept["missing_days"] = missing
		transponders[tkey]["services"].append(kept)
	out = []
	for tp in transponders.values():
		tp["services"].sort(key=lambda s: (s["sid"], s.get("type", 1)))
		out.append(tp)
	out.sort(key=lambda tp: (tp.get("position", 0), tp.get("frequency", tp.get("centre_frequency", 0)),
		tp.get("polarization", ""), tp.get("is_id", -1), tp.get("t2mi_plp_id", -1), tp["namespace"], tp["tsid"], tp["onid"]))
	services = sum(len(tp["services"]) for tp in out)
	receivers = max([s.get("confirmations", {}).get("receivers", 0) for tp in out for s in tp["services"]] or [0])
	summary = {"transponders": len(out), "services": services, "new": new, "gone": gone,
		"kept_missing": sum(1 for tp in out for s in tp["services"] if s.get("missing_days")), "receivers": receivers}
	return {"summary": summary, "transponders": out}


# --- files ---------------------------------------------------------------------------------------------------------

HEAD_KEYS = ("format", "version", "delivery", "group", "generated", "summary")


def dumps(data):
	"""services.json as text: the header, then one line per transponder and one per service, in the stable order of
	the data (so a new version only changes the lines that changed)."""
	head = {k: data[k] for k in HEAD_KEYS if k in data}
	text = json.dumps(head, ensure_ascii=False)[:-1] + ',\n "transponders": [\n'
	blocks = []
	for tp in data["transponders"]:
		t = {k: v for k, v in tp.items() if k != "services"}
		lines = ["  " + json.dumps(t, ensure_ascii=False)[:-1] + ', "services": [']
		lines += [",\n".join("   " + json.dumps(s, ensure_ascii=False) for s in tp["services"])]
		blocks.append("\n".join(lines) + "]}")
	text += ",\n".join(blocks)
	return text + ("\n" if blocks else "") + " ]}\n"


def loads(text):
	data = json.loads(text)
	if not isinstance(data, dict) or data.get("format") != FORMAT:
		raise ValueError(f'not a services file (format must be "{FORMAT}")')
	if data.get("version") != VERSION:
		raise ValueError(f"unsupported services version {data.get('version')!r} (this generator reads version {VERSION})")
	return data


def folder_name(delivery, group):
	"""The folder of a group: a position in lower case, as in every other path ("19.2E" -> "19.2e"); a network key as it is."""
	return group.lower() if delivery == SATELLITE else group


def folder(directory, delivery, group):
	"""services/<satellites|cables|terrestrial>/<folder_name>/: the folder is plural (FOLDERS), "delivery" in services.json stays
	singular."""
	return os.path.join(directory, FOLDERS[delivery], folder_name(delivery, group))


def read_all(directory):
	"""{(delivery, group): services.json dict} of a services/ folder (missing folder: {}); a file that can not be
	read is skipped with a warning on stderr (its services start again: first_seen, and no days of the retention)."""
	out = {}
	if not directory or not os.path.isdir(directory):
		return out
	for delivery in sorted(os.listdir(directory)):
		d = os.path.join(directory, delivery)
		if not os.path.isdir(d):
			continue
		for group in sorted(os.listdir(d)):
			path = os.path.join(d, group, "services.json")
			try:
				with open(path, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
					data = loads(f.read())
			except (FileNotFoundError, NotADirectoryError):
				continue  # a README, a folder without services
			except (OSError, ValueError) as e:
				print(f"warning: {path}: not readable, its services start again: {e}", file=sys.stderr)
				continue
			out[(data.get("delivery", delivery), data.get("group", group))] = data
	return out


def write_all(groups, directory):
	"""Write services.json, lamedb5, channels.dvbv5 and channels.conf (VDR) per group. -> list of the folders written
	(relative)."""
	from .formats import dvbv5, lamedb5, vdr
	written = []
	for (delivery, group), data in sorted(groups.items()):
		target = folder(directory, delivery, group)
		os.makedirs(target, exist_ok=True)  # NOSONAR - path from the caller (command line or workflow), not from external data
		for name, text in (("services.json", dumps(data)), ("lamedb5", lamedb5.dumps(data)),
				("channels.dvbv5", dvbv5.service_channels(data)), ("channels.conf", vdr.service_channels(data))):
			with open(os.path.join(target, name), "w", encoding="utf-8") as f:  # NOSONAR - fixed file names in the folder of a network key ([A-Z]{2}-[a-z0-9]+)
				f.write(text)
		written.append(f"{delivery}/{group}")
	return written


def markdown(groups, title="## Services"):
	"""Section of the report."""
	lines = [title, ""]
	if not groups:
		return lines + ["No source reported services in this run.", ""]
	lines += ["| Delivery | Group | Transponders | Services | New | Gone | Kept for now |", "|---|---|---|---|---|---|---|"]
	for (delivery, group), data in sorted(groups.items()):
		s = data["summary"]
		lines.append(f"| {delivery} | [{group}](services/{FOLDERS[delivery]}/{folder_name(delivery, group)}/services.json) | {s['transponders']} | "
			f"{s['services']} | {s['new']} | {s['gone']} | {s['kept_missing']} |")
	return lines + [""]
