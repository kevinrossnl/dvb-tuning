#!/usr/bin/env python3
"""Contribute what another DVB program found, as the plugin does with the scans of a receiver.

	scan_import.py --from-tvheadend URL --config FILE [--name NAME] [--user NAME] [--password-file FILE]
		[--dry-run] [--save FILE] [--yes]

Reads the muxes and services of TVHeadend (api/mpegts/mux/grid and service/grid; TVHeadend itself is only read), writes them as
lines of a lamedb5 and hands them to channel_lists_update.py (next to this file), which makes the pull request: the same
fork, token, rules and files as for a receiver. It needs a copy of the repository, and is not part of the plugin package.

- Only muxes TVHeadend scanned with success (scan_result 1) in the last 90 days (scan_last). The description gets the date of
  the oldest of them, so that no mux counts longer than 90 days.
- TVHeadend keeps the FEC, modulation, roll-off and pilot it was given, whatever it received. They are no measurement, so
  they are sent as "auto". The project counts such a scan only as proof that a transponder is there, with its TSID and ONID.
- Cable and terrestrial only with the opt-in of the settings file and a Yes to the warning, as on a receiver.
- What would be sent is shown first, and sent only after a "yes" on the terminal (or with --yes). --dry-run sends nothing.
- The settings file is your own (--config, the format of channellistsupdate.conf.example), never the one of a receiver. Its
  token and the date of the last upload are kept next to it, unless the file says otherwise.
- The password of TVHeadend comes from the variable TVH_PASSWORD or --password-file. It is never saved, shown or taken from the
  command line; an address with a password in it is refused.
"""
import argparse
import configparser
import contextlib
import datetime
import importlib.util
import os
import re
import sys
import tempfile
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name, *folders):
	"""A module of clients/ by its path: the folders are no packages."""
	path = os.path.join(HERE, *folders, name + ".py")
	spec = importlib.util.spec_from_file_location(name, path)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


upload = _load("channel_lists_update")
tvheadend = _load("channel_lists_update_tvheadend", os.pardir, "tvheadend")

MAX_AGE_DAYS = 90  # as long as a scan counts (dvbgen/combine.py receiver_max_age_days)
DAY = 86400
SCAN_OK = 1  # scan_result of a mux: 0 none, 1 OK, 2 failed, 3 partial, 4 ignored
NO_ID = 0x10000  # TVHeadend's "no TSID or ONID yet"
POLARISATIONS = {"H": 0, "V": 1, "L": 2, "R": 3}
PLS_MODES = {"ROOT": 0, "GOLD": 1, "COMBO": 2}
# delsys of a mux -> (delivery system, system of enigma2); other muxes (ATSC, ISDB, IPTV) are left out
SYSTEMS = {"DVB-S": ("satellite", 0), "DVB-S2": ("satellite", 1), "DVB-C": ("cable", 0), "DVB-C/ANNEX-A": ("cable", 0),
	"DVB-C/ANNEX-C": ("cable", 1), "DVB-T": ("terrestrial", 0), "DVB-T2": ("terrestrial", 1)}
# The limits of the pull request check (scripts/checks/receiver_pr.py): one value outside them refuses the whole scan.
LIMITS = {"cable": ((47000, 1218000), (900000, 7200000)), "terrestrial": ((47000000, 1000000000), None)}
SATELLITE_SYMBOL_RATE = (50000, 100000000)


class Refused(Exception):
	"""Something that stops the run before anything is sent."""


# --- from TVHeadend to lamedb5 ----------------------------------------------------------------------------------

def _number(value, default=0):
	try:
		return int(value)
	except (TypeError, ValueError):
		return default


def _within(value, limits):
	return limits[0] <= value <= limits[1]


def orbital_position(text):
	"""Tenths of a degree, west negative, of TVHeadend's "19.2E"; None when it is no position."""
	m = re.match(r"^\s*(\d{1,3})(?:\.(\d))?\s*([EW])\s*$", str(text or "").upper())
	if not m:
		return None
	tenths = int(m.group(1)) * 10 + int(m.group(2) or 0)
	return None if tenths > 1800 else -tenths if m.group(3) == "W" else tenths


def transponder(mux, position):
	"""(delivery system, namespace, frontend part of the t: line) of a mux; None when it is of another kind or has a value the
	project does not take. The namespace is the full one of enigma2, with the frequency in it."""
	delivery, system = SYSTEMS.get(str(mux.get("delsys") or "").upper(), (None, 0))
	frequency, symbol_rate = _number(mux.get("frequency")), _number(mux.get("symbolrate"))
	if delivery == "satellite":
		polarisation = POLARISATIONS.get(str(mux.get("polarisation") or "").upper()[:1])
		if position is None or polarisation is None or not any(_within(frequency, b) for b in upload.SAT_BANDS) \
				or not _within(symbol_rate, SATELLITE_SYMBOL_RATE):
			return None
		orbital = position % 3600
		namespace = (orbital << 16) | (frequency // 1000) | ((polarisation & 1) << 15)
		# FEC 0, modulation 0, roll-off 3 and pilot 2 are enigma2's "auto": TVHeadend does not know the real ones
		line = f"s:{frequency}:{symbol_rate}:{polarisation}:0:{orbital}:2:0:{system}:0:3:2"
		stream = _number(mux.get("stream_id"), -1)
		if 0 <= stream <= 254:
			mode = PLS_MODES.get(str(mux.get("pls_mode") or "").upper(), 0)
			line += f",MIS/PLS:{stream}:{_number(mux.get('pls_code'), 1) & 0x3FFFF}:{mode}"
		return delivery, namespace, line
	if delivery == "cable":
		frequency //= 1000  # TVHeadend: Hz; a lamedb5: kHz
		if not _within(frequency, LIMITS[delivery][0]) or not _within(symbol_rate, LIMITS[delivery][1]):
			return None
		return delivery, 0xFFFF0000 | (frequency // 1000), f"c:{frequency}:{symbol_rate}:2:0:0:0:{system}"
	if delivery == "terrestrial":
		if not _within(frequency, LIMITS[delivery][0]):
			return None
		plp = _number(mux.get("plp_id"), -1)
		return delivery, 0xEEEE0000 | (frequency // 1000000), f"t:{frequency}:3:5:5:3:2:4:4:2:0:{system}:{plp if 0 <= plp <= 255 else 0}"
	return None


def _ids(mux):
	"""(TSID, ONID) of a mux; 0 for what TVHeadend did not receive."""
	return tuple(value if 0 <= value < NO_ID else 0 for value in (_number(mux.get("tsid")), _number(mux.get("onid"))))


def _text(value, provider=False):
	"""A name as a line of a lamedb5 can hold it."""
	text = re.sub(r"\s+", " ", upload.CONTROL_CHARS.sub(" ", str(value or ""))).strip().replace('"', "'")
	return text.replace(",", ";") if provider else text


def convert(networks, muxes, services, now=None):
	"""The entries of TVHeadend's grids -> {"text": lamedb5, "lcn": lcndb with the channel numbers, "scanned": date of the
	oldest scan, "deliveries": what is in it, "notes": what was left out and why}."""
	now = time.time() if now is None else now
	positions = {n.get("uuid"): orbital_position(n.get("orbital_pos")) for n in networks}
	left_out = {}

	def skip(reason):
		left_out[reason] = left_out.get(reason, 0) + 1

	chosen = {}  # (namespace, TSID, ONID) -> (time of the scan, uuid, line, delivery system)
	key_of = {}  # uuid of a mux -> its key
	for mux in muxes:
		last = _number(mux.get("scan_last"))
		if _number(mux.get("scan_result")) != SCAN_OK or last <= 0:
			skip("no successful scan")
		elif not now - MAX_AGE_DAYS * DAY < last < now + DAY:
			skip(f"last scan more than {MAX_AGE_DAYS} days ago, or in the future")
		else:
			found = transponder(mux, positions.get(mux.get("network_uuid")))
			if found is None:
				skip("another kind of mux, a network without an orbital position, or an impossible value")
				continue
			delivery, namespace, line = found
			key = (namespace,) + _ids(mux)
			key_of[mux.get("uuid")] = key
			if key not in chosen or last > chosen[key][0]:  # one mux in two networks: the newest scan
				chosen[key] = (last, line, delivery)
	lines, numbers, seen = [], ["#VERSION 1"], set()
	for service in services:
		key, sid = key_of.get(service.get("multiplex_uuid")), _number(service.get("sid"))
		seen_last = _number(service.get("last_seen"))
		if key is None or (key, sid) in seen or (seen_last and seen_last < now - MAX_AGE_DAYS * DAY):
			continue
		seen.add((key, sid))
		namespace, tsid, onid = key
		lines.append(upload.service_line({"sid": sid, "ns": namespace, "tsid": tsid, "onid": onid,
			"type": _number(service.get("dvb_servicetype")), "name": _text(service.get("svcname")),
			"provider": _text(service.get("provider"), provider=True)}))
		lcn = _number(service.get("lcn"))
		if lcn > 0:
			numbers.append(f"{namespace:x}:{onid:x}:{tsid:x}:{sid:x}:{lcn}:0")
	text = upload.HEADER + "".join("t:%08x:%04x:%04x,%s\n" % (key + (chosen[key][1],)) for key in sorted(chosen))
	scanned = datetime.datetime.fromtimestamp(min(c[0] for c in chosen.values()), datetime.timezone.utc) if chosen else None
	return {"text": text + "".join(line + "\n" for line in lines), "lcn": "\n".join(numbers) + "\n",
		"scanned": scanned.strftime("%Y-%m-%d") if scanned else "", "deliveries": {c[2] for c in chosen.values()},
		"notes": [f"{n} muxes left out: {reason}" for reason, n in sorted(left_out.items())]}


def checked_address(url):
	"""The web address of TVHeadend; refused with a user or password in it (it would be shown in messages and in the list of
	processes). The refusal does not repeat the address."""
	try:
		parts = urllib.parse.urlsplit(url)
		good = parts.scheme in ("http", "https") and bool(parts.hostname) and (parts.port is None or parts.port > 0)
	except ValueError:
		good = False
	if "@" in url:
		raise Refused("the address of TVHeadend must not hold a user or password: use --user, and TVH_PASSWORD or --password-file")
	if not good or parts.query or parts.fragment:
		raise Refused("the address of TVHeadend must look like http://localhost:9981")
	return url


def read_tvheadend(url, user=None, password=None):
	"""(networks, muxes, services) of TVHeadend; it is only read (hidemode none: also of a disabled network)."""
	server = tvheadend.Tvheadend(checked_address(url), user, password, dry_run=True)
	out = []
	for grid in ("network", "mux", "service"):
		answer = server.call(f"mpegts/{grid}/grid", start=0, limit=999999, hidemode="none")
		entries = answer.get("entries") if isinstance(answer, dict) else None
		if not isinstance(entries, list):
			raise Refused(f"TVHeadend mpegts/{grid}/grid: not the answer of TVHeadend")
		out.append([e for e in entries if isinstance(e, dict)])
	return tuple(out)


# --- sending ----------------------------------------------------------------------------------------------------

def read_settings(config, name=None):
	"""The settings of the file, with the token and the state next to it instead of in the folders of a receiver."""
	if os.path.abspath(config) == upload.CONFIG:
		raise Refused("give a settings file of its own with --config: that one is of a receiver")
	try:
		s, _sections = upload.load_config(config)
	except FileNotFoundError:
		raise Refused(f"settings file {config} not found (see channellistsupdate.conf.example)") from None
	except (ValueError, configparser.Error) as e:
		raise Refused(f"cannot read {config}: {e}") from None
	folder = os.path.dirname(os.path.abspath(config))
	if s["token_file"] == upload.TOKEN_FILE:
		s["token_file"] = os.path.join(folder, os.path.basename(upload.TOKEN_FILE))
	if s["state_file"] == upload.STATE_FILE:
		s["state_file"] = os.path.join(folder, "channellistsupdate", os.path.basename(upload.STATE_FILE))
	if name:
		s["name"] = name
	if not s["name"]:
		raise Refused("give the receiver a name with --name or name = in the settings file, for example tvheadend (it is public: no "
			"name of a person or a room)")
	return upload.read_token(s)


def ask_sharing(s, deliveries, out=print):
	"""The warning about cable and terrestrial and its question, as upload.ask_sharing on a receiver, for what TVHeadend has."""
	for delivery in ("cable", "terrestrial"):
		if delivery in deliveries and s["share_" + delivery] and not s["only_satellite"] and not upload.share_agreed(s, delivery):
			out(upload.SHARE_WARNING)
			if (upload.terminal_answer(f'Share {delivery} data? Type "yes" to agree: ') or "").strip().lower() == "yes":
				upload.agree_sharing(s, delivery)


SENT = "sent "  # before the day in the state file


@contextlib.contextmanager
def once_a_day(s, scanned, today):
	"""upload.run() takes the date of the scan for the day of the upload; here they differ. In the state file the day of the upload is
	kept as "sent <day>", and only during a run on that same day it is the date of the scan."""
	def change(old, new):
		names, _none = upload.names_of_this_box(upload.load_upload_state(s["state_file"]), upload.box_id(s["state_file"]))
		for name, value in names.items():
			if value == old:
				upload.remember_upload(dict(s, name=name), new)
	if not s["state_file"]:
		yield
		return
	change(SENT + today, scanned)
	try:
		yield
	finally:
		change(scanned, SENT + today)


def contribute(s, found, tool, dry_run=False, save=None, yes=False, transport=upload.urllib_transport, out=print, sleep=time.sleep):
	"""Shows what goes, and sends it after a yes. -> exit code."""
	for note in found["notes"]:
		out(note)
	if not found["scanned"]:
		raise Refused("nothing to send: no mux with a successful scan in the last %d days" % MAX_AGE_DAYS)
	if not dry_run:
		ask_sharing(s, found["deliveries"], out)
	with tempfile.TemporaryDirectory(prefix="scan-import-") as folder:  # mode 700
		path = os.path.join(folder, "scan.lamedb5")
		with open(path, "w", encoding="utf-8") as f:
			f.write(found["text"])
		options = dict(date=found["scanned"], tool=tool, channels=(found["text"], found["lcn"]), tuners=found["deliveries"],
			transport=transport, sleep=sleep)

		def say(text):
			out(str(text).replace(path, "the scan"))
		if save:
			content = upload.prepare_upload(s, found["text"], found["scanned"], tool, "", found["text"], found["lcn"], found["deliveries"])["content"]
			with open(save, "w", encoding="utf-8") as f:
				f.write(content)
			out(f"the transponders and channels that go are in {save}")
		upload.run(s, path, True, out=say, **options)
		if dry_run:
			return 0
		if not yes and (upload.terminal_answer('Send this? It becomes public. Type "yes": ') or "").strip().lower() != "yes":
			out("nothing sent (without a terminal: use --yes after a look at --dry-run)")
			return 1
		today = time.strftime("%Y-%m-%d")
		lock = os.path.join(os.path.dirname(s["state_file"]) or folder, "lock")
		with upload.JobLock(lock), once_a_day(s, found["scanned"], today):
			try:
				result = upload.run(s, path, False, out=say, **options)
			except upload.UploadError as e:
				raise Refused(str(e).replace(path, "the scan").replace(f"today ({found['scanned']})", f"today ({today})")) from None
		out(upload.result_text(result))
	return 0


def main(argv=None, transport=upload.urllib_transport, out=print, sleep=time.sleep):
	p = argparse.ArgumentParser(description="Contribute the transponders and channels another DVB program found to the dvb-tuning repository.")
	p.add_argument("--from-tvheadend", metavar="URL", required=True, help="the web address of TVHeadend, for example http://localhost:9981")
	p.add_argument("--config", metavar="FILE", required=True, help="your own settings file (see channellistsupdate.conf.example)")
	p.add_argument("--name", help="receiver name, public (overrides name= of the settings)")
	p.add_argument("--user", default=os.environ.get("TVH_USER"), help="a TVHeadend user with admin rights (default TVH_USER; none: no "
		"login); the password comes from TVH_PASSWORD or --password-file")
	p.add_argument("--password-file", metavar="FILE", help="a file with the password of that user on its first line")
	p.add_argument("--dry-run", action="store_true", help="show what would be sent, send nothing")
	p.add_argument("--save", metavar="FILE", help="also write the transponders and channels that go to this file")
	p.add_argument("--yes", action="store_true", help="send without the question (cron); look at --dry-run first")
	a = p.parse_args(argv)
	try:
		s = read_settings(a.config, a.name)
		found = convert(*read_tvheadend(a.from_tvheadend, a.user, tvheadend.read_password(a) if a.user else None))
		return contribute(s, found, "tvheadend", a.dry_run, a.save, a.yes, transport, out, sleep)
	except (Refused, tvheadend.Refused, upload.UploadError, OSError) as e:
		out(f"error: {e}")
		return 1


if __name__ == "__main__":
	sys.exit(main())
