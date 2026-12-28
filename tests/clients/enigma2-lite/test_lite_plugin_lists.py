# -*- coding: utf-8 -*-
"""Channel Lists Update Lite: Which lists (lists per country and position) around channel-lists-update.sh: the
proposal of the script, the choice saved with `set` in the settings file shared with the full plugin, the countries
ticked one by one in a ChoiceBox (no skin of its own), the border area, "All lists for now", and the tuners file written
at the start of enigma2. unittest only and Python 2.7 compatible (job py2 of tests.yml)."""
from __future__ import absolute_import, division, print_function

import os
import shutil
import sys
import tempfile
import unittest

import io

from test_lite_plugin import LANGUAGE, PLUGIN, ChoiceBox, Console, Folder, MessageBox, i18n, logic, menu_keys, mo, plugin  # noqa: F401

PROPOSAL = ("satellites\tauto\t130,192\t\t\n"
	"cables\tall\tnl\t\tnl=Netherlands;de=Germany\n"
	"terrestrial\tauto\tnl\tbe,de\tbe=Belgium;de=Germany;fr=France;nl=Netherlands\n")


class TestLogic(unittest.TestCase):
	def test_parse_the_proposal_of_the_script(self):
		p = logic.parse_proposal(PROPOSAL + "garbage\n")
		self.assertEqual(sorted(p), ["cables", "satellites", "terrestrial"])
		self.assertEqual(p["terrestrial"]["proposal"], ["nl"])
		self.assertEqual(p["terrestrial"]["near"], ["be", "de"])
		self.assertEqual(p["terrestrial"]["have"][0], ("be", "Belgium"))
		self.assertEqual(p["satellites"]["proposal"], ["130", "192"])
		self.assertIsNone(p["satellites"]["tuner"])  # an older script: the tuners unknown
		p = logic.parse_proposal("cables\tauto\tnl\t\t\tno\nsatellites\tauto\t192\t\t\tyes\n")
		self.assertIs(p["cables"]["tuner"], False)
		self.assertIs(p["satellites"]["tuner"], True)
		self.assertNotIn("atsc", p)
		self.assertIn("atsc", logic.parse_proposal("atsc\tall\t\t\t\tyes\n"))

	def test_positions_as_the_full_plugin_shows_them(self):
		self.assertEqual([logic.position_text(x) for x in ("130", "192", "-300", "-8", "3592", "0")],
			["13.0E", "19.2E", "30.0W", "0.8W", "0.8W", "0.0E"])
		self.assertEqual(logic.position_text("19.2e"), "19.2E")
		self.assertEqual(logic.short_list(["DE", "AT", "CH", "PL"], 2), "DE,AT +2")
		self.assertEqual(logic.short_list(["DE", "AT"], 2), "DE,AT")

	def test_command_lines(self):
		self.assertIn("set 'TERRESTRIAL_COUNTRIES=nl,de'", logic.set_line("TERRESTRIAL_COUNTRIES", "nl,de", "/x.sh", "/o"))
		self.assertRaises(ValueError, logic.set_line, "URL", "x")
		self.assertIn("-c all -p all update", logic.all_lists_line("/x.sh", "/o"))
		self.assertEqual(logic.countries_of("nl,de"), ["nl", "de"])
		self.assertEqual(logic.countries_of("auto"), [])

	def test_the_tuners_file_as_the_full_plugin_writes_it(self):
		self.assertEqual(logic.format_tuners([192, 130, 3592], rotor=True), "-8\n130\n192\nrotor\n")
		# 3600/3601 (automatic, nothing connected in enigma2) are no positions (3601 was 0.1E)
		self.assertEqual(logic.format_tuners([192, 3601, 3600]), "192\n")
		tmp = tempfile.mkdtemp()
		try:
			path = os.path.join(tmp, "channellistsupdate", "tuners")
			self.assertTrue(logic.write_tuners("192\n", path))
			self.assertFalse(logic.write_tuners("192\n", path))
			with open(path) as f:
				self.assertEqual(f.read(), "192\n")
		finally:
			shutil.rmtree(tmp)


class Setting(object):
	"""A ConfigSelection of enigma2: a value that is not in the choices becomes the first one, saved_value keeps it."""

	def __init__(self, saved, choices):
		self.choices, self.saved_value, self.saves, self.save_forced = choices, saved, 0, False
		self.value = saved if saved in choices else choices[0]

	def save(self):
		self.saved_value, self.saves = self.value, self.saves + 1


class Slot(object):
	def __init__(self, **attrs):
		self.__dict__.update(attrs)


class TestNamesOfRegions(unittest.TestCase):
	"""The names file of the script (keep_names): set in enigma2 at the start of the GUI."""

	def setUp(self):
		self.tmp = tempfile.mkdtemp()
		self.path = os.path.join(self.tmp, "region-names")
		self.saves = []
		self.old = Setting("Old K\xf6ln" if str is not bytes else "Old K\xc3\xb6ln", ["First", "Old K\xf6ln" if str is not bytes else "Old K\xc3\xb6ln", "New"])
		self.other = Setting("First", ["First", "New"])
		self.cable = Setting("Lost", ["First", "Back"])  # its name is not in the loaded list
		config = Slot(Nims=[Slot(dvbs=1), Slot(dvbt=Slot(terrestrial=self.old)), Slot(terrestrial=self.other), Slot(cable=Slot(scan_provider=self.cable))])
		self.before = dict((name, sys.modules.get(name)) for name in ("Components", "Components.config"))
		module = Slot(config=config, configfile=Slot(save=lambda: self.saves.append(1)))
		sys.modules["Components"] = Slot(__path__=[], config=module)  # Python 2 imports the package first
		sys.modules["Components.config"] = module

	def tearDown(self):
		shutil.rmtree(self.tmp)
		for name, module in self.before.items():
			if module is None:
				del sys.modules[name]
			else:
				sys.modules[name] = module

	def write(self, text):
		with io.open(self.path, "w", encoding="utf-8") as f:
			f.write(text)

	def read(self):
		with io.open(self.path, encoding="utf-8") as f:
			return f.read()

	def test_the_names_are_set_once(self):
		self.write(u"terrestrial\tOld K\xf6ln\tNew\ttodo\ncables\tLost\tBack\ttodo\n")
		plugin.save_names(self.path)
		self.assertEqual((self.old.saved_value, self.old.save_forced), ("New", True))
		self.assertEqual(self.cable.saved_value, "Back")
		self.assertEqual((self.other.saved_value, self.other.saves), ("First", 0))
		self.assertEqual(self.read(), u"terrestrial\tOld K\xf6ln\tNew\tdone\ncables\tLost\tBack\tdone\n")
		plugin.save_names(self.path)
		self.assertEqual((self.old.saves, self.saves), (1, [1]))

	def test_a_name_enigma2_has_not_loaded_waits(self):
		self.write(u"cables\tLost\tNot loaded\ttodo\n")
		plugin.save_names(self.path)
		self.assertEqual((self.cable.saved_value, self.saves), ("Lost", []))
		self.assertEqual(self.read(), u"cables\tLost\tNot loaded\ttodo\n")

	def test_a_tuner_the_user_changed_stays(self):
		self.write(u"terrestrial\tSomething else\tNew\ttodo\n")
		plugin.save_names(self.path)
		self.assertEqual((self.old.saves, self.other.saves, self.saves), (0, 0, []))
		self.assertTrue(self.read().endswith(u"\tdone\n"))

	def test_no_file_or_a_damaged_one_never_stops_enigma2(self):
		plugin.save_names(self.path)
		self.write(u"x\ny\tz\n\n")
		plugin.save_names(self.path)
		self.assertEqual(self.saves, [])


class TestTunersFromTheSettings(unittest.TestCase):
	"""VTi reads only its own keys of the tuner setup; when enigma2 gives no satellites (the setup only in the keys of
	OpenATV, config.Nims.N.dvbs.*), the tuners file is written from the settings file, both forms of the keys."""

	SETTINGS = ("config.Nims.0.dvbs.configMode=simple\nconfig.Nims.0.dvbs.diseqcA=192\nconfig.Nims.0.dvbs.diseqcB=130\n"
		"config.Nims.1.diseqcC=3592\nconfig.Nims.1.advanced.sat.235.lnb=1\nconfig.Nims.1.advanced.sat.282.lnb=0\n")

	def test_both_forms_of_the_keys(self):
		self.assertEqual(logic.settings_tuners(self.SETTINGS), ([-8, 130, 192, 235], False))
		self.assertEqual(logic.settings_tuners("config.Nims.0.dvbs.diseqcMode=positioner\n"), ([], True))
		self.assertEqual(logic.settings_tuners("config.Nims.0.advanced.lnb.1.diseqcMode=1_2\n"), ([], True))
		self.assertEqual(logic.settings_tuners(""), ([], False))
		self.assertEqual(logic.settings_tuners("config.Nims.0.dvbs.diseqcA=3601\nconfig.Nims.1.dvbs.configMode=equal\n"
			"config.Nims.1.dvbs.diseqcA=192\nconfig.Nims.2.diseqcA=130\n"), ([130], False))

	def test_the_menu_takes_the_tuner_setup_of_now(self):
		"""A satellite that was added in the tuner setup after the start of enigma2 was not in the list of the update: the
		tuners file was only written at the start."""
		calls = []
		saved = plugin.save_tuners, plugin.LiteMenu
		plugin.save_tuners = lambda: calls.append("tuners")
		plugin.LiteMenu = lambda session: type("Menu", (object,), {"open": lambda self: calls.append("menu")})()
		try:
			plugin.main(None)
		finally:
			plugin.save_tuners, plugin.LiteMenu = saved
		self.assertEqual(calls, ["tuners", "menu"])

	def test_the_tuners_file_when_enigma2_gives_no_satellites(self):
		import types
		tmp = tempfile.mkdtemp()
		saved = sys.modules.get("Components.NimManager")

		class NoSatellites(object):
			def getNimListOfType(self, kind):
				return [0, 1]

			def getSatListForNim(self, slot):
				return []

			def getRotorSatListForNim(self, slot):
				return []

		module = types.ModuleType("Components.NimManager")
		module.nimmanager = NoSatellites()
		sys.modules["Components.NimManager"] = module
		try:
			settings = os.path.join(tmp, "settings")
			with open(settings, "w") as f:
				f.write(self.SETTINGS)
			tuners = os.path.join(tmp, "channellistsupdate", "tuners")
			plugin.save_tuners(tuners, settings)
			with open(tuners) as f:
				self.assertEqual(f.read(), "-8\n130\n192\n235\n")
		finally:
			if saved is None:
				sys.modules.pop("Components.NimManager", None)
			else:
				sys.modules["Components.NimManager"] = saved
			shutil.rmtree(tmp)


class TestWhichLists(Folder):
	def setUp(self):
		Folder.setUp(self)
		with open(self.script, "w") as f:  # a script that knows the command proposal and records set
			f.write("#!/bin/sh\nif [ \"$1\" = proposal ]; then printf '%s'; else echo ran \"$@\" >> %s; fi\n"
				% (PROPOSAL.replace("\t", "\\t").replace("\n", "\\n"), os.path.join(self.tmp, "calls")))

	def calls(self):
		try:
			with open(os.path.join(self.tmp, "calls")) as f:
				return f.read()
		except (OSError, IOError):
			return ""

	def test_the_menu_line_shows_the_choice(self):
		session, menu = self.menu()
		menu.open()
		self.assertEqual(session.last[3]["list"][1][0], "Which lists: My positions · All · NL")

	def test_positions_readable_and_screens_with_a_title_of_their_own(self):
		session, menu = self.menu()
		menu.chosen(("x", "lists"))
		self.assertEqual(session.last[3]["list"][0][0], "Satellites: My positions (13.0E,19.2E)")
		self.assertEqual(session.last[3]["list"][-1][0], "All lists for now")
		menu.lists_chosen(("x", "satellites"))
		self.assertEqual(session.last[3]["title"], "Satellites")
		self.assertEqual(session.last[3]["list"][2][0], "My positions (13.0E,19.2E)")
		menu.value_chosen(None)
		menu.lists_chosen(("x", "terrestrial"))
		self.assertEqual(session.last[3]["title"], "Terrestrial")
		menu.value_chosen(None)
		menu.lists_chosen(("x", "cables"))
		self.assertEqual(session.last[3]["title"], "Cable")

	def test_a_country_list_with_the_border_area(self):
		session, menu = self.menu()
		menu.chosen(("x", "lists"))
		self.assertEqual(menu_keys(session.last), ["satellites", "cables", "terrestrial", "search", "all_lists"])
		menu.lists_chosen(("x", "terrestrial"))
		self.assertEqual(menu_keys(session.last), ["", "near", "all", "choose"])
		self.assertIn("BE,DE", session.last[3]["list"][1][0])
		menu.value_chosen(("x", "near"))
		session.last[0](False)  # do not update now
		self.assertIn("set TERRESTRIAL_COUNTRIES=nl,be,de", self.calls())

	def test_choose_countries_one_by_one(self):
		session, menu = self.menu()
		menu.chosen(("x", "lists"))
		menu.lists_chosen(("x", "terrestrial"))
		menu.value_chosen(("x", "choose"))
		entries = session.last[3]["list"]
		self.assertEqual([v for _t, v in entries], ["", "be", "de", "nl", "fr"])  # border area and proposal first
		self.assertTrue(entries[3][0].startswith("[x] Netherlands"))
		menu.ticked_one(("x", "fr"))
		menu.ticked_one(("x", "nl"))
		menu.ticked_one(("x", ""))
		self.assertIs(session.last[1], MessageBox)
		session.last[0](True)  # update now
		self.assertIn("set TERRESTRIAL_COUNTRIES=fr", self.calls())
		self.assertIs(session.last[1], Console)

	def test_no_country_ticked_is_not_saved_as_the_proposal(self):
		session, menu = self.menu()
		menu.chosen(("x", "lists"))
		menu.lists_chosen(("x", "terrestrial"))
		menu.value_chosen(("x", "choose"))
		menu.ticked_one(("x", "nl"))
		menu.ticked_one(("x", ""))
		self.assertEqual((session.last[1], session.last[2]), (MessageBox, ("Choose at least one country.", MessageBox.TYPE_INFO)))
		self.assertNotIn("set ", self.calls())
		session.last[0](True)  # OK: back in the list, still without a tick
		self.assertIs(session.last[1], ChoiceBox)
		self.assertEqual([t for t, _v in session.last[3]["list"] if t.startswith("[x]")], [])

	def test_a_choice_that_can_not_be_saved_is_not_called_saved(self):
		for text in ("ERROR: could not write /etc/x.conf", "error: set: 'x' is no valid value\nUsage: ..."):
			with open(self.script, "w") as f:
				f.write("#!/bin/sh\n[ \"$1\" = proposal ] && exit 0\ncat <<'END'\n%s\nEND\nexit 1\n" % text)
			session, menu = self.menu()
			menu.chosen(("x", "lists"))
			menu.save("SEARCH_LISTS", "extended")
			_callback, screen, args, _kwargs = session.last
			self.assertEqual((screen, args[1]), (MessageBox, MessageBox.TYPE_ERROR))
			self.assertEqual(args[0], "Not saved: " + text.split("\n")[0].split(": ", 1)[1])
			session.last[0](True)
			self.assertIs(session.last[1], ChoiceBox)  # back to the lists, no update

	def test_a_choice_is_not_saved_without_the_script(self):
		session, menu = self.menu()
		os.remove(self.script)
		menu.save("SEARCH_LISTS", "extended")
		self.assertEqual(session.last[2][1], MessageBox.TYPE_ERROR)
		self.assertIn("missing", session.last[2][0])

	def at(self, session):
		"""The entry the cursor stands on when the last ChoiceBox opens (its own argument selection, 0 without it)."""
		self.assertIs(session.last[1], ChoiceBox)
		return menu_keys(session.last)[session.last[3].get("selection", 0)]

	def test_the_cursor_stays_on_the_country_that_was_ticked(self):
		session, menu = self.menu()
		menu.chosen(("x", "lists"))
		menu.lists_chosen(("x", "terrestrial"))
		menu.value_chosen(("x", "choose"))
		self.assertEqual(self.at(session), "")  # just opened: the first line
		before = menu_keys(session.last)
		for code in ("fr", "nl", "nl", "be"):
			menu.ticked_one(("x", code))
			self.assertEqual(self.at(session), code)
			self.assertEqual(menu_keys(session.last), before)  # no line moves
		menu.ticked_one(None)
		menu.lists_chosen(("x", "cables"))
		menu.value_chosen(("x", "choose"))
		self.assertEqual(self.at(session), "")  # another list: from the top again

	def test_the_cursor_stays_on_the_line_a_menu_was_left_from(self):
		session, menu = self.menu()
		menu.open()
		self.assertEqual(self.at(session), "update")
		menu.chosen(("x", "lists"))
		self.assertEqual(self.at(session), "satellites")
		menu.lists_chosen(("x", "terrestrial"))
		menu.value_chosen(None)
		self.assertEqual(self.at(session), "terrestrial")
		menu.lists_chosen(("x", "search"))
		menu.search_chosen(None)
		self.assertEqual(self.at(session), "search")
		menu.lists_chosen(None)
		self.assertEqual(self.at(session), "lists")
		menu.chosen(("x", "restore"))
		menu.restore_chosen(None)
		self.assertEqual(self.at(session), "restore")

	def opened_with(self, kind, proposal):
		"""The entry the cursor stands on when the screen of a kind opens, with these lines of the script."""
		with open(self.script, "w") as f:
			f.write("#!/bin/sh\n[ \"$1\" = proposal ] && printf '%s'\n" % proposal.replace("\t", "\\t").replace("\n", "\\n"))
		session, menu = self.menu()
		menu.chosen(("x", "lists"))
		menu.lists_chosen(("x", kind))
		return self.at(session)

	def test_the_screen_of_a_kind_opens_on_the_current_choice(self):
		for choice, line in (("all", "all"), ("auto", "auto"), ("30w-45e", "30W-45E"), ("60w-75e", "60W-75E"), ("", ""),
				("130,192", "")):  # positions typed in the settings file have no line of their own
			self.assertEqual(self.opened_with("satellites", "satellites\t%s\t130\t\t\n" % choice), line, choice)
		for kind in ("cables", "terrestrial"):
			for choice, line in (("auto", ""), ("", ""), ("all", "all"), ("nl,be,de", "near"), ("de,nl,be", "near"), ("nl", "choose"),
					("fr", "choose")):
				self.assertEqual(self.opened_with(kind, "%s\t%s\tnl\tbe,de\tnl=Netherlands\n" % (kind, choice)), line, choice)
			# without a border area its line is not there
			self.assertEqual(self.opened_with(kind, "%s\tnl\tnl\t\tnl=Netherlands\n" % kind), "choose")

	def test_the_search_lists_open_on_the_current_choice(self):
		rows = "satellites\tauto\t130\t\t\ncables\tauto\tnl\t\tnl=Netherlands\n"
		for more, line in (("search\tshort\t\t\t\t\n", "short"), ("search\textended\t\t\t\t\n", "extended"),
				("", "short"),  # an older script does not say it: the first line
				("search\tsomething else\t\t\t\t\n", "short")):
			self.assertEqual(self.opened_with("search", rows + more), line, more)

	def test_the_line_of_the_search_lists_is_no_kind_of_list(self):
		with open(self.script, "w") as f:
			f.write("#!/bin/sh\nprintf '%s'\n" % (PROPOSAL + "search\textended\t\t\t\t\n").replace("\t", "\\t").replace("\n", "\\n"))
		session, menu = self.menu()
		menu.open()
		self.assertEqual(session.last[3]["list"][1][0], "Which lists: My positions · All · NL")
		menu.chosen(("x", "lists"))
		self.assertEqual(menu_keys(session.last), ["satellites", "cables", "terrestrial", "search", "all_lists"])

	def test_all_lists_for_now(self):
		session, menu = self.menu()
		menu.chosen(("x", "lists"))
		menu.lists_chosen(("x", "all_lists"))
		self.assertIs(session.last[1], Console)
		self.assertIn("-c all -p all update", session.last[2][1][0])

	def test_satellites_and_search_lists(self):
		session, menu = self.menu()
		menu.chosen(("x", "lists"))
		menu.lists_chosen(("x", "satellites"))
		self.assertEqual(menu_keys(session.last), ["", "all", "auto", "30W-45E", "60W-75E"])
		menu.value_chosen(("x", "30W-45E"))
		menu.lists_chosen(("x", "search"))
		menu.search_chosen(("x", "extended"))
		self.assertIn("set POSITIONS=30W-45E", self.calls())
		self.assertIn("set SEARCH_LISTS=extended", self.calls())



def po_catalogue(lang):
	"""The translations of a language from its .po file (msgid -> msgstr), Python 2 and 3."""
	path = os.path.join(PLUGIN, "locale", lang, "LC_MESSAGES", "ChannelListsUpdateLite.po")
	out, key, cur = {}, None, None
	with io.open(path, encoding="utf-8") as f:
		for line in f:
			line = line.strip()
			if line.startswith("msgid "):
				key, cur = "id", [line[6:]]
				msgid = cur
			elif line.startswith("msgstr "):
				key, cur = "str", [line[7:]]
				msgstr = cur
			elif line.startswith('"') and cur is not None:
				cur.append(line)
			elif not line and key == "str":
				text = lambda bits: "".join(b[1:-1] for b in bits).replace('\\"', '"')
				if text(msgid):
					out[text(msgid)] = text(msgstr)
				key = cur = None
	if key == "str" and "".join(b[1:-1] for b in msgid):
		out["".join(b[1:-1] for b in msgid).replace('\\"', '"')] = "".join(b[1:-1] for b in msgstr).replace('\\"', '"')
	return out


LONG_PROPOSAL = ("satellites\tauto\t130,192,235,282\t\t\tyes\n"
	"cables\tde,at,ch,cz,dk,fr,lu,nl,pl\tde\t\tde=Germany\tyes\n"
	"terrestrial\tde,at,ch,cz,dk,fr,lu,nl,pl\tde\tat,ch,cz,dk,fr,lu,nl,pl\tde=Germany\tyes\n")


class TestLinesFit(Folder):
	"""A line of a ChoiceBox is cut off at the right edge (VTi, 1280 skin: about 58 characters): every line of the
	menus fits in English, Dutch and German, also with nine countries chosen and four positions. A title shares its line
	with the clock of the skin: OpenATV 6.4 showed 38 characters of one."""
	LIMIT = 56
	TITLE_LIMIT = 36

	def setUp(self):
		Folder.setUp(self)
		with open(self.script, "w") as f:
			f.write("#!/bin/sh\n[ \"$1\" = proposal ] && printf '%s'\n" % LONG_PROPOSAL.replace("\t", "\\t").replace("\n", "\\n"))

	def lines(self):
		session, menu = self.menu()
		menu.open()
		out = [t for t, _v in session.last[3]["list"]]
		menu.chosen(("x", "lists"))
		out += [t for t, _v in session.last[3]["list"]] + [session.last[3]["title"]]
		for kind in ("satellites", "cables", "terrestrial"):
			menu.lists_chosen(("x", kind))
			out += [t for t, _v in session.last[3]["list"]] + [session.last[3]["title"]]
		menu.chosen(("x", "restore"))
		out += [t for t, _v in session.last[3]["list"]]
		return out

	def titles(self):
		"""The titles of every screen the menu can open (a MessageBox has none of its own)."""
		session, menu = self.menu()
		menu.open()
		menu.chosen(("x", "lists"))
		for kind in ("satellites", "cables", "terrestrial", "search"):
			menu.lists_chosen(("x", kind))
		menu.kind = "terrestrial"
		menu.value_chosen(("x", "choose"))
		menu.chosen(("x", "restore"))
		menu.run_line("update", "true")
		for command in ("update", "status", "restore", "previous", "cron", "uncron"):
			menu.run(command)
		menu.run_line("curl", "true")
		return [kwargs["title"] if screen is ChoiceBox else args[0] for _callback, screen, args, kwargs in session.opened]

	def in_every_language(self):
		"""Sets the language to English and to each one the plugin has a translation for, one after the other."""
		i18n.set_language(None)
		yield "en"
		languages = sorted(name for name in os.listdir(os.path.join(PLUGIN, "locale"))
			if os.path.isdir(os.path.join(PLUGIN, "locale", name)))
		self.assertIn("nl", languages)
		for lang in languages:
			folder = os.path.join(self.tmp, "locale", lang, "LC_MESSAGES")
			os.makedirs(folder)
			with open(os.path.join(folder, i18n.DOMAIN + ".mo"), "wb") as f:
				f.write(mo(po_catalogue(lang)))
			self.assertTrue(i18n.set_language(lang, os.path.join(self.tmp, "locale")))
			yield lang
		i18n.set_language(None)

	def too_long(self, texts, limit):
		texts = [t.decode("utf-8") if isinstance(t, bytes) else t for t in texts]
		return [t for t in texts if len(t) > limit]

	def test_every_line_fits_in_every_language(self):
		for lang in self.in_every_language():
			self.assertEqual(self.too_long(self.lines(), self.LIMIT), [], lang)

	def test_every_title_fits_next_to_the_clock_in_every_language(self):
		for lang in self.in_every_language():
			titles = self.titles()
			self.assertEqual(len(titles), 16)
			self.assertEqual(self.too_long(titles, self.TITLE_LIMIT), [], lang)

	def test_the_menu_line_shows_a_summary(self):
		session, menu = self.menu()
		menu.open()
		self.assertEqual(session.last[3]["list"][1][0], "Which lists: My positions · DE,AT +7 · DE,AT +7")
		menu.chosen(("x", "lists"))
		self.assertEqual(session.last[3]["list"][0][0], "Satellites: My positions (13.0E,19.2E,23.5E,28.2E)")
		self.assertEqual(session.last[3]["list"][2][0], "Terrestrial: DE,AT,CH,CZ,DK,FR +3")


class TestOnlyTheKindsOfTheTuners(Folder):
	def test_a_box_with_satellite_tuners_only(self):
		with open(self.script, "w") as f:
			f.write("#!/bin/sh\n[ \"$1\" = proposal ] && printf 'satellites\\tall\\t192\\t\\t\\tyes\\n"
				"cables\\tauto\\tnl\\t\\t\\tno\\nterrestrial\\tauto\\tnl\\t\\t\\tno\\n'\n")
		session, menu = self.menu()
		menu.open()
		self.assertEqual(session.last[3]["list"][1][0], "Which lists: All")


class TestDescriptionInTheLanguageOfTheBox(Folder):
	def test_translated_again_at_the_start_of_the_session(self):
		del LANGUAGE.callbacks[:]
		entry = plugin.Plugins()[0]  # read before the language is known (VTi): English
		self.assertEqual(entry.kwargs["description"], "Update satellites.xml, cables.xml and terrestrial.xml")
		folder = os.path.join(self.tmp, "locale", "nl", "LC_MESSAGES")
		os.makedirs(folder)
		with open(os.path.join(folder, i18n.DOMAIN + ".mo"), "wb") as f:
			f.write(mo({"Update satellites.xml, cables.xml and terrestrial.xml": u"Lijsten bijwerken"}))
		i18n.set_language("nl", os.path.join(self.tmp, "locale"))
		tuners = logic.TUNERS_FILE
		logic.TUNERS_FILE = os.path.join(self.tmp, "tuners")
		try:
			plugin.sessionstart(0, session=None)
		finally:
			logic.TUNERS_FILE = tuners
		self.assertIn(entry.description, (u"Lijsten bijwerken", b"Lijsten bijwerken"))
		i18n.set_language(None)
		LANGUAGE.callbacks[-1]()  # the language changes: translated again
		self.assertEqual(entry.description, "Update satellites.xml, cables.xml and terrestrial.xml")

if __name__ == "__main__":
	unittest.main()
