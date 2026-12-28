# -*- coding: utf-8 -*-
"""Channel Lists Update Lite: a small enigma2 menu around channel-lists-update.sh, for images where the full plugin
does not run (Python 2: VTi, OpenATV 6.x, the original Vu+ image and others).

It starts the script with one command, shows its output in enigma2's console and offers a restart of the GUI when a
list changed. Python 2.7 and 3, no f-strings, and only screens that every image has (ChoiceBox, MessageBox, Console,
TryQuitMainloop).
"""
from __future__ import absolute_import, division, print_function

import os

from Plugins.Plugin import PluginDescriptor
from Screens.ChoiceBox import ChoiceBox
from Screens.Console import Console
from Screens.MessageBox import MessageBox

try:
	from . import logic
	from .i18n import _, follow_enigma2, image_text
except (ImportError, ValueError):  # loaded as a top-level module (tests)
	import logic
	from i18n import _, follow_enigma2, image_text



def N_(text):
	"""A text to translate later, when it is shown (found by i18n_extract.py as _() is)."""
	return text


NAME = "Channel Lists Update Lite"
DESCRIPTION = N_("Update satellites.xml, cables.xml and terrestrial.xml")
# The kinds of lists with the title of their screen (translated when shown).
TITLES = (("satellites", N_("Satellites")), ("cables", N_("Cable")), ("terrestrial", N_("Terrestrial")))
# A line of a ChoiceBox is cut off at the right edge (about 58 characters on a 1280 skin): the menu line "Which lists"
# shows at most this many countries or positions per kind, the screen of a kind a few more.
SHORT, LONG = 2, 6
# A title shares its line with the clock of the skin: at most 36 characters, in every language (a test counts them).
# Commands that change the lists: after them the GUI must start again to read them.
CHANGING = ("update", "restore", "previous")
# How enigma2's console ends on most images. The Dutch of OpenATV 6.4 for it is "the full backup is done".
CONSOLE_END = "Execution finished!!"


def restart_gui(session):
	"""Restarts the GUI through enigma2's own TryQuitMainloop (it asks about running recordings), else quitMainloop."""
	try:
		from Screens.Standby import TryQuitMainloop
	except ImportError:
		TryQuitMainloop = None
	if TryQuitMainloop is not None:
		session.open(TryQuitMainloop, 3)
		return "TryQuitMainloop"
	from enigma import quitMainloop
	quitMainloop(3)
	return "quitMainloop"


class LiteMenu(object):
	"""The menu (a ChoiceBox) and what each entry starts. After an action the menu opens again; Exit leaves it."""

	def __init__(self, session, script=logic.SCRIPT, output=logic.OUTPUT, path=None):
		self.session = session
		self.script = script
		self.output = output
		self.path = path  # the PATH to look for crontab, opkg and curl in (None: the environment's)
		self.command = self.console = None
		self.refused = None  # the command line to run again once curl is installed
		self.menu_at = self.lists_at = None  # the entry chosen last: the cursor stands on it when the menu opens again

	# --- the menu ---------------------------------------------------------------------------------------------

	def schedule_text(self, state):
		if state == "on":
			return _("Weekly update: on (select to switch it off)")
		if state == "off":
			return _("Weekly update: off (select to switch it on)")
		return _("Weekly update: not available on this image")

	def entries(self):
		self.state = logic.schedule_state(self.path)
		return [
			(_("Update the lists now (for the tuners of this receiver)"), "update"),
			(_("Which lists: %s") % self.lists_summary(), "lists"),
			(_("Restore the lists"), "restore"),
			(_("Status: what is installed, backups, weekly update"), "status"),
			(self.schedule_text(self.state), "schedule"),
		]

	def choose(self, callback, title, entries, at=None):
		"""A ChoiceBox with the cursor on the entry with the value at, on the first line without it."""
		values = [value for _text, value in entries]
		self.session.openWithCallback(callback, ChoiceBox, title=title, list=entries,
			selection=values.index(at) if at in values else 0)

	def open(self):
		self.choose(self.chosen, NAME, self.entries(), self.menu_at)

	def chosen(self, answer):
		key = answer and answer[1]
		if not key:
			return
		self.menu_at = key
		if key == "restore":
			self.choose(self.restore_chosen, _("Restore the lists"), [
				(_("The previous version (before the last update)"), "previous"),
				(_("The lists of before the first update (the image's)"), "restore"),
			])
		elif key == "schedule":
			self.schedule()
		elif key == "lists":
			self.lists()
		else:
			self.run(key)

	def restore_chosen(self, answer):
		key = answer and answer[1]
		if key in ("previous", "restore"):
			self.run(key)
		else:
			self.open()

	# --- which lists (lists per country and position) --------------------------------------------------------

	def codes_text(self, kind, codes, limit):
		"""Positions as 13.0E (the script keeps tenths), countries in capitals; at most limit of them."""
		shown = [logic.position_text(c) if kind == "satellites" else c.upper() for c in codes]
		return logic.short_list(shown, limit) or "-"

	def choice_text(self, kind, item, short=False):
		"""The choice of one kind: on the menu line "Which lists" short (no list of positions, at most SHORT
		countries), on the screen of the kinds with the positions or countries."""
		item = item or {}
		choice = item.get("choice", "")
		limit = SHORT if short else LONG
		if choice == "all":
			return _("All")
		if choice in ("auto", ""):
			shown = self.codes_text(kind, item.get("proposal") or [], limit)
			if kind == "satellites":
				return _("My positions") if short else _("My positions (%s)") % shown
			return shown if short else _("Proposal (%s)") % shown
		if kind == "satellites" and "-" not in choice[1:]:
			return self.codes_text(kind, [c for c in choice.split(",") if c], limit)
		if kind == "satellites":
			return choice.upper()
		return self.codes_text(kind, logic.countries_of(choice), limit)

	def lists_summary(self):
		"""The kinds of tuners of this box (all three when the script does not say): satellites, cable, terrestrial; ATSC
		only with a tuner for it."""
		self.proposal = logic.read_proposal(self.script)
		shown = [self.choice_text(k, self.proposal.get(k), short=True) for k, _t in TITLES
			if k in self.proposal and self.proposal[k].get("tuner") is not False]
		return " · ".join(shown + (["ATSC"] if "atsc" in self.proposal else [])) or "-"

	def title_of(self, kind):
		return _(dict(TITLES)[kind])

	def lists(self):
		p = self.proposal = logic.read_proposal(self.script)
		labels = {"satellites": _("Satellites: %s"), "cables": _("Cable: %s"), "terrestrial": _("Terrestrial: %s")}
		entries = [(labels[k] % self.choice_text(k, p.get(k)), k) for k, _t in TITLES if k in p]
		entries.append((_("Search lists for cable: short or extended"), "search"))
		entries.append((_("All lists for now"), "all_lists"))
		self.choose(self.lists_chosen, NAME, entries, self.lists_at)

	def lists_chosen(self, answer):
		key = answer and answer[1]
		if not key:
			return self.open()
		self.lists_at = key
		if key == "all_lists":
			return self.run_line("update", logic.all_lists_line(self.script, self.output))
		if key == "search":
			return self.choose(self.search_chosen, _("Search lists for cable"),
				[(_("Short (CableBruteforce Kurz)"), "short"), (_("Extended (all search lists)"), "extended")],
				(self.proposal.get("search") or {}).get("choice"))
		item = self.proposal.get(key) or {}
		if key == "satellites":
			entries = [(_("Default of this box"), ""), (_("All"), "all"),
				(_("My positions (%s)") % self.codes_text("satellites", item.get("proposal") or [], LONG), "auto")]
			entries += [(r, r) for r in logic.RANGES]
		else:
			entries = [(_("Proposal (%s)") % self.codes_text(key, item.get("proposal") or [], LONG), ""),
				(_("All"), "all"), (_("Choose countries"), "choose")]
			if item.get("near"):
				entries.insert(1, (_("Border area: also %s") % self.codes_text(key, item["near"], LONG), "near"))
		self.kind = key
		self.choose(self.value_chosen, self.title_of(key), entries, self.current_value(key, item))

	def current_value(self, kind, item):
		"""The value of the line on the screen of a kind that is the choice now."""
		choice = item.get("choice", "")
		if kind == "satellites":
			return choice.upper() if choice.upper() in logic.RANGES else choice
		if choice in ("auto", "all", ""):
			return "all" if choice == "all" else ""
		near = item.get("near") or []
		if near and set(logic.countries_of(choice)) == set((item.get("proposal") or []) + near):
			return "near"
		return "choose"

	def value_chosen(self, answer):
		value = answer and answer[1]
		if value is None:
			return self.lists()
		item = self.proposal.get(self.kind) or {}
		if value == "near":
			value = ",".join((item.get("proposal") or []) + item["near"])
		if value == "choose":
			self.ticked = logic.countries_of(item.get("choice", "")) or list(item.get("proposal") or [])
			return self.tick()
		self.save(logic.LIST_KEYS[self.kind], value)

	def tick(self, at=None):
		"""The countries with their ticks; it opens again after every tick, with the cursor on that country (at)."""
		item = self.proposal.get(self.kind) or {}
		have = item.get("have") or [(c, c.upper()) for c in sorted(set((item.get("proposal") or []) + (item.get("near") or [])))]
		first = [c for c in (item.get("proposal") or []) + (item.get("near") or [])]
		order = [x for x in have if x[0] in first] + [x for x in have if x[0] not in first]
		entries = [(_("Done"), "")] + [(("[x] " if c in self.ticked else "[ ] ") + "%s (%s)" % (name, c.upper()), c) for c, name in order]
		self.choose(self.ticked_one, _("Choose countries"), entries, at)

	def ticked_one(self, answer):
		code = answer and answer[1]
		if code is None:
			return self.lists()
		if code == "" and not self.ticked:  # saved empty it would be the proposal
			return self.session.openWithCallback(lambda *_answer: self.tick(), MessageBox,
				_("Choose at least one country."), MessageBox.TYPE_INFO)
		if code == "":
			return self.save(logic.LIST_KEYS[self.kind], ",".join(self.ticked))
		if code in self.ticked:
			self.ticked.remove(code)
		else:
			self.ticked.append(code)
		self.tick(code)

	def search_chosen(self, answer):
		value = answer and answer[1]
		if value is None:
			return self.lists()
		self.save("SEARCH_LISTS", "" if value == "short" else value)

	def save(self, key, value):
		"""Saves the choice (the script writes its settings file) and asks to update the lists with it now."""
		if self.no_script():
			return
		self.forget_output()
		try:
			os.system(logic.set_line(key, value, self.script, self.output) + " >/dev/null")
		except OSError:
			pass
		error = logic.error_in(logic.read_output(self.output))
		if error:
			self.session.openWithCallback(lambda *_answer: self.lists(), MessageBox, _("Not saved: %s") % error,
				MessageBox.TYPE_ERROR)
			return
		self.session.openWithCallback(self.update_answer, MessageBox, _("Saved. Update the lists now with this choice?"),
			MessageBox.TYPE_YESNO)

	def update_answer(self, yes=False):
		if yes:
			self.run("update")
		else:
			self.lists()

	# --- weekly update ----------------------------------------------------------------------------------------

	def schedule(self):
		if self.state == "unavailable":
			self.session.openWithCallback(self.back, MessageBox, _("The weekly update is not available on this image: "
				"it has no crontab. Update the lists by hand now and then, for example after an image update."),
				MessageBox.TYPE_INFO)
		elif self.state == "on":
			self.session.openWithCallback(self.schedule_answer("uncron"), MessageBox,
				_("The lists are updated once a week. Switch the weekly update off?"), MessageBox.TYPE_YESNO)
		else:
			self.session.openWithCallback(self.schedule_answer("cron"), MessageBox,
				_("Update the lists once a week, at a moment of its own between 01:00 and 06:00 at night?"),
				MessageBox.TYPE_YESNO)

	def schedule_answer(self, command):
		def answer(yes=False):
			if yes:
				self.run(command)
			else:
				self.open()
		return answer

	# --- running the script -----------------------------------------------------------------------------------

	def title(self, command):
		return {
			"update": _("Updating the lists"),
			"status": _("Status"),
			"restore": _("Restoring the original lists"),
			"previous": _("Restoring the previous version"),
			"cron": _("Switching the weekly update on"),
			"uncron": _("Switching the weekly update off"),
			"curl": _("Installing curl"),
		}[command]

	def run(self, command):
		self.run_line(command, logic.command_line(command, self.script, self.output))

	def no_script(self):
		"""True, with a message, when the script is not there."""
		if not logic.script_missing(self.script):
			return False
		self.session.openWithCallback(self.back, MessageBox, _("The script %s is missing: install the plugin again.")
			% self.script, MessageBox.TYPE_ERROR)
		return True

	def forget_output(self):
		"""The output of an earlier run must not be read as that of this one."""
		try:
			os.remove(self.output)
		except OSError:
			pass

	def run_line(self, command, line):
		if self.no_script():
			return
		self.forget_output()
		self.command, self.line = command, line
		self.console = self.session.openWithCallback(self.ran, Console, self.title(command), [line],
			finishedCallback=self.finished)

	def failed(self):
		"""The run that just ended: an error line of the script, or no curl after its installation."""
		if self.command == "curl":
			return logic.find_program("curl", self.path) is None
		return bool(logic.error_in(logic.read_output(self.output)))

	def finished(self):
		"""The run is over and the console still open: a last line of our own instead of enigma2's CONSOLE_END. A console
		that ends in another way (OpenATV 7: "Command finished.") keeps its text."""
		try:
			end = image_text(CONSOLE_END)
			text = self.console["text"].getText()
			if not text.endswith(end):
				return
			own = (_("Finished with an error, see above. Exit closes this window.") if self.failed()
				else _("Finished. Exit closes this window."))
			self.console["text"].setText(text[:-len(end)])
			self.console["text"].appendText(own)
			if "summary_description" in self.console:  # the display of the box
				self.console["summary_description"].setText(own)
		except Exception as e:
			print("[ChannelListsUpdateLite] end of the console: %s" % e)

	def ran(self, *args):
		"""The console was closed: offer the restart when the run changed a list, or curl when the script could not download
		safely; else back to the menu."""
		if self.command == "curl":
			self.curl_ran()
		elif logic.can_not_download(logic.read_output(self.output)) and logic.find_program("opkg", self.path):
			self.refused = self.line
			self.session.openWithCallback(self.curl_answer, MessageBox, _("This image can not check that the lists really "
				"come from the project: for that it needs the program curl. Install curl from the feed of the image and "
				"update the lists?"), MessageBox.TYPE_YESNO)
		elif self.command in CHANGING and logic.needs_restart(logic.read_output(self.output)):
			self.session.openWithCallback(self.restart_answer, MessageBox, _("The lists were changed. enigma2 reads them "
				"only when it starts: restart the GUI now?"), MessageBox.TYPE_YESNO)
		else:
			self.open()

	def curl_answer(self, yes=False):
		if yes:
			self.run_line("curl", logic.install_curl_line(self.output))
		else:
			self.open()

	def curl_ran(self):
		"""After the installation: the update that was refused, or why it still can not run."""
		if self.failed():
			self.session.openWithCallback(self.back, MessageBox, _("curl could not be installed: the feed of this image "
				"does not have it or does not answer. The lists were not changed."), MessageBox.TYPE_ERROR)
		else:
			self.run_line("update", self.refused)

	def restart_answer(self, yes=False):
		if yes:
			restart_gui(self.session)
		else:
			self.open()

	def back(self, *args):
		self.open()


def main(session, **kwargs):
	save_tuners()  # the tuner setup may have changed since the start
	LiteMenu(session).open()


def save_tuners(path=None, settings=None):
	"""The positions of the satellite tuners (enigma2 knows them) in the tuners file the script reads for the lists
	per position; only when they changed. When enigma2 gives none (VTi with the tuner setup only in the keys of
	OpenATV, config.Nims.N.dvbs.*), the positions of enigma2's settings file in either form. Never stops enigma2."""
	positions, rotor = set(), False
	try:
		from Components.NimManager import nimmanager
		for slot in nimmanager.getNimListOfType("DVB-S"):
			for sat in nimmanager.getSatListForNim(slot):
				positions.add(int(sat[0]))
			try:
				if nimmanager.getRotorSatListForNim(slot):
					rotor = True
			except Exception:
				pass
	except Exception as e:
		print("[ChannelListsUpdateLite] tuners of enigma2: %s" % e)
	try:
		if not positions and not rotor:
			found, rotor = logic.read_settings_tuners(settings or logic.SETTINGS)
			positions = set(found)
		logic.write_tuners(logic.format_tuners(positions, rotor), path or logic.TUNERS_FILE)
	except Exception as e:
		print("[ChannelListsUpdateLite] tuners: %s" % e)


def save_names(path=None):
	"""The region or provider of a tuner under the name it has in the list the script installed. The script can not set
	it while enigma2 runs (enigma2 writes its settings when it stops), so the list has it under both names until this
	start. Never stops enigma2."""
	path = path or logic.NAMES_FILE
	try:
		rows = logic.read_names(path)
		if not [r for r in rows if r[3] == "todo"]:
			return
		from Components.config import config, configfile
		new, changed = logic.set_names(rows, config.Nims)
		if changed:
			configfile.save()
		if new != rows:
			logic.write_names(new, path)
	except Exception as e:
		print("[ChannelListsUpdateLite] names of regions and providers: %s" % e)


# The entry of the plugin menu: its description is translated again when the language of enigma2 is known (the plugins
# are read before that on some images, VTi among them) and when it changes.
MENU_ENTRY = []


def translate_description():
	for descriptor in MENU_ENTRY:
		try:
			descriptor.description = _(DESCRIPTION)
		except Exception as e:
			print("[ChannelListsUpdateLite] description: %s" % e)


def sessionstart(reason, session=None, **kwargs):
	if reason == 0:
		translate_description()
		save_names()
		save_tuners()


def Plugins(**kwargs):
	follow_enigma2(translate_description)
	entry = PluginDescriptor(name=NAME, description=_(DESCRIPTION), where=PluginDescriptor.WHERE_PLUGINMENU,
		icon="plugin.png", fnc=main)
	MENU_ENTRY[:] = [entry]
	return [entry, PluginDescriptor(where=PluginDescriptor.WHERE_SESSIONSTART, fnc=sessionstart)]
