"""Channel Lists Update: checks which transponders this receiver receives and uploads them to the
dvb-tuning repository. The enigma2 parts only; the logic is in scanlogic.py and channel_lists_update.py.

The default scan never changes the channel list: transponders are tuned on a raw channel (like Satfinder) and the ones
that lock are written to /etc/enigma2/channellistsupdate/scan.lamedb5. The opt-in full scan uses enigma2's service scan and
puts the channel list back afterwards. Keeping satellites.xml up to date comes first: on its own schedule the
satellites.xml of the results branch is installed as /etc/enigma2/satellites.xml (read before the image's
/etc/tuxbox/satellites.xml, which is never changed); enigma2 reads it when the GUI restarts, which the plugin does in
standby only (and starts in standby again, without waking the TV). Contributing scans is optional ([plugin] contribute). The layout
of the setup screens is in layout.py, the self-test and report in selftest.py, "what's new" in changes.py.
"""
import functools
import os
import socket
import sys
import textwrap
import threading
import time
import traceback

import enigma
from enigma import eDVBDB, eTimer, getDesktop
from twisted.internet import threads

from Components.ActionMap import ActionMap
from Components.config import ConfigClock, ConfigNothing, ConfigPassword, ConfigSelection, ConfigSubsection, ConfigText, ConfigYesNo, config, getConfigListEntry
try:
	from Components.config import ConfigOnOff  # switches show on/off, questions yes/no
except ImportError:
	ConfigOnOff = ConfigYesNo
from Components.ConfigList import ConfigListScreen
from Components.Label import Label
from Components.ScrollLabel import ScrollLabel
from Components.NimManager import nimmanager
from Components.Pixmap import Pixmap
try:
	from Components.ProgressBar import ProgressBar
except ImportError:  # an image without it: the progress is only text
	ProgressBar = None
from Components.Sources.StaticText import StaticText
from Plugins.Plugin import PluginDescriptor
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen

from . import changes, countries, languagepack, layout, qrimage, scanlogic, selftest, si, webconfig
from .i18n import _, enigma2_language, follow_enigma2, missing_pack, set_language
try:
	from . import channel_lists_update as uploader
except ImportError:  # running from the repository: clients/common/channel_lists_update.py
	sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "common"))
	import channel_lists_update as uploader

regionchoice = uploader.regionchoice
CONF = uploader.CONFIG
WORKDIR = scanlogic.WORKDIR
SCAN_FILE = os.path.join(WORKDIR, "scan.lamedb5")
TRIED_FILE = os.path.join(WORKDIR, "tried.json")  # when a frequency a provider names was tried last (scanlogic.new_frequencies)
SIGNAL_FILE = os.path.join(WORKDIR, uploader.SIGNAL_FILE)  # the signal values of that scan (scanlogic.format_signal)
STATE_FILE = os.path.join(WORKDIR, "state.json")
CHANGES_FILE = os.path.join(WORKDIR, changes.FILE)  # what changed in the last installed satellites.xml
RESTART_MARKER = os.path.join(WORKDIR, "restart-to-standby")  # written before a GUI restart made in standby
RESTART_MARKER_AGE = 900  # an older marker is left over from something else: ignored
# Read by enigma2's HDMI-CEC when the GUI switches to normal operation ("power on without TV", also used by OpenWebif):
# "True" skips switching the TV on once.
POWERUP_WITHOUT_TV = "/tmp/powerup_without_waking_tv.txt"  # NOSONAR - file name fixed by enigma2 itself
CHECK_INTERVAL = scanlogic.CHECK_INTERVAL
POLL_MS = 200
TUNER_BACK_SETTLE, TUNER_BACK_POLLS = 10, 25  # after a scan: 2 seconds of rest, then 5 at most to switch a tuner back (TunerBack)


def log(text):
	print("[ChannelListsUpdate] " + text)


def guarded(fn=None, recover=None):
	"""Decorator for everything enigma2 calls (plugin entries, eTimer callbacks, ActionMap handlers, notifiers, onClose
	and onLayoutFinish hooks, the answers of questions): an exception is logged with its place and never reaches
	enigma2, where it would crash the GUI. recover(self, exception): called after the error, for a job to end itself
	(free the tuner, put the channel list back) and call its done callback."""
	def wrap(f):
		@functools.wraps(f)
		def inner(*args, **kwargs):
			try:
				return f(*args, **kwargs)
			except Exception as e:
				log("error in %s: %s: %s" % (f.__name__, type(e).__name__, e))
				for line in traceback.format_exc().strip().splitlines()[-6:]:
					log("  " + line)
				if recover is not None:
					try:
						recover(args[0] if args else None, e)
					except Exception as e2:
						log("error after the error in %s: %s: %s" % (f.__name__, type(e2).__name__, e2))
				return None
		inner.guarded = True
		return inner
	return wrap(fn) if fn is not None else wrap


def error_text(e):
	return "%s: %s" % (type(e).__name__, e)


def open_screen(session, callback, screen, *args, **kwargs):
	"""Opens a screen (session.openWithCallback, or session.open when callback is None) -> the dialog. enigma2's
	Session.open ends the exec of the current screen before it builds the new one: when the constructor or its skin
	raises, no screen would get the keys any more, the power key included. The error is logged, the previous
	screen is put back (session.popCurrent, as enigma2 does itself with config.crash.bsodpython on), an error message is
	shown, and the error goes on to the caller (under @guarded), which stops as before. Only a screen that open itself
	took away is put back: an open refused before that (not modal) or put back by enigma2 changes nothing."""
	stack = getattr(session, "dialog_stack", None)
	current = getattr(session, "current_dialog", None)
	was_in_exec = getattr(session, "in_exec", None) is True and isinstance(stack, list)
	depth = len(stack) if was_in_exec else 0
	try:
		if callback is None:
			return session.open(screen, *args, **kwargs)
		return session.openWithCallback(callback, screen, *args, **kwargs)
	except Exception as e:
		log("could not open %s: %s" % (getattr(screen, "__name__", screen), error_text(e)))
		try:
			taken_away = (was_in_exec and session.in_exec is False and len(stack) == depth + 1
				and stack[-1] is current and session.current_dialog is current)
			if taken_away:
				session.popCurrent()
			if screen is not MessageBox:
				session.open(MessageBox, _("Error: %(reason)s") % {"reason": error_text(e)}, MessageBox.TYPE_ERROR)
		except Exception as e2:
			log("error after the error in open_screen: %s" % error_text(e2))
		raise


def call_done(done, *args):
	"""Calls the done callback of a job; an error in it is logged, never passed on (a job must always end)."""
	try:
		done(*args)
	except Exception as e:
		log("error after the job: %s: %s" % (type(e).__name__, e))


# Names that not every image may offer: looked up here, so that a missing one switches a part off (see
# probe_features) instead of stopping the plugin from loading.
quitMainloop = getattr(enigma, "quitMainloop", None)
eComponentScan = getattr(enigma, "eComponentScan", None)
eDVBFrontendParameters = getattr(enigma, "eDVBFrontendParameters", None)
eDVBFrontendParametersSatellite = getattr(enigma, "eDVBFrontendParametersSatellite", None)
eDVBResourceManager = getattr(enigma, "eDVBResourceManager", None)
FE_KEYS = ("frequency", "symbol_rate", "polarisation", "fec", "inversion", "orbital_position", "system", "modulation",
	"rolloff", "pilot", "is_id", "pls_mode", "pls_code", "t2mi_plp_id", "t2mi_pid")


def has(obj, *names):
	"""True when obj has every name, False when one is missing, None when obj itself could not be looked at."""
	if obj is None:
		return False
	try:
		return all(hasattr(obj, n) for n in names)
	except Exception:
		return None


def probe_features():
	"""Which enigma2 functions this image offers: {feature: True/False/None} (see scanlogic.FEATURES)."""
	out = {}
	out["raw_channel"] = has(eDVBResourceManager, "getInstance", "allocateRawChannel")
	channel_class = getattr(enigma, "iDVBChannel", None) or getattr(enigma, "eDVBChannel", None)
	out["tsid_onid"] = has(channel_class, "requestTsidOnid") if channel_class is not None else None
	try:
		out["fe_params"] = has(eDVBFrontendParametersSatellite(), *FE_KEYS) if eDVBFrontendParametersSatellite and eDVBFrontendParameters else False
	except Exception:
		out["fe_params"] = None
	out["component_scan"] = has(eComponentScan, "scanNetworkSearch", "addInitial", "start")
	out["nimmanager"] = has(nimmanager, "getTransponders", "getNimListForSat")
	out["restart"] = quitMainloop is not None
	out["provider_text"] = has(channel_class, "reserveDemux") if channel_class is not None else None
	if out["provider_text"] and not si.demuxes():
		out["provider_text"] = False
	return out


features = {}


def unavailable(part):
	"""'' when part ("scan", "full", "restart") can run on this image, else the reason."""
	global features
	if not features:
		try:
			features = probe_features()
		except Exception as e:  # never let the check itself stop the plugin
			log("feature check failed: %s" % e)
			features = {"checked": None}
		missing = [k for k, v in features.items() if v is False]
		if missing:
			log("missing on this image: " + ", ".join(missing))
	return scanlogic.unavailable_text(part, features)


def rotor_slots(pos):
	"""The tuners that reach pos only through a positioner (rotor, USALS, DiSEqC 1.2), as NimManager sees them."""
	out = []
	for slot in nimmanager.getNimListForSat(pos):
		try:
			sats = nimmanager.getRotorSatListForNim(slot)
		except Exception:  # an image without this function: no positioner known
			continue
		if any((s[0] if isinstance(s, (tuple, list)) else s) == pos for s in sats or ()):
			out.append(slot)
	return out


def slots_for(pos, settings):
	"""-> (tuners to try in order, the tuners among them with a positioner, reason when the position is skipped)."""
	rotor = rotor_slots(pos)
	slots, reason = scanlogic.choose_slots(nimmanager.getNimListForSat(pos), rotor, settings.get("positioner"))
	return slots, set(rotor), reason


def read_conf():
	"""-> (upload settings, sections); defaults when the file is missing or broken. Without a saved country the
	country of the time zone or language of the box is used: the setup screen and the phone page show it, so it is
	also what is checked and uploaded (and what the next save writes)."""
	try:
		s, sections = uploader.load_config(CONF)
		s = uploader.read_token(s)
	except Exception as e:  # missing file or a syntax error: start from the defaults
		if not isinstance(e, FileNotFoundError):
			log("cannot read %s: %s" % (CONF, e))
		s, sections = uploader.read_token(uploader.normalize({})), {}  # with the token: a save without it removes its file
	if not countries.valid(s.get("region")):
		s = dict(s, region=guessed_country())
	return s, sections


def box_language():
	"""The language of the user interface ("nl_NL"): config.osd.language, else enigma2's language object."""
	for name in ("osd", "misc"):
		try:
			section = getattr(config, name)
			value = section.language.value if name == "osd" else section.locale.value
			if value:
				return str(value)
		except Exception:
			pass
	return enigma2_language() or ""


def box_timezone():
	"""The time zone ("Europe/Amsterdam"): enigma2's setting (area and city, or one value with a slash), else the
	system's."""
	try:
		value = str(config.timezone.val.value or "")
		area = str(getattr(getattr(config.timezone, "area", None), "value", "") or "")
		if "/" in value:
			return value
		if area and value:
			return "%s/%s" % (area, value)
	except Exception:
		pass
	return countries.system_timezone()


def guessed_country():
	"""The country of the time zone of the box, else of its language (countries.guess); "" when neither tells."""
	try:
		return countries.guess(box_language(), box_timezone()) or ""
	except Exception as e:
		log("country of the box: %s" % e)
		return ""


def changed_elsewhere(stamp):
	"""True when the settings or the token file changed since stamp (conf_stamp() when a screen loaded them): the phone
	page or the GitHub sign-in saved meanwhile."""
	return conf_stamp() != stamp


def without_upload(sections):
	"""The sections without [upload] (compared as the typed upload settings)."""
	return {k: v for k, v in (sections or {}).items() if k != "upload"}


def conf_stamp():
	"""Changes when the settings or the token file change (the web page or the GitHub sign-in saved them)."""
	out = []
	for path in (CONF, uploader.TOKEN_FILE):
		try:
			st = os.stat(path)
			out.append((st.st_mtime_ns, st.st_size))
		except OSError:
			out.append(None)
	return tuple(out)


def box_dishes():
	"""The dishes of the box, from the tuner configuration of enigma2 (scanlogic.derive_dishes)."""
	tuners = []
	for slot in nimmanager.getNimListOfType("DVB-S"):
		try:
			rotor = [x[0] if isinstance(x, (tuple, list)) else x for x in nimmanager.getRotorSatListForNim(slot) or ()]
		except Exception:  # an image without this function: no positioner known
			rotor = []
		tuners.append({"slot": slot, "positions": [sat[0] for sat in nimmanager.getSatListForNim(slot)], "rotor": rotor})
	return scanlogic.derive_dishes(tuners)


def upload_settings(s):
	"""s for an upload: when no dishes are saved (set up on the phone page or the command line), the dishes of the tuner
	setup as not chosen, so that the upload waits for a choice per dish (scanlogic.fill_dishes) instead of going
	without dishes. Runs on the main thread (nimmanager)."""
	try:
		save_tuner_positions()  # the upload refuses the channel list of a box without satellites on its tuners
	except Exception as e:
		log("cannot save the tuner positions: %s" % e)
	try:
		derived = box_dishes()
	except Exception as e:  # the tuner setup can not be read: the settings as saved
		log("dishes: %s" % e)
		return s
	return dict(s, dishes=scanlogic.fill_dishes(s.get("dishes", ""), derived))


def configured_satellites():
	"""[(orbital position, name)] of every satellite a DVB-S tuner is configured for."""
	out = {}
	for slot in nimmanager.getNimListOfType("DVB-S"):
		for sat in nimmanager.getSatListForNim(slot):
			out[sat[0]] = sat[1]
	return sorted(out.items(), key=lambda x: x[0] - 3600 if x[0] > 1800 else x[0])


def save_tuner_positions():
	"""The positions set for the tuners in state.json (only when they changed), so that the command line, which
	can not ask enigma2, does not upload the channel list of a box on which no tuner has a satellite. Also the tuners
	file of the lists per position (uploader.TUNERS_FILE, read by the command line and channel-lists-update.sh). Main
	thread."""
	uploader.remember_tuners([pos for pos, _name in configured_satellites()], STATE_FILE)
	try:
		t = lists_tuners()
		uploader.remember_tuners_file(t["positions"], t["rotor"], t["site"], os.path.join(WORKDIR, "tuners"))
	except Exception as e:  # the tuners of the command line above count more
		log("cannot save the tuners file: %s" % e)


def usals_site(slot):
	"""(longitude east, latitude north) of the USALS setting of a tuner, None when it can not be read."""
	try:
		nim = config.Nims[slot]
		sec = getattr(nim, "dvbs", nim)
		lon, lat = sec.longitude.float, sec.latitude.float
		if str(sec.longitudeOrientation.value) == "west":
			lon = -lon
		if str(sec.latitudeOrientation.value) == "south":
			lat = -lat
		return (float(lon), float(lat))
	except Exception:
		return None


def lists_tuners():
	"""The tuners as the lists per position need them (main thread): the configured positions, whether a tuner has a
	positioner (it then reaches every position of satellites.xml) and the site of its USALS setting."""
	positions = [pos - 3600 if pos > 1800 else pos for pos, _name in configured_satellites()]
	rotor, site = False, None
	try:
		slots = nimmanager.getNimListOfType("DVB-S")
	except Exception:
		slots = []
	for slot in slots:
		try:
			if nimmanager.getRotorSatListForNim(slot):
				rotor = True
				site = site or usals_site(slot)
		except Exception:  # an image without this function: no positioner known
			continue
	if not positions and not rotor:
		# enigma2 gives no satellites: an image that does not read the form of the keys of the tuner setup that is
		# there (config.Nims.N.dvbs.* or config.Nims.N.*); the settings file in either form, as the script reads it
		try:
			with open(uploader.ENIGMA2_SETTINGS, encoding="utf-8", errors="replace") as f:
				found = uploader.tuner_settings(f.read())
			positions, rotor, site = sorted(set(found["positions"])), found["rotor"], found["site"]
		except OSError:
			pass
	return {"positions": positions, "rotor": rotor, "site": site}


def lists_context(temporary_all=False):
	"""The context of the lists per country and position for an update (main thread: nimmanager)."""
	try:
		tuners = lists_tuners()
	except Exception as e:
		log("tuners for the lists: %s" % e)
		tuners = None
	return uploader.lists_context(tuners=tuners, timezone=box_timezone(), temporary_all=temporary_all)


def fallback_index():
	"""An index without parts files, for the screens before the first update with the lists per country: the
	countries of Europe (time zones and neighbours of countries.py), each with the alpha-3 code that names the country of a
	region or provider in the lists of the image: a region set in a tuner goes before the time zone, as in the update."""
	parts = [{"kind": kind, "group": "country", "code": c.lower(), "alpha3": alpha3}
		for kind in ("cables", "terrestrial") for c, alpha3 in sorted(countries.ALPHA3.items())]
	return {"parts": parts, "zones": {}, "neighbours": {c.lower(): [n.lower() for n in v] for c, v in countries.NEIGHBOURS.items()}}


def lists_info(tuners):
	"""The proposal and the countries for "Which lists" (main thread). tuners: the delivery systems of the box; without a
	tuner for cable or terrestrial the regions of the settings are not looked up."""
	ctx = lists_context()
	index = uploader.load_json(os.path.join(WORKDIR, uploader.INDEX_NAME))
	if not isinstance(index.get("parts"), list) or not index["parts"]:
		index = fallback_index()
	info = {"conf": ctx["conf"], "strength": ctx["strength"], "kinds": {}, "arc": None}
	sat = uploader.suggest_positions(index, ctx.get("tuners"))
	if sat["mode"] == "range" and sat["value"]:
		info["arc"] = uploader.format_selection("satellites", "range", sat["value"])
	for kind, delivery, _file in layout.COUNTRY_KINDS:
		p = webconfig.network_proposal(kind, ctx if delivery in tuners else dict(ctx, settings={}), index, WORKDIR)
		available = [x["code"] for x in index["parts"] if x.get("kind") == kind and x.get("group") == "country"]
		info["kinds"][kind] = {"proposal": p["codes"], "neighbours": p["neighbours"], "available": available,
			"why": p["why"], "names": dict((c, layout.country_label(c)) for c in available)}
	return info


def timer_begins(session):
	"""Begin times of the next record, zap and power timer."""
	out = []
	nav = session.nav
	for get in (lambda: nav.RecordTimer.getNextRecordingTime(), lambda: nav.RecordTimer.getNextZapTime(),
			lambda: (getattr(nav, "Scheduler", None) or nav.PowerTimer).getNextPowerManagerTime()):  # OpenViX: PowerTimer
		try:
			value = get()
			out.append(value[0] if isinstance(value, tuple) else value)
		except Exception:
			pass
	return out


def streaming_clients():
	"""How many clients stream from the box (port 8001 and OpenWebif streams). OpenATV 8 also counts them in
	getRecordings(), not every image does: asked separately. 0 when the image can not tell."""
	server = getattr(enigma, "eStreamServer", None)
	try:
		return len(server.getInstance().getConnectedClients() or ()) if server is not None else 0
	except Exception:
		return 0


def is_recording(session):
	"""A recording, a timer that is recording or a stream to a client: a scan or GUI restart waits for it."""
	try:
		return bool(session.nav.RecordTimer.isRecording() or session.nav.getRecordings() or streaming_clients())
	except Exception:
		return True  # when in doubt, do not scan


def in_standby():
	try:
		from Screens import Standby
		return Standby.inStandby is not None
	except Exception:
		return False


def paused_in_standby():
	"""A recording or timeshift that standby paused and plays on when the box is switched on (Standby.paused_service):
	a GUI restart would lose it."""
	try:
		from Screens import Standby
		return bool(getattr(Standby.inStandby, "paused_service", None))
	except Exception:
		return False


def tuner_name(slot):
	"""The name of the tuner in slot (scanlogic.tuner_name), '' when the image does not tell."""
	try:
		return scanlogic.tuner_name(next(n.description for n in nimmanager.nim_slots if n.slot == slot))
	except Exception:
		return ""


def unavailable_feature(name):
	"""Whether this image clearly lacks an optional function (scanlogic.OPTIONAL_FEATURES)."""
	unavailable("scan")  # fills features
	return features.get(name) is False


# --- the scan ---------------------------------------------------------------------------------------------------

NETWORK_TYPES = {"cable": "DVB-C", "terrestrial": "DVB-T"}
FRONTEND_MODE = "/proc/stb/frontend/%d/mode"  # the driver's switch of a tuner that has one reception at a time


class Network:
	"""The cable or terrestrial transponders a tuner is set up for, next to the positions of a ScanJob."""

	def __init__(self, name, slots, transponders, t2_left=(), left_out=0, set_to="", second_tries=0):
		self.name, self.slots, self.transponders = name, slots, transponders
		self.t2_left, self.no_t2 = list(t2_left), len(t2_left)  # DVB-T2 transponders left out: no tuner with this region can receive them
		self.left_out, self.set_to = left_out, set_to  # all of them left out: the tuner is set to another reception
		self.second_tries = second_tries  # transponders "DVB-T or T2": a tuner with DVB-T2 can tune them twice (TransponderCheck)

	def skipped(self):
		"""What is not checked, for the result: ([what, how many, the reception the tuner is set to or ""], text for the log)."""
		out = []
		if self.left_out:
			out.append(([NETWORK_TYPES[self.name], self.left_out, self.set_to],
				"%s: %d not checked, the tuner is set to %s" % (self.name, self.left_out, self.set_to)))
		if self.no_t2:
			out.append((["DVB-T2", self.no_t2, ""], "%s: %d not checked, the tuner has no DVB-T2" % (self.name, self.no_t2)))
		return out


def tuner_set_to(slot):
	"""The reception ("DVB-C", "DVB-T2") a tuner with several of them, one at a time, is set to; "" for any other tuner, for one
	the image switches by itself and when the image does not tell. Only read, never changed. OpenPLi and OpenViX call a tuner
	that takes all its receptions side by side "combined", which is no multi type; on another image the driver's file tells
	them apart, as OpenPLi does it. OpenATV (a switch per reception in the settings) switches the tuner to whatever it tunes:
	its setting stays on the first reception and says nothing."""
	try:
		nim = next(n for n in nimmanager.nim_slots if n.slot == slot)
		if not nim.isMultiType() or any(hasattr(config.Nims[slot], part) for part in ("dvbs", "dvbc", "dvbt")):
			return ""
		if not hasattr(nim, "isCombined") and not (os.path.exists(FRONTEND_MODE % nim.frontend_id) or nim.isFBCTuner()):
			return ""
		return nim.getType() or ""
	except Exception:
		return ""


def tuner_mode(slot):
	"""The reception the driver of a tuner is switched to, as in its file: "0", "1"; "" for a tuner without that file."""
	try:
		with open(FRONTEND_MODE % next(n.frontend_id for n in nimmanager.nim_slots if n.slot == slot)) as f:
			return f.read().strip()
	except Exception:
		return ""


def network_tuners(kind):
	"""The tuners for "DVB-C" or "DVB-T" -> (slots that receive it now, [(slot, the other reception it is set to)]). The list of
	OpenATV has every tuner that can receive it; the one of OpenPLi and OpenViX leaves out a tuner set to another reception."""
	slots, others = list(nimmanager.getNimListOfType(kind)), []
	for nim in getattr(nimmanager, "nim_slots", None) or ():
		try:
			if nim.slot not in slots and nim.canBeCompatible(kind) and tuner_set_to(nim.slot):
				slots.append(nim.slot)
		except Exception:  # an image without canBeCompatible: its own list counts
			continue
	for slot in list(slots):
		set_to = tuner_set_to(slot)
		if set_to and not set_to.startswith(kind):
			slots.remove(slot)
			others.append((slot, set_to))
	return slots, others


def lacks_t2(slot):
	"""Whether the driver of a terrestrial tuner says that it can not receive DVB-T2 (False when the image does not tell)."""
	try:
		return eDVBResourceManager.getInstance().frontendIsCompatible(slot, "DVB-T2") is False
	except Exception:
		return False


def terrestrial_network(slots, transponders):
	"""The Network of a terrestrial region. DVB-T2 goes only to a tuner that can receive it: another one refuses it, and
	every frequency costs the time of a lock. Without DVB-T2 in the list such a tuner still goes first, for "DVB-T or T2" and the
	frequencies the network names; the others can try DVB-T."""
	with_t2 = [slot for slot in slots if not lacks_t2(slot)]
	either = sum(tp["system"] == scanlogic.SYSTEM_DVB_T_T2 for tp in transponders)
	t2 = [tp for tp in transponders if tp["system"] == scanlogic.SYSTEM_DVB_T2]
	if not t2 or with_t2:
		slots = with_t2 if t2 else with_t2 + [slot for slot in slots if slot not in with_t2]
		return Network("terrestrial", slots, transponders, second_tries=either if with_t2 else 0)
	return Network("terrestrial", slots, [tp for tp in transponders if tp not in t2], t2)


def tuner_networks(delivery, slots):
	"""[(slot, name, transponders)] of the provider or region set in the first of these tuners that has one, for every tuner
	with the same one."""
	found = []
	for slot in slots:
		if not region_in_use(config.Nims[slot], {"cable": "cables"}.get(delivery, delivery)):
			continue
		if delivery == "cable":
			name, transponders = nimmanager.getCableDescription(slot), nimmanager.getTranspondersCable(slot)
		else:
			name = nimmanager.getTerrestrialDescription(slot)
			transponders = nimmanager.getTranspondersTerrestrial(name)
		if transponders and (not found or found[0][1] == name):
			found.append((slot, name, transponders))
	return found


def shared_networks(s):
	"""What of cable and terrestrial the quick scan checks: only with its own switch on ("Share cable and terrestrial"), the
	provider or region set in the first tuner that has one, on every tuner with the same one. A tuner that has one reception
	at a time is only used for the one it is set to, unless the image switches it by itself (tuner_set_to). Without another
	tuner for it the Network only says what is left out."""
	out = []
	for delivery in uploader.shared_deliveries(s)[0]:
		try:
			slots, others = network_tuners(NETWORK_TYPES[delivery])
			found = tuner_networks(delivery, slots)
			left_out = [] if found else tuner_networks(delivery, [slot for slot, _set_to in others])
		except Exception as e:
			log("%s is not checked: %s" % (delivery, error_text(e)))
			continue
		if found:
			slots, transponders = [slot for slot, _name, _tps in found], scanlogic.network_list(found[0][2])
			out.append(Network(delivery, slots, transponders) if delivery == "cable" else terrestrial_network(slots, transponders))
		elif left_out:
			out.append(Network(delivery, [], [], left_out=len(scanlogic.network_list(left_out[0][2])), set_to=dict(others)[left_out[0][0]]))
	return out


def frontend_parameters(tp):
	"""What enigma2 tunes with, for a transponder of tune_list or network_list."""
	feparm = eDVBFrontendParameters()
	if tp["type"] == scanlogic.CABLE_TYPE:
		p = enigma.eDVBFrontendParametersCable()
		p.frequency, p.symbol_rate, p.modulation, p.fec_inner = tp["frequency"], tp["symbol_rate"], tp["modulation"], tp["fec"]
		p.inversion, p.system = tp["inversion"], tp["system"]
		feparm.setDVBC(p)
	elif tp["type"] == scanlogic.TERRESTRIAL_TYPE:
		p = enigma.eDVBFrontendParametersTerrestrial()
		p.frequency, p.bandwidth, p.modulation, p.hierarchy = tp["frequency"], tp["bandwidth"], tp["constellation"], tp["hierarchy"]
		p.code_rate_HP, p.code_rate_LP, p.guard_interval = tp["code_rate_hp"], tp["code_rate_lp"], tp["guard_interval"]
		p.transmission_mode, p.inversion, p.system, p.plp_id = tp["transmission_mode"], tp["inversion"], tp["system"], tp["plp_id"]
		feparm.setDVBT(p)
	else:
		p = eDVBFrontendParametersSatellite()
		for key in FE_KEYS:
			setattr(p, key, tp[key])
		feparm.setDVBS(p, False)
	return feparm


class TunerBack:
	"""After a scan: puts a tuner the image switched over (OpenATV, tuner_set_to) back to the reception of before, by tuning
	one transponder of it and letting go as soon as the driver has switched. First it waits: the driver can switch some time
	after the last frequency of the scan. Writing the driver's file would leave enigma2 with the wrong idea of the tuner.
	A tuner that is in use, or that a recording may need, stays as it is: it switches by itself for what is tuned next."""

	running = []  # kept until they are done: nobody else holds them

	def __init__(self, session, slot, mode):
		self.session, self.slot, self.mode = session, slot, mode
		self.channel, self.settle, self.left = None, TUNER_BACK_SETTLE, TUNER_BACK_POLLS
		self.timer = eTimer()
		self.timer.callback.append(self.poll)

	def start(self):
		self.running.append(self)
		self.timer.start(POLL_MS, True)

	def tune(self):
		"""Whether the tuner is switching back."""
		if tuner_mode(self.slot) == self.mode or is_recording(self.session):
			return False
		kind = next(n for n in nimmanager.nim_slots if n.slot == self.slot).getMultiTypeList().get(self.mode, "")
		delivery = next((d for d, name in NETWORK_TYPES.items() if kind.startswith(name)), None)
		found = tuner_networks(delivery, [self.slot]) if delivery else []
		transponders = scanlogic.network_list(found[0][2]) if found else []
		manager = eDVBResourceManager.getInstance()
		self.channel = manager.allocateRawChannel(self.slot) if manager and transponders else None
		frontend = self.channel and self.channel.getFrontend()
		if frontend:
			frontend.tune(frontend_parameters(transponders[0]))
		return bool(frontend)

	def end(self):
		self.timer.stop()
		self.channel = None
		if self in self.running:
			self.running.remove(self)

	@guarded(recover=lambda self, e: self.end())
	def poll(self):
		if self.settle:
			self.settle -= 1
			wait = self.settle or self.tune()
		else:
			self.left -= 1
			wait = self.left > 0 and tuner_mode(self.slot) != self.mode
		if wait:
			return self.timer.start(POLL_MS, True)
		self.end()


def last_scan():
	"""The text of the last good scan ('' without one)."""
	try:
		with open(SCAN_FILE, encoding="utf-8", errors="replace") as f:
			return f.read()
	except OSError:
		return ""


class ScanJob:
	"""Checks the transponders of the chosen positions one position at a time, each on a free tuner for it.
	done(ok, message) is called at the end."""

	def __init__(self, session, positions, settings, done, progress=None, manual=False):
		self.session = session
		self.positions = list(positions)
		self.settings = settings
		self.done = done
		self.progress = progress or (lambda text, percent=None: None)
		self.manual = manual
		self.rest = 0  # transponders of the positions still to come (for the progress)
		self.results = []
		self.signal = []  # (signal entry, locked result or None) of every tuned transponder (scanlogic.signal_entry)
		self.counts = []
		self.total = 0
		self.done_positions = []
		self.skipped = []  # what of cable and terrestrial the tuners can not check (Network.skipped)
		self.unchecked = []  # positions without a free tuner: the scan is incomplete
		self.t2_left = None  # the tuner has no DVB-T2: the transponders of the list left out for that
		self.modes = {}  # tuner for cable and terrestrial -> tuner_mode before the scan
		self.si = []  # what the providers broadcast about the locked transponders (si.py)
		self.reader = None
		self.announced = []  # of this position: every row the providers name
		self.listed = []
		self.new_check = False  # the check of frequencies that are not in the list runs
		self.new_left = scanlogic.NEW_MAX
		self.new_found = 0
		self.summary = None
		self.check = None
		self.channel = None
		self.frontend = None
		self.old_service = None
		self.standby_service = None  # what Standby plays when the receiver is switched on
		self.finished = False
		self.pending_tsid = None
		self.abort_reason = None
		self.tsid_signal = True
		self.timer = eTimer()
		self.timer.callback.append(self.poll)

	def start(self):
		if self.manual and not in_standby():
			# Free the tuner of the live service; it is played again at the end.
			self.old_service = self.session.nav.getCurrentlyPlayingServiceOrGroup()
			self.session.nav.stopService()
		self.session.nav.record_event.append(self.record_event)
		if not self.manual:
			from Screens import Standby
			if Standby.inStandby is not None:
				Standby.inStandby.onClose.append(self.left_standby)
				# what Standby plays when the receiver is switched on, kept for replay()
				self.standby_service = getattr(Standby.inStandby, "prev_running_service", None)
		self.next_position()

	@guarded
	def record_event(self, service, event):
		if is_recording(self.session):
			self.abort("a recording started")

	@guarded
	def left_standby(self):
		self.abort("the receiver left standby")

	def close_reader(self):
		reader, self.reader = self.reader, None
		if reader is not None:
			self.announced += [r for r in reader.announced() if r not in self.announced]
			reader.close()

	def read_provider(self):
		"""After the lock: listens to what the provider broadcasts, on the demux enigma2 gives this channel. Whatever goes
		wrong, the scan goes on without it."""
		self.close_reader()
		if unavailable_feature("provider_text"):
			return
		try:
			number = self.channel.reserveDemux()
			reader = si.Reader([number]) if isinstance(number, int) and number >= 0 else None
			if reader is not None and reader.ok:
				self.reader, self.check.si_wait = reader, True
				features["provider_text"] = True  # before the first channel the image does not show whether it can
		except Exception as e:
			log("no text of the provider: %s" % error_text(e))

	def poll_provider(self):
		if self.reader is None or not self.check.si_wait:
			return
		try:
			self.reader.poll()
			row = self.reader.own_row(self.check.current)
			if row is not None or self.reader.given_up():
				self.check.got_si(row)
		except Exception as e:
			log("the text of the provider can not be read: %s" % error_text(e))
			self.check.got_si(None)

	def free_channel(self):
		self.close_reader()
		if self.channel is not None:
			try:
				self.channel.receivedTsidOnid.get().remove(self.got_tsid)
			except Exception:
				pass
		self.frontend = None
		self.channel = None

	def allocate(self, slots):
		res = eDVBResourceManager.getInstance()
		for slot in slots:
			channel = res.allocateRawChannel(slot) if res else None
			frontend = channel and channel.getFrontend()
			if frontend:
				self.channel, self.frontend = channel, frontend
				try:
					channel.receivedTsidOnid.get().append(self.got_tsid)
				except Exception:  # an image without tsid/onid: the check works without them
					self.tsid_signal = False
				return slot
		return None

	def next_position(self):
		self.free_channel()
		if self.finished:
			return
		if not self.positions:
			return self.finish(True)
		pos = self.positions.pop(0)
		if isinstance(pos, Network):
			return self.next_network(pos)
		slots, rotor, reason = slots_for(pos, self.settings)
		if reason:
			log("%s: %s" % (scanlogic.format_position(pos), reason))
			self.counts.append("%s: %s" % (scanlogic.format_position(pos), reason))
			return self.next_position()
		transponders = scanlogic.tune_list(pos, nimmanager.getTransponders(pos))
		try:
			self.rest = sum(len(p.transponders) if isinstance(p, Network) else len(nimmanager.getTransponders(p)) for p in self.positions)
		except Exception:
			self.rest = 0
		slot = self.allocate(slots)
		if slot is None:
			self.counts.append("%s: no free tuner" % scanlogic.format_position(pos))
			self.unchecked.append(pos)
			return self.next_position()
		log("checking %d transponders of %s on tuner %d%s" % (len(transponders), scanlogic.format_position(pos), slot, " (positioner)" if slot in rotor else ""))
		self.pos = pos
		self.start_check(scanlogic.format_position(pos), transponders, slot, *scanlogic.lock_timeouts(self.settings, slot in rotor))

	def next_network(self, network):
		"""The transponders of the cable provider or terrestrial region set in the tuner."""
		self.rest = sum(len(p.transponders) for p in self.positions if isinstance(p, Network))
		for entry, text in network.skipped():
			self.skipped.append(entry)
			self.counts.append(text)
			log(text)
		if not network.transponders:
			return self.next_position()
		modes = {slot: tuner_mode(slot) for slot in network.slots}
		slot = self.allocate(network.slots)
		if slot is None:
			self.counts.append("%s: no free tuner" % network.name)
			self.unchecked.append(network.name)
			return self.next_position()
		self.modes.setdefault(slot, modes[slot])
		no_t2 = network.name == "terrestrial" and lacks_t2(slot)
		self.t2_left = network.t2_left if no_t2 else None
		log("checking %d transponders of %s on tuner %d" % (len(network.transponders), network.name, slot))
		lock, _first = scanlogic.lock_timeouts(self.settings, False)
		self.start_check(network.name, network.transponders, slot, lock, lock, network.second_tries > 0 and not no_t2)

	def start_check(self, where, transponders, slot, lock, first_lock, t2=False):
		self.where = where  # the position, or "cable"/"terrestrial"
		self.announced = []
		self.listed = transponders
		self.tuner = tuner_name(slot)
		self.pending_tsid = None
		tsid_timeout = self.settings["tsid_timeout"] if self.tsid_signal else 0
		self.check = scanlogic.TransponderCheck(transponders, lock, tsid_timeout, first_lock, scanlogic.SI_TIMEOUT, t2)
		tp = self.check.start(time.monotonic())
		if tp is None:
			return self.end_position()
		self.tune(tp)
		self.timer.start(POLL_MS, True)

	def tune(self, tp):
		self.close_reader()
		self.frontend.tune(frontend_parameters(tp))
		done, total = self.check.progress()
		lock, _first = scanlogic.lock_timeouts(self.settings, False)
		tries = self.check.second_tries_left() + sum(p.second_tries for p in self.positions if isinstance(p, Network))
		self.progress(*layout.check_progress(self.where, self.total, done + 1, total, self.rest,
			len(self.check.results), lock + max(self.settings["tsid_timeout"], scanlogic.SI_EXPECTED) + 1, tries * (lock + 1)))

	@guarded(recover=lambda self, e: self.finish(False, "error: " + error_text(e)))
	def poll(self):
		if self.abort_reason is not None and not self.finished:
			log("scan aborted: " + self.abort_reason)
			return self.finish(False, "aborted: " + self.abort_reason)
		if self.finished or self.frontend is None:
			return
		if self.pending_tsid is not None:
			tsid, onid = self.pending_tsid
			self.pending_tsid = None
			action = self.check.got_tsid(tsid, onid, time.monotonic())
			if action is not None:
				return self.act(action)
		self.poll_provider()
		status = {}
		self.frontend.getFrontendStatus(status)
		state = status.get("tuner_state")
		reported = None
		if state == "LOCKED":
			reported = {}
			self.frontend.getTransponderData(reported, False)
			if self.check.phase == "tuning":
				self.read_provider()
		self.act(self.check.poll(state, time.monotonic(), reported, status))

	def act(self, action):
		if action == "request_tsid":
			try:
				asked = self.channel.requestTsidOnid() == 0
			except Exception:  # not offered by this image
				asked = False
			if not asked:
				action = self.check.got_tsid(-1, -1, time.monotonic())
		if action == "tune":
			self.tune(self.check.current)
		if action == "done":
			return self.end_position()
		if action is not None:
			self.timer.start(POLL_MS, True)

	@guarded
	def got_tsid(self, tsid, onid):
		# Called from inside eDVBChannel::SDTready, which still uses the channel after this returns: only note the
		# answer here and handle it in the timer, never tune or free the channel from this callback.
		if self.check is not None and not self.finished:
			self.pending_tsid = (tsid, onid)
			self.timer.start(0, True)

	def try_new(self):
		"""After the transponders of the list: the frequencies providers name on this position that are not in it, on
		the same tuner, at most NEW_MAX in a scan. The channel list is not touched. -> whether there are any."""
		self.close_reader()
		todo = []
		try:
			tried = uploader.load_json(TRIED_FILE)
			positions = 1 + len(self.positions)  # what is left is shared with the positions still to come
			limit = -(-self.new_left // positions)
			if self.listed and self.listed[0]["type"] != scanlogic.SATELLITE_TYPE:
				todo = scanlogic.new_networks(self.listed, self.announced, tried, limit, t2=self.t2_left is None)
				if self.t2_left is not None:
					self.skip_t2(scanlogic.new_t2(self.listed + self.t2_left, self.announced))
			else:
				todo = scanlogic.new_frequencies(self.pos, self.listed, self.announced, tried, limit)
			if todo:
				uploader.save_json(TRIED_FILE, scanlogic.tried_now(tried, todo, time.time()))
		except Exception as e:
			log("new frequencies of the providers: %s" % error_text(e))
			todo = []
		if not todo:
			return False
		self.new_left -= len(todo)
		log("%s: trying %d frequencies the providers name that are not in the list" % (self.where, len(todo)))
		lock, _first = scanlogic.lock_timeouts(self.settings, False)
		self.check = scanlogic.TransponderCheck(todo, lock, self.settings["tsid_timeout"] if self.tsid_signal else 0, None, scanlogic.SI_TIMEOUT)
		self.new_check = True
		self.tune(self.check.start(time.monotonic()))
		self.timer.start(POLL_MS, True)
		return True

	def skip_t2(self, count):
		"""The DVB-T2 frequencies the network names, for a tuner without it: counted with those of the list (Network.skipped)."""
		if not count:
			return
		text = "%s: %d new not checked, the tuner has no DVB-T2" % (self.where, count)
		self.counts.append(text)
		log(text)
		entry = next((e for e in self.skipped if e[0] == "DVB-T2"), None)
		if entry is None:
			self.skipped.append(["DVB-T2", count, ""])
		else:
			entry[1] += count

	def end_new(self):
		"""Only what locked and named itself in the SDT counts: a tuner can lock on something that is no transponder."""
		c, self.new_check = self.check, False
		good = [r for r in c.results if r["tsid"] >= 0]
		self.results.extend(good)
		self.new_found += len(good)
		self.signal.extend((dict(e, tuner=self.tuner) if self.tuner else e, r) for e, r in c.signal if r is not None and r["tsid"] >= 0)
		self.si.extend(row for row in c.si if any(row["tsid"] == r["tsid"] for r in good))
		log("%s: %d of %d new frequencies are on the air" % (self.where, len(good), len(c.transponders)))
		self.check = None
		self.next_position()

	def end_position(self):
		if self.new_check:
			return self.end_new()
		c = self.check
		self.si.extend(getattr(c, "si", ()))
		self.results.extend(c.results)
		for entry, _result in c.signal:
			if self.tuner and entry.get("lock"):
				entry["tuner"] = self.tuner
		self.signal.extend(c.signal)
		self.total += len(c.transponders)
		self.done_positions.append(self.where)
		self.counts.append("%s: %d of %d" % (self.where, len(c.results), len(c.transponders)))
		log("%s: %d locked, %d failed, %d on another carrier" % (self.where, len(c.results), len(c.failed), len(c.other_carrier)))
		unproven = len(getattr(c, "unproven", ()))
		if unproven:
			log("%s: %d locks without an ID and without a signal do not count" % (self.where, unproven))
		if self.try_new():
			return
		self.check = None
		self.next_position()

	def fail(self, message):
		self.finish(False, message)

	def abort(self, reason):
		"""Can be called from enigma2 callbacks (standby close, record events): the work is done in the timer."""
		if not self.finished and self.abort_reason is None:
			self.abort_reason = reason
			self.timer.start(0, True)

	def tuners_back(self):
		"""Never raises."""
		try:
			for slot, mode in self.modes.items():
				if mode:
					TunerBack(self.session, slot, mode).start()
		except Exception as e:
			log("the tuner is not put back: %s" % error_text(e))

	def finish(self, ok, message=None):
		if self.finished:
			return
		self.finished = True
		try:
			self.timer.stop()
			self.free_channel()
			try:
				self.session.nav.record_event.remove(self.record_event)
			except ValueError:
				pass
			replay(self.session, self.left_standby, self.old_service, self.standby_service)
			self.tuners_back()
			text = scanlogic.format_scan(self.results)
			if ok and (self.unchecked or scanlogic.silent_positions(self.done_positions, text, last_scan())):
				# A position without a free tuner was not checked, or nothing is received any more: no success, the last
				# good scan stays (an upload would lack the position), the scheduler tries again later
				ok, message = False, ("incomplete: " if self.done_positions else "no free tuner: ") + ", ".join(self.counts)
			if ok:
				os.makedirs(WORKDIR, exist_ok=True)
				uploader.write_atomic(SCAN_FILE, text.encode("utf-8"))
				# The signal values of this scan, kept with its SHA-256: an upload sends them only with this scan.
				uploader.write_atomic(SIGNAL_FILE, scanlogic.format_signal([e for e, _r in self.signal], text, si=self.si).encode("utf-8"))
				weak = scanlogic.weak_transponders(self.signal)
				message = "%d transponders locked (%s)" % (len(self.results), ", ".join(self.counts) or "no positions")
				if weak:
					message += ", %d with little margin" % len(weak)
				if self.new_found:
					message += ", %d new" % self.new_found
				self.summary = {"found": len(self.results), "total": self.total, "positions": self.done_positions, "count": len(self.results),
					"weak": [list(w) for w in weak[:scanlogic.WEAK_SHOWN]], "weak_count": len(weak)}
				if self.skipped:
					self.summary["skipped"] = self.skipped
		except Exception as e:
			log("finishing the scan failed: %s: %s" % (type(e).__name__, e))
			ok, message = False, "finishing the scan failed: %s" % e
		finally:
			call_done(self.done, ok, message)


class FullScanJob:
	"""Full service scan (opt-in): enigma2's own scan with the network search (NIT), so transponders that are not in
	satellites.xml are found too. The scan writes its result into the channel list, so the channel files are backed up
	first and put back afterwards (also after an abort, and on the next start after a crash); the found transponders
	of the chosen positions are kept in scan.lamedb5. done(ok, message) is called at the end."""

	name = "full scan"

	def __init__(self, session, positions, settings, done, progress=None, manual=False):
		self.session = session
		self.positions = list(positions)
		self.todo = list(positions)
		self.settings = settings
		self.scanned = []
		self.failed = []
		self.skipped = []
		self.done = done
		self.progress = progress or (lambda text, percent=None: None)
		self.manual = manual
		self.scan = None
		self.pos = None
		self.tuners = set()  # the names of the tuners that scanned ("" for one without a name)
		self.reader = None  # listens along with enigma2's scan (si.py), without tuning
		self.rows = {}  # TSID -> what was broadcast with it
		self.listen_timer = eTimer()
		self.listen_timer.callback.append(self.listen)
		self.old_service = None
		self.standby_service = None  # what Standby plays when the receiver is switched on
		self.finished = False
		self.abort_reason = None
		self.timer = eTimer()
		self.timer.callback.append(self.poll)

	def start(self):
		if scanlogic.restore_pending():  # a backup of an earlier run that was not put back yet: that comes first
			ok, problems, _notes = restore_channel_list()
			if not ok:
				return self.end(False, "the channel list of an earlier full scan could not be restored: " + "; ".join(problems), restore=False)
		try:
			names = scanlogic.backup_channel_files(positions=self.positions)
		except Exception as e:
			return self.end(False, "no backup of the channel list, full scan not started: %s" % e, restore=False)
		log("%s: backup of %d channel files in %s" % (self.name, len(names), scanlogic.RESTORE_DIR))
		if self.manual and not in_standby():
			self.old_service = self.session.nav.getCurrentlyPlayingServiceOrGroup()
			self.session.nav.stopService()
		self.session.nav.record_event.append(self.record_event)
		if not self.manual:
			from Screens import Standby
			if Standby.inStandby is not None:
				Standby.inStandby.onClose.append(self.left_standby)
				# what Standby plays when the receiver is switched on, kept for replay()
				self.standby_service = getattr(Standby.inStandby, "prev_running_service", None)
		self.clear_memory()
		self.next_position()

	def clear_memory(self):
		"""The old transponders of the chosen positions are taken out of the database in memory first, so that the result
		holds exactly what this scan found (the scan itself runs without "clear before scan"); the backup brings everything
		back."""
		db = eDVBDB.getInstance()
		for pos in self.positions:
			db.removeServices(-1, -1, -1, pos)

	def transponders(self, pos):
		"""Where the scan of a position starts from."""
		return scanlogic.tune_list(pos, nimmanager.getTransponders(pos))

	def flags(self):
		return eComponentScan.scanNetworkSearch

	@guarded
	def record_event(self, service, event):
		if is_recording(self.session):
			self.abort("a recording started")

	@guarded
	def left_standby(self):
		self.abort("the receiver left standby")

	def abort(self, reason):
		if not self.finished and self.abort_reason is None:
			self.abort_reason = reason
			self.timer.start(0, True)

	def fail(self, message):
		self.end(False, message)

	def start_listening(self):
		"""enigma2 does not tell which demux its scan uses: the plugin listens to all of them. It changes nothing on them
		(not their source, no other filter), so nothing is taken from enigma2. No text when that gives nothing."""
		try:
			reader = None if unavailable_feature("provider_text") else si.Reader(si.demuxes(), single=False)
			if reader is not None and reader.ok:
				self.reader = reader
				self.listen_timer.start(POLL_MS, False)
		except Exception as e:
			log("full scan without the text of the providers: %s" % error_text(e))

	@guarded
	def listen(self):
		if self.reader is not None:
			self.reader.poll()

	def stop_listening(self):
		self.listen_timer.stop()
		reader, self.reader = self.reader, None
		if reader is None:
			return
		for tsid, rows in reader.rows.items():
			known = self.rows.setdefault(tsid, [])
			known += [r for r in rows if r not in known]
		reader.close()

	def next_position(self):
		self.stop_listening()
		self.scan = None
		if not self.todo:
			return self.finish()
		self.pos = self.todo.pop(0)
		slots, rotor, reason = slots_for(self.pos, self.settings)
		if reason:
			log("%s: %s %s" % (self.name, scanlogic.format_position(self.pos), reason))
			self.skipped.append(self.pos)
			return self.next_position()
		transponders = self.transponders(self.pos)
		for slot in slots:
			scan = eComponentScan()
			for tp in transponders:
				p = eDVBFrontendParametersSatellite()
				for key in FE_KEYS:
					setattr(p, key, tp[key])
				scan.addInitial(p)
			if scan.start(slot, self.flags(), 0) == 0:
				log("%s of %s on tuner %d: %d transponders to start from" % (self.name, scanlogic.format_position(self.pos), slot, len(transponders)))
				self.scan = scan
				self.tuners.add(tuner_name(slot))
				self.start_listening()
				self.timer.start(1000, True)
				return
		log("%s: no free tuner for %s" % (self.name, scanlogic.format_position(self.pos)))
		self.failed.append(self.pos)
		self.next_position()

	@guarded(recover=lambda self, e: self.end(False, "error: " + error_text(e)))
	def poll(self):
		if self.finished:
			return
		if self.abort_reason is not None:
			log(self.name + " aborted: " + self.abort_reason)
			self.scan = None  # frees the tuner and stops the scan
			return self.end(False, "aborted: " + self.abort_reason)
		if self.scan is None:
			return
		done = self.scan.isDone()
		if done == 1:
			if self.scan.getError():
				log("%s of %s failed (error %d)" % (self.name, scanlogic.format_position(self.pos), self.scan.getError()))
				self.failed.append(self.pos)
			else:
				self.scanned.append(self.pos)
			return self.next_position()
		self.progress(*layout.full_scan_progress(scanlogic.format_position(self.pos), len(self.positions) - len(self.todo) - 1,
			len(self.positions), self.scan.getProgress(), self.scan.getNumServices()))
		self.timer.start(1000, True)

	def finish(self):
		try:
			with open(scanlogic.ETC + "/lamedb5", encoding="utf-8", errors="replace") as f:
				text = scanlogic.extract_transponders(f.read(), self.scanned, services=True)
		except OSError as e:
			return self.end(False, "cannot read the scan result: %s" % e)
		count = sum(1 for line in text.splitlines() if line.startswith("t:"))
		# Only a scan of every position replaces the last good scan; a failed position (no free tuner, an
		# error) or one where nothing is received any more makes it incomplete: no success, nothing uploaded, the
		# scheduler tries again later
		silent = scanlogic.silent_positions([scanlogic.format_position(p) for p in self.scanned], text, last_scan())
		ok = bool(self.scanned) and not self.failed and not silent
		if ok:
			os.makedirs(WORKDIR, exist_ok=True)
			uploader.write_atomic(SCAN_FILE, text.encode("utf-8"))
			# no signal values; the tuner only when one type made the whole scan
			tuner = next(iter(self.tuners)) if len(self.tuners) == 1 else ""
			uploader.write_atomic(SIGNAL_FILE, scanlogic.format_signal([], text, tuner, si=si.rows_of_scan(text, self.rows)).encode("utf-8"))
		message = "full scan: %d transponders on %s" % (count, ", ".join(scanlogic.format_position(p) for p in self.scanned) or "no position")
		if self.scanned and not ok:
			message = "incomplete: " + message
		self.summary = {"found": count, "positions": [scanlogic.format_position(p) for p in self.scanned], "count": count}
		if self.failed:
			message += "; failed: " + ", ".join(scanlogic.format_position(p) for p in self.failed)
		if silent:
			message += "; nothing received: " + ", ".join(silent)
		if self.skipped:
			message += "; %s: %s" % (scanlogic.SKIPPED_POSITIONER, ", ".join(scanlogic.format_position(p) for p in self.skipped))
		self.end(ok, message)

	def end(self, ok, message, restore=True):
		if getattr(self, "ended", False):
			return
		self.finished = self.ended = True
		try:
			self.timer.stop()
			self.stop_listening()
			self.scan = None
			try:
				self.session.nav.record_event.remove(self.record_event)
			except ValueError:
				pass
			unwatch_standby(self.left_standby)
			if restore:
				restored, problems, notes = restore_channel_list()  # never raises
				if not restored:
					ok = False
					message += "; RESTORE FAILED: " + "; ".join(problems)
				elif notes:
					message += "; %d changes of others kept" % len(notes)
				if restored:
					ok, message = self.put_back(ok, message)
			# after the restore: the transponders of the service are in memory again
			replay(self.session, None, self.old_service, self.standby_service)
		except Exception as e:
			log("ending the full scan failed: %s: %s" % (type(e).__name__, e))
			ok, message = False, message + "; %s" % e
		finally:
			call_done(self.done, ok, message)

	def put_back(self, ok, message):
		"""The channel list of before is back, also in enigma2's memory. -> (ok, message)"""
		return ok, message


class NewChannelsJob(FullScanJob):
	"""The search for new channels after an update ("Add new channels automatically"): enigma2's service scan of only the
	new and changed transponders (batch: scanlogic.new_channels_batch), without a network search. The channel list is backed
	up and put back exactly as with the full scan; then the channels that were not in it are added
	(scanlogic.add_channels). The channels in memory stay there during the scan."""

	name = "search for new channels"

	def __init__(self, session, batch, settings, done):
		FullScanJob.__init__(self, session, sorted(batch), settings, done)
		self.batch = batch
		self.found = {}
		self.news = None  # {"names", "moved"} after a search that worked

	def start(self):
		if not scanlogic.restore_pending():
			save_channel_list()  # what only enigma2's memory has is in the backup too
		FullScanJob.start(self)

	def clear_memory(self):
		pass

	def transponders(self, pos):
		return self.batch[pos]

	def flags(self):
		return 0

	def start_listening(self):
		pass

	def finish(self):
		if not self.scanned:
			return self.end(False, "no free tuner")
		for name in scanlogic.SERVICE_FILES:
			path = os.path.join(scanlogic.ETC, name)
			if os.path.isfile(path):
				with open(path, "rb") as f:
					self.found[name] = f.read()
		self.end(True, "%d transponders searched" % sum(len(self.batch[pos]) for pos in self.scanned))

	def put_back(self, ok, message):
		if not ok:
			return ok, message
		try:
			names, moved, changed = scanlogic.add_channels(self.found, [tp for pos in self.scanned for tp in self.batch[pos]])
		except Exception as e:  # the channel list is that of before
			log("adding the new channels failed: %s" % error_text(e))
			return False, "%s; nothing added: %s" % (message, e)
		if changed:
			try:
				load_channel_list()
			except Exception as e:  # the files are complete: the next start of enigma2 reads them
				log("loading the channel list failed: %s" % error_text(e))
		self.news = {"names": names, "moved": moved}
		return ok, message + ", %d channels added" % len(names) + (", %d transponders on another frequency left alone" % moved if moved else "")


def save_channel_list():
	"""Has enigma2 write its channel list: it keeps some choices of the user (the audio track of a channel) only in memory
	until it stops. An image without this function: the files as they are. Not on a full flash: not every image checks
	whether the file was written completely before it takes the place of the old one."""
	if scanlogic.free_space(scanlogic.ETC) < scanlogic.backup_space(scanlogic.ETC):
		raise RuntimeError("not enough free space on the flash")
	save = getattr(eDVBDB.getInstance(), "saveServicelist", None)
	if save is not None:
		save()


def load_channel_list():
	db = eDVBDB.getInstance()
	db.reloadServicelist()
	db.reloadBouquets()


def unwatch_standby(left):
	from Screens import Standby
	if Standby.inStandby is not None and left in Standby.inStandby.onClose:
		Standby.inStandby.onClose.remove(left)


def replay(session, left, old_service, standby_service):
	"""At the end of a scan, with the tuner free and the channel list back: the service of before plays again.
	- a manual scan (old_service): when the receiver is on; in standby it is left for the switch-on (Standby
	  kept None, the service was stopped already);
	- a scheduled scan (standby_service): when the receiver was switched on meanwhile, Standby played its service while
	  the scan still held the tuner (or the full scan had the transponders out of memory), so nothing plays;
	  a service the user chose meanwhile is kept."""
	from Screens import Standby
	if left is not None:
		unwatch_standby(left)
	if Standby.inStandby is not None:
		if old_service is not None and getattr(Standby.inStandby, "prev_running_service", None) is None:
			Standby.inStandby.prev_running_service = old_service
		return
	if old_service is not None:
		session.nav.playService(old_service)
	elif standby_service is not None and session.nav.getCurrentlyPlayingServiceOrGroup() is None:
		log("the receiver was switched on during the scan: playing the service of before")
		session.nav.playService(standby_service)


def restore_channel_list():
	"""Puts the channel files of a full scan back and makes enigma2 load them again. Never raises: an error is a
	problem in the answer (the marker stays, so the next start tries again). -> (ok, problems, notes)"""
	try:
		if not scanlogic.restore_pending():
			return True, [], []
		positions = scanlogic.positions_to_reload()
		ok, problems, notes = scanlogic.restore_channel_files()
	except Exception as e:
		log("restore of the channel list FAILED: %s: %s" % (type(e).__name__, e))
		return False, ["%s: %s" % (type(e).__name__, e)], []
	try:
		db = eDVBDB.getInstance()
		# reloadServicelist() keeps the transponders in memory: drop those of the scanned positions (and of every
		# transponder only the scan found) first, so that memory holds exactly the restored files again.
		for pos in positions:
			db.removeServices(-1, -1, -1, pos)
		db.reloadServicelist()
		db.reloadBouquets()
	except Exception as e:
		ok = False
		problems = problems + ["reloading the channel list failed: %s" % e]
	for note in notes:
		log("channel list: " + note)
	log("channel list restored" if ok else "restore of the channel list FAILED: " + "; ".join(problems))
	return ok, problems, notes


# --- jobs shared by the screen and the scheduler ----------------------------------------------------------------

def record(key, ok, message, **extra):
	entry = dict(extra, time=int(time.time()), ok=bool(ok), message=message)
	try:
		uploader.update_json(STATE_FILE, lambda state: state.__setitem__(key, entry))
	except OSError as e:
		log("cannot save the state: %s" % e)


class ActiveJob:
	"""The one job that uses a tuner or the channel list at a time (a scan, a full scan, a tune test), started from a
	screen or by the scheduler: the scheduler waits for a manual job, and a screen does not start a second one."""

	def __init__(self):
		self.name = None

	def start(self, name):
		"""-> True when name may start (and now counts as running), False while another job runs."""
		if self.name is not None:
			return False
		self.name = name
		return True

	def end(self):
		self.name = None


active_job = ActiveJob()


def upload(file, done, settings=None):
	"""Uploads file in a thread; done(ok, message) in the main thread. settings: the upload settings to use (those on
	the screen), default the saved ones."""
	chosen = upload_settings(settings if settings is not None else read_conf()[0])

	def work():
		s = chosen
		lines = []
		with uploader.JobLock():  # one run at a time, also against the command line
			return uploader.run(s, file, out=lines.append, tool="plugin", conf=CONF)

	def success(r):
		try:
			if r["unchanged"]:
				message = "unchanged, nothing uploaded (%d transponders)" % r["count"]
				result = "unchanged"
			else:
				message = uploader.result_text(r)
				result = (("pr_opened" if r.get("pr_created") else "pr_updated") if r.get("pr_url") else
					"pr_needed" if r.get("pr_open_url") else "uploaded")
			record("upload", True, message, count=r["count"], result=result, url=r.get("pr_url") or r.get("pr_open_url") or "")
			ok = True
		except Exception as e:
			ok, message = False, "%s: %s" % (type(e).__name__, e)
			log("upload: " + message)
		call_done(done, ok, message)

	def failure(f):
		try:
			message = uploader.message_of(f.value) if isinstance(f.value, uploader.UploadError) else "%s: %s" % (type(f.value).__name__, f.value)
			record("upload", False, message)
		except Exception as e:
			message = "%s: %s" % (type(e).__name__, e)
		call_done(done, False, message)

	d = threads.deferToThread(work)
	d.addCallback(success)
	d.addErrback(failure)
	d.addErrback(lambda f: log("upload: %s" % f.value))


def scan(session, done, progress=None, manual=False, sections=None):
	"""Starts the transponder check of the configured positions. -> the ScanJob, or None (done was called).
	sections: the settings to use (those on the screen), default the saved ones."""
	upload_s, saved = read_conf()
	sections = saved if sections is None else sections
	settings = scanlogic.scan_settings(sections.get("scan"))
	part = "full" if settings["source"] == "full" else "scan"
	reason = unavailable(part)
	if reason:
		record("scan", False, reason)
		done(False, reason)
		return None
	available = [pos for pos, name in configured_satellites()]
	positions = [p for p in settings["positions"] if p in available] or available
	if settings["source"] != "full":
		positions = positions + shared_networks(uploader.normalize(upload_s))
	if not positions:  # saved like the other failures: the status screen and the self-test show it
		message = "no satellites configured for the tuners"
		record("scan", False, message)
		done(False, message)
		return None
	name = "the full scan" if settings["source"] == "full" else "the quick scan"
	if not active_job.start(name):
		message = "%s is running; try again later" % active_job.name
		done(False, message)
		return None

	def finished(ok, message):
		active_job.end()
		try:
			record("scan", ok, message, **(getattr(job, "summary", None) or {}))
		except Exception as e:
			log("cannot save the scan result: %s" % e)
		done(ok, message)

	try:
		job = (FullScanJob if settings["source"] == "full" else ScanJob)(session, positions, settings, finished, progress, manual)
	except Exception:
		active_job.end()
		raise
	try:
		job.start()
	except Exception as e:  # ends the job: tuner free, channel list back, done called
		log("starting the scan failed: " + error_text(e))
		job.fail("error: " + error_text(e))
	return job


def new_channels_batch(state, settings):
	"""scanlogic.new_channels_batch of what waits in state: only positions that a tuner may be used for."""
	def listed(pos):
		slots, _rotor, reason = slots_for(pos, settings)
		return None if reason or not slots else scanlogic.tune_list(pos, nimmanager.getTransponders(pos))
	return scanlogic.new_channels_batch((state.get(uploader.NEW_CHANNELS) or {}).get("queue") or [], listed)


def update_new_channels(fn):
	"""Changes the part "new_channels" of state.json: fn(entry)."""
	def merge(state):
		entry = state.setdefault(uploader.NEW_CHANNELS, {})
		fn(entry)
	uploader.update_json(STATE_FILE, merge)


def without_rows(entry, rows, now=None):
	"""Takes rows out of the queue; now: they were searched then, so they are not searched again."""
	entry["queue"] = [row for row in entry.get("queue") or [] if row not in rows]
	if now is not None:
		entry.setdefault("searched", {}).update((uploader.new_transponder_key(row), int(now)) for row in rows)


def search_new_channels(session, batch, rows, settings, done):
	"""Starts the search for new channels (NewChannelsJob). The try is counted in state.json before it starts, so that a
	crash of enigma2 or a power cut can not make it start over and over. -> the job, or None (done was called)."""
	if not active_job.start("the search for new channels"):
		done(False, "%s is running; try again later" % active_job.name)
		return None

	def started(entry):
		entry["tries"] = int(entry.get("tries") or 0) + 1
		entry["next_at"] = int(time.time()) + scanlogic.new_channels_wait(entry["tries"])
		entry["running"] = True

	def finished(ok, message):
		active_job.end()

		def note(entry):
			now = int(time.time())
			entry.update(running=False, last={"time": now, "ok": bool(ok), "message": message})
			if ok:
				without_rows(entry, [row for row in rows if row[0] % 3600 in job.scanned], now)
				entry["tries"] = 0
				entry["next_at"] = now + scanlogic.NEW_CHANNELS_WAIT if entry["queue"] else 0
				changes.keep_channel_news(entry, job.news, now)
			elif entry.get("tries", 0) >= scanlogic.NEW_CHANNELS_TRIES:
				log("the search for new channels was stopped %d times: given up" % entry["tries"])
				without_rows(entry, rows, now)
				entry["tries"] = 0
		try:
			update_new_channels(note)
		except Exception as e:
			log("cannot save the search for new channels: %s" % error_text(e))
		done(ok, message)

	try:
		update_new_channels(started)
		job = NewChannelsJob(session, batch, settings, finished)
	except Exception:
		active_job.end()
		raise
	try:
		job.start()
	except Exception as e:  # ends the job: tuner free, channel list back, done called
		log("starting the search for new channels failed: " + error_text(e))
		job.fail("error: " + error_text(e))
	return job


def take_channels_back():
	"""Takes the channels back that the plugin added, except those in a bouquet or a timer. -> how many."""
	save_channel_list()
	count = scanlogic.take_channels_back()
	load_channel_list()
	update_new_channels(lambda entry: entry.pop("news", None))
	log("%d channels taken back" % count)
	return count


def expected_duration(settings):
	"""Upper bound in seconds of a scan with these [scan] settings (timers within it make a scan wait)."""
	if settings["source"] == "lamedb":
		return 120
	positions = settings["positions"] or [x[0] for x in configured_satellites()]
	count = sum(len(nimmanager.getTransponders(p)) for p in positions)
	second_tries = 0
	if settings["source"] != "full":
		networks = shared_networks(uploader.normalize(read_conf()[0]))
		count += sum(len(n.transponders) for n in networks)
		second_tries = sum(n.second_tries for n in networks)
	duration = scanlogic.scan_duration(count, settings["lock_timeout"], settings["tsid_timeout"], full=settings["source"] == "full",
		si_timeout=0 if unavailable_feature("provider_text") else scanlogic.SI_EXPECTED, second_tries=second_tries)
	if settings["positioner"]:  # the dish may turn before the first transponder of every position
		duration += scanlogic.POSITIONER_LOCK_TIMEOUT * len(positions)
	return duration


def manual_scan_problem(session, settings):
	"""Why a scan started on the TV must wait ('' when it may start): a recording, or a timer that starts within the
	expected duration of the scan (the full scan takes the channels of the scanned positions out of memory)."""
	ok, reason = scanlogic.may_run(time.time(), True, is_recording(session), timer_begins(session), expected_duration(settings), manual=True)
	return "" if ok else reason


def manual_scan_refusal(session, source, sections):
	"""Why a scan can not be started on the TV now: (text, MessageBox type), or None."""
	if (scheduler is not None and scheduler.busy) or active_job.name is not None:
		return _("The scheduled job is running; try again later."), MessageBox.TYPE_INFO
	if is_recording(session):
		return _("A recording is running; try again when it has finished."), MessageBox.TYPE_ERROR
	waits = manual_scan_problem(session, scanlogic.scan_settings(sections.get("scan")))
	if waits:
		return _("Not started: %(reason)s.") % {"reason": layout.wait_reason(waits)}, MessageBox.TYPE_ERROR
	reason = unavailable("full" if source == "full" else "scan")
	if reason:
		reason = layout.failure_reason(reason) or layout.translated(reason)
		return reason[0].upper() + reason[1:] + ".", MessageBox.TYPE_ERROR
	return None


def box_tuners():
	try:
		return uploader.tuner_deliveries()
	except Exception as e:
		log("tuners: %s" % e)
		return set()


def update_satellites(done, force=False, source=None, temporary_all=False):
	"""Downloads and installs the satellites.xml of the results branch in a thread and, on a box with a cable or
	terrestrial tuner (and its switch on), cables.xml and terrestrial.xml as well, with the same checks.
	done(ok, message, installed, deviation, results): ok and message of satellites.xml; installed: any file was
	installed (one GUI restart loads them all); deviation: the numbers (uploader.deviation_details, with "file": the
	kind) of the first file that differs too much from the one on the box and was not installed (only a person can
	decide to install it anyway, with force; the scheduled job never forces), else None; results: per file
	{"kind", "ok", "message", "action", "networks"/"satellites", "transponders", "deviation"}.
	force: True (satellites.xml, as before) or the kind of the file to install anyway. temporary_all: the full lists
	this once, whatever the choice of the lists (to set up a new tuner, region or provider)."""
	forced = {"satellites"} if force is True else {force} if force else set()
	try:
		lists = lists_context(temporary_all)
	except Exception as e:  # the full lists as before
		log("lists per country: %s" % e)
		lists = None

	def work():
		s, sections = read_conf()
		sat = layout.sat_settings(sections)
		kinds = ["satellites"] + layout.network_kinds(sat, box_tuners())
		results = []
		search = {"queue_new": True} if sat["new_channels"] else {}  # what the search for new channels has to do
		# After an installation the tool also saves what changed (changes.json of the repository, or "replaces your
		# image's satellites.xml" on the first installation) for "what's new".
		with uploader.JobLock():  # one run at a time, also against the command line
			for kind in kinds:
				lines = []
				try:
					if kind == "satellites":
						r = uploader.update_satellites(s, source=source or sat["source"], state_path=STATE_FILE,
							out=lines.append, force=kind in forced, changes_path=CHANGES_FILE, lists=lists, **search)
					else:
						r = uploader.update_network(kind, s, source=source or sat["source"], state_path=STATE_FILE,
							out=lines.append, force=kind in forced, tuners={layout.tuner_for(kind)}, lists=lists)
					if lists is not None:
						uploader.remember_lists(lists, r, STATE_FILE)
					message = next((l for l in lines if l.startswith("installed ") or l.startswith("unchanged")), lines[-1] if lines else r["action"])
					results.append({"kind": kind, "ok": True, "message": message, "action": r["action"],
						"satellites": r.get("satellites"), "networks": r.get("networks"), "transponders": r.get("transponders")})
				except uploader.UploadError as e:
					details = None
					if isinstance(e, uploader.SatellitesDeviation):
						details = dict(getattr(e, "details", None) or {}, file=kind)
					results.append({"kind": kind, "ok": False, "message": str(e), "action": "", "deviation": details,
						"temporary": isinstance(e, (uploader.TemporaryError, uploader.Busy))})
				except Exception as e:  # one file must not stop the others
					results.append({"kind": kind, "ok": False, "message": "%s: %s" % (type(e).__name__, e), "action": ""})
		return results

	def success(results):
		try:
			now = int(time.time())

			def note(state):
				for x in results:
					if not x["ok"] or x["action"] != "installed":
						uploader.note_update(state, x["kind"], x["ok"], x["message"], now)
			uploader.update_json(STATE_FILE, note)
		except Exception as e:
			log("satellites.xml update: cannot save the state: %s" % e)
		primary = results[0]
		installed = any(x["ok"] and x["action"] == "installed" for x in results)
		deviation = next((x["deviation"] for x in results if x.get("deviation") is not None), None)
		for x in results[1:]:
			log("%s update: %s" % (layout.network_file(x["kind"]), x["message"]))
		call_done(done, primary["ok"], primary["message"], installed, deviation, results)
		selftest_after_update()

	def failure(f):
		try:
			message = uploader.message_of(f.value) if isinstance(f.value, uploader.UploadError) else "%s: %s" % (type(f.value).__name__, f.value)
			uploader.update_json(STATE_FILE, lambda state: state.__setitem__("satellites",
				dict(state.get("satellites") or {}, time=int(time.time()), ok=False, message=message)))
		except Exception as e:
			message = "%s: %s" % (type(e).__name__, e)
		# Another run held the lock (Busy) or a reason that may pass: the scheduled job tries again.
		temporary = isinstance(f.value, (uploader.TemporaryError, uploader.Busy))
		call_done(done, False, message, False, None,
			[{"kind": "satellites", "ok": False, "message": message, "action": "", "temporary": True}] if temporary else [])
		selftest_after_update()

	d = threads.deferToThread(work)
	d.addCallback(success)
	d.addErrback(failure)
	d.addErrback(lambda f: log("satellites.xml update: %s" % f.value))


def token_fingerprint(token):
	"""The first 16 hex digits of the SHA-256 of the token: no secret (it can not be turned back into the token), only
	to know that the GitHub user saved in state.json still belongs to the current token."""
	import hashlib
	return hashlib.sha256(token.encode("utf-8")).hexdigest()[:16]


LOGIN_KEY = "github_login"  # state.json: {"login": the GitHub user, "token_fingerprint": token_fingerprint(token)}


def cached_login(token):
	"""The GitHub user of the token, as last asked from the API (state.json), or '' when not known for this token."""
	if not token:
		return ""
	entry = scanlogic.load_state(STATE_FILE).get(LOGIN_KEY) or {}
	return entry.get("login", "") if entry.get("token_fingerprint") == token_fingerprint(token) else ""


def remember_login(token, login):
	try:
		entry = {"login": str(login)[:39], "token_fingerprint": token_fingerprint(token)}
		uploader.update_json(STATE_FILE, lambda state: state.__setitem__(LOGIN_KEY, entry))
	except OSError as e:
		log("cannot save the GitHub user: %s" % e)


def refresh_login(token, then=lambda: None):
	"""Asks GitHub for the user of the token in a thread and keeps it (for "Signed in as ..."); then() afterwards."""
	def found(login):
		remember_login(token, login)
		then()
	d = threads.deferToThread(uploader.github_user, token)
	d.addCallback(found)
	d.addErrback(lambda f: log("GitHub user of the token: %s" % f.value))


def whats_new_date(c):
	"""'13-12': the date of changes.json (its "generated" day, else when it was saved), '' without changes."""
	if not c:
		return ""
	try:
		return layout.list_date(c.get("generated")) or layout.date_text(os.path.getmtime(CHANGES_FILE))
	except OSError:
		return ""


def current_state():
	"""state.json for the status lines and the self-test, with "active" saved when enigma2 restarted since the last
	installation or restore of satellites.xml (also after a restart from the menu or a reboot)."""
	try:
		return uploader.refresh_satellites_active(STATE_FILE)
	except Exception as e:
		log("cannot check whether enigma2 restarted: %s" % e)
		return scanlogic.load_state(STATE_FILE)


def restart_when(sat, now=None):
	"""The window of a waiting GUI restart for the status lines ("" without a window). sat: [satellites] settings."""
	return scanlogic.chance_text(scanlogic.restart_chance(time.time() if now is None else now, sat))


def window_choices(*current):
	"""The choices of a window field: the usual values and the ones in the settings file."""
	values = sorted(set(scanlogic.WINDOW_CHOICES) | {int(v) for v in current})
	return [(str(v), layout.window_label(v)) for v in values]


def catch_up_choices(*current):
	"""The choices of "Catch up a missed time": the usual windows, and "own setting" while the two of the file differ."""
	out = window_choices(*current)
	if len({int(v) for v in current}) > 1:
		out.append(("own", _(layout.WINDOW_OWN)))
	return out


def other_jobs():
	"""Names of the jobs of enigma2 and other plugins that run now (Components.Task.job_manager: a settings backup, a
	software update, an EPG import ...): a GUI restart in standby waits for them. [] when the image can not tell."""
	try:
		from Components.Task import job_manager
		return [str(getattr(job, "name", "") or job) for job in (job_manager.getPendingJobs() or [])]
	except Exception:
		return []


def restart_gui(to_standby, session=None):
	"""Restarts the GUI so that enigma2 reads satellites.xml (and cables.xml, terrestrial.xml) again, not the whole box.
	Asked on the screen (session given): through enigma2's own TryQuitMainloop, which checks recordings and running
	jobs and asks itself; the next start sees that enigma2 restarted (current_state)."""
	if session is not None and not to_standby:
		try:
			from Screens.Standby import TryQuitMainloop
			log("restarting the GUI to load the new satellites.xml (TryQuitMainloop)")
			open_screen(session, None, TryQuitMainloop, 3)
			return
		except ImportError:
			pass
	try:
		uploader.mark_satellites_active(STATE_FILE)
	except OSError as e:  # a full flash: the restart still loads the files; the next start sees that (current_state)
		log("cannot save the state before the GUI restart: %s" % e)
	if to_standby:
		try:
			with open(RESTART_MARKER, "w") as f:
				f.write(str(int(time.time())))
		except OSError as e:
			log("cannot write %s: %s" % (RESTART_MARKER, e))
	if quitMainloop is None:
		log("cannot restart the GUI on this image; the new satellites.xml is read at the next start")
		return
	log("restarting the GUI to load the new satellites.xml")
	quitMainloop(3)


# --- back to standby after a GUI restart made in standby ---------------------------------------------------------
# enigma2 does not remember standby over a GUI restart: it starts in normal operation, and on OpenATV the start itself
# (Navigation) sends the HDMI-CEC wake-up to the TV. So the plugin prepares the start very early (autostart, before
# Navigation exists): the CEC wake-up is skipped, and standby comes back the way enigma2 itself enters standby at a
# start after a timer wake-up: a notification that the InfoBar opens as soon as it runs, before anyone could use
# the box. That standby skips the CEC messages too: a TV that is used with another input is not switched off.

restore_standby = False  # this start follows a GUI restart the plugin made in standby
quiet_standby_opened = False


def take_restart_marker(marker=None, now=None):
	"""True (once) when the plugin restarted the GUI in standby a moment ago; the marker is removed either way."""
	marker = marker or RESTART_MARKER
	try:
		age = (time.time() if now is None else now) - os.path.getmtime(marker)
		os.remove(marker)
	except OSError:
		return False
	return -60 < age < RESTART_MARKER_AGE


def has_tv_in_standby():
	"""OpenATV's own way to skip the HDMI-CEC messages once (Screens.Standby.TVinStandby, None until Navigation runs, and
	the power-up file). OpenPLi and OpenViX have neither: there the plugin does it itself (cec_silent_start,
	cec_silent_standby)."""
	try:
		from Screens import Standby
		return hasattr(Standby, "TVinStandby")
	except Exception:
		return True


CEC_WAKING = (0x04, 0x0d, 0x82, 0x44, 0x70, 0x36)  # image/text view on, active source, a power key, audio on, standby
cec_woke_tv = False  # this start already sent the HDMI-CEC wake-up before the plugin could stop it


def cec_instance():
	"""The HdmiCec object of the image, None when there is none (OpenViX: also with HDMI-CEC off) or it is not loaded."""
	module = sys.modules.get("Components.HdmiCec")
	return getattr(getattr(module, "HdmiCec", None), "instance", None)


def cec_start_woke(cec):
	"""Whether HdmiCec sent its wake-up when it was created: OpenViX at every start, OpenPLi with "handle deep standby
	events" on. The wake-up starts the repeat timer, which can not have run out: the main loop does not run yet."""
	try:
		c = config.hdmicec
		if not c.enabled.value or not (c.control_tv_wakeup.value or c.report_active_source.value or c.control_receiver_wakeup.value):
			return False
		if int(c.repeat_wakeup_timer.value or 0):
			return bool(cec.repeat.isActive())
		return hasattr(cec, "sendWakeupMessages") or c.handle_deepstandby_events.value == "yes"
	except Exception as e:
		log("HDMI-CEC: cannot tell whether the TV was switched on: %s" % error_text(e))
		return True  # then the standby messages go out as usual: a TV that was woken does not stay on


def cec_silent_start():
	"""Without OpenATV's power-up file: HdmiCec sends its wake-up while it is created, on OpenPLi when its module is
	imported. When the plugin is first, it imports it with the messages that switch a TV or amplifier held back. When it was
	created before (OpenViX: always, StartEnigma does it before the plugins), the wake-up is out already."""
	global cec_woke_tv
	if "Components.HdmiCec" in sys.modules:
		cec = cec_instance()
		cec_woke_tv = cec is not None and cec_start_woke(cec)
		if cec_woke_tv:
			log("HDMI-CEC: this image switched the TV on at the start of the GUI, before the plugin")
		return
	driver = getattr(enigma, "eHdmiCEC", None)
	send = getattr(driver, "sendMessage", None)

	def held_back(self, address, cmd, *args):
		if cmd not in CEC_WAKING:
			return send(self, address, cmd, *args)
	try:
		if send is not None:
			driver.sendMessage = held_back
		__import__("Components.HdmiCec")
	except Exception as e:
		log("HDMI-CEC not available: %s" % e)
	finally:
		if send is not None:
			driver.sendMessage = send
	cec = cec_instance()
	if cec is None:
		return
	try:
		cec.repeat.stop()  # the wake-up again after some seconds
		cec.queue[:] = [m for m in cec.queue if m[1] not in CEC_WAKING]  # with a minimum time between the messages
	except Exception as e:
		log("cannot hold the HDMI-CEC messages back: %s" % error_text(e))


def cec_silent_standby(screen):
	"""Without TVinStandby: the standby messages of HdmiCec are left out for this one standby. HdmiCec still notes the
	standby, so the TV is switched on as usual when the box is. When this start woke the TV, they are sent: they
	switch it off again."""
	cec = cec_instance()
	if cec is None or cec_woke_tv or not hasattr(cec, "standbyMessages"):
		return

	@guarded
	def normal():
		cec.__dict__.pop("standbyMessages", None)

	def silent(*args, **kwargs):
		normal()
		log("HDMI-CEC: standby without switching the TV off")
	cec.standbyMessages = silent
	screen.onClose.append(normal)


def keep_tv_off(path=None):
	"""Asks enigma2's HDMI-CEC to skip the TV wake-up of this start once. HdmiCec writes "False" to the file when it
	is created, so it is created first (normally Navigation does that a moment later; there is only one)."""
	if not has_tv_in_standby():  # no file there: OpenWebif takes it as a sign that the image knows it
		cec_silent_start()
		return
	try:
		__import__("Components.HdmiCec")  # only to be sure it exists: it creates the power-up file itself
	except Exception as e:
		log("HDMI-CEC not available: %s" % e)
	path = path or POWERUP_WITHOUT_TV
	try:
		with open(path, "w") as f:
			f.write("True")
	except OSError as e:
		log("cannot write %s: %s" % (path, e))


def wake_tv_again(path=None):
	"""With "handle deep standby events" off, OpenATV sends no wake-up at the start, so the power-up file still
	said "True" and the first switch-on by the user left the TV off. Once the quiet standby is there it is not needed."""
	path = path or POWERUP_WITHOUT_TV
	try:
		with open(path) as f:
			if f.read().strip() != "True":
				return
		with open(path, "w") as f:
			f.write("False")
	except OSError:
		pass  # no file: nothing to skip


def skip_cec_once():
	"""The next standby without HDMI-CEC messages (enigma2's own "standby without switching the TV off")."""
	try:
		from Screens import Standby
		tv = getattr(Standby, "TVinStandby", None)
		if tv is not None and hasattr(tv, "skipHdmiCecNow"):
			tv.skipHdmiCecNow(True)
	except Exception as e:
		log("cannot skip the HDMI-CEC messages: %s" % e)


def quiet_standby_screen():
	"""enigma2's Standby screen that leaves the TV alone (opened by the InfoBar as a notification)."""
	from Screens import Standby as StandbyModule

	class Standby(StandbyModule.Standby):
		def __init__(self, session):
			global quiet_standby_opened
			quiet_standby_opened = True
			skip_cec_once()
			StandbyModule.Standby.__init__(self, session)
			if has_tv_in_standby():
				wake_tv_again()
			else:  # before its first exec, in which HdmiCec hears of the standby
				cec_silent_standby(self)
	return Standby


def return_to_standby(session):
	"""At the session start after a GUI restart made in standby: standby before the box is ever used."""
	global standby_timer
	try:
		session.nav.skipWakeup = True  # what enigma2 sets itself when it enters standby at a start
	except Exception:
		pass
	try:
		from Tools import Notifications
		Notifications.AddNotification(quiet_standby_screen())
	except Exception as e:
		log("cannot queue standby: %s" % e)

	@guarded
	def check():  # only when the notification never ran (no InfoBar?): not after someone switched the box on
		if not quiet_standby_opened and not in_standby():
			log("standby notification did not run; opening standby")
			open_screen(session, None, quiet_standby_screen())
	standby_timer = eTimer()
	standby_timer.callback.append(check)
	standby_timer.start(15000, True)


def restoring_standby():
	"""True while this start still has to go back to standby (the first question waits)."""
	return restore_standby and not quiet_standby_opened


@guarded
def autostart(reason, **kwargs):
	"""Called by enigma2 while it reads the plugins, before the session and Navigation exist."""
	global restore_standby
	if reason == 1:  # enigma2 stops, or the package was removed: its settings are saved without the plugin from now on
		apply_uninstall()
		return
	if reason == 0 and not restore_standby and take_restart_marker():
		restore_standby = True
		log("GUI restarted in standby: starting in standby without waking the TV")
		keep_tv_off()


class Scheduler:
	"""Runs the scheduled job (scan and/or upload) when it is due, the receiver is in standby, nothing records and no
	timer starts within the scan window. It never stays busy for good: every step ends in a finally, and a watchdog
	frees it when a job did not end within its time (BUSY_MIN or twice the expected duration)."""

	BUSY_MIN = 3 * 3600

	def __init__(self, session):
		self.session = session
		self.job = None
		self.busy = False
		self.busy_until = 0
		self.generation = 0
		try:
			if scanlogic.restore_pending():  # enigma2 stopped during a full scan: the channel list comes back first
				ok, problems, notes = restore_channel_list()
				if ok and (scanlogic.load_state(STATE_FILE).get(uploader.NEW_CHANNELS) or {}).get("running"):
					update_new_channels(lambda entry: entry.update(running=False))
					log("the search for new channels was interrupted; channel list restored")
				else:
					record("scan", False, "aborted: full scan interrupted; channel list restored" if ok else
						"aborted: full scan interrupted; RESTORE FAILED: " + "; ".join(problems))
			else:
				removed = scanlogic.clean_backup()  # a backup without a pending restore is no longer needed
				if removed:
					log("removed the old backup of a full scan (%d files)" % removed)
		except Exception as e:  # never stop the GUI start for this; the marker stays for the next start
			log("restore at start failed: %s: %s" % (type(e).__name__, e))
		self.started = time.time()  # the scheduler starts with enigma2 (sessionstart)
		self.timer = eTimer()
		self.timer.callback.append(self.check)
		self.timer.startLongTimer(scanlogic.first_check_delay(in_standby()))
		config.misc.standbyCounter.addNotifier(self.standby_changed, initial_call=False)

	@guarded
	def standby_changed(self, element):
		# shortly after going to standby, but not in the first minutes after the start (scanlogic.START_DELAY)
		self.timer.startLongTimer(int(scanlogic.standby_check_delay(time.time() - self.started)))

	def start_busy(self, duration, now=None):
		"""Marks the scheduler busy for a job of about duration seconds. now: time.monotonic(), as the clock of the box can
		be set during the job. -> the generation of this job."""
		now = time.monotonic() if now is None else now
		self.generation += 1
		self.busy = True
		self.busy_until = now + max(self.BUSY_MIN, 2 * duration)
		return self.generation

	def idle(self, generation=None):
		if generation is None or generation == self.generation:
			self.busy = False
			self.job = None

	def current(self, generation):
		"""False (with a log line) for a callback of a job the watchdog already gave up on."""
		if generation != self.generation or not self.busy:
			log("late answer of a scheduled job that was given up on: ignored")
			return False
		return True

	def watchdog(self, now):
		"""now: time.monotonic(). -> True when the scheduler is still busy with a job within its time."""
		if not self.busy:
			return False
		if now < self.busy_until:
			return True
		log("scheduled job did not end in time: the scheduler is free again")
		job, self.job = self.job, None
		self.generation += 1  # its later answers are ignored
		self.busy = False
		if job is not None:
			try:
				job.abort("did not end in time")
			except Exception as e:
				log("cannot abort the job: %s" % e)
		return False

	@guarded
	def check(self):
		self.timer.startLongTimer(CHECK_INTERVAL)
		apply_uninstall()
		now = time.time()
		try:  # the tuner setup may have changed since the start
			save_tuner_positions()
		except Exception as e:
			log("cannot save the tuner positions: %s" % e)
		if self.watchdog(time.monotonic()):
			return
		try:
			self.run_due(now)
		except Exception as e:  # a broken check must not stop the next ones, nor leave the scheduler busy
			log("scheduled check failed: %s: %s" % (type(e).__name__, e))
			self.idle()

	def run_due(self, now):
		if active_job.name is not None:
			log("scheduled check waits: %s is running" % active_job.name)
			return
		if scanlogic.clock_wrong(now):
			log("scheduled check waits: " + uploader.clock_text(now))
			return
		_unused, sections = read_conf()
		settings = scanlogic.scan_settings(sections.get("scan"))
		state = scanlogic.load_state(STATE_FILE)
		if self.activate_satellites(now) or self.satellites_due(now, sections, state) or self.lists_follow_tuners(now, sections, state) \
				or self.lists_put_back(now, sections, state) or self.new_channels_due(now, sections, state):
			return
		if not layout.plugin_settings(sections)["contribute"]:  # without [scan] (a broken file) the schedule is the default
			return
		if not scanlogic.is_due(now, settings, state.get("scheduled", 0)) or scanlogic.waits_for_retry(state, now):
			return
		duration = expected_duration(settings)
		ok, reason = scanlogic.may_run(now, in_standby(), is_recording(self.session), timer_begins(self.session), duration)
		if not ok:
			log("scheduled job waits: " + reason)
			return
		if settings["source"] == "lamedb" and not settings["upload"]:
			# The box's channel list is only sent with "Send right after the scan" on (switched on with Yes
			# on the TV); this scheduled time counts as done
			uploader.update_json(STATE_FILE, lambda current: scanlogic.job_started(current, now, settings))
			log("scheduled job: nothing sent, \"Send right after the scan\" is off")
			return
		gen = self.start_busy(duration)
		uploader.update_json(STATE_FILE, lambda current: scanlogic.job_started(current, now, settings))
		if settings["source"] == "lamedb":
			upload(uploader.LAMEDB, lambda ok, message: self.finished(ok, message, gen))
		else:
			self.job = scan(self.session, lambda ok, message: self.scanned(ok, message, settings, gen))

	def scanned(self, ok, message, settings, gen=None):
		gen = self.generation if gen is None else gen
		if not self.current(gen):
			return
		self.job = None
		if not ok and str(message).startswith("aborted:"):
			self.try_again(message)
		elif not ok and (str(message).startswith("incomplete:") or "no free tuner" in str(message)):
			# A tuner was busy (or a position failed): tried again in the same slot, after a wait
			self.try_again(message, retry_at=time.time() + scanlogic.RETRY_WAITS[0])
		try:
			s = upload_settings(read_conf()[0])
			if ok and settings["upload"] and uploader.settings_problem(s):
				record("upload", False, "not uploaded: " + uploader.settings_problem(s))
				return self.finished(ok, message + "; not uploaded: " + uploader.settings_problem(s), gen)
			if ok and settings["upload"]:
				return upload(SCAN_FILE, lambda ok2, message2: self.finished(ok2, message2, gen))
		except Exception as e:
			log("after the scan: %s: %s" % (type(e).__name__, e))
		self.finished(ok, message, gen)

	def try_again(self, message, retry_at=None):
		"""An aborted scan (a recording started, the box was switched on) is tried again in the same slot; an
		incomplete one (no free tuner) after retry_at."""
		try:
			again = []
			uploader.update_json(STATE_FILE, lambda state: again.append(scanlogic.job_aborted(state, retry_at=retry_at)))
			if again[0]:
				log("scheduled job will be tried again (%s)" % message)
			else:
				log("scheduled job aborted %d times: next try at the next scheduled time" % scanlogic.MAX_TRIES_PER_SLOT)
		except Exception as e:
			log("cannot mark the scheduled job for another try: %s: %s" % (type(e).__name__, e))

	def finished(self, ok, message, gen=None):
		gen = self.generation if gen is None else gen
		if not self.current(gen):
			return
		log("scheduled job %s: %s" % ("done" if ok else "failed", message))
		# satellites.xml (with cables.xml and terrestrial.xml) has its own schedule ([satellites], satellites_due)
		self.idle(gen)

	def satellites_done(self, ok, message, installed, deviation=None, results=None, gen=None, retry=None):
		gen = self.generation if gen is None else gen
		if not self.current(gen):
			return
		log("satellites.xml update %s: %s" % ("done" if ok else "failed", message))
		# Retried when any file failed for a reason that may pass, also when satellites.xml itself was fine.
		if retry is not None and any(not x.get("ok") and x.get("temporary") for x in results or []):
			self.retry_satellites(retry)
		self.idle(gen)
		if installed:
			try:
				self.activate_satellites(time.time())
			except Exception as e:
				log("GUI restart for the new satellites.xml: %s" % e)

	def satellites_due(self, now, sections, state):
		"""The satellites.xml update on its own schedule ([satellites]), in standby only. -> True when it started. A
		download that failed for a reason that may pass (network, rate limit, server error) is tried again after
		15, 30 and 60 minutes (scanlogic.RETRY_WAITS), within the window."""
		sat = layout.sat_settings(sections)
		if not layout.sat_is_due(now, sat, state.get("satellites_scheduled", 0)):
			return False
		if scanlogic.waits_for_retry(state, now, "satellites_scheduled"):
			return False
		ok, reason = scanlogic.may_run(now, in_standby(), is_recording(self.session), timer_begins(self.session), 300)
		if not ok:
			log("satellites.xml update waits: " + reason)
			return False
		uploader.update_json(STATE_FILE, lambda current: scanlogic.job_started(current, now, sat, "satellites_scheduled"))
		gen = self.start_busy(300)
		update_satellites(lambda *a, **k: self.satellites_done(*a, gen=gen, retry=now))
		return True

	def lists_follow_tuners(self, now, sections, state):
		"""The lists per country and position follow the tuner setup: after a change of the tuners (a new region,
		provider or position), the next check in standby updates the lists again, also when the results did not change,
		when the lists are updated automatically or a list of chosen countries or positions is installed. -> True when
		it started."""
		if not isinstance(state.get("lists"), dict):
			return False
		filtered = any((state.get(k) or {}).get("selection", "all") != "all" for k in uploader.FILE_KINDS)
		if layout.sat_settings(sections)["schedule"] == "off":
			# without automatic updates a list that something else replaced stays as it is (lists_put_back)
			if not filtered or any(regionchoice.list_replaced(k, state, uploader.network_target(k)) for k in regionchoice.KINDS):
				return False
		try:
			ctx = lists_context()
			if not uploader.tuners_changed(ctx, STATE_FILE) or state["lists"].get("tried") == ctx["fingerprint"]:
				return False  # unchanged, or already tried for this setup (a failed try waits for the schedule)
		except Exception as e:
			log("lists per country: %s" % e)
			return False
		ok, reason = scanlogic.may_run(now, in_standby(), is_recording(self.session), timer_begins(self.session), 300)
		if not ok:
			log("lists after a change of the tuners wait: " + reason)
			return False
		log("the tuner setup changed: the lists are updated again")
		uploader.update_json(STATE_FILE, lambda current: current.setdefault("lists", {}).__setitem__("tried", ctx["fingerprint"]))
		gen = self.start_busy(300)
		update_satellites(lambda *a, **k: self.satellites_done(*a, gen=gen))
		return True

	def lists_put_back(self, now, sections, state):
		"""A cables.xml or terrestrial.xml of this project that something else replaced or removed (a settings package, a
		flash) while a tuner uses a region or provider of it: installed again at the next check in standby, once per
		replacement, when the lists are updated automatically. -> True when it started."""
		sat = layout.sat_settings(sections)
		if sat["schedule"] == "off":
			return False
		for kind in layout.network_kinds(sat, box_tuners()):
			target = uploader.network_target(kind)
			if not (state.get("regions") or {}).get(kind) or not regionchoice.list_replaced(kind, state, target):
				continue
			found = regionchoice.fingerprint(target)
			if (state.get("lists_put_back") or {}).get(kind) == found:
				continue  # tried for this file: the next scheduled update does it
			ok, reason = scanlogic.may_run(now, in_standby(), is_recording(self.session), timer_begins(self.session), 300)
			if not ok:
				log("%s was replaced; installing it again waits: %s" % (uploader.file_name(kind), reason))
				return False
			log("%s was replaced by something else: the lists are updated again" % uploader.file_name(kind))
			uploader.update_json(STATE_FILE, lambda current: current.setdefault("lists_put_back", {}).__setitem__(kind, found))
			gen = self.start_busy(300)
			update_satellites(lambda *a, **k: self.satellites_done(*a, gen=gen))
			return True
		return False

	def new_channels_due(self, now, sections, state):
		"""With "Add new channels automatically" on: searches the new and changed transponders of the last updates, once
		enigma2 has read the new list, by the same rules as a scan. -> True when it started."""
		entry = state.get(uploader.NEW_CHANNELS)
		if not layout.sat_settings(sections)["new_channels"] or not isinstance(entry, dict) or not entry.get("queue"):
			return False
		# a time further away than the longest wait was saved while the clock stood in the future
		if now < int(entry.get("next_at") or 0) <= now + scanlogic.NEW_CHANNELS_WAIT or uploader.satellites_pending(STATE_FILE):
			return False
		reason = unavailable("full")
		if reason:
			log("search for new channels: %s" % reason)
			return False
		settings = scanlogic.scan_settings(sections.get("scan"))
		batch, rows, dropped = new_channels_batch(state, settings)
		if dropped:
			log("search for new channels: %d transponders left out (no tuner for them, or not in the list any more)" % len(dropped))
			update_new_channels(lambda current: without_rows(current, dropped))
		if not batch:
			return False
		duration = len(rows) * scanlogic.NEW_CHANNELS_SECONDS + 300
		if settings["positioner"]:
			duration += scanlogic.POSITIONER_LOCK_TIMEOUT * len(batch)
		ok, reason = scanlogic.may_run(now, in_standby(), is_recording(self.session), timer_begins(self.session), duration)
		if not ok:
			log("search for new channels waits: " + reason)
			return False
		gen = self.start_busy(duration)
		self.job = search_new_channels(self.session, batch, rows, settings, lambda ok, message: self.new_channels_done(ok, message, gen))
		return True

	def new_channels_done(self, ok, message, gen):
		if self.current(gen):
			log("search for new channels %s: %s" % ("done" if ok else "failed", message))
			self.idle(gen)

	def retry_satellites(self, started):
		"""A scheduled download failed for a reason that may pass: due again after a wait, at most
		scanlogic.SAT_MAX_TRIES tries a slot."""
		try:
			again = []

			def note(state):
				tries = int(state.get("satellites_scheduled_tries") or 1)
				again.append(scanlogic.job_aborted(state, "satellites_scheduled", started + scanlogic.retry_wait(tries),
					scanlogic.SAT_MAX_TRIES))
			uploader.update_json(STATE_FILE, note)
			log("satellites.xml update will be tried again later" if again[0] else
				"satellites.xml update failed %d times: next try at the next scheduled time" % scanlogic.SAT_MAX_TRIES)
		except Exception as e:
			log("cannot mark the satellites.xml update for another try: %s" % error_text(e))

	def activate_satellites(self, now):
		"""A new satellites.xml (or cables.xml, terrestrial.xml: one restart for all) waits for a GUI restart: restart when the same rules as for a scan allow it (standby, no
		recording, no timer soon) and, with a window in [satellites], only within that window; otherwise the file waits
		for the next window (or a restart by the user, which uses it as well). -> True when the GUI restarts."""
		if not uploader.satellites_pending(STATE_FILE) or unavailable("restart"):
			return False
		_unused, sections = read_conf()
		sat = layout.sat_settings(sections)
		if not scanlogic.in_window(now, sat):
			log("new satellites.xml waits for a GUI restart in the next window: " + scanlogic.chance_text(scanlogic.restart_chance(now, sat), day=True))
			return False
		ok, reason = scanlogic.may_run(now, in_standby(), is_recording(self.session), timer_begins(self.session), 120)
		if not ok:
			log("new satellites.xml waits for a GUI restart: " + reason)
			return False
		if paused_in_standby():
			log("new satellites.xml waits for a GUI restart: a paused recording or timeshift goes on after standby")
			return False
		jobs = other_jobs()
		if jobs:
			log("new satellites.xml waits for a GUI restart: a job is running (%s)" % ", ".join(jobs)[:200])
			return False
		restart_gui(True)
		return True


scheduler = None
standby_timer = None


# --- the region or provider of the tuners after a change of the lists (regionchoice.py, docs/plugin/region-choice.md) ---

REGION_START_MS = 3000  # after the start: Navigation and its recordings are there
REGION_RETRY_MS = 60000  # while something records, streams, scans or has the tuner setup open
REGION_NOTICE = "region_notice"  # state.json: the lines not shown yet (standby)
TUNER_SCREENS = ("Screens.ServiceScan", "Screens.ScanSetup", "Screens.Satconfig")
region_choice = None


def region_element(slot, kind):
	"""The setting of enigma2 with the region or provider of a tuner, in either form of the keys, or None."""
	for path in regionchoice.ATTRIBUTES[kind]:
		item = slot
		try:
			for name in path:
				item = getattr(item, name)
			if hasattr(item, "saved_value") and hasattr(item, "choices"):
				return item
		except (AttributeError, KeyError):
			continue
	return None


def region_loaded(kind):
	"""The names of the list enigma2 has loaded, in its order."""
	return [x[0] for x in getattr(nimmanager, "terrestrialsList" if kind == "terrestrial" else "cablesList", None) or ()]


def region_in_use(slot, kind):
	"""False when this reception of the tuner is switched off."""
	try:
		return getattr(slot, regionchoice.ATTRIBUTES[kind][0][0], slot).configMode.value != "nothing"
	except (AttributeError, KeyError):
		return True


def region_confirmed(slot, kind):
	"""True when the user confirmed the setup of this tuner (OpenATV remembers that), so that the first entry of the
	list, which enigma2 does not write to its settings, is a choice too."""
	try:
		return bool(getattr(slot, regionchoice.ATTRIBUTES[kind][0][0]).settingsConfigured.value) and region_in_use(slot, kind)
	except (AttributeError, KeyError):
		return False


def save_settings_of_enigma2():
	from Components.config import configfile
	configfile.save()


def apply_uninstall():
	"""The package was removed while enigma2 runs (prerm: regionchoice.uninstall): the names of before go into the
	settings enigma2 has in memory, or it would write the converted ones back when it stops."""
	path = os.path.join(WORKDIR, regionchoice.UNINSTALL)
	if not os.path.exists(path):
		return
	names = uploader.load_json(path)
	os.remove(path)
	for kind in regionchoice.KINDS:
		for slot, name in (names.get(kind) or {}).items():
			element = region_element(config.Nims[int(slot)], kind) if int(slot) < len(config.Nims) else None
			if element is not None:
				element.saved_value = name  # not the value: the loaded list does not have the name
	save_settings_of_enigma2()
	log("the plugin was removed: the tuners have the regions or providers of before again")


class RegionChoice:
	"""At every start: the region or provider of every tuner against the loaded list; a name that is not in it is
	converted (regionchoice.decide) when nothing records, streams or scans. enigma2 uses the new value at once. Only
	this setting changes: channels, bouquets and timers do not know the region."""

	def __init__(self, session):
		self.session = session
		self.asking = False
		self.timer = eTimer()
		self.timer.callback.append(self.check)
		self.timer.start(REGION_START_MS, True)

	def busy(self):
		"""Why a tuner setting must not change now, or ""."""
		if is_recording(self.session):
			return "a recording or stream runs"
		if active_job.name is not None:
			return "%s is running" % active_job.name
		stack = [x[0] if isinstance(x, tuple) else x for x in getattr(self.session, "dialog_stack", None) or ()]
		for screen in stack + [getattr(self.session, "current_dialog", None)]:
			if any(c.__module__ in TUNER_SCREENS for c in type(screen).__mro__):
				return "a scan or the tuner configuration is open"
		return ""

	def tuners(self):
		"""(kind, slot number as text, setting, loaded names, slot) of every tuner with such a setting."""
		for kind in regionchoice.KINDS:
			loaded = region_loaded(kind)
			for number, slot in enumerate(config.Nims if loaded else ()):
				element = region_element(slot, kind)
				if element is not None:
					yield kind, str(number), element, loaded, slot

	@guarded
	def check(self):
		"""Decides and converts; tried again a minute later while something runs."""
		saved = current_state().get("regions") or {}
		entries, changes_made, lines, suggestions = {k: {} for k in regionchoice.KINDS}, [], [], []
		tables = {}
		for kind, number, element, loaded, slot in self.tuners():
			table = tables.setdefault(kind, regionchoice.load_table(WORKDIR, kind))
			before = (saved.get(kind) or {}).get(number)
			tuner = chr(ord("A") + int(number))
			if (before or {}).get("chosen") in loaded:  # the answer to the question
				entries[kind][number] = {k: v for k, v in before.items() if k != "chosen"}
				changes_made.append((element, before["chosen"]))
				log("tuner %s: %r is chosen" % (tuner, before["chosen"]))
				continue
			name, entry = regionchoice.decide(element.saved_value, loaded, before, table, region_confirmed(slot, kind))
			if entry is None:
				if kind == "terrestrial" and region_in_use(slot, kind):
					new = table.whole_country((guessed_country() or "").lower(), set(loaded))
					suggestions += [{"tuner": tuner, "how": "suggestion", "old": "", "new": new}] if new else []
				continue
			entries[kind][number] = entry
			if name is not None:
				changes_made.append((element, name))
				lines.append({"kind": kind, "tuner": tuner, "how": entry.get("how", regionchoice.SAME),
					"old": element.saved_value or (before or {}).get("current", ""), "new": name})
			elif entry.get("missing") and not (before or {}).get("missing"):
				lines.append({"kind": kind, "tuner": tuner, "how": "missing", "old": entry["current"], "new": ""})
			element.save_forced = True  # also the first entry of a list is written: it is another region in the next list
		if changes_made:
			reason = self.busy()
			if reason:
				log("the region or provider of a tuner changes later: " + reason)
				self.timer.start(REGION_RETRY_MS, True)
				return
		# a kind whose list is not loaded (the tuner was switched off or taken out) keeps what was remembered
		entries = {k: entries[k] if region_loaded(k) else saved.get(k) or {} for k in regionchoice.KINDS}

		def note(state):
			state["regions"], state["region_suggestions"] = entries, suggestions
			if lines:
				# the question tells the same about a split region
				told = [x for x in lines if x["how"] != regionchoice.SPLIT]
				state[REGION_NOTICE] = regionchoice.merge_notes(state.get(REGION_NOTICE) or [], told)
		if (entries, suggestions) != (saved, current_state().get("region_suggestions") or []) or lines:
			try:  # before the settings change: without the old name there is no exact way back
				uploader.update_json(STATE_FILE, note)
			except OSError as e:  # a full disk
				log("the regions or providers of the tuners are looked at later: %s" % e)
				self.timer.start(REGION_RETRY_MS, True)
				return
		if changes_made:
			self.convert(changes_made)
		for line in lines:
			log("tuner %(tuner)s: %(old)r -> %(new)r (%(how)s)" % line)
		self.tell()

	def convert(self, items):
		"""Sets the names and saves the settings of enigma2. The lists per country follow a change of the tuners
		(Scheduler.lists_follow_tuners): this one is no change of the user."""
		try:
			followed = not uploader.tuners_changed(lists_context(), STATE_FILE)
		except Exception as e:
			log("lists per country: %s" % e)
			followed = False
		for element, name in items:
			element.save_forced = True
			element.value = name
			element.save()
		save_settings_of_enigma2()
		if followed and current_state().get("lists"):
			uploader.remember_lists(lists_context(), None, STATE_FILE)

	def tell(self):
		"""The note and the question, when somebody can see them: not in standby (then when the box is switched on)."""
		if in_standby() or restoring_standby():
			return
		from Tools import Notifications
		state = current_state()
		if state.get(REGION_NOTICE):
			text = "\n".join(layout.selftest_text(selftest.region_line(x)) for x in state[REGION_NOTICE])
			Notifications.AddNotification(MessageBox, text, MessageBox.TYPE_INFO, timeout=30)
			uploader.update_json(STATE_FILE, lambda current: current.pop(REGION_NOTICE, None) and None)
		if self.asking:
			return
		for kind, slots in (state.get("regions") or {}).items():
			for number, entry in slots.items():
				if entry.get("ask"):
					self.asking = True
					self.ask(kind, number, entry)
					return

	def ask(self, kind, number, entry):
		from Screens.ChoiceBox import ChoiceBox
		from Tools import Notifications
		texts = {"tuner": chr(ord("A") + int(number)), "old": entry.get("other", ""), "new": entry["current"]}
		choices = [(name, name) for name in entry["ask"]] + [(_(layout.REGION_LATER) % texts, None)]

		@guarded
		def answered(choice):
			self.asking = False
			self.answered(kind, number, choice[1] if choice else None)
		Notifications.AddNotificationWithCallback(answered, ChoiceBox, title=textwrap.fill(_(layout.REGION_QUESTION) % texts, 45),  # one line would be cut off
			list=choices)

	def answered(self, kind, number, name):
		"""The answer is kept first, and set (check) when nothing runs, if need be after a restart."""
		def note(state):
			entry = ((state.get("regions") or {}).get(kind) or {}).get(number)
			if entry:
				state["regions"][kind][number] = dict(regionchoice.answer(entry, name), **({"chosen": name} if name else {}))
		uploader.update_json(STATE_FILE, note)
		self.check()


def start_region_choice(session):
	global region_choice
	try:
		os.remove(os.path.join(WORKDIR, regionchoice.UNINSTALL))  # of an earlier removal: the package is back
	except OSError:
		pass
	region_choice = RegionChoice(session)




# --- settings page in OpenWebif and GitHub sign-in --------------------------------------------------------------

def spawn(fn, *args):
	threading.Thread(target=fn, args=args, daemon=True).start()


web_keys = webconfig.Keys()
github_signin = webconfig.GitHubSignIn(CONF)
def web_report(facts):
	"""For the phone page: the self-test as a report and the new-issue link (in a thread; facts: selftest_facts(),
	collected on the main thread when the request came in)."""
	results, s = run_selftest(facts)
	text = selftest.report_markdown(results, s)
	try:
		selftest.write_report(text)
	except OSError as e:
		log("cannot write the report: %s" % e)
	return text, selftest.issue_url(uploader.upstream(s), report_title(results), selftest.report_fields(results, s))


def report_title(results):
	"""The title of the issue: "Receiver problem: <image>" (the image line is no private data)."""
	return "Receiver problem: %s" % next((t for st, a, t in results if a == "image"), "plugin %s" % uploader.package_version())


SELFTEST_PENDING = "selftest_pending"  # state.json: an update ended, its self-test has not finished yet (GUI restart)
SELFTEST_NOTIFIED = "selftest_notified"  # state.json: the keys of the failures the notice was shown for
SELFTEST_NOTICE = "selftest_notice"  # state.json: the keys of a notice that has not been shown yet (standby, GUI restart)
_notice_queued = []  # the keys of the notice in enigma2's notification queue (lost at a GUI restart, as this list)


SELFTEST_DELAY_MS = 5000  # after the update has settled (its notices, a GUI restart that may come first)
SELFTEST_START_DELAY_MS = 60000  # at the start: the network may not be up yet
_selftest_timer = []


def selftest_after_update(delay=SELFTEST_DELAY_MS):
	"""After every update of the lists (scheduled or by hand), also a failed one: the self-test runs quietly (a few
	seconds later, then in a thread) and saves its JSON in the private folder (selftest.write_json); with "Report
	problems" on and a FAIL the box shows one notice with the QR code of the report (selftest.report_notice). Nothing is
	sent anywhere. When a GUI restart for the new list comes first, it runs after the next start (SELFTEST_PENDING)."""
	try:
		uploader.update_json(STATE_FILE, lambda state: state.__setitem__(SELFTEST_PENDING, int(time.time())))
		timer = eTimer()
		timer.callback.append(run_selftest_after_update)
		timer.start(delay, True)
		_selftest_timer[:] = [timer]  # kept, or the timer is gone before it fires
	except Exception as e:
		log("self-test after the update: %s" % error_text(e))


@guarded
def run_selftest_after_update():
	facts = selftest_facts()  # enigma2: on the main thread

	def work():
		results, s = run_selftest(facts)
		data = selftest.to_json(results, s, trigger="update")
		selftest.write_json(data)
		return data

	@guarded
	def done(data):
		_unused, sections = read_conf()
		enabled = layout.sat_settings(sections)["report_problems"]
		standby = in_standby()
		holder = {}

		def note(state):
			state.pop(SELFTEST_PENDING, None)
			show, keys = selftest.report_notice(enabled, data, state.get(SELFTEST_NOTIFIED))
			if show:
				# remembered as shown only when the report screen has opened (report_notice_shown); until then it
				# waits here, for standby and for a GUI restart before the InfoBar came (show_waiting_report_notice)
				state[SELFTEST_NOTICE] = keys
			else:
				state[SELFTEST_NOTIFIED] = keys
				state.pop(SELFTEST_NOTICE, None)
			holder["keys"] = keys if show else None
		uploader.update_json(STATE_FILE, note)
		log("self-test after the update: %s" % data.get("status"))
		if holder.get("keys") and not standby:
			queue_report_notice(holder["keys"], data)

	d = threads.deferToThread(work)
	d.addCallback(done)
	d.addErrback(lambda f: log("self-test after the update failed: %s" % f.value))


def selftest_if_pending():
	"""At the start: the self-test of an update that a GUI restart interrupted (SELFTEST_PENDING, at most a day old)."""
	started = current_state().get(SELFTEST_PENDING)
	if isinstance(started, int) and 0 <= time.time() - started < 86400:
		selftest_after_update(SELFTEST_START_DELAY_MS)


def show_report_notice(data=None, keys=None):
	"""The one notice of a failed self-test after an update: the report screen with the QR code (the phone page with
	the full report, or the short GitHub link). From the saved JSON, already scrubbed. keys: the keys of its failures,
	remembered when the screen opens (report_notice_shown). -> whether it was queued."""
	data = data or selftest.load_json()
	if not data:
		return False
	results = [(r.get("status"), r.get("area"), r.get("text", "")) for r in data.get("results") or ()]
	s, _sections = read_conf()
	text = selftest.report_markdown(results, s)
	try:
		selftest.write_report(text)
	except OSError as e:
		log("cannot write the report: %s" % e)
	url = selftest.qr_issue_url(uploader.upstream(s), report_title(results), results, s)
	try:
		# enigma2's notification queue opens it when the InfoBar is in front (not in the middle of another screen)
		from Tools import Notifications
		Notifications.AddNotification(ReportScreen, url, text, list(keys) if keys else True)
	except ImportError:
		log("self-test: no notification queue, the notice is not shown")
		return False
	return True


def queue_report_notice(keys, data=None):
	"""The notice in enigma2's queue, once per GUI session for the same failures."""
	if _notice_queued == list(keys):
		return
	if show_report_notice(data, keys):
		_notice_queued[:] = list(keys)


def report_notice_shown(keys):
	"""The report screen of the notice has opened: from now on the same failures give no notice (selftest_notified)."""
	keys = list(keys)

	def mark(state):
		state[SELFTEST_NOTIFIED] = keys
		if state.get(SELFTEST_NOTICE) == keys:
			state.pop(SELFTEST_NOTICE, None)
	uploader.update_json(STATE_FILE, mark)
	del _notice_queued[:]


def show_waiting_report_notice():
	"""At the start and when the box leaves standby: the notice that has not been shown yet (SELFTEST_NOTICE), from the
	saved self-test. Without that (a reboot emptied /tmp) it is dropped; the next update shows it."""
	if in_standby():
		return
	keys = current_state().get(SELFTEST_NOTICE)
	if not keys:
		return
	data = selftest.load_json()
	if not data:
		uploader.update_json(STATE_FILE, lambda state: state.pop(SELFTEST_NOTICE, None))
		return
	queue_report_notice(keys, data)


def openwebif_config():
	try:
		return config.OpenWebif
	except Exception:
		return None


class WebConfirm:
	"""Asks on the TV whether a change from the web page (mode "confirm", see webconfig) may be applied: a MessageBox
	with exactly what changes, default No. It waits while the receiver is in standby and is asked as soon as it is
	switched on; a change that expires or is replaced closes the question."""

	def __init__(self):
		self.session = None
		self.dialog = None
		self.shown = None
		self.deadline = 0
		self.timer = None

	def start(self, session):
		self.session = session
		self.timer = eTimer()
		self.timer.callback.append(self.check)
		self.check()

	def poke(self):
		"""Called by the page (from the web server's thread of the main loop) when a change waits."""
		if self.timer is not None:
			self.timer.start(200, True)

	@guarded
	def check(self):
		item = web.pending.waiting()
		if self.dialog is not None and (item is None or item["id"] != self.shown):
			dialog, self.dialog = self.dialog, None
			try:
				dialog.close(None)  # replaced or expired: the answer to it is ignored
			except Exception:
				pass
		if item is not None and self.dialog is None and self.session is not None and not in_standby():
			self.shown = item["id"]
			self.deadline = item["expires"]
			text = _("Apply these changes made on the web page of Channel Lists Update?") + "\n\n" + "\n".join(item["lines"])
			remaining = max(1, int(item["expires"] - time.monotonic()))
			try:
				self.dialog = open_screen(self.session, guarded(lambda answer, ident=item["id"]: self.answered(ident, answer)),
					MessageBox, text, MessageBox.TYPE_YESNO, default=False, timeout=remaining)
			except Exception as e:
				log("cannot ask on the TV: %s" % e)
		if item is not None and self.timer is not None:
			self.timer.start(3000, True)

	def answered(self, ident, answer):
		if ident == self.shown:
			self.dialog = None
		meaning = webconfig.tv_answer(answer, self.deadline, time.monotonic())
		if meaning is None:
			return
		if meaning == "timeout":  # the MessageBox ran out (its default is No): expired, not refused
			web.pending.expire(ident)
			log("change from the web page not confirmed in time")
			return
		try:
			if web.confirm(ident, meaning == "yes"):
				log("change from the web page confirmed on the TV and applied")
		except Exception as e:
			log("applying the confirmed change failed: %s" % e)


web_confirm = WebConfirm()
web = webconfig.WebConfig(CONF, web_keys, satellites=lambda: configured_satellites(), github=github_signin, spawn=spawn,
	report=lambda facts=None: web_report(facts), facts=lambda: selftest_facts(), changes_file=CHANGES_FILE,
	auth=lambda secure: webconfig.openwebif_auth(openwebif_config(), secure), standby=in_standby,
	on_pending=lambda: web_confirm.poke(), login=lambda token: cached_login(token), country=lambda: guessed_country(),
	tuners=lambda: uploader.tuner_deliveries(), upload_state=lambda: current_state().get("upload") or {},
	changes_state=lambda: scanlogic.load_state(STATE_FILE),
	dishes=lambda: box_dishes())
web_registered = False


def render_page(request, later):
	"""The answer to a request of the web server: the body, or later (twisted's NOT_DONE_YET) when a thread has work first."""
	args = {}
	for k, values in (request.args or {}).items():
		name = k.decode("utf-8", "replace") if isinstance(k, bytes) else k
		args[name] = [v.decode("utf-8", "replace") if isinstance(v, bytes) else v for v in values]
	method = request.method.decode() if isinstance(request.method, bytes) else request.method
	headers = {}
	for name in ("host", "origin", "referer", "cookie"):
		value = request.getHeader(name)
		if value is not None:
			headers[name] = value.decode("utf-8", "replace") if isinstance(value, bytes) else value
	try:
		secure = bool(request.isSecure())
	except Exception:
		secure = False

	def start(answer):
		status, out, body = answer
		request.setResponseCode(status)
		webconfig.apply_headers(request, out)
		return body

	gone = []

	def finish(answer):
		if not gone:  # the browser is still there
			request.write(start(answer))
			request.finish()

	def failed(f):
		log("settings page: %s" % f.value)
		finish(web.respond(500, webconfig.esc("Error: %s" % f.value)))

	answer = web.handle(method, args, headers, secure)
	if not isinstance(answer, webconfig.Work):
		return start(answer)
	request.notifyFinish().addErrback(lambda f: gone.append(True))
	d = threads.deferToThread(answer.fn)
	d.addCallback(answer.then)
	d.addCallback(finish)
	d.addErrback(failed)  # also of then() and of building the page: without an answer the browser waits for ever
	d.addErrback(lambda f: log("settings page: no answer possible: %s" % f.value))
	return later


def register_web():
	"""Adds /channellistsupdate to OpenWebif (when it is installed). OpenWebif starts its web server in its own sessionstart,
	which runs after this one (weight 100), and then adds every registered child to its root; its authentication
	wraps the root, so it covers this page too. -> True when registered."""
	try:
		from Plugins.Extensions.WebInterface.WebChilds.Toplevel import addExternalChild
		from twisted.web import resource, server
	except ImportError:
		log("OpenWebif not found: no settings page")
		return False

	class SettingsPage(resource.Resource):
		isLeaf = True

		def render(self, request):
			return render_page(request, server.NOT_DONE_YET)

	try:
		ok = addExternalChild((webconfig.PATH, SettingsPage(), webconfig.TITLE, uploader.package_version(), True))
	except Exception as e:
		log("cannot register the settings page: %s" % e)
		return False
	log("settings page registered at /%s" % webconfig.PATH)
	return bool(ok)


def box_ip():
	"""IPv4 address of the first network adapter that is up, else the address used for the default route."""
	try:
		from Components.Network import iNetwork
		for adapter in iNetwork.getAdapterList():
			ip = iNetwork.getAdapterAttribute(adapter, "ip")
			if iNetwork.getAdapterAttribute(adapter, "up") and ip and list(ip) != [0, 0, 0, 0]:
				return "%d.%d.%d.%d" % tuple(ip)
	except Exception:
		pass
	try:
		sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
		sock.connect(("192.0.2.1", 9))  # no packet is sent
		ip = sock.getsockname()[0]
		sock.close()
		return ip
	except OSError:
		return "127.0.0.1"


def openwebif_value(name, default):
	try:
		return getattr(config.OpenWebif, name).value
	except Exception:
		return default


def scale():
	return 1.5 if getDesktop(0).size().width() >= 1920 else 1.0


class QrScreen(Screen):
	"""A QR code with text next to it; subclasses fill in the texts and update them with tick()."""

	report = False  # the report screen: a taller text box, no status lines

	def __init__(self, session, title):
		Screen.__init__(self, session)
		f = scale()
		s = lambda v: int(v * f)
		t = layout.qr_text_box(self.report, f)
		self.qr_size = s(380)
		self.qr_path = os.path.join(uploader.private_dir(), "qr-%d.png" % id(self))
		self.skin = """<screen name="ChannelListsUpdateQr" position="center,center" size="%d,%d" title="%s">
		<widget name="qr" position="%d,%d" size="%d,%d" alphatest="off" />
		<widget name="code" position="%d,%d" size="%d,%d" font="Regular;%d" halign="center" valign="center" />
		<widget name="text" position="%d,%d" size="%d,%d" font="Regular;%d" />
		<widget name="status" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#ffcc00" />
		<widget source="key_red" render="Label" position="%d,%d" size="%d,%d" backgroundColor="#9f1313" font="Regular;%d" halign="center" valign="center" />
		</screen>""" % (s(980), s(520), title, s(20), s(20), self.qr_size, self.qr_size,
			s(420), s(20), s(540), s(70), s(44),
			t["x"], t["y"], t["width"], t["height"], t["font"],
			s(420), s(365) if not self.report else s(460), s(540), s(90) if not self.report else 1, s(20),
			s(20), s(470), s(212), s(35), s(18))
		self.setTitle(title)
		self["qr"] = Pixmap()
		self["code"] = Label("")
		self["text"] = Label("")
		self["status"] = Label("")
		self["key_red"] = StaticText(_("Close"))
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions"], {"cancel": self.close, "ok": self.close, "red": self.close}, -1)
		self.qr_text = None
		self.timer = eTimer()
		self.timer.callback.append(self.tick)
		self.onLayoutFinish.append(self.started)
		self.onClose.append(self.cleanup)

	def set_qr(self, text):
		if text == self.qr_text or self["qr"].instance is None:
			return
		self.qr_text = text  # also after an error: not tried again every second
		if not text:
			self["qr"].hide()
			return
		try:
			qrimage.write_png(self.qr_path, text, size=self.qr_size)
		except Exception as e:  # /tmp full, a text too long for a QR code: the text next to it still helps
			log("QR code: %s" % error_text(e))
			self["qr"].hide()
			return
		self["qr"].instance.setPixmapFromFile(self.qr_path)
		self["qr"].show()

	@guarded
	def started(self):
		self.tick()
		self.timer.start(1000, False)

	@guarded
	def tick(self):
		pass

	@guarded
	def cleanup(self):
		self.timer.stop()
		try:
			os.remove(self.qr_path)
		except OSError:
			pass


class PhoneSetupScreen(QrScreen):
	"""QR code of the settings page with a fresh key; the key is valid while this screen is open (at most 10 min)."""

	SAVED_SECONDS = 5  # a save ends the link: the screen says so before it closes

	def __init__(self, session):
		QrScreen.__init__(self, session, _("Set up from your phone"))
		self.key = web_keys.issue()
		port = openwebif_value("port", 80)
		self.url = webconfig.page_url(box_ip(), port, self.key)
		self.stamp = conf_stamp()
		self.saved_until = 0
		text = _("Scan the code with your phone (on the same network as the receiver) or open this address:\n\n%(url)s\n\n"
			"Fill in the settings there and press Save. The link works while this screen is open, at most 10 minutes.") % {"url": self.url}
		text += " " + _("The link works for one phone and one save.")  # webconfig.LINK_ONCE
		if openwebif_value("auth", False):
			text += " " + _("OpenWebif asks for the user name and password of the receiver.")
		self["text"].setText(text)
		self.onClose.append(web_keys.revoke)

	@guarded
	def started(self):
		self.set_qr(self.url)
		QrScreen.started(self)

	@guarded
	def tick(self):
		left = web_keys.remaining()
		stamp = conf_stamp()
		if stamp != self.stamp:  # saved (again) from the phone: note the time once
			self.stamp = stamp
			self.saved_text = _("Settings saved from the phone (%(time)s).") % {"time": scanlogic.clock_time(time.time())}
			self.saved_until = time.monotonic() + self.SAVED_SECONDS
		status = getattr(self, "saved_text", "")
		if not left and time.monotonic() >= self.saved_until:  # never left open over live TV: the screen closes when its link has expired
			self.close()
			return
		elif not status:
			status = _("Waiting for the phone ... (%(time)s left)") % {"time": "%d:%02d" % (left // 60, left % 60)}
		self["status"].setText(status)


class ForkSyncScreen(QrScreen):
	"""The fork is behind, "Do it myself": the link to the fork on github.com as text and QR code, with what to press there; OK or
	GREEN closes with True (try again), RED with False."""

	def __init__(self, session, url):
		QrScreen.__init__(self, session, _(layout.FORK_SELF))
		f = scale()
		s = lambda v: int(v * f)
		self.skin = self.skin.replace("</screen>", '<widget source="key_green" render="Label" position="%d,%d" size="%d,%d" '
			'backgroundColor="%s" font="Regular;%d" halign="center" valign="center" />\n\t\t</screen>'
			% (s(242), s(470), s(212), s(35), BUTTON_COLOURS["green"], s(18)))
		self.url = url
		self["key_green"] = StaticText(_(layout.TRY_AGAIN))
		self["text"].setText(layout.fork_self_text(url))
		self["fork_actions"] = ActionMap(["OkCancelActions", "ColorActions"], {"ok": self.again, "green": self.again,
			"cancel": self.back, "red": self.back}, -2)

	@guarded
	def again(self):
		self.close(True)

	@guarded
	def back(self):
		self.close(False)

	@guarded
	def started(self):
		self.set_qr(self.url)
		QrScreen.started(self)


# --- setup screens ----------------------------------------------------------------------------------------------
#
# Main screen: a status line and one line per part (layout.SCREENS); OK opens its own screen. The layout of every
# screen (which lines, in which group) comes from layout.rows, which is tested without enigma2.

# yellow darker than the usual #a08000: white text on it has a contrast of at least 4.5:1
BUTTON_COLOURS = {"red": "#9f1313", "green": "#1f771f", "yellow": "#7a6200", "blue": "#18188b"}


def skin(name="ChannelListsUpdateSetup", colors=layout.COLORS, intro=0, progress=False):
	"""The list, under it the explanation of the selected line (grey, like enigma2's setup screens), the status block
	and the colour buttons. The grey widget is not called "description": ConfigListScreen of OpenViX and OpenPLi fills a
	widget of that name itself, OpenViX a moment later, and that emptied it. colors: the colour buttons the screen can
	show; only those are drawn, and a button without a text is hidden (no empty coloured boxes). intro: the height of a
	text above the list (the consent screen). HelpWindow: where enigma2 puts the help of the number keys while a text
	field is edited (else it covers the top left of the list)."""
	f = scale()
	s = lambda v: int(v * f)
	keys = "".join('\n\t<widget name="key_%s" position="%d,%d" size="%d,%d" backgroundColor="%s" font="Regular;%d" halign="center" valign="center" />'
		% (c, s(10 + 222 * i), s(530), s(212), s(35), BUTTON_COLOURS[c], s(18)) for i, c in enumerate(layout.COLORS) if c in colors)
	box = layout.skin_boxes(intro)
	top = '\n\t<widget name="intro" position="%d,%d" size="%d,%d" font="Regular;%d" />' % (s(10), s(10), s(880), s(intro), s(18)) if intro else ""
	if progress:  # the progress bar of a scan, at the foot of the status block
		keys += '\n\t<widget name="progress" position="%d,%d" size="%d,%d" borderWidth="1" />' % (s(10), s(box["status_y"] + box["status"] - 12), s(880), s(10))
	return """<screen name="%s" position="center,center" size="%d,%d" title="Channel Lists Update">%s
	<widget name="config" position="%d,%d" size="%d,%d" %s scrollbarMode="showOnDemand" />
	<widget name="explanation" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#bbbbbb" />
	<widget name="status" position="%d,%d" size="%d,%d" font="Regular;%d" />
	<widget name="HelpWindow" position="%d,%d" size="%d,%d" />%s
	</screen>""" % ((name, s(900), s(580), top, s(10), s(10 + intro), s(880), s(box["list"] - intro), layout.list_style(f))
		+ (s(10), s(box["description_y"]), s(layout.DESCRIPTION_WIDTH), s(box["description"]), s(layout.DESCRIPTION_FONT))
		+ (s(10), s(box["status_y"]), s(880), s(box["status"]), s(17)) + help_window_position(f) + (s(1), s(1)) + (keys,))


def help_window_position(f):
	"""Where the help of the number keys goes: enigma2 moves it to the position of the HelpWindow widget as if that
	were a position on the whole screen, so the window's own place (centred) is added. It ends up at the lower right of
	the list, which is empty on the screens with text fields, instead of over the description."""
	width, height = (1920, 1080) if f > 1 else (1280, 720)
	return (int((width - 900 * f) / 2 + 405 * f), int((height - 580 * f) / 2 + 145 * f))


def header_text(label):
	"""A group heading: in capitals, without the old "--- ---"."""
	return label.upper()


def set_buttons(screen, texts):
	"""The texts of the colour buttons; a button without a text is hidden."""
	for color in layout.COLORS:
		widget = screen["key_" + color]
		widget.setText(texts.get(color, ""))
		try:
			widget.show() if texts.get(color) else widget.hide()
		except Exception:  # not shown yet, or a stand-in in the tests
			pass


def masked_token_class(base, text_base):
	"""A token field that never shows the token: dots also while it is edited (enigma2's ConfigPassword shows the text
	while the field is selected). base: ConfigPassword, text_base: ConfigText of the image."""
	class MaskedToken(base):
		def getMulti(self, selected):
			multi = list(text_base.getMulti(self, selected))
			if len(multi) >= 2:
				multi[1] = layout.masked(multi[1])
			return tuple(multi)

		def getHTML(self, id):
			return layout.masked(self.value)

		def onSelect(self, session):
			text_base.onSelect(self, session)
			self.hidden = True

	return MaskedToken


CONF_WATCH_MS = 2000  # how often an open setup screen looks for a save on the phone page


class SettingsChanged(Exception):
	"""The settings file changed elsewhere (the phone page, the GitHub sign-in) since a screen loaded it."""


class Settings:
	"""The values of all setup screens, shared by them: loaded from and saved to channellistsupdate.conf."""

	# github_client_id (an own OAuth App) is only set in the settings file: collect() keeps the loaded value
	TEXT_KEYS = ("upstream", "fork_owner", "pr_base", "branch", "name") + uploader.GROUP_KEYS
	# services: send the channels of the uploaded satellite transponders; share_*: the opt-in for cable/terrestrial
	SWITCH_KEYS = ("services", "share_cable", "share_terrestrial", "sync_fork")
	UPLOAD_KEYS = ("mode", "region") + TEXT_KEYS + ("token",) + SWITCH_KEYS

	def __init__(self):
		c = self.c = ConfigSubsection()
		c.mode = ConfigSelection(choices=[("pr", _("pull request from my fork")), ("direct", _("direct (repository maintainer only)"))])
		for key in self.TEXT_KEYS:
			setattr(c, key, ConfigText(default="", fixed_size=False))
		c.region = ConfigSelection(choices=layout.country_choices(), default="")  # a country code, never free text
		c.token = masked_token_class(ConfigPassword, ConfigText)(default="", fixed_size=False)  # never readable on the TV
		c.contribute = ConfigOnOff(default=False)
		c.services = ConfigOnOff(default=True)
		c.share_cable = ConfigOnOff(default=False)
		c.share_terrestrial = ConfigOnOff(default=False)
		c.sync_fork = ConfigOnOff(default=False)  # "Update my fork automatically" (only then linking asks for "workflow")
		try:
			self.tuners = uploader.tuner_deliveries()
		except Exception as e:
			log("tuners: %s" % e)
			self.tuners = set()
		c.schedule = ConfigSelection(choices=layout.schedule_choices(), default="weekly")
		c.weekday = ConfigSelection(choices=[(str(i), _(d)) for i, d in enumerate(scanlogic.WEEKDAYS)], default="6")
		c.time = ConfigClock(default=time.mktime((2000, 1, 1, 3, 30, 0, 0, 0, -1)))
		c.source = ConfigSelection(choices=layout.source_choices(), default="scan")
		c.upload = ConfigOnOff(default=True)
		c.positioner = ConfigOnOff(default=False)
		c.sat_schedule = ConfigSelection(choices=layout.schedule_choices(), default="off")
		c.sat_weekday = ConfigSelection(choices=[(str(i), _(d)) for i, d in enumerate(scanlogic.WEEKDAYS)], default="6")
		c.sat_time = ConfigClock(default=time.mktime((2000, 1, 1, 4, 15, 0, 0, 0, -1)))
		c.sat_source = ConfigText(default=layout.SAT_DEFAULTS["source"], fixed_size=False)
		c.sat_whats_new = ConfigOnOff(default=True)
		c.sat_report = ConfigOnOff(default=False)  # "Report problems": the notice of a failed self-test after an update
		c.sat_new_channels = ConfigOnOff(default=False)  # only shown with a satellite set in a tuner
		c.sat_cables = ConfigOnOff(default=True)  # only shown with a cable tuner
		c.sat_terrestrial = ConfigOnOff(default=True)  # only shown with a terrestrial tuner
		c.sat_atsc = ConfigOnOff(default=True)  # only shown with a tuner for ATSC or QAM-B cable
		_unused, sections = read_conf()
		windows = (scanlogic.scan_settings(sections.get("scan"))["window"], layout.sat_settings(sections)["window"])
		c.window = ConfigSelection(choices=window_choices(*windows), default="0")
		c.sat_window = ConfigSelection(choices=window_choices(*windows), default="0")
		# "Catch up a missed time": one choice on the screen for both windows of the file ("own" while they differ)
		c.catch_up = ConfigSelection(choices=catch_up_choices(*windows), default="0")
		self.sats = [(pos, name, ConfigOnOff(default=False)) for pos, name in configured_satellites()]
		try:
			self.derived = box_dishes()
		except Exception as e:
			log("dishes: %s" % e)
			self.derived = []
		# Which dish every satellite without a motor is on (the derived layout unless changed by hand: "Satellites per
		# dish"), and the size of every dish (layout.dish_choices): "" until it is chosen; the upload waits for it.
		fixed = sorted(p - 3600 if p > 1800 else p for d in self.derived if not d.get("motor") for p in d["positions"])
		self.positions = [(p, ConfigSelection(choices=layout.dish_number_choices(len(fixed)), default="1")) for p in fixed]
		self.dishes = []
		self.init_lists()
		self.load()

	# --- Which lists: /etc/channel-lists-update.conf (shared with channel-lists-update.sh and the lite plugin)

	def init_lists(self):
		"""The elements of "Which lists": the proposal from the index of the last update (kept in WORKDIR/index.json),
		else from the countries of Europe (the tuner names then can not be matched yet)."""
		info = self.lists_info = lists_info(self.tuners)
		c = self.c
		c.lists_satellites = ConfigSelection(choices=layout.sat_list_choices(info["strength"], info.get("arc"),
			uploader.selection_text("satellites", info["conf"])), default="default")
		c.lists_search = ConfigSelection(choices=layout.search_choices(), default="short")
		self.lists_modes, self.lists_ticks = {}, {}
		for kind, _delivery, _file in layout.COUNTRY_KINDS:
			item = info["kinds"][kind]
			self.lists_modes[kind] = ConfigSelection(choices=layout.country_mode_choices(item["proposal"]), default="default")
			self.lists_ticks[kind] = [(code, ConfigOnOff(default=False)) for code in item["available"]]

	def load_lists(self):
		conf = self.lists_info["conf"] = uploader.read_lists_conf()
		c = self.c
		sat = uploader.selection_text("satellites", conf) or "default"
		try:  # a choice saved by the script or the phone page meanwhile
			c.lists_satellites.setChoices(layout.sat_list_choices(self.lists_info["strength"], self.lists_info.get("arc"), sat), default="default")
		except Exception as e:
			log("satellite choices: %s" % e)
		c.lists_satellites.value = sat
		c.lists_search.value = "extended" if (conf.get(uploader.SEARCH_KEY) or "").strip().lower() == "extended" else "short"
		for kind, ticks in self.lists_ticks.items():
			raw = uploader.selection_text(kind, conf)
			try:
				choice = uploader.parse_selection(kind, raw)
			except uploader.UploadError:
				choice = None
			mode = "default" if choice is None or choice[0] == "auto" else "all" if choice[0] == "all" else "chosen"
			self.lists_modes[kind].value = mode
			chosen = choice[1] if mode == "chosen" else []
			for code, element in ticks:
				element.value = code in chosen

	def lists_elements(self):
		return [self.c.lists_satellites, self.c.lists_search] + list(self.lists_modes.values()) + [
			e for ticks in self.lists_ticks.values() for _c, e in ticks]

	def lists_values(self):
		"""What layout.lists_rows / countries_rows need; Chosen countries starts with the proposal ticked."""
		out = {"satellites": self.c.lists_satellites.value, "strength": self.lists_info["strength"]}
		for kind, ticks in self.lists_ticks.items():
			item = self.lists_info["kinds"][kind]
			mode = self.lists_modes[kind].value
			if mode == "chosen" and not any(e.value for _c, e in ticks):
				for code, element in ticks:
					element.value = code in item["proposal"]
			out[kind] = dict(item, mode=mode, chosen=[code for code, e in ticks if e.value])
		return out

	def lists_conf_values(self):
		"""{key: value or None} for uploader.write_lists_conf (None removes the key: the default). An explicit choice is
		kept also when it equals the default of this box ("all" on a box that is not weak), so it survives a change of
		the default (docs/how-it-works/lists-per-country.md, "Default and explicit choice")."""
		conf = self.lists_info["conf"]
		sat = self.c.lists_satellites.value
		out = {uploader.LISTS_KEYS["satellites"]: None if sat == "default" else sat,
			uploader.SEARCH_KEY: "extended" if self.c.lists_search.value == "extended" else None}
		for kind, ticks in self.lists_ticks.items():
			mode = self.lists_modes[kind].value
			chosen = [code for code, e in ticks if e.value]
			if mode == "all":
				value = "all"
			elif mode == "chosen" and chosen:
				value = ",".join(chosen)
			else:  # the proposal; "auto" when COUNTRIES= of the script would otherwise decide
				value = "auto" if (conf.get(uploader.COUNTRIES_KEY) or "").strip() else None
			out[uploader.LISTS_KEYS[kind]] = value
		return out

	def save_lists(self):
		values = self.lists_conf_values()
		conf = self.lists_info["conf"]
		if any((conf.get(k) or None) != (v or None) for k, v in values.items()):
			uploader.write_lists_conf(values)
			self.lists_info["conf"] = uploader.read_lists_conf()

	def element(self, key):
		if key.startswith("mode:"):
			return self.lists_modes[key[5:]]
		if key.startswith("cc:"):
			_cc, kind, code = key.split(":")
			return next(e for c, e in self.lists_ticks[kind] if c == code)
		if key.startswith("sat:"):
			pos = int(key[4:])
			return next(e for p, _n, e in self.sats if p == pos)
		if key.startswith("dish:"):
			return next(e for k, e in self.dishes if k == key[5:])
		if key.startswith("pos:"):
			return next(e for p, e in self.positions if p == int(key[4:]))
		return getattr(self.c, key)

	def elements(self):
		keys = self.UPLOAD_KEYS + ("contribute", "schedule", "weekday", "time", "source", "upload", "positioner",
			"sat_schedule", "sat_weekday", "sat_time", "sat_source", "sat_whats_new", "sat_report", "sat_new_channels", "catch_up", "sat_cables",
			"sat_terrestrial", "sat_atsc")
		return [getattr(self.c, k) for k in keys] + [e for _p, _n, e in self.sats] + [e for _p, e in self.positions] + [
			e for _k, e in self.dishes] + self.lists_elements()

	def relayout(self, sizes=None):
		"""The dishes after the choice of "Satellites per dish": a dish that stays keeps its size element, a new one
		(split or joined) starts at "" (to choose). sizes: {key: size} to set (loading the settings)."""
		if self.positions:
			dishes = scanlogic.layout_from_choice({p: int(e.value) for p, e in self.positions}, self.derived)
		else:
			dishes = scanlogic.saved_layout("", self.derived)
		known = self.__dict__.setdefault("dish_cache", {})  # every dish of this visit: joined again, it keeps its size
		known.update(self.dishes)
		self.dishes = []
		for d in dishes:
			key = scanlogic.dish_key(d)
			element = known.get(key) or ConfigSelection(choices=layout.dish_choices(), default="")
			known[key] = element
			if sizes is not None:
				element.value = sizes.get(key, "")
			self.dishes.append((key, element))

	def load(self):
		"""Fills the fields from the settings files (again after the phone or the GitHub sign-in saved them)."""
		self.stamp = conf_stamp()
		s, sections = read_conf()
		sections, _unused = layout.fill_in(sections, box_spread())
		self.loaded, self.sections = s, sections
		sc = scanlogic.scan_settings(sections.get("scan"))
		sat = layout.sat_settings(sections)
		c = self.c
		c.mode.value = s["mode"] if s["mode"] in uploader.MODES else "pr"
		for key in self.TEXT_KEYS + ("token",) + self.SWITCH_KEYS:
			getattr(c, key).value = s[key]
		self.model = uploader.box_model()
		c.name.value = layout.shown_name(s["name"], self.model)  # without a name the upload uses the box model
		# read_conf already offers the country of the time zone or language of the box when none is saved
		c.region.value = s["region"] if countries.valid(s["region"]) else ""
		c.contribute.value = layout.plugin_settings(sections)["contribute"]
		c.schedule.value = layout.displayed_scan_schedule(sections)
		c.weekday.value = str(sc["weekday"])
		c.time.value = list(sc["time"])
		c.source.value = sc["source"]
		c.upload.value = sc["upload"]
		c.positioner.value = sc["positioner"]
		c.sat_schedule.value = sat["schedule"]
		c.sat_weekday.value = str(sat["weekday"])
		c.sat_time.value = list(sat["time"])
		c.sat_source.value = sat["source"]
		c.sat_whats_new.value = sat["whats_new"]
		c.sat_report.value = sat["report_problems"]
		c.sat_new_channels.value = sat["new_channels"]
		c.sat_cables.value = sat["cables"]
		c.sat_terrestrial.value = sat["terrestrial"]
		c.sat_atsc.value = sat["atsc"]
		for element, value in ((c.window, sc["window"]), (c.sat_window, sat["window"])):
			try:
				if str(value) not in [str(k) for k in element.choices]:
					element.setChoices(window_choices(value), default="0")  # changed on the phone page meanwhile
			except Exception as e:
				log("window choices: %s" % e)
			element.value = str(value)
		try:
			c.catch_up.setChoices(catch_up_choices(sc["window"], sat["window"]), default="0")
		except Exception as e:
			log("catch-up choices: %s" % e)
		c.catch_up.value = layout.window_value({"window": sc["window"], "sat_window": sat["window"]})
		shown = layout.shown_positions(sc["positions"], [pos for pos, _n, _e in self.sats])  # none chosen: all are scanned
		for pos, name, element in self.sats:
			element.value = pos in shown
		choice = scanlogic.choice_of(scanlogic.saved_layout(s.get("dishes", ""), self.derived))
		for p, element in self.positions:
			element.value = str(choice.get(p, 1))
		self.dishes = []
		self.dish_cache = {}
		self.relayout(scanlogic.parse_dishes(s.get("dishes", "")))
		try:
			self.load_lists()
		except Exception as e:  # never stop the screens for the lists
			log("lists per country: %s" % e)
		# The loaded values count as unchanged, so that leaving without changes does not ask "exit without saving?".
		# save() of an element that is not part of config only sets its saved value; nothing is written.
		for element in self.elements():
			element.save()
		self.other_scan = {k: v for k, v in (sections.get("scan") or {}).items() if k in ("lock_timeout", "tsid_timeout")}

	# The screens opened from a line of another screen: leaving one of them only asks about, and only undoes, its own
	# values (the screen it came from keeps its changes until that one is left).
	CHILD_SCREENS = ("scan", "satlist", "share", "token", "dishes", "dishlayout", "lists", "countries_cables",
		"countries_terrestrial")

	def part_elements(self, part):
		"""The elements of the lines of a child screen (all elements for the other screens)."""
		if part not in self.CHILD_SCREENS:
			return self.elements()
		keys = [key for kind, key, _label in layout.rows(part, self.values()) if kind == "field"]
		if part == "scan":  # its lines depend on the values; all of them count
			keys = ["schedule", "weekday", "time", "source"]
		if part.startswith("countries_"):  # the same: the mode and every country
			kind = part[len("countries_"):]
			return [self.lists_modes[kind]] + [e for _c, e in self.lists_ticks[kind]]
		return [self.element(key) for key in keys]

	def revert(self, part=None):
		for element in (self.part_elements(part) if part else self.elements()):
			element.cancel()

	def changed(self, part=None):
		"""True when a value on the screens differs from the loaded settings (of a child screen: one of its own). A
		country offered from the time zone or language of the box counts as chosen (read_conf), so it is no change."""
		for element in (self.part_elements(part) if part else self.elements()):
			try:
				if element.isChanged():
					return True
			except Exception:
				pass
		return False

	def values(self):
		"""What layout.rows needs to decide which lines a screen shows."""
		self.relayout()
		c = self.c
		whats_new = changes.load(CHANGES_FILE) if os.path.exists(uploader.SATELLITES) else None
		kinds = [kind for kind, delivery, _f in layout.NETWORK_KINDS if delivery in self.tuners]
		state = scanlogic.load_state(STATE_FILE)
		news = changes.whats_new_news(state, whats_new)
		news += changes.network_lines(state, [k for k in kinds if os.path.exists(uploader.network_target(k))])
		networks = {}
		for kind in kinds:
			f = uploader.NETWORK_FILES[kind]["file"]
			networks[kind + "_previous_exists"] = os.path.exists(os.path.join(WORKDIR, f + ".previous"))
			networks[kind + "_ours_exists"] = os.path.exists(uploader.network_target(kind))
			networks[kind + "_own_exists"] = os.path.exists(os.path.join(WORKDIR, f + ".own"))
		return dict(networks, **{"contribute": c.contribute.value, "mode": c.mode.value, "region": c.region.value,
			"github_signin": bool(uploader.github_client_id(self.loaded)),
			"token_set": bool(c.token.value), "token": c.token.value, "login": cached_login(c.token.value),
			"sat_schedule": c.sat_schedule.value, "scan_schedule": c.schedule.value,
			"source": c.source.value, "satellites": [(p, n) for p, n, _e in self.sats], "web": web_registered,
			"ticked": [p for p, _n, e in self.sats if e.value],
			"dishes": [k for k, _e in self.dishes], "dishes_missing": any(not e.value for _k, e in self.dishes),
			"dish_positions": [p for p, _e in self.positions], "dish_sizes": {k: e.value for k, e in self.dishes if e.value},
			"tuners": self.tuners, "share_cable": c.share_cable.value, "share_terrestrial": c.share_terrestrial.value,
			"previous_exists": os.path.exists(os.path.join(WORKDIR, uploader.SAT_PREVIOUS)),
			"ours_exists": os.path.exists(uploader.SATELLITES),
			"own_exists": os.path.exists(os.path.join(WORKDIR, uploader.SAT_OWN)),
			"channels_added": bool(scanlogic.added_channels()), "whats_new": "; ".join(news),
			"whats_new_date": whats_new_date(whats_new), "lists": self.lists_values(),
			"sat_cables": c.sat_cables.value, "sat_terrestrial": c.sat_terrestrial.value,
			"sat_atsc": c.sat_atsc.value})

	def collect(self):
		c = self.c
		s = dict(self.loaded)
		s.update({k: getattr(c, k).value for k in self.UPLOAD_KEYS})
		s["name"] = layout.saved_name(s["name"], self.loaded.get("name"), getattr(self, "model", ""))
		self.relayout()
		if self.dishes:  # every dish of the box, "key=?" while its size is not chosen (no upload until it is)
			s["dishes"] = scanlogic.format_dishes({k: e.value for k, e in self.dishes if e.value}, [k for k, _e in self.dishes])
		s = uploader.normalize(dict(s, **layout.only_satellite_for(s)))
		h, m = c.time.value
		available = [pos for pos, _n, _e in self.sats]
		sc = scanlogic.scan_section({"positions": layout.saved_positions([pos for pos, name, e in self.sats if e.value], available), "schedule": c.schedule.value,
			"weekday": int(c.weekday.value), "time": (h, m), "upload": c.upload.value, "source": c.source.value,
			"satellites": False, "positioner": c.positioner.value, "window": self.window("window"),
			"lock_timeout": scanlogic.int_in(self.other_scan.get("lock_timeout", 6), 2, 30, 6),
			"tsid_timeout": scanlogic.int_in(self.other_scan.get("tsid_timeout", 4), 0, 30, 4)})
		sat = {"schedule": c.sat_schedule.value, "weekday": int(c.sat_weekday.value), "time": tuple(c.sat_time.value),
			"source": c.sat_source.value.strip() or layout.SAT_DEFAULTS["source"], "whats_new": c.sat_whats_new.value,
			"report_problems": c.sat_report.value, "new_channels": c.sat_new_channels.value, "window": self.window("sat_window"), "cables": c.sat_cables.value, "terrestrial": c.sat_terrestrial.value,
			"atsc": c.sat_atsc.value}
		sections = dict(self.sections, scan=sc, satellites=layout.sat_section(sat))
		sections = layout.apply_contribute(sections, c.contribute.value, c.schedule.value)
		return s, sections

	def window(self, key):
		"""The minutes of a window to save: the choice "Catch up a missed time", or the loaded value of the file while it
		shows "own" (the two windows differ)."""
		value = str(self.c.catch_up.value)
		return int(value) if value.isdigit() else int(getattr(self.c, key).value)

	def save(self, force=False):
		"""The settings go to channellistsupdate.conf, the token to its own file (both mode 600). Raises SettingsChanged
		when the file changed elsewhere since it was loaded (unless force): the screen asks before it overwrites that."""
		with webconfig.SETTINGS_LOCK:
			if not force and changed_elsewhere(getattr(self, "stamp", None)):
				raise SettingsChanged()
			s, sections = self.collect()
			webconfig.save_settings(CONF, s, sections)
		try:
			self.save_lists()
		except Exception as e:
			log("cannot save the choice of the lists: %s" % e)
		self.stamp = conf_stamp()
		self.loaded, self.sections = s, sections
		for element in self.elements():
			element.save()


def upstream_mistake(settings):
	"""What is wrong with an upstream repository changed on the screen (a Message), or ''. One that was in the file
	already does not stop a save of something else."""
	typed = getattr(getattr(settings, "c", None), "upstream", None)
	if typed is None or typed.value == (getattr(settings, "loaded", None) or {}).get("upstream"):
		return ""
	return uploader.upstream_problem(uploader.normalize({"upstream": typed.value}))


def save_for_phone(settings):
	"""Before the phone page opens from the TV, the values of the TV that are not saved yet (contributing agreed on
	the consent screen, a dish size) go to the settings file, so that the page shows what the TV shows and a save
	there starts from them. Not when the file changed elsewhere meanwhile (the TV asks before it overwrites that).
	-> True when something was saved."""
	if not settings.changed():
		return False
	if upstream_mistake(settings):
		log("phone page: the upstream repository on the TV is not valid, the values of the TV are not saved first")
		return False
	try:
		settings.save()
	except SettingsChanged:
		log("phone page: the settings file changed elsewhere, the values of the TV are not saved first")
		return False
	except OSError as e:
		log("phone page: not saved first: %s" % e)
		return False
	settings.saved_for_phone = True
	return True


def switch_off_saved_contribute():
	"""Contributing was saved on for the phone page, but linking ended without a token: off again in the file."""
	with webconfig.SETTINGS_LOCK:
		s, sections = read_conf()
		if layout.plugin_settings(sections)["contribute"]:
			webconfig.save_settings(CONF, s, layout.apply_contribute(sections, False))


def value_element(text):
	"""A line that only shows a value on the right (the lines that open a screen): one choice, nothing to change."""
	return ConfigSelection(choices=[("shown", text)], default="shown")


def next_update_text(sat, state, now=None):
	"""The text of the next automatic update for the status lines, None when none is planned."""
	now = time.time() if now is None else now
	nxt = scanlogic.next_chance(now, sat, state.get("satellites_scheduled", 0)) if sat.get("schedule", "off") != "off" else None
	return layout.when_text(*nxt) if nxt else None


class MainScreen(ConfigListScreen, Screen):
	"""The status and one line per part, with its state on the right; OK opens it. The line under the list explains
	the selected line. The first question is asked when the plugin is opened for the first time."""

	def __init__(self, session):
		Screen.__init__(self, session)
		self.skin = skin("ChannelListsUpdateMain", colors=layout.used_colors("main"))
		self.setTitle("Channel Lists Update")
		self.settings = Settings()
		self.entries = {}
		self.texts = {}
		self["status"] = Label("")
		self["explanation"] = Label("")
		for color in layout.COLORS:
			self["key_" + color] = Label("")
		ConfigListScreen.__init__(self, [], session=session)
		follow_selection(self)
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions"], {
			"ok": self.open_current, "green": self.open_current, "red": self.close, "cancel": self.close,
		}, -2)
		# HELP: what the plugin does (the plugin browser has only the short description)
		self["help_actions"] = ActionMap(["HelpActions"], {"displayHelp": self.about}, -2)
		self.is_open = True
		self.installing = False  # the language pack
		self.onClose.append(self.closed)
		self.onLayoutFinish.append(self.layout_done)  # a bound method: enigma2 exec()s anything else
		self.build()
		self.onFirstExecBegin.append(self.first_question)

	@guarded
	def closed(self):
		self.is_open = False

	@guarded
	def about(self):
		open_screen(self.session, None, MessageBox, _(layout.ABOUT), MessageBox.TYPE_INFO)

	@guarded
	def layout_done(self):
		set_buttons(self, layout.buttons("main", False))

	def build(self):
		items = []
		self.entries = {}
		v = dict(self.settings.values(), language_pack=missing_pack())
		self.texts = layout.descriptions("main", v)
		shown = layout.values_of("main", v)
		for kind, key, label in layout.rows("main", v):
			element = value_element(shown[key]) if key in shown else ConfigNothing()
			self.entries[id(element)] = key
			items.append(getConfigListEntry(label, element))
		self["config"].list = items
		self["config"].l.setList(items)
		state = current_state()
		c = self.settings.c
		sat = {"schedule": c.sat_schedule.value, "weekday": int(c.sat_weekday.value), "time": tuple(c.sat_time.value), "window": self.settings.window("sat_window")}
		ours = os.path.exists(uploader.SATELLITES)
		self["status"].setText("\n".join(layout.status_lines(state, "main", ours, c.contribute.value, restart_when(sat),
			next_update=next_update_text(sat, state))))
		if self.installing:
			self["status"].setText(_(languagepack.INSTALLING))
		self.selection_changed()

	def current_key(self):
		current = self["config"].getCurrent()
		return self.entries.get(id(current[1])) if current else None

	@guarded
	def selection_changed(self):
		self["explanation"].setText(self.texts.get(self.current_key() or "", ""))

	@guarded
	def keySelect(self):
		self.open_current()

	keyOK = keySelect

	@guarded
	def open_current(self):
		key = self.current_key()
		if key == "test":
			open_screen(self.session, self.back, TestScreen, self.settings)
		elif key == "language_pack":
			self.install_language_pack(missing_pack())
		elif key:
			open_screen(self.session, self.back, SubScreen, self.settings, key)

	@guarded
	def back(self, *args):
		self.settings.load()
		self.build()

	@guarded
	def first_question(self):
		broken = broken_settings_to_tell()
		if broken:
			open_screen(self.session, guarded(lambda *_answer: self.ask_first()), MessageBox,
				_(layout.SETTINGS_BROKEN) % {"file": broken}, MessageBox.TYPE_INFO)
		else:
			self.ask_first()

	def ask_first(self):
		_unused, sections = read_conf()
		if layout.should_ask(sections, in_standby(), is_recording(self.session)):
			ask_first_question(self.session, self.first_answered)
		else:
			self.offer_language_pack()

	def first_answered(self):
		self.back()
		self.offer_language_pack()

	def offer_language_pack(self):
		"""Asks once per language whether to install its language pack; the line on this screen stays while it is missing."""
		language = languagepack.to_offer(uploader.load_json(STATE_FILE))
		if not language:
			return

		@guarded
		def answered(answer):
			if answer:  # a Yes is not kept: a pack that is gone later (the image installed again) is offered again
				self.install_language_pack(language)
			else:
				uploader.update_json(STATE_FILE, lambda state: languagepack.remember(state, language))
		try:
			open_screen(self.session, answered, MessageBox, _(languagepack.OFFER), MessageBox.TYPE_YESNO, default=True,
				list=layout.language_pack_answers())
		except TypeError:  # an old MessageBox without its own answers: Yes and No
			open_screen(self.session, answered, MessageBox, _(languagepack.OFFER), MessageBox.TYPE_YESNO, default=True)

	def install_language_pack(self, language):
		if self.installing or not language:
			return
		self.installing, self.pack_language = True, language
		self["status"].setText(_(languagepack.INSTALLING))
		threads.deferToThread(languagepack.install, language, log).addCallbacks(self.language_pack_done, self.language_pack_failed)

	@guarded
	def language_pack_failed(self, failure):
		log("language pack: %s" % failure.value)
		self.language_pack_done(False)

	@guarded
	def language_pack_done(self, installed):
		self.installing = False
		if not installed:
			uploader.update_json(STATE_FILE, lambda state: languagepack.remember(state, self.pack_language))
		set_language(enigma2_language())  # the new texts at once, without a GUI restart
		if not self.is_open:
			return
		self.settings = Settings()  # its choices hold texts too
		self.build()
		set_buttons(self, layout.buttons("main", False))
		if installed:
			open_screen(self.session, None, MessageBox, _(languagepack.DONE), MessageBox.TYPE_INFO)
		else:
			open_screen(self.session, None, MessageBox, languagepack.failed_text(), MessageBox.TYPE_ERROR)


def follow_selection(screen):
	"""Calls screen.selection_changed when the cursor moves (enigma2's Setup screens do the same)."""
	try:
		screen["config"].onSelectionChanged.append(screen.selection_changed)
	except Exception as e:  # an image without the hook: the description follows OK and the colour buttons only
		log("no selection hook: %s" % e)


def ask(session, then, text, default=False):
	"""A yes/no question (MessageBox, default No unless given)."""
	open_screen(session, guarded(lambda answer: answer and then()), MessageBox, text, MessageBox.TYPE_YESNO, default=default)


def agreed_elsewhere(screen):
	"""The switches of SubScreen.ASKS_FIRST were set on the consent screen or loaded again from the file: the values of
	now count as seen, so the screen does not ask about them."""
	for keys in SubScreen.ASKS_FIRST.values():
		for key in keys:
			screen.__dict__.pop("shown_" + key, None)


class SubScreen(ConfigListScreen, Screen):
	"""One part of the settings (layout.SCREENS): Update lists, Contribute scans, Advanced, and the screens opened from
	a line (When and what, Satellites to scan, Share cable and terrestrial, Access token). The actions (colour buttons
	and OK on an action line) use the values on the screen; nothing is saved without GREEN or a Yes on leaving."""

	intro = 0  # the height of a text above the list (ConsentScreen)
	SHARES = {"share_cable": "cable", "share_terrestrial": "terrestrial"}
	ASKS_FIRST = {"share": tuple(SHARES), "contribute": ("services", *SHARES)}  # see ask_public

	def __init__(self, session, settings, part, keep=False):
		Screen.__init__(self, session)
		self.keep = keep  # opened from the consent screen: GREEN keeps the values for it, nothing is saved yet
		bar = self.has_bar = part in layout.PROGRESS_SCREENS and ProgressBar is not None
		self.skin = skin("ChannelListsUpdate_" + part, colors=layout.used_colors(part), intro=self.intro, progress=bar)
		self.part = part
		self.settings = settings
		self.c = settings.c
		self.busy = False
		self.job = None
		self.actions = {}
		self.opens = {}
		self.row_keys = []
		self.texts = {}
		self.top = None  # the countries at the top of the list, fixed while the screen is open
		self.last_result = ""
		title = layout.screen_title(part)
		self.setTitle(title)
		self["status"] = Label("")
		self["explanation"] = Label("")
		if bar:
			self["progress"] = ProgressBar()
			self.onLayoutFinish.append(self.hide_progress)
		for color in layout.COLORS:
			self["key_" + color] = Label("")
		ConfigListScreen.__init__(self, [], session=session, on_change=self.entry_changed, fullUI=True)
		follow_selection(self)
		self["actions"] = ActionMap(["ColorActions"], {
			"red": self.cancel, "green": self.keySave, "yellow": self.yellow, "blue": self.blue,
		}, -2)
		# Group headings are not selectable: up/down skip them (before the list's own handling).
		self["navigation"] = ActionMap(["DirectionActions"], {"up": guarded(lambda: self.step(-1)), "down": guarded(lambda: self.step(1))}, -3)
		self.kinds = []
		self.is_open = True
		self.shown_contribute = self.c.contribute.value
		self.onClose.append(self.closed)
		self.onLayoutFinish.append(self.select_first)
		self.conf_timer = eTimer()  # a save on the phone page while this screen is open (watch_conf)
		self.conf_timer.callback.append(self.watch_conf)
		self.conf_timer.start(CONF_WATCH_MS, False)
		self.build()
		self.show_state()
		if part == "contribute" and self.c.token.value and not cached_login(self.c.token.value):
			refresh_login(self.c.token.value, self.login_found)

	def select(self, index):
		if self["config"].instance is not None:
			self["config"].instance.moveSelectionTo(index)
		self.selection_changed()

	@guarded
	def select_first(self):
		set_buttons(self, layout.buttons(self.part, self.c.contribute.value, self.settings.changed(self.part)))
		self.select(layout.first_selectable(self.kinds))

	@guarded
	def step(self, direction):
		self.select(layout.next_selectable(self.kinds, self["config"].getCurrentIndex() or 0, direction))

	@guarded
	def selection_changed(self):
		index = self["config"].getCurrentIndex() or 0
		key = self.row_keys[index] if 0 <= index < len(self.row_keys) else ""
		self["explanation"].setText(self.texts.get(key, ""))

	def current_key(self):
		index = self["config"].getCurrentIndex() or 0
		return self.row_keys[index] if 0 <= index < len(self.row_keys) else ""

	def build(self):
		if self.part == "contribute" and self.ask_consent():
			return
		if self.ask_public():
			return
		set_buttons(self, layout.buttons(self.part, self.c.contribute.value, self.settings.changed(self.part)))
		items = []
		self.actions = {}
		self.opens = {}
		v = self.settings.values()
		if self.part.startswith("countries_"):
			self.top = layout.keep_top(v, self.part[len("countries_"):], self.top)
		rows = layout.rows(self.part, v)
		self.texts = layout.descriptions(self.part, v)
		shown = layout.values_of(self.part, v)
		first_build = not self.kinds
		self.kinds = [kind for kind, key, label in rows]
		self.row_keys = [key for kind, key, label in rows]
		for kind, key, label in rows:
			if kind == "field":
				items.append(getConfigListEntry(label, self.settings.element(key)))
			elif kind == "open":
				element = value_element(shown.get(key, ""))
				self.opens[id(element)] = key
				items.append(getConfigListEntry(label, element))
			else:
				element = ConfigNothing()
				if kind == "action":
					self.actions[id(element)] = key
				items.append(getConfigListEntry(header_text(label) if kind == "header" else label, element))
		self["config"].list = items
		self["config"].l.setList(items)
		if first_build:
			self.select_first()
		self.selection_changed()
		if "status" in self:
			self.show_state()

	@guarded
	def entry_changed(self):
		"""A value changed. Typing in a text field (a name, the token) only updates the buttons and the status: building
		the list again would select the field anew, and enigma2 then replaces the whole text with the next key."""
		current = self["config"].getCurrent()
		if current and isinstance(current[1], ConfigText):
			set_buttons(self, layout.buttons(self.part, self.c.contribute.value, self.settings.changed(self.part)))
			return
		self.build()

	def ask_consent(self):
		"""Switching on "Contribute scans" opens the consent screen first: what happens and what becomes public,
		with the country, the name and the channels; then linking to GitHub when the receiver is not linked yet.
		-> True when the consent screen was opened (contributing stays off until it is accepted)."""
		element = self.c.contribute
		shown, self.shown_contribute = self.shown_contribute, element.value
		if not element.value or shown:
			return False
		element.value = False
		self.shown_contribute = False
		open_screen(self.session, self.consented, ConsentScreen, self.settings)
		return True

	@guarded
	def consented(self, accepted=False):
		if not self.is_open:
			return
		if accepted != CONSENT_ACCEPTED:  # only GREEN on the consent screen (a long EXIT closes with True)
			self.build()
			return
		self.c.contribute.value = True
		self.shown_contribute = True
		agreed_elsewhere(self)
		self.build()
		if not self.c.token.value:  # step 2: link to GitHub (a token that is still saved is used again)
			self.link(step=True)

	def link(self, step=False):
		self.stamp = conf_stamp()
		open_screen(self.session, self.linked, LinkScreen, self.settings, step)

	@guarded
	def linked(self, *args):
		"""Back from linking: a token saved by the sign-in or the phone page is taken over; without a token contributing
		stays off (it can not send anything)."""
		if not self.is_open:
			return
		if conf_stamp() != getattr(self, "stamp", None):
			self.signed_in()
		if not self.c.token.value and self.part == "contribute":
			self.c.contribute.value = False
			self.shown_contribute = False
			if getattr(self.settings, "saved_for_phone", False):  # saved on for the phone page: off again in the file
				try:
					switch_off_saved_contribute()
					self.c.contribute.save()
					self.settings.stamp = conf_stamp()
				except OSError as e:
					log("contribute off: %s" % e)
			self.build()
			self.show_state(_("Not linked: contributing stays off."))

	def ask_public(self):
		"""Switching on what makes more public asks first (default No): cable or terrestrial data, which tell roughly where
		the receiver is, and the channels. Sharing that is on without a Yes on this box (a settings file) is asked too.
		-> True when the question was opened (the screen is built again after the answer)."""
		for key in self.ASKS_FIRST.get(self.part, ()):
			element = getattr(self.c, key)
			if key in self.SHARES:
				if self.ask_sharing(key, element):
					return True
				continue
			shown = getattr(self, "shown_" + key, element.value)
			setattr(self, "shown_" + key, element.value)
			if element.value and not shown:
				@guarded
				def answered(yes, element=element, key=key):
					if not yes:
						element.value = False
						setattr(self, "shown_" + key, False)
					self.build()
				text = _(layout.SERVICES_LABEL) + "\n\n" + _(layout.SERVICES_HINT)
				open_screen(self.session, answered, MessageBox, text, MessageBox.TYPE_YESNO, default=False)
				return True
		return False

	def ask_sharing(self, key, element):
		"""The warning before cable or terrestrial data is shared, as long as nobody said Yes to it on this box; switching it off takes
		the Yes back. -> True when the question was opened."""
		delivery, s = self.SHARES[key], self.settings.loaded
		if not element.value:
			if self.part == "share":
				uploader.agree_sharing(s, delivery, False)
			return False
		if uploader.share_agreed(s, delivery) or delivery not in self.settings.tuners or (self.part == "contribute" and not self.c.contribute.value):
			return False

		@guarded
		def answered(yes):
			if yes:
				uploader.agree_sharing(s, delivery)
			element.value = bool(yes and uploader.share_agreed(s, delivery))
			self.build()
		text = "%s\n\n%s\n\n%s" % (_(layout.SHARE_LABELS[key]), _(layout.SHARE_WARNING), _(layout.SHARE_QUESTION))
		open_screen(self.session, answered, MessageBox, text, MessageBox.TYPE_YESNO, default=False)
		return True

	@guarded
	def keySelect(self):
		current = self["config"].getCurrent()
		key = self.actions.get(id(current[1])) if current else None
		opened = self.opens.get(id(current[1])) if current else None
		if opened:
			return self.open_line(opened)
		handler = {"phone": self.phone_setup, "restore": self.restore,
			"all_lists": self.all_lists_now,
			"whats_new": lambda: open_screen(self.session, None, WhatsNewScreen)}.get(key)
		if handler:
			return handler()
		if current and isinstance(current[1], ConfigNothing):
			return  # a group heading or an info line
		if self.current_key() == "token":
			return  # typed with the number keys or a keyboard: the virtual keyboard would show the token
		ConfigListScreen.keySelect(self)

	@guarded
	def keyOK(self):
		self.keySelect()

	@guarded
	def keyText(self):
		if self.current_key() == "token":
			return  # never in the virtual keyboard, which shows what is typed
		ConfigListScreen.keyText(self)

	KeyText = keyText  # older images  # NOSONAR - older enigma2 skins look up KeyText

	@guarded
	def open_line(self, key):
		if key == "github":
			return self.github_line()
		open_screen(self.session, self.child_closed, SubScreen, self.settings, key, self.part == "consent" or getattr(self, "keep", False))

	@guarded
	def child_closed(self, *args):
		if self.is_open:
			self.build()

	def github_line(self):
		"""GitHub: not linked: link (step 2 of switching on); linked: link again or remove the link."""
		if not self.c.token.value:
			return self.link()
		choices = [(_("Link again"), "link"), (_("Remove the link of this receiver"), "forget")]
		from Screens.ChoiceBox import ChoiceBox
		open_screen(self.session, guarded(lambda choice: choice and (self.link() if choice[1] == "link" else self.forget_token())),
			ChoiceBox, title="GitHub", list=choices)

	def restore(self):
		"""One line Restore with the ways back that exist on this box (instead of up to six lines)."""
		choices = [(text, key) for key, text in layout.restore_choices(self.settings.values())]
		if not choices:
			return
		from Screens.ChoiceBox import ChoiceBox

		@guarded
		def chosen(choice):
			if not choice:
				return
			key = choice[1]
			if key == "channels":
				self.channels_back()
			elif key.startswith("sat_"):
				self.satellites_restore(key[4:])
			else:
				kind, which = key.split("_")
				self.network_restore(kind, which)
		open_screen(self.session, chosen, ChoiceBox, title=_("Restore"), list=choices)

	@guarded
	def yellow(self):
		{"satellites": self.satellites_now, "contribute": self.upload_now, "scan": self.scan_now}.get(self.part, lambda: None)()

	@guarded
	def blue(self):
		if self.part == "contribute":
			self.test()

	@guarded
	def cancel(self):
		if not self.settings.changed(self.part):
			return self.close()
		choices = [(_("Yes"), "yes"), (_("No"), "no"), (_("Back"), "back")]
		try:
			open_screen(self.session, self.leave, MessageBox, _("Save the changes?"), MessageBox.TYPE_YESNO, list=choices)
		except TypeError:  # an old MessageBox without choices
			from Screens.ChoiceBox import ChoiceBox
			open_screen(self.session, guarded(lambda choice: self.leave(choice and choice[1])), ChoiceBox, title=_("Save the changes?"), list=choices)

	@guarded
	def leave(self, answer):
		if answer in ("yes", True):
			self.keySave()
		elif answer in ("no", False):
			self.settings.revert(self.part)
			self.close()

	@guarded
	def keyCancel(self):
		self.cancel()

	@guarded
	def keySave(self, force=False):
		if getattr(self, "keep", False):
			self.settings.relayout()
			return self.close()
		c = getattr(self, "c", None)
		relink = bool(c is not None and c.sync_fork.value and not (getattr(self.settings, "loaded", None) or {}).get("sync_fork")
			and c.token.value)
		problem = upstream_mistake(self.settings)
		if problem:  # the same check as on the phone page; the screen and its values stay
			open_screen(self.session, None, MessageBox, _("Not saved: %(reason)s") % {"reason": layout.translated(problem)}, MessageBox.TYPE_ERROR)
			return
		try:
			self.settings.save(force)
		except OSError as e:  # a full or read-only flash: say so, keep the screen and its values
			open_screen(self.session, None, MessageBox, _("Not saved: %(reason)s") % {"reason": layout.write_error(e)}, MessageBox.TYPE_ERROR)
			return
		except SettingsChanged:
			open_screen(self.session, self.save_anyway, MessageBox, _("The settings were changed on the phone page "
				"meanwhile. Save the values of this screen anyway?"), MessageBox.TYPE_YESNO, default=False)
			return
		if relink:  # The link of before has no "workflow" (only asked with the switch on)
			return self.ask_relink()
		self.close()

	def ask_relink(self):
		"""Update my fork automatically was switched on: link again, so that GitHub gives the permission "workflow"
		(No: it stays on; when GitHub refuses, the screens of an outdated fork ask)."""
		@guarded
		def answered(yes):
			if yes and self.is_open:
				open_screen(self.session, guarded(lambda *a: self.close()), LinkScreen, self.settings, False, True)
			elif self.is_open:
				self.close()
		open_screen(self.session, answered, MessageBox, _(layout.SYNC_FORK_RELINK), MessageBox.TYPE_YESNO, default=True)

	@guarded
	def save_anyway(self, answer):
		if answer:
			return self.keySave(True)
		self.settings.load()
		agreed_elsewhere(self)
		self.build()

	@guarded
	def watch_conf(self):
		"""The settings file changed elsewhere (the phone page): without unsaved values on the TV the screen shows the
		saved ones at once; with unsaved values it says so once (GREEN then asks before it overwrites the phone's)."""
		if not self.is_open:
			return
		stamp = conf_stamp()
		if stamp == getattr(self.settings, "stamp", None):
			return
		if not self.settings.changed():
			self.settings.load()
			self.shown_contribute = self.c.contribute.value
			agreed_elsewhere(self)
			self.build()
			self.show_state(_("Settings saved from the phone (taken over)."))
		elif getattr(self, "warned_stamp", None) != stamp:
			self.warned_stamp = stamp
			self.show_state(_("The settings were changed on the phone page meanwhile. GREEN asks before it overwrites them."))

	@guarded
	def closed(self):
		self.is_open = False
		if getattr(self, "conf_timer", None) is not None:
			self.conf_timer.stop()
		if self.job is not None:
			self.job.abort("setup closed")

	# --- satellites.xml

	def satellites_now(self, force=False):
		if self.busy:
			return
		self.busy = True
		self["status"].setText(_("Downloading satellites.xml ..."))
		source = self.c.sat_source.value.strip() or layout.SAT_DEFAULTS["source"]
		update_satellites(self.satellites_updated, force, source=source)

	def all_lists_now(self):
		"""The full lists this once (to set up a new tuner, region or provider); the next update takes the choice again."""
		if self.busy:
			return
		self.busy = True
		self["status"].setText(_("Downloading satellites.xml ..."))
		source = self.c.sat_source.value.strip() or layout.SAT_DEFAULTS["source"]
		update_satellites(self.satellites_updated, source=source, temporary_all=True)

	def satellites_updated(self, ok, message, installed, deviation=None, results=None):
		if not self.is_open:
			return
		self.busy = False
		self.build()
		outcome = None
		if ok:
			sat = current_state().get("satellites") or {}
			first = (results or [{}])[0]
			done = installed and first.get("action", "installed") == "installed"
			outcome = {"kind": "installed", "satellites": sat.get("satellites") or 0, "transponders": sat.get("transponders") or 0} if done else {"kind": "unchanged"}
		lines = [layout.result_line(ok, message, token=bool(self.c.token.value), outcome=outcome)]
		lines += [layout.network_result_line(x, token=bool(self.c.token.value)) for x in (results or [])[1:]]
		self.show_state("\n".join(lines))
		if deviation is not None:
			kind = deviation.get("file", "satellites")
			ours = os.path.exists(uploader.SATELLITES if kind == "satellites" else uploader.network_target(kind))
			open_screen(self.session, guarded(lambda answer: answer and self.satellites_now(True if kind == "satellites" else kind)), MessageBox,
				deviation_question(deviation, ours), MessageBox.TYPE_YESNO, default=False)
		elif installed:
			self.ask_restart([x["kind"] for x in results or [] if x.get("ok") and x.get("action") == "installed"])

	def channels_back(self):
		"""The channels the plugin added after an update ("Add new channels automatically")."""
		@guarded
		def go():
			refused = ((_("The scheduled job is running; try again later."), MessageBox.TYPE_INFO)
				if active_job.name is not None or scanlogic.restore_pending() else
				(_("A recording is running; try again when it has finished."), MessageBox.TYPE_ERROR) if is_recording(self.session) else None)
			if refused:
				return open_screen(self.session, None, MessageBox, *refused)
			try:
				count = take_channels_back()
			except (OSError, ValueError, KeyError, RuntimeError) as e:
				return self.show_state(layout.result_line(False, e))
			self.build()
			self.show_state(_(layout.CHANNELS_BACK_DONE) % {"count": count})
		ask(self.session, go, _(layout.CHANNELS_BACK_QUESTION), default=False)

	def satellites_restore(self, which):
		question = (_("Put the previous satellites.xml back?") if which == "previous" else
			_(layout.RESTORE_OWN_QUESTION) % {"file": "satellites.xml"} if which == "own" else
			_("Remove the project's satellites.xml, so the one that came with the box is used again?"))
		ask(self.session, lambda: self.satellites_restored(which), question, default=True)

	def satellites_restored(self, which):
		try:
			with uploader.JobLock():
				uploader.restore_satellites(which, workdir=WORKDIR, state_path=STATE_FILE)
		except (uploader.UploadError, OSError) as e:
			self.show_state(layout.result_line(False, e))
			return
		self.build()
		self.show_state(layout.result_line(True, outcome={"kind": {"previous": "restored_previous", "own": "restored_own"}.get(which, "restored_image"),
			"file": "satellites.xml"}))
		self.ask_restart()

	def network_restore(self, kind, which):
		name = layout.network_file(kind)
		question = (_("Put the previous %(file)s back?") if which == "previous" else _(layout.RESTORE_OWN_QUESTION) if which == "own" else
			_("Remove the project's %(file)s, so the one that came with the box is used again?")) % {"file": name}
		ask(self.session, lambda: self.network_restored(kind, which), question, default=True)

	def network_restored(self, kind, which):
		try:
			with uploader.JobLock():
				uploader.restore_network(kind, which, workdir=WORKDIR, state_path=STATE_FILE)
		except (uploader.UploadError, OSError) as e:
			self.show_state(layout.network_file(kind) + ": " + layout.result_line(False, e))
			return
		self.build()
		self.show_state(layout.result_line(True, outcome={"kind": {"previous": "net_restored_previous", "own": "restored_own"}.get(which, "net_restored_image"),
			"file": layout.network_file(kind)}))
		self.ask_restart([kind])

	def ask_restart(self, kinds=None):
		if is_recording(self.session):
			return  # it becomes active at the next restart, or the scheduler restarts the GUI in standby
		kinds = kinds or ["satellites"]
		if kinds == ["satellites"]:
			text = _("enigma2 reads satellites.xml when the GUI starts. Restart the GUI now?")
		else:
			text = _("enigma2 reads %(files)s when the GUI starts. Restart the GUI now?") % {"files": ", ".join(layout.network_file(k) for k in kinds)}
		ask(self.session, lambda: restart_gui(False, self.session), text, default=True)

	# --- account

	def forget_token(self):
		ask(self.session, self.token_forgotten, _("Remove the access token from this receiver? Uploads stop until you enter a new one. "
			"Revoke it on GitHub too if it may have leaked."))

	def token_forgotten(self):
		try:
			with webconfig.SETTINGS_LOCK:
				uploader.forget_token(CONF, self.settings.loaded.get("token_file") or uploader.TOKEN_FILE)
		except (OSError, ValueError) as e:
			self.show_state(layout.result_line(False, e))
			return
		self.c.token.value = ""
		self.c.token.save()
		self.settings.stamp = conf_stamp()  # our own change
		self.settings.loaded = dict(self.settings.loaded, token="")
		self.build()
		self.show_state(_("The token was removed."))

	@guarded
	def login_found(self):
		if self.is_open:
			self.build()

	def phone_setup(self):
		if not web_registered:
			open_screen(self.session, None, MessageBox, _("The settings page needs OpenWebif, which is not installed or not running on this receiver."), MessageBox.TYPE_ERROR)
			return
		save_for_phone(self.settings)
		self.stamp = conf_stamp()
		open_screen(self.session, self.phone_done, PhoneSetupScreen)

	@guarded
	def phone_done(self, *args):
		"""Saved on the phone: the saved settings are loaded (the phone's values win over changes not saved here)."""
		if self.is_open and conf_stamp() != self.stamp:
			self.settings.load()
			agreed_elsewhere(self)
			self.build()

	@guarded
	def signed_in(self, *args):
		"""The sign-in saved the token and the fork owner: only those two are taken over, other changes stay."""
		if not self.is_open or conf_stamp() == self.stamp:
			return
		s, sections = read_conf()
		for key in ("token", "fork_owner"):
			element = getattr(self.c, key)
			element.value = s[key]
			element.save()
		ignored = ("token", "fork_owner", "token_file")
		only_link = ({k: v for k, v in s.items() if k not in ignored} == {k: v for k, v in (self.settings.loaded or {}).items() if k not in ignored}
			and without_upload(layout.fill_in(sections, box_spread())[0]) == without_upload(getattr(self.settings, "sections", None)))
		self.settings.loaded = dict(self.settings.loaded, token=s["token"], fork_owner=s["fork_owner"])
		if only_link:  # the sign-in changed only these two, taken over above
			self.settings.stamp = conf_stamp()
		# else something else was saved meanwhile (the phone page): GREEN still asks before it overwrites it
		login = github_signin.snapshot().get("login")
		if login and s["token"]:
			remember_login(s["token"], login)
		self.build()

	# --- status

	def show_state(self, extra=None):
		"""Short lines from state.json (layout.status_lines); first the result of the last action, which stays until
		the next one."""
		if extra is not None:
			self.last_result = extra
		state = current_state()
		ours = os.path.exists(uploader.SATELLITES)
		now = time.time()
		sat = {"schedule": self.c.sat_schedule.value, "weekday": int(self.c.sat_weekday.value), "time": tuple(self.c.sat_time.value),
			"window": self.settings.window("sat_window")}
		networks = {kind: os.path.exists(uploader.network_target(kind)) for kind, delivery, _f in layout.NETWORK_KINDS
			if delivery in self.settings.tuners} if self.part == "satellites" else None
		lines = layout.status_lines(state, self.part, ours, self.c.contribute.value, restart_when(sat, now), networks,
			next_update=next_update_text(sat, state, now) if self.part == "satellites" else False)
		if self.part in ("scan", "contribute") and self.c.contribute.value:
			reason = unavailable("full" if self.c.source.value == "full" else "scan") if self.c.source.value in ("scan", "full") else ""
			if self.part == "contribute" and not countries.valid(self.c.region.value):
				lines.insert(0, _(layout.COUNTRY_MISSING))  # only when no country is shown: a shown one counts as chosen
			if self.part == "contribute" and any(not e.value for _k, e in self.settings.dishes):
				lines.insert(0, _(layout.DISH_MISSING))
			if reason and self.part == "scan":
				lines.insert(0, _("This image can not scan; uploading the box's lamedb5 and updating satellites.xml still work."))
			sc = {"schedule": self.c.schedule.value, "weekday": int(self.c.weekday.value), "time": tuple(self.c.time.value),
				"window": self.settings.window("window")}
			nxt = scanlogic.next_chance(now, sc, state.get("scheduled", 0))
			lines.append(_("Next scheduled scan: %(when)s") % {"when": layout.when_text(*nxt)} if nxt else _("No scheduled scan"))
		if self.last_result:
			lines.insert(0, self.last_result)
		# the result of an update can have a line per file: the block shows at most STATUS_LINES + 1 lines
		self["status"].setText("\n".join("\n".join(lines).split("\n")[:layout.STATUS_LINES + 1]))

	# --- contributing

	def test(self):
		if self.busy or not self.c.contribute.value:
			return
		s, _unused = self.settings.collect()
		self.busy = True
		self["status"].setText(_("Testing the connection ..."))
		threads.deferToThread(uploader.test_connection, s).addCallbacks(self.tested, self.failed)

	def tested(self, result):
		if not self.is_open:
			return
		self.busy = False
		ok, lines = result
		text = "\n".join(layout.connection_lines(lines))
		open_screen(self.session, None, MessageBox, text, MessageBox.TYPE_INFO if ok else MessageBox.TYPE_ERROR)
		self.show_state()

	def failed(self, f):
		if not self.is_open:
			return
		self.busy = False
		self.show_state(layout.result_line(False, f.value, token=bool(self.c.token.value)))

	def upload_now(self):
		if self.busy or not self.c.contribute.value:
			return
		s, sections = self.settings.collect()
		source = scanlogic.scan_settings(sections.get("scan"))["source"]
		file = SCAN_FILE if source in ("scan", "full") and os.path.exists(SCAN_FILE) else uploader.LAMEDB
		try:
			question = upload_question(file, s)
		except Exception as e:  # nothing to upload (no transponders, a damaged file)
			self.show_state(layout.result_line(False, e))
			return
		ask(self.session, lambda: self.upload_confirmed(file, s), question)

	def upload_confirmed(self, file, s):
		self.last_upload = file
		self.busy = True
		self["status"].setText(_("Uploading ..."))
		upload(file, self.uploaded, s)

	def uploaded(self, ok, message):
		if not self.is_open:
			return
		self.busy = False
		job = current_state().get("upload") or {}
		outcome = {"kind": "upload", "result": job.get("result"), "count": job.get("count") or 0} if ok else None
		self.show_state(layout.result_line(ok, message, token=bool(self.c.token.value), outcome=outcome))
		fork = None if ok else uploader.fork_behind(message)
		if fork:
			self.ask_fork_behind(fork)

	# --- the fork is behind and the receiver may not bring it up to date

	def ask_fork_behind(self, fork):
		"""Not sent because the fork is behind: do it myself (link and QR code, then try again), automatically from
		now on (link again with the permission for it, then try again), or later (the scan waits for the next try)."""
		from Screens.ChoiceBox import ChoiceBox

		@guarded
		def chosen(choice):
			if not choice or not self.is_open:
				return
			if choice[1] == "self":
				open_screen(self.session, guarded(lambda again=False: again and self.retry_upload()), ForkSyncScreen, fork["url"])
			elif choice[1] == "auto":
				self.fork_automatically()
		open_screen(self.session, chosen, ChoiceBox, title=_(layout.FORK_BEHIND), list=[(label, key) for key, label in layout.fork_choices()])

	def fork_automatically(self):
		"""Update my fork automatically goes on (saved at once, like the token of a sign-in); a token of Sign in with
		GitHub (or none) is renewed by linking again, a token made by hand needs the permission "workflow": which one,
		and a new token via the phone."""
		self.switch_on_sync_fork()
		signin = bool(uploader.github_client_id(self.settings.loaded))
		self.stamp = conf_stamp()
		if layout.fork_auto_route(self.c.token.value, signin) == "signin":
			open_screen(self.session, self.fork_linked, LinkScreen, self.settings, False, True)
			return
		from Screens.ChoiceBox import ChoiceBox
		token = self.c.token.value

		@guarded
		def chosen(choice):
			if not choice or choice[1] != "phone" or not self.is_open:
				return
			if not web_registered:
				open_screen(self.session, None, MessageBox, _("The settings page needs OpenWebif, which is not installed or not running on this receiver."), MessageBox.TYPE_ERROR)
				return
			self.stamp = conf_stamp()
			open_screen(self.session, guarded(lambda *a: self.fork_token_back(token)), PhoneSetupScreen)
		open_screen(self.session, chosen, ChoiceBox, title=_(layout.FORK_TOKEN),
			list=[(_("Token via phone"), "phone"), (_(layout.FORK_LATER), "later")])

	def switch_on_sync_fork(self):
		if self.c.sync_fork.value and self.settings.loaded.get("sync_fork"):
			return
		with webconfig.SETTINGS_LOCK:
			s, sections = read_conf()
			webconfig.save_settings(CONF, dict(s, sync_fork=True), sections)
		self.c.sync_fork.value = True
		self.c.sync_fork.save()
		self.settings.loaded = dict(self.settings.loaded, sync_fork=True)
		self.settings.stamp = conf_stamp()  # our own change

	@guarded
	def fork_linked(self, *args):
		"""Back from linking again: the new token is taken over and the upload is tried again at once."""
		if not self.is_open:
			return
		old = self.c.token.value
		if conf_stamp() != getattr(self, "stamp", None):
			self.signed_in()
		if self.c.token.value and self.c.token.value != old:  # a new token: not when the sign-in did not work
			self.retry_upload()

	@guarded
	def fork_token_back(self, old):
		"""Back from the phone page: a new token is taken over and the upload is tried again."""
		if not self.is_open:
			return
		self.phone_done()
		if self.c.token.value and self.c.token.value != old:
			self.retry_upload()

	def retry_upload(self):
		"""Try again: the same file with the settings on the screen (asked already, so no question again)."""
		if self.busy or not self.c.contribute.value:
			return
		s, _unused = self.settings.collect()
		file = getattr(self, "last_upload", None) or uploader.LAMEDB
		if not os.path.exists(file):
			file = uploader.LAMEDB
		self.upload_confirmed(file, s)

	def scan_now(self):
		if self.busy or not self.c.contribute.value:
			return
		refused = manual_scan_refusal(self.session, self.c.source.value, self.settings.collect()[1])
		if refused:
			open_screen(self.session, None, MessageBox, *refused)
			return
		if self.c.source.value == "full":
			text = _("Run a full scan of the chosen satellites now? The live service is stopped. The channel list is backed up "
				"first and restored when the scan has finished; this can take many minutes.")
		else:
			text = _("Check the transponders of the chosen satellites now? The live service is stopped during the check; the channel list is not changed.")
		open_screen(self.session, self.scan_confirmed, MessageBox, text, MessageBox.TYPE_YESNO)

	@guarded
	def scan_confirmed(self, answer):
		if not answer:
			return
		_unused, sections = self.settings.collect()
		refused = manual_scan_refusal(self.session, self.c.source.value, sections)  # again: the question has no time limit
		if refused:
			open_screen(self.session, None, MessageBox, *refused)
			return
		self.busy = True
		self.job = scan(self.session, self.scanned, self.show_progress, manual=True, sections=sections)

	@guarded
	def show_progress(self, text, percent=None):
		"""The progress of a scan started here: the text in the status block, the bar under it."""
		if not self.is_open:
			return
		self["status"].setText(text)
		if percent is not None and self.has_bar:
			self["progress"].setValue(percent)
			self["progress"].show()

	@guarded
	def hide_progress(self):
		if self.has_bar:
			self["progress"].hide()

	def scanned(self, ok, message):
		if not self.is_open:
			return
		self.busy = False
		self.job = None
		self.hide_progress()
		job = current_state().get("scan") or {}
		outcome = None
		if ok and job.get("total") is not None:
			outcome = dict(kind="scan", found=job.get("found", 0), total=job.get("total", 0), positions=", ".join(job.get("positions") or []) or "-")
		elif ok and job.get("found") is not None:
			outcome = dict(kind="full_scan", found=job.get("found", 0), positions=", ".join(job.get("positions") or []) or "-")
		self.show_state(layout.result_line(ok, message, outcome=outcome))
		weak = layout.weak_text(job.get("weak") or [], job.get("weak_count")) if ok else ""
		if weak:  # help to point the dish: the transponders that only just lock
			open_screen(self.session, None, MessageBox, weak, MessageBox.TYPE_INFO)


CONSENT_ACCEPTED = "accepted"  # what the consent screen closes with after GREEN, and only then


class ConsentScreen(SubScreen):
	"""Step 1 of switching on "Contribute scans": on one screen what happens automatically, what becomes public
	and what never does, with the three choices that go with it (country, receiver name, channels). GREEN agrees, RED
	leaves contributing off. Nothing is saved here: the Contribute scans screen saves."""

	intro = 190  # eight lines (a test keeps the text of every language within them)

	def __init__(self, session, settings):
		SubScreen.__init__(self, session, settings, "consent")
		self["intro"] = Label(layout.consent_text(settings.values(), settings.c.weekday.value, tuple(settings.c.time.value)))

	@guarded
	def keySave(self, force=False):
		self.settings.relayout()
		if any(not e.value for _k, e in self.settings.dishes):  # required ("Don't know" is a choice)
			open_screen(self.session, None, MessageBox, _(layout.DISH_MISSING), MessageBox.TYPE_INFO)
			return
		self.close(CONSENT_ACCEPTED)

	@guarded
	def cancel(self):
		self.close(False)

	@guarded
	def keyCancel(self):
		self.cancel()

	@guarded
	def closeRecursive(self):
		"""A long EXIT (ConfigListScreen closes with True there) is never consent."""
		self.cancel()

	def show_state(self, extra=None):
		missing = [] if countries.valid(self.c.region.value) else [_(layout.COUNTRY_MISSING)]
		if any(not e.value for _k, e in self.settings.dishes):
			missing.append(_(layout.DISH_MISSING))
		self["status"].setText("\n".join(missing))


class LinkScreen(QrScreen):
	"""Linking the receiver to GitHub in one step: sign in with the code (QR code), or a token via the phone page
	(BLUE) or masked on the TV (YELLOW). When signing in can not work, the screen
	says why and offers the token only. step: step 2 of switching on Contribute scans (else: link again)."""

	def __init__(self, session, settings, step=False, sync_fork=None):
		title = _(LINK_STEP_TITLE) if step else _("Link to GitHub")
		self.sync_fork = sync_fork  # "Automatically from now on": the sign-in asks for "workflow" too
		QrScreen.__init__(self, session, title)
		f = scale()
		s = lambda v: int(v * f)
		self.qr_size = s(360)
		buttons = "".join('<widget %s="key_%s" %sposition="%d,%d" size="%d,%d" backgroundColor="%s" font="Regular;%d" halign="center" valign="center" />'
			% ("source" if c == "red" else "name", c, 'render="Label" ' if c == "red" else "", s(20 + 295 * i), s(545), s(280), s(38),
			BUTTON_COLOURS[c], s(18)) for i, c in enumerate(layout.COLORS) if c != "green")
		self.skin = """<screen name="ChannelListsUpdateLink" position="center,center" size="%d,%d" title="%s">
		<widget name="qr" position="%d,%d" size="%d,%d" alphatest="off" />
		<widget name="code" position="%d,%d" size="%d,%d" font="Regular;%d" halign="center" valign="center" />
		<widget name="text" position="%d,%d" size="%d,%d" font="Regular;%d" />
		<widget name="note" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#bbbbbb" />
		<widget name="status" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#ffcc00" />%s
		</screen>""" % (s(1200), s(600), title, s(20), s(20), self.qr_size, self.qr_size,
			s(400), s(20), s(780), s(70), s(44), s(400), s(100), s(780), s(150), s(19), s(400), s(255), s(780), s(230), s(17),
			s(400), s(495), s(780), s(40), s(19), buttons)
		self.settings = settings
		self["note"] = Label("")
		for color in ("yellow", "blue"):
			self["key_" + color] = Label("")
		self["key_yellow"].setText(_("Token on the TV"))
		self["key_blue"].setText(_("Token via phone"))
		self["link_actions"] = ActionMap(["ColorActions"], {"yellow": self.token_tv, "blue": self.token_phone}, -2)
		self.client_id = uploader.github_client_id(settings.loaded)
		self.done_ticks = 0
		self.signing_in = False

	@guarded
	def started(self):
		if self.client_id:
			self.signing_in = github_signin.start(spawn, sync_fork=self.sync_fork)
		QrScreen.started(self)

	@guarded
	def tick(self):
		if self.settings.c.token.value and not self.signing_in:
			self.close(True)  # linked meanwhile (token on the TV or from the phone)
			return
		if not self.signing_in:
			self.set_qr("")
			self["code"].setText("")
			self["text"].setText(_(layout.SIGNIN_UNAVAILABLE) if not self.client_id
				else _("Sign in with GitHub: %(reason)s") % {"reason": layout.translated(github_signin.snapshot()["message"])})
			self["note"].setText(_(layout.TOKEN_HINT))
			self["status"].setText("")
			return
		state = github_signin.snapshot()
		if state["state"] == "waiting":
			self.set_qr(state["uri"])
			self["code"].setText(state["user_code"])
			self["text"].setText(_(LINK_STEPS) % {"url": state["uri"].replace("https://", "")})
			workflow = self.sync_fork if self.sync_fork is not None else self.settings.c.sync_fork.value
			self["note"].setText(_(LINK_WHY) + "\n\n" + _(LINK_NOTE if workflow else LINK_NOTE_PLAIN))
			left = state["remaining"]
			self["status"].setText(_("Waiting for GitHub ... (%(time)s left)") % {"time": "%d:%02d" % (left // 60, left % 60)})
		elif state["state"] == "starting":
			self["status"].setText(_("Asking GitHub for a code ..."))
		elif state["state"] == "done":
			self.set_qr("")
			self["code"].setText("")
			self["text"].setText("")
			self["status"].setText(_("Signed in: %(user)s") % {"user": state.get("login") or layout.translated(state["message"])})
			self.done_ticks += 1
			if self.done_ticks >= 3:
				self.close(True)
		elif state["state"] == "idle":  # cancelled on the settings page
			self.set_qr("")
			self["code"].setText("")
			self["text"].setText("")
			self["status"].setText(_("Sign-in cancelled."))
		elif state["state"] == "error":
			self.set_qr("")
			self["code"].setText("")
			self["status"].setText(_("Error: %(reason)s") % {"reason": layout.translated(state["message"])})

	@guarded
	def cleanup(self):
		if github_signin.running():
			github_signin.cancel()
		QrScreen.cleanup(self)

	@guarded
	def token_tv(self):
		open_screen(self.session, self.token_back, SubScreen, self.settings, "token")

	@guarded
	def token_phone(self):
		if not web_registered:
			open_screen(self.session, None, MessageBox, _("The settings page needs OpenWebif, which is not installed or not running on this receiver."), MessageBox.TYPE_ERROR)
			return
		save_for_phone(self.settings)
		open_screen(self.session, self.token_back, PhoneSetupScreen)

	@guarded
	def token_back(self, *args):
		if changed_elsewhere(getattr(self.settings, "stamp", None)) and not self.settings.changed():
			self.settings.load()  # saved on the phone: the TV shows what the phone saved (the TV's values were saved first)
		s, _unused = read_conf()
		if s.get("token") and not self.settings.c.token.value:  # saved from the phone
			self.settings.c.token.value = s["token"]
			self.settings.c.token.save()
			self.settings.loaded = dict(self.settings.loaded, token=s["token"])
			self.settings.stamp = conf_stamp()
		if self.settings.c.token.value:
			if github_signin.running():
				github_signin.cancel()
			self.close(True)


LINK_STEP_TITLE = layout.N_("Contribute scans - step 2 of 2: link to GitHub")
LINK_STEPS = layout.N_("1. Scan the code with your phone, or go to %(url)s\n2. Log in to GitHub (or create a free account) and "
	"enter the code above.\n3. Press Authorize.")
LINK_WHY = layout.N_("Why? Your scans go into the project as a proposal under your name. For that the receiver must be able "
	"to make a copy (fork) and a proposal for you.")
LINK_NOTE_PLAIN = layout.N_("Note: GitHub gives this link write access to all your public repositories. You can always "
	"revoke it: github.com > Settings > Applications.")
LINK_NOTE = layout.N_("Note: GitHub gives this link write access to all your public repositories, also to their workflow "
	"files (to keep your fork up to date). You can always revoke it: github.com > Settings > Applications.")


def deviation_question(d, ours_exists):
	"""The question when a new satellites.xml (or cables.xml, terrestrial.xml: d["file"]) differs a lot from the one in
	use: plain words, the numbers, and the way back (the line that exists after installing it)."""
	kind = d.get("file", "satellites")
	if kind != "satellites":
		name = layout.network_file(kind)
		restore = (_(layout.RESTORE_PREVIOUS_FILE) if ours_exists else _(layout.USE_IMAGE_FILE)) % {"file": name}
		if d.get("lost"):
			return _("The new %(file)s is very different from the one you use now (%(missing)d of %(total)d networks missing). "
				"This may be a mistake in the project's list. Install it anyway? You can always go back with '%(restore)s'.") % {
				"file": name, "missing": d["lost"], "total": d.get("networks", 0), "restore": restore}
		return _("The new %(file)s is very different from the one you use now (%(new)d instead of %(old)d transponders). "
			"This may be a mistake in the project's list. Install it anyway? You can always go back with '%(restore)s'.") % {
			"file": name, "new": d.get("transponders", 0), "old": d.get("current_transponders", 0), "restore": restore}
	restore = _(layout.RESTORE_PREVIOUS) if ours_exists else _(layout.USE_IMAGE)
	if d.get("lost"):
		return _("The new satellites.xml is very different from the one you use now (%(missing)d of %(total)d positions missing). "
			"This may be a mistake in the project's list. Install it anyway? You can always go back with '%(restore)s'.") % {
			"missing": d["lost"], "total": d.get("positions", 0), "restore": restore}
	return _("The new satellites.xml is very different from the one you use now (%(new)d instead of %(old)d transponders). "
		"This may be a mistake in the project's list. Install it anyway? You can always go back with '%(restore)s'.") % {
		"new": d.get("transponders", 0), "old": d.get("current_transponders", 0), "restore": restore}


def upload_question(file, s):
	"""What Upload now would send, to confirm (default No): which file (the last scan with its time, or the channel
	list), its transponders and positions, the number of channels, cable/terrestrial data when shared, as which
	receiver, and that it becomes public. Raises UploadError."""
	with open(file, encoding="utf-8", errors="replace") as f:
		text = f.read()
	s = uploader.normalize(s)
	channels = uploader.channel_list_for(file, text) if s["services"] or s["share_cable"] or s["share_terrestrial"] else ("", "")
	prepared = uploader.prepare_upload(s, text, channel_text=channels[0], lcn_text=channels[1])
	count, positions = uploader.summarize(prepared["content"])
	if not prepared["transponders"]:
		raise uploader.UploadError("%s has no satellite transponders, nothing to upload" % file)
	shown = ", ".join(positions[:6]) + (", ..." if len(positions) > 6 else "")
	name = uploader.with_default_name(s)["name"]
	values = {"count": count, "positions": shown, "name": name, "repo": uploader.upstream(s), "when": layout.when_text(os.path.getmtime(file))}
	extra = ""
	if prepared["services"]:
		extra += "\n\n" + _("Channels: %(services)d") % {"services": prepared["services"]}
	if prepared["groups"]:
		extra += "\n\n" + _("Also cable or terrestrial data: it shows roughly where you live.") + " (%s)" % ", ".join(
			"%s %s" % (s["region"], name) for _d, name in sorted(prepared["groups"].items()))
	if file == SCAN_FILE:
		return _("Upload the last scan (%(when)s: %(count)d transponders on %(positions)s) as receiver %(name)s?\n\n"
			"It becomes public in a pull request to %(repo)s.") % values + extra
	return _("Upload the channel list of the box (%(count)d transponders on %(positions)s) as receiver %(name)s?\n\n"
		"It becomes public in a pull request to %(repo)s.") % values + extra


class WhatsNewScreen(Screen):
	"""What changed in the installed lists: satellites.xml per satellite, then cables.xml, terrestrial.xml and atsc.xml."""

	def __init__(self, session):
		Screen.__init__(self, session)
		f = scale()
		s = lambda v: int(v * f)
		self.skin = """<screen name="ChannelListsUpdateWhatsNew" position="center,center" size="%d,%d" title="What's new">
		<widget name="text" position="%d,%d" size="%d,%d" font="Regular;%d" />
		<widget source="key_red" render="Label" position="%d,%d" size="%d,%d" backgroundColor="#9f1313" font="Regular;%d" halign="center" valign="center" />
		</screen>""" % (s(900), s(580), s(10), s(10), s(880), s(505), s(17), s(10), s(530), s(212), s(35), s(18))
		self.setTitle(_("What's new"))  # the heading on the phone page too
		state = scanlogic.load_state(STATE_FILE)
		lines = changes.whats_new_networks(state, changes.whats_new_lines(state, changes.load(CHANGES_FILE)))
		self["text"] = ScrollLabel("\n".join(lines))
		if changes.own_entries(state) or changes.channel_news(state):
			uploader.own_changes_told(STATE_FILE)  # the note does not have to tell it any more
		self["key_red"] = StaticText(_("Close"))
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], {
			"cancel": self.close, "ok": self.close, "red": self.close,
			"up": self["text"].pageUp, "down": self["text"].pageDown, "left": self["text"].pageUp, "right": self["text"].pageDown,
		}, -1)


OWN_NOTE_DELAY = 8  # seconds after switching on: the TV has a picture by then
OWN_NOTE_SECONDS = 10


class OwnChangesNote(Screen):
	"""A few lines at the top of the picture. Shown with session.instantiateDialog, so it never takes a key and nothing waits
	for it; the timer of show_own_changes takes it away."""

	def __init__(self, session, text):
		Screen.__init__(self, session)
		f = scale()
		s = lambda v: int(v * f)
		height = 24 * (text.count("\n") + 1) + 20
		self.skin = """<screen name="ChannelListsUpdateNote" position="center,%d" size="%d,%d" flags="wfNoBorder" zPosition="5" title="Channel Lists Update">
		<widget name="text" position="%d,%d" size="%d,%d" font="Regular;%d" halign="center" valign="center" />
		</screen>""" % (s(40), s(620), s(height), s(10), s(10), s(600), s(height - 20), s(18))
		self["text"] = Label(text)


def live_tv_in_front(session):
	"""True when only the InfoBar is there: no menu, no question, no recording that plays."""
	from Screens.InfoBar import InfoBar
	return InfoBar.instance is not None and session.current_dialog is InfoBar.instance


def show_own_changes_later(session):
	"""After switching on: what the updates in standby changed for the satellites and regions of this box, once. Nothing
	changed for this box: nothing at all."""
	if not changes.own_note(scanlogic.load_state(STATE_FILE)) or not layout.sat_settings(read_conf()[1])["whats_new"]:
		return
	timer = eTimer()
	timer.callback.append(guarded(lambda: own_note_timers.remove(timer) or show_own_changes(session)))
	own_note_timers.append(timer)  # enigma2 stops a timer nobody holds
	timer.start(OWN_NOTE_DELAY * 1000, True)


own_note_timers = []


def show_own_changes(session):
	if in_standby() or not live_tv_in_front(session):
		return  # the next time
	text = changes.own_note(scanlogic.load_state(STATE_FILE))
	if not text:
		return
	dialog = session.instantiateDialog(OwnChangesNote, text)
	dialog.show()
	uploader.own_changes_told(STATE_FILE)
	timer = eTimer()
	timer.callback.append(guarded(lambda: own_note_timers.remove(timer) or session.deleteDialog(dialog)))
	own_note_timers.append(timer)
	timer.start(OWN_NOTE_SECONDS * 1000, True)


def watch_whats_new(session):
	"""Shows the notes when the box leaves standby (every standby gets its own one-time hook)."""
	@guarded
	def entered(element):
		from Screens import Standby
		if Standby.inStandby is not None:
			Standby.inStandby.onClose.append(guarded(lambda: show_own_changes_later(session)))
			Standby.inStandby.onClose.append(guarded(show_waiting_report_notice))
			Standby.inStandby.onClose.append(guarded(lambda: region_choice is not None and region_choice.tell()))
	try:
		config.misc.standbyCounter.addNotifier(entered, initial_call=False)
	except Exception as e:
		log("what's new watcher: %s" % e)


# --- first start: one question ----------------------------------------------------------------------------------

def broken_settings_to_tell():
	"""The settings file that could not be read and was kept (webconfig.save_settings), once per file: its name, or None."""
	path = CONF + uploader.BROKEN
	try:
		changed = os.stat(path).st_mtime_ns
	except OSError:
		return None
	if uploader.load_json(STATE_FILE).get("broken_settings_told") == changed:
		return None
	uploader.update_json(STATE_FILE, lambda state: state.update(broken_settings_told=changed))
	return path


def ask_first_question(session, then=None):
	"""Asks once whether to use (and weekly update) the satellites.xml of this project."""
	@guarded
	def answered(answer):
		try:
			with webconfig.SETTINGS_LOCK:
				s, sections = read_conf()
				sections, _unused = layout.fill_in(sections, box_spread())
				webconfig.save_settings(CONF, s, layout.answer_first_question(sections, bool(answer)))
		except OSError as e:
			log("cannot save the answer: %s" % e)
		if answer:
			log("satellites.xml of the project: weekly update switched on")
		if then:
			then()

	question = layout.first_question(layout.uses_satellites(configured_satellites(), uploader.tuner_deliveries()))
	try:
		open_screen(session, answered, MessageBox, question, MessageBox.TYPE_YESNO, default=True,
			list=layout.first_answers())
	except TypeError:  # an old MessageBox without its own answers: Yes and No
		open_screen(session, answered, MessageBox, question, MessageBox.TYPE_YESNO, default=True)


# --- test and report a problem ----------------------------------------------------------------------------------

def tuner_results():
	"""The tuners as enigma2 sees them, for the self-test (positioner, unicable, FBC when recognisable)."""
	out = []
	try:
		slots = list(getattr(nimmanager, "nim_slots", []) or [])
	except Exception:
		slots = []
	if not slots:
		return [(selftest.WARN, "tuners", selftest.M(selftest.N_("no tuners found")))]
	for nim in slots:
		try:
			slot = getattr(nim, "slot", len(out))
			name = getattr(nim, "friendly_full_description", None) or getattr(nim, "description", "") or str(nim)
			notes = []
			try:
				if nimmanager.getRotorSatListForNim(slot):
					notes.append(selftest.M(selftest.N_("positioner")))
			except Exception:
				pass
			try:
				if "unicable" in str(nimmanager.getNimConfig(slot).dvbs.configMode.value).lower() or "unicable" in name.lower():
					notes.append(selftest.data("unicable"))
			except Exception:
				pass
			for attr in ("isFBCTuner", "isFBCRoot", "isFBCLink"):
				try:
					if getattr(nim, attr)():
						notes.append(selftest.data("FBC"))
						break
				except Exception:
					pass
			listed = {"n%d" % i: note for i, note in enumerate(notes)}  # "name (positioner, FBC)": the notes translated
			out.append((selftest.INFO, "tuners", selftest.M("%(name)s" + (" (" + ", ".join("%%(%s)s" % k for k in listed) + ")" if notes else ""),
				name=name, **listed)))
		except Exception as e:
			out.append((selftest.WARN, "tuners", selftest.M(selftest.N_("a tuner could not be read: %(error)s"), error=str(e))))
	return out


def feature_results():
	unavailable("scan")  # fills features
	out = []
	for key, value in sorted(features.items()):
		answer = selftest.N_("yes") if value else selftest.N_("no") if value is False else selftest.N_("unknown")
		status = selftest.INFO if key in scanlogic.OPTIONAL_FEATURES and not value else selftest.feature_status(value)
		out.append((status, "image", selftest.M("%(feature)s: %(answer)s", feature=key, answer=selftest.M(answer))))
	for part in ("scan", "full", "restart"):
		reason = unavailable(part)
		if reason:
			out.append((selftest.WARN, "image", reason))
	return out


def schedule_results(now, sections, state, sat):
	"""Self-test lines of the two schedules (window and next chance) and of a satellites.xml that is not active yet."""
	return selftest.schedules(now, sections, state, sat)


def selftest_facts():
	"""On the main thread: the self-test lines that read enigma2 (features of the image, tuners, schedules), which is
	not thread-safe. The rest of the self-test (files, network) runs in a thread with these lines (run_selftest)."""
	s, sections = read_conf()
	sections, _unused = layout.fill_in(sections)
	out = []
	for part in (feature_results, tuner_results):
		try:
			out += part()
		except Exception as e:
			out.append((selftest.WARN, "image", selftest.M("%(part)s: %(error)s", part=part.__name__, error=error_text(e))))
	try:  # the scan is on, but no tuner has a satellite: every scan stops at once
		out += selftest.satellite_tuners(sections, [pos for pos, _name in configured_satellites()])
	except Exception as e:
		out.append((selftest.WARN, "tuners", selftest.data(error_text(e))))
	try:
		out += schedule_results(time.time(), sections, current_state(), layout.sat_settings(sections))
	except Exception as e:
		out.append((selftest.WARN, "schedule", selftest.data(error_text(e))))
	out += selftest.clock(time.time())
	try:
		out += selftest.regions(current_state())
	except Exception as e:
		out.append((selftest.WARN, "tuners", selftest.data(error_text(e))))
	try:
		out += security_results(s)
	except Exception as e:
		out.append((selftest.WARN, "security", selftest.data(error_text(e))))
	return out


def security_results(s):
	"""With a token on the box: whether OpenWebif asks for a password (selftest.security, also on the command line)."""
	return selftest.security(s, webconfig.openwebif_auth(openwebif_config()))


def run_selftest(facts):
	"""In a thread: the self-test with the enigma2 lines of selftest_facts (collected on the main thread); nothing of
	enigma2 is read here. -> (results, settings)."""
	s, sections = read_conf()
	sections, _unused = layout.fill_in(sections)
	results = selftest.run(s, sections, current_state(), extra=list(facts or ()),
		contribute=layout.plugin_settings(sections)["contribute"], source=layout.sat_settings(sections)["source"],
		tuners_from_state=False)  # selftest_facts asked enigma2 for the tuners
	return results, s


def live_frontend(session):
	"""Frontend data of the live service (orbital_position, frequency, polarization, tuner_number) or None."""
	try:
		service = session.nav.getCurrentService() if session else None
		info = service and service.frontendInfo()
		data = info and info.getAll(True)
		if data and data.get("tuner_type", "DVB-S") in ("DVB-S", "DVB-S2") and "orbital_position" in data:
			data = dict(data)
			try:
				status = info.getFrontendStatus() or {}
				data["locked"] = status.get("tuner_state") == "LOCKED" or bool(status.get("tuner_locked"))
			except Exception:
				data["locked"] = False
			return data
	except Exception as e:
		log("live frontend: %s" % e)
	return None


def cable_shared_slots(slots, live):
	"""The tuners among slots that can not tune freely while live TV runs (see scanlogic.shares_cable)."""
	if not live:
		return set()
	live_slot = live.get("tuner_number")
	nims = {getattr(n, "slot", i): n for i, n in enumerate(getattr(nimmanager, "nim_slots", []) or [])}

	def fbc(nim):
		try:
			return bool(nim.isFBCTuner())
		except Exception:
			return False
	out = set()
	for slot in slots:
		nim = nims.get(slot)
		try:
			mode = nimmanager.getNimConfig(slot).dvbs.configMode.value
		except Exception:
			mode = ""
		try:
			link = bool(nim.isFBCLink()) if nim is not None else False
		except Exception:
			link = False
		same_group = live_slot is not None and nim is not None and fbc(nim) and nims.get(live_slot) is not None and fbc(nims[live_slot])
		if scanlogic.shares_cable(mode, link, same_group):
			out.add(slot)
	return out


class TuneTest:
	"""Tunes up to three transponders of one position (those that locked in the last scan first) on free tuners, with
	the same tuner choice and lock timeout as the scan, and reports the tuner used. Live TV is never interrupted: only
	tuners that are free get a raw channel, and a tuner that shares the cable with live TV only tries transponders it
	can receive at the same time (same position, band and polarisation as the live service). Every free suitable tuner
	is tried. A recording that starts, or the screen that closes, ends it (abort). done(ok, message)."""

	def __init__(self, pos, done, settings=None, session=None):
		self.pos, self.done = pos, done
		self.session = session
		self.settings = scanlogic.scan_settings((settings or {}).get("scan") if isinstance(settings, dict) else None)
		self.channel = self.frontend = None
		self.attempts = []
		self.live = None
		self.cable_blocked = False
		self.finished = False
		self.timer = eTimer()
		self.timer.callback.append(self.poll)

	def start(self):
		reason = unavailable("scan")
		if reason:
			return self.done(False, reason)
		if not active_job.start("the tune test"):
			return self.done(False, "%s is running; try again later" % active_job.name)
		self.session.nav.record_event.append(self.record_event)
		try:
			self.prepare()
		except Exception as e:
			log("tune test: %s" % error_text(e))
			self.finish(False, error_text(e))

	@guarded
	def record_event(self, service, event):
		if is_recording(self.session):
			self.abort("a recording started")

	def abort(self, reason):
		self.finish(False, layout.failure_reason("aborted: " + reason))

	def finish(self, ok, message):
		"""Once: the tuner is free again, then done()."""
		if self.finished:
			return
		self.finished = True
		self.free()
		if self.record_event in self.session.nav.record_event:
			self.session.nav.record_event.remove(self.record_event)
		active_job.end()
		self.done(ok, message)

	def prepare(self):
		slots, rotor, skipped = slots_for(self.pos, self.settings)
		if skipped:
			return self.finish(False, "%s: %s" % (scanlogic.format_position(self.pos), skipped))
		try:
			with open(SCAN_FILE) as f:
				scan_text = f.read()
		except OSError:
			scan_text = ""
		self.live = live_frontend(self.session)
		transponders = scanlogic.tune_test_transponders(self.pos, scanlogic.tune_list(self.pos, nimmanager.getTransponders(self.pos)),
			scan_text, live=self.live)
		if not transponders:
			return self.finish(False, _("no transponders in satellites.xml for %(position)s") % {"position": scanlogic.format_position(self.pos)})
		self.rotor = rotor
		shared = cable_shared_slots(slots, self.live)
		self.plan, blocked = scanlogic.tune_test_plan(list(slots), transponders, self.live, shared)
		self.cable_blocked = bool(blocked)
		self.shared = shared
		self.next_tuner()

	def next_tuner(self):
		self.free()
		res = eDVBResourceManager.getInstance()
		while self.plan:
			slot, transponders = self.plan.pop(0)
			channel = res.allocateRawChannel(slot) if res else None
			frontend = channel and channel.getFrontend()
			if not frontend:
				continue  # in use (live TV, a recording): never taken away
			self.channel, self.frontend, self.slot = channel, frontend, slot
			lock, first_lock = scanlogic.lock_timeouts(self.settings, slot in self.rotor)
			self.check = scanlogic.TransponderCheck(transponders, lock, 0, first_lock)
			log("tune test: %s on tuner %s" % (scanlogic.format_position(self.pos), chr(65 + slot)))
			self.tune(self.check.start(time.monotonic()))
			self.timer.start(POLL_MS, True)
			return
		self.end()

	def tune(self, tp):
		self.current = tp
		p = eDVBFrontendParametersSatellite()
		for key in FE_KEYS:
			setattr(p, key, tp[key])
		feparm = eDVBFrontendParameters()
		feparm.setDVBS(p, False)
		self.frontend.tune(feparm)

	@guarded(recover=lambda self, e: self.end())
	def poll(self):
		if self.frontend is None:
			return
		status = {}
		self.frontend.getFrontendStatus(status)
		if self.finished:
			return
		state = status.get("tuner_state")
		reported = None
		if state == "LOCKED":
			reported = {}
			self.frontend.getTransponderData(reported, False)
		tp = self.current
		action = self.check.poll(state, time.monotonic(), reported)
		if self.check.results:
			self.attempts.append((self.slot, tp["frequency"], tp["polarisation"], "locked"))
			return self.end()
		if action in ("tune", "done"):
			self.attempts.append((self.slot, tp["frequency"], tp["polarisation"], "failed" if state == "FAILED" else "timeout"))
		if action == "tune":
			self.tune(self.check.current)
		if action == "done":
			return self.next_tuner()
		self.timer.start(POLL_MS, True)

	def free(self):
		self.timer.stop()
		self.frontend = None
		self.channel = None

	def end(self):
		args = (scanlogic.format_position(self.pos), self.attempts, self.live, self.cable_blocked)
		log("tune test: " + scanlogic.tune_test_message(*args)[1])
		ok, message = scanlogic.tune_test_message(*args, tr=_)
		self.finish(ok, message)


class TestScreen(Screen):
	"""Self-test, tune test and a report for an issue."""

	def __init__(self, session, settings):
		Screen.__init__(self, session)
		f = scale()
		s = lambda v: int(v * f)
		self.skin = """<screen name="ChannelListsUpdateTest" position="center,center" size="%d,%d" title="Test and report a problem">
		<widget name="text" position="%d,%d" size="%d,%d" font="Regular;%d" />
		<widget source="key_red" render="Label" position="%d,%d" size="%d,%d" backgroundColor="#9f1313" font="Regular;%d" halign="center" valign="center" />
		<widget source="key_green" render="Label" position="%d,%d" size="%d,%d" backgroundColor="#1f771f" font="Regular;%d" halign="center" valign="center" />
		<widget source="key_yellow" render="Label" position="%d,%d" size="%d,%d" backgroundColor="#7a6200" font="Regular;%d" halign="center" valign="center" />
		<widget source="key_blue" render="Label" position="%d,%d" size="%d,%d" backgroundColor="#18188b" font="Regular;%d" halign="center" valign="center" />
		</screen>""" % ((s(900), s(580), s(10), s(10), s(880), s(505), s(17))
			+ sum(((s(10 + 222 * i), s(530), s(212), s(35), s(18)) for i in range(4)), ()))
		self.setTitle(layout.screen_title("test"))
		self.settings = settings
		self.results = []
		self.busy = False
		self.job = None
		note = layout.translation_note()
		self["text"] = ScrollLabel(_(layout.DESCRIPTIONS["main:test"]) + "\n\n" + _("The tune test (YELLOW) tunes up to "
			"%(count)d transponders of a position, only on a free tuner.") % {"count": scanlogic.TUNE_TEST_COUNT}
			+ ("\n\n" + note if note else ""))
		buttons = layout.buttons("test", settings.c.contribute.value)
		for color in ("red", "green", "yellow", "blue"):
			self["key_" + color] = StaticText(buttons.get(color, ""))
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], {
			"cancel": self.close, "red": self.close, "ok": self.selftest, "green": self.selftest,
			"yellow": self.tune_test, "blue": self.report,
			"up": self["text"].pageUp, "down": self["text"].pageDown, "left": self["text"].pageUp, "right": self["text"].pageDown,
		}, -1)
		self.is_open = True
		self.onClose.append(self.closed)

	@guarded
	def closed(self):
		self.is_open = False
		if self.job is not None:
			self.job.abort("setup closed")

	@guarded
	def selftest(self, then=None):
		if self.busy:
			return
		self.busy = True
		self["text"].setText(_("Running the self-test ..."))

		def shown(result):
			self.busy = False
			if not self.is_open:
				return
			self.results, s = result
			self["text"].setText(selftest_screen(self.results))
			try:
				selftest.write_json(selftest.to_json(self.results, s, trigger="manual"))
			except Exception as e:
				log("cannot write the self-test JSON: %s" % error_text(e))
			if then:
				then(s)

		threads.deferToThread(run_selftest, selftest_facts()).addCallbacks(shown, lambda f: self.is_open and (setattr(self, "busy", False) or self["text"].setText(_("Self-test failed: %(reason)s") % {"reason": f.value})))

	@guarded
	def tune_test(self):
		if self.busy:
			return
		sats = configured_satellites()
		if not sats:
			self["text"].setText(_("No satellites configured for the tuners."))
			return
		from Screens.ChoiceBox import ChoiceBox
		open_screen(self.session, self.tune_chosen, ChoiceBox, title=_("Tune test: which position?"), list=[(n, p) for p, n in sats])

	@guarded
	def tune_chosen(self, choice):
		if not choice:
			return
		self.busy = True
		self["text"].setText(_("Tuning %(position)s ...") % {"position": choice[0]})

		def done(ok, message):
			self.busy = False
			self.job = None
			if self.is_open:
				self["text"].setText((_("OK: ") if ok else _("FAILED: ")) + layout.translated(message))
		self.job = TuneTest(choice[1], done, read_conf()[1], self.session)
		self.job.start()

	@guarded
	def report(self):
		def made(s):
			text = selftest.report_markdown(self.results, s)
			try:
				selftest.write_report(text)
			except OSError as e:
				log("cannot write the report: %s" % e)
			url = selftest.qr_issue_url(uploader.upstream(s), report_title(self.results), self.results, s)  # short: the code must stay readable
			open_screen(self.session, None, ReportScreen, url, text)
		self.selftest(made)


def selftest_screen(results):
	"""The self-test on the TV: first what needs attention (with what to do), then a short summary of the box, then
	the technical lines under Details (the full list is in the report)."""
	problems = [r for r in results if r[0] == selftest.FAIL] + [r for r in results if r[0] == selftest.WARN]
	checks = sum(1 for r in results if r[0] in (selftest.OK, selftest.WARN, selftest.FAIL))
	lines = []
	if not problems:
		lines.append(_("Everything OK (%(count)d checks)") % {"count": checks})
	for status, area, text in problems:
		# in the language of the box; an error in it as its short reason where known (a 404 of the project ...)
		token = "without a token" not in text
		lines.append("%s  %s: %s" % (layout.selftest_status(status), layout.selftest_area(area), layout.selftest_text(text, token)))
		advice = layout.advice(status, area, text)
		if advice:
			lines.append("      " + advice)
	first = lambda area: next((t for st, a, t in results if a == area), "")
	tuners = {}
	for st, area, text in results:
		if area == "tuners" and st == selftest.INFO:
			name = layout.tuner_short(text)
			tuners[name] = tuners.get(name, 0) + 1
	lines.append("")
	if first("box"):
		lines.append(_("Box: %(model)s") % {"model": layout.selftest_text(first("box"))})
	if first("image"):
		lines.append(_("Image: %(image)s") % {"image": layout.selftest_text(first("image"))})
	if tuners:
		lines.append(_("Tuners: %(tuners)s") % {"tuners": ", ".join("%d\u00d7 %s" % (n, name) for name, n in tuners.items())})
	lines.append(_("Plugin version: %(version)s") % {"version": uploader.package_version()})
	lines += ["", header_text(_("Details")), layout.selftest_lines(results), layout.selftest_summary(*selftest.counts(results))]
	return "\n".join(lines)


class ReportScreen(QrScreen):
	"""Report a problem in one step: the QR code opens the report page on the phone (with the key of this screen),
	with "Open a GitHub issue with this report" and "Copy report". Without OpenWebif: the new-issue link with a short
	summary."""

	report = True

	def __init__(self, session, url, text, notice=False):
		QrScreen.__init__(self, session, _("Report a problem"))
		self.key = None
		if web_registered:
			self.key = web_keys.issue()
			self.url = webconfig.page_url(box_ip(), openwebif_value("port", 80), self.key) + "&report=1"
			intro = _("Scan the code with your phone. The page shows the report with a button to open a GitHub issue with it "
				"(a GitHub account is needed) and a button to copy it. The report contains no token, IP addresses or serial numbers.")
			self.onClose.append(web_keys.revoke)
		else:
			self.url = url
			intro = _("Scan the code to open a new issue on GitHub with a short summary filled in (a GitHub account "
				"is needed). Paste the full report from the phone page of the plugin (Test and report a problem) into the "
				"issue. It contains no token, IP addresses, host names or serial numbers.")
		if notice:  # shown by itself after an update ("Report problems" on)
			intro = _("The self-test after the update found a problem.") + " " + intro
			if isinstance(notice, list):  # remembered only now that it is really on the screen
				self.notice_keys = notice
				self.onLayoutFinish.append(self.notice_shown)
		self["text"].setText(layout.report_text(intro, text, scale()))

	@guarded
	def started(self):
		self.set_qr(self.url)
		QrScreen.started(self)

	@guarded
	def tick(self):
		if self.key and not web_keys.remaining():  # the link has expired: never left open over live TV
			self.close()

	@guarded
	def notice_shown(self):
		report_notice_shown(self.notice_keys)


# --- entry points -----------------------------------------------------------------------------------------------

@guarded
def main(session, **kwargs):
	box_clock()  # the notation may have been changed in the settings of the image meanwhile
	open_screen(session, None, MainScreen)


def box_clock():
	"""The notation of times and dates of the box for the screens and the phone page (scanlogic.CLOCK). The time: the
	short time format of enigma2 (config.usage.time.short: 24-hour or am/pm, as the image shows it). The date: the
	date format of enigma2 when the user chose one in the settings of the image (own_date_format), else the date order
	of the language of the box (OpenATV's own default is the US order for most languages, also Dutch)."""
	time_format = date_format = ""
	try:
		usage = config.usage
		short = getattr(getattr(usage, "time", None), "short", None)
		time_format = str(short.value) if short is not None else ""
		date = getattr(usage, "date", None)
		if date is not None and own_date_format(date):
			for name in ("noDayNoYear", "short", "dayshort", "daylong", "date"):
				element = getattr(date, name, None)
				if element is not None and "%" in str(element.value):
					date_format = str(element.value)
					break
	except Exception as e:
		log("time notation of the box: %s" % e)
	if not time_format or not date_format:
		formats = locale_formats(box_language())
		time_format, date_format = time_format or formats[0], date_format or formats[1]
	scanlogic.set_clock(*scanlogic.clock_from_formats(time_format, date_format))
	log("time notation: %s, date: %s" % (scanlogic.CLOCK["time"], scanlogic.CLOCK["date"]))


DATE_SETTINGS = ("layout", "dateFormat", "monthFormat", "firstSeparator", "secondSeparator")


def own_date_format(date):
	"""Whether the user set a date format in the settings of the image: OpenATV saves its date settings
	(config.usage.date.layout and the rest) only when they differ from the default. OpenPLi has none of them and only
	a chosen format (config.usage.date.short ...): that one counts."""
	present = [getattr(date, name) for name in DATE_SETTINGS if getattr(date, name, None) is not None]
	if not present:
		return True
	return any(getattr(element, "saved_value", None) is not None for element in present)


def locale_formats(language):
	"""(time format, date format) of a language such as "nl_NL" (enigma2 itself does not set LC_TIME, so the locale of
	the process says "C"): read with that language for a moment, then the previous setting is back. The date format of
	an image without that locale: scanlogic.language_date_format."""
	import locale
	own = scanlogic.language_date_format(language)
	try:
		before = locale.setlocale(locale.LC_TIME)
	except Exception:
		return "", own
	try:
		for name in ([language + ".UTF-8", language] if language else []) + [before]:
			try:
				locale.setlocale(locale.LC_TIME, name)
				# the setting of before says nothing about the language: only when there is no language
				other = name == before and (language or name in ("C", "POSIX"))
				return locale.nl_langinfo(locale.T_FMT), own if other else locale.nl_langinfo(locale.D_FMT)
			except Exception:
				continue
		return "", own
	finally:
		try:
			locale.setlocale(locale.LC_TIME, before)
		except Exception:
			pass


def box_spread(folder=None):
	"""The moments of this box for the scan and the satellites.xml update (scanlogic.box_moment), from its salt; None
	when the salt can not be read or made (then the usual defaults apply)."""
	try:
		salt = uploader.box_salt(folder or WORKDIR)
	except Exception as e:
		log("box salt: %s" % error_text(e))
		return None
	return {"scan": scanlogic.box_moment(salt, "scan"), "satellites": scanlogic.box_moment(salt, "satellites")}


def fill_in_conf():
	"""Fills in what a new installation has not chosen yet (the moments of this box, contributing off); see
	layout.fill_in."""
	try:
		s, sections = read_conf()
		sections, changed = layout.fill_in(sections, box_spread())
		if changed:
			webconfig.save_settings(CONF, s, sections)
			log("settings filled in")
	except Exception as e:
		log("settings not filled in: %s" % e)


@guarded
def sessionstart(reason, session=None, **kwargs):
	global scheduler, web_registered, restore_standby
	if reason != 0 or session is None or scheduler is not None:
		return

	def step(name, fn, *args):
		"""Every part of the start on its own: one that fails (an API difference of an image, a strange value in the
		settings) is logged and the others still run; nothing reaches enigma2, which would crash at every start."""
		try:
			return fn(*args)
		except Exception as e:
			log("start: %s failed: %s" % (name, error_text(e)))
			return None
	step("language", follow_enigma2, box_clock)  # the dates follow a change of the language too
	step("time notation", box_clock)
	step("state", current_state)  # enigma2 has just read satellites.xml: a waiting installation is active now
	step("settings", fill_in_conf)
	step("tuner positions", save_tuner_positions)
	step("regions of the tuners", start_region_choice, session)
	scheduler = step("scheduler", Scheduler, session)
	step("what's new", watch_whats_new, session)
	step("self-test after an update", selftest_if_pending)
	web_registered = bool(step("settings page", register_web))
	step("questions of the settings page", web_confirm.start, session)
	if not restore_standby and step("restart marker", take_restart_marker):  # an image without autostart: late, but still
		restore_standby = True
	if restore_standby:
		step("back to standby", return_to_standby, session)
	else:  # a notice that a GUI restart took away before it was shown (in standby: when the box is switched on)
		step("waiting report notice", show_waiting_report_notice)


def plugin_icon():
	"""plugin_fhd.png (150x60) on full HD skins, plugin.png (100x40) otherwise."""
	try:
		from enigma import getDesktop
		return "plugin_fhd.png" if getDesktop(0).size().width() > 1280 else "plugin.png"
	except Exception:
		return "plugin.png"


def Plugins(**kwargs):
	return [
		PluginDescriptor(name="Channel Lists Update", description=_(layout.PLUGIN_DESCRIPTION),
			where=PluginDescriptor.WHERE_PLUGINMENU, icon=plugin_icon(), fnc=main),
		PluginDescriptor(where=PluginDescriptor.WHERE_AUTOSTART, fnc=autostart),
		PluginDescriptor(where=PluginDescriptor.WHERE_SESSIONSTART, fnc=sessionstart),
	]
