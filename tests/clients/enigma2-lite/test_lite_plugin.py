# -*- coding: utf-8 -*-
"""clients/enigma2-lite: the small menu around channel-lists-update.sh, with stubs of the enigma2 modules.

unittest only and Python 2.7 compatible: the CI runs this file on Python 2.7 (job py2 of tests.yml) and with pytest on
Python 3:
	python2.7 -m unittest discover -s tests/clients/enigma2-lite -p 'test_lite_plugin*.py'
"""
from __future__ import absolute_import, division, print_function

import ast
import os
import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import types
import unittest

try:
	import __builtin__ as builtins
except ImportError:
	import builtins

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
PLUGIN = os.path.join(ROOT, "clients", "enigma2-lite", "plugin", "ChannelListsUpdateLite")
SCRIPT = os.path.join(ROOT, "clients", "shell", "channel-lists-update.sh")
SOURCES = sorted(name for name in os.listdir(PLUGIN) if name.endswith(".py"))
# Every module the plugin may import: the standard library of Python 2.7 that is also in Python 3, and the enigma2
# modules that VTi and OpenATV 6.4 have.
ALLOWED_IMPORTS = {"__future__", "gettext", "os", "re", "Plugins", "Screens", "Components", "enigma", "logic", "i18n",
	"__builtin__", "builtins"}  # one of the two, for enigma2's own _()
# fetch.py is no part of the plugin in enigma2: the script runs it, and asks first whether it can (--check).
FETCH_IMPORTS = ALLOWED_IMPORTS | {"socket", "ssl", "sys", "time", "urllib", "urllib2"}


class Record(object):
	"""A stub screen class: remembers how it was opened."""

	TYPE_YESNO, TYPE_INFO, TYPE_WARNING, TYPE_ERROR = 0, 1, 2, 3

	def __init__(self, *args, **kwargs):
		self.args, self.kwargs = args, kwargs


def stub(name, **attrs):
	module = types.ModuleType(name)
	for key, value in attrs.items():
		setattr(module, key, value)
	sys.modules[name] = module
	return module


class Descriptor(object):
	WHERE_PLUGINMENU = "pluginmenu"
	WHERE_SESSIONSTART = "sessionstart"

	def __init__(self, **kwargs):
		self.kwargs = kwargs


class Language(object):
	def __init__(self):
		self.code, self.callbacks = None, []

	def getLanguage(self):
		return self.code

	def addCallback(self, fn):
		self.callbacks.append(fn)


class ChoiceBox(Record):
	pass


class Console(Record):
	pass


class MessageBox(Record):
	pass


class TryQuitMainloop(Record):
	pass


LANGUAGE = Language()
QUIT = []
STUBS = ("Plugins", "Screens", "Components", "Plugins.Plugin", "Screens.ChoiceBox", "Screens.Console", "Screens.MessageBox",
	"Screens.Standby", "Components.Language", "enigma")


def install_stubs():
	"""The enigma2 modules as stubs; -> what sys.modules had before, for restore_stubs (other tests of the same run
	have stubs of their own)."""
	saved = dict((name, sys.modules.get(name)) for name in STUBS)
	for package in ("Plugins", "Screens", "Components"):
		stub(package)
	stub("Plugins.Plugin", PluginDescriptor=Descriptor)
	stub("Screens.ChoiceBox", ChoiceBox=ChoiceBox)
	stub("Screens.Console", Console=Console)
	stub("Screens.MessageBox", MessageBox=MessageBox)
	stub("Screens.Standby", TryQuitMainloop=TryQuitMainloop)
	stub("Components.Language", language=LANGUAGE)
	stub("enigma", quitMainloop=QUIT.append)
	return saved


def restore_stubs(saved):
	for name, module in saved.items():
		if module is None:
			sys.modules.pop(name, None)
		else:
			sys.modules[name] = module


# The plugin as the package it is on a box (its own names: the full plugin has an i18n module too).
_saved = install_stubs()
sys.path.insert(0, os.path.dirname(PLUGIN))
try:
	from ChannelListsUpdateLite import i18n, logic, plugin  # noqa: E402
finally:
	sys.path.remove(os.path.dirname(PLUGIN))
	restore_stubs(_saved)


class Stubbed(unittest.TestCase):
	"""The enigma2 stubs during each test (the plugin imports Screens.Standby and Components.Language when it runs)."""

	def setUp(self):
		self.saved_modules = install_stubs()
		i18n.set_language(None)

	def tearDown(self):
		restore_stubs(self.saved_modules)
		i18n.set_language(None)


class Session(object):
	def __init__(self):
		self.opened = []

	def openWithCallback(self, callback, screen, *args, **kwargs):
		"""As enigma2's: returns the screen it opened."""
		self.opened.append((callback, screen, args, kwargs))
		self.dialog = screen(*args, **kwargs)
		return self.dialog

	def open(self, screen, *args, **kwargs):
		self.opened.append((None, screen, args, kwargs))

	@property
	def last(self):
		return self.opened[-1]


def menu_keys(opened):
	return [value for _text, value in opened[3]["list"]]


class Folder(Stubbed):
	def setUp(self):
		Stubbed.setUp(self)
		self.tmp = tempfile.mkdtemp()
		self.script = os.path.join(self.tmp, "channel-lists-update.sh")
		with open(self.script, "w") as f:
			f.write("#!/bin/sh\necho ran \"$@\"\n")
		self.output = os.path.join(self.tmp, "out")
		self.nocron = os.path.join(self.tmp, "nocron")  # a PATH without crontab
		os.mkdir(self.nocron)
		self.withcron = os.path.join(self.tmp, "withcron")
		os.mkdir(self.withcron)

	def tearDown(self):
		shutil.rmtree(self.tmp)
		Stubbed.tearDown(self)

	def crontab(self, text):
		"""A fake crontab in self.withcron whose -l prints text."""
		path = os.path.join(self.withcron, "crontab")
		with open(path, "w") as f:
			f.write("#!/bin/sh\ncat <<'END'\n%sEND\n" % text)
		os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

	def menu(self, path=None):
		session = Session()
		return session, plugin.LiteMenu(session, self.script, self.output, path=path if path is not None else self.nocron)


class TestMenu(Folder):
	def test_the_menu_has_update_restore_status_and_the_weekly_update(self):
		session, menu = self.menu()
		menu.open()
		callback, screen, _args, kwargs = session.last
		self.assertIs(screen, ChoiceBox)
		self.assertEqual(kwargs["title"], "Channel Lists Update Lite")
		self.assertEqual(menu_keys(session.last), ["update", "lists", "restore", "status", "schedule"])
		self.assertIn("not available", kwargs["list"][4][0])

	def test_exit_leaves_the_menu(self):
		session, menu = self.menu()
		menu.open()
		session.last[0](None)
		self.assertEqual(len(session.opened), 1)

	def test_update_runs_the_script_in_the_console_with_its_output_in_a_file(self):
		session, menu = self.menu()
		menu.chosen(("Update", "update"))
		callback, screen, args, _kwargs = session.last
		self.assertIs(screen, Console)
		self.assertEqual(args[0], "Updating the lists")
		self.assertEqual(args[1], ["/bin/sh '%s' update 2>&1 | tee '%s'" % (self.script, self.output)])
		self.assertEqual(callback, menu.ran)

	def test_status_runs_the_status_command(self):
		session, menu = self.menu()
		menu.chosen(("Status", "status"))
		self.assertIn(" status 2>&1", session.last[2][1][0])

	def test_a_missing_script_is_an_error_not_a_crash(self):
		session, menu = self.menu()
		os.remove(self.script)
		menu.chosen(("Update", "update"))
		self.assertIs(session.last[1], MessageBox)
		self.assertEqual(session.last[2][1], MessageBox.TYPE_ERROR)
		self.assertIn("missing", session.last[2][0])
		session.last[0]()
		self.assertIs(session.last[1], ChoiceBox)

	def test_restore_asks_previous_or_the_lists_of_before_the_first_update(self):
		session, menu = self.menu()
		menu.chosen(("Restore", "restore"))
		self.assertEqual(menu_keys(session.last), ["previous", "restore"])
		session.last[0](session.last[3]["list"][0])
		self.assertIn(" previous 2>&1", session.last[2][1][0])
		menu.chosen(("Restore", "restore"))
		session.last[0](session.last[3]["list"][1])
		self.assertIn(" restore 2>&1", session.last[2][1][0])
		menu.chosen(("Restore", "restore"))
		session.last[0](None)  # Exit: back to the menu
		self.assertEqual(menu_keys(session.last), ["update", "lists", "restore", "status", "schedule"])


class TestAfterARun(Folder):
	def finish(self, command, text):
		session, menu = self.menu()
		menu.run(command)
		with open(self.output, "w") as f:
			f.write(text)
		session.last[0]()  # the console closes
		return session, menu

	def test_a_changed_list_asks_for_a_restart_of_the_gui(self):
		for command in ("update", "restore", "previous"):
			session, _menu = self.finish(command, "installed ...\nrestart the GUI to read the lists again: /sbin/init 4\n")
			self.assertIs(session.last[1], MessageBox, command)
			self.assertEqual(session.last[2][1], MessageBox.TYPE_YESNO)
			self.assertIn("restart the GUI now", session.last[2][0])

	def test_yes_restarts_through_try_quit_mainloop(self):
		session, _menu = self.finish("update", logic.RESTART_LINE + ": x\n")
		session.last[0](True)
		self.assertIs(session.last[1], TryQuitMainloop)
		self.assertEqual(session.last[2], (3,))

	def test_no_goes_back_to_the_menu(self):
		session, _menu = self.finish("update", logic.RESTART_LINE + ": x\n")
		session.last[0](False)
		self.assertIs(session.last[1], ChoiceBox)

	def test_without_a_change_no_restart_is_asked(self):
		for command, text in (("update", "unchanged: ... newest version\n"), ("status", logic.RESTART_LINE)):
			session, _menu = self.finish(command, text)
			self.assertIs(session.last[1], ChoiceBox, command)

	def test_the_output_of_the_previous_run_is_not_read_again(self):
		with open(self.output, "w") as f:
			f.write(logic.RESTART_LINE)
		session, menu = self.menu()
		menu.run("update")
		self.assertFalse(os.path.exists(self.output))
		session.last[0]()
		self.assertIs(session.last[1], ChoiceBox)

	def test_without_try_quit_mainloop_the_gui_quits_with_3(self):
		stub("Screens.Standby")  # an image without TryQuitMainloop (restored by tearDown)
		self.assertEqual(plugin.restart_gui(Session()), "quitMainloop")
		self.assertEqual(QUIT[-1], 3)


class TestAnImageWithOnlyBusyboxWget(Folder):
	"""OpenPLi and the original Vu+ image have only BusyBox wget, which can not check the certificate of the server: the
	script refuses the download. The menu then offers curl from the image's own feed; it never skips the check (-k)."""

	REFUSED = "ERROR: this image has only BusyBox wget, which can not check the certificate of the server; install curl\n"

	def program(self, name):
		path = os.path.join(self.withcron, name)
		with open(path, "w") as f:
			f.write("#!/bin/sh\n")
		os.chmod(path, 0o755)

	def refused(self, opkg=True, start=lambda menu: menu.chosen(("Update", "update"))):
		"""An update the script refused, after its console closed."""
		if opkg:
			self.program("opkg")
		session, menu = self.menu(self.withcron)
		start(menu)
		self.close(session, self.REFUSED)
		return session, menu

	def close(self, session, text):
		with open(self.output, "w") as f:
			f.write(text)
		session.last[0]()

	def test_the_reason_is_the_one_of_the_script(self):
		with open(os.path.join(os.path.dirname(SCRIPT), "lists-common.sh")) as f:
			self.assertIn('fail "%s, which' % logic.NO_SAFE_DOWNLOAD, f.read())
		self.assertIn(logic.NO_SAFE_DOWNLOAD, self.REFUSED)

	def test_it_asks_before_it_installs_curl(self):
		session, _menu = self.refused()
		self.assertIs(session.last[1], MessageBox)
		self.assertEqual(session.last[2][1], MessageBox.TYPE_YESNO)
		self.assertIn("curl", session.last[2][0])
		session.last[0](False)
		self.assertIs(session.last[1], ChoiceBox)
		self.assertFalse([o for o in session.opened if o[1] is Console and "opkg" in o[2][1][0]])

	def test_yes_installs_curl_from_the_feed_and_updates_the_lists(self):
		session, _menu = self.refused()
		session.last[0](True)
		self.assertIs(session.last[1], Console)
		self.assertEqual(session.last[2][1], ["(opkg update; opkg install curl) 2>&1 | tee '%s'" % self.output])
		self.program("curl")
		self.close(session, "Configuring curl.\n")
		self.assertIs(session.last[1], Console)
		self.assertIn("' update 2>&1", session.last[2][1][0])

	def test_the_update_that_was_refused_is_the_one_that_runs_again(self):
		session, menu = self.refused(start=lambda menu: menu.lists_chosen(("All lists for now", "all_lists")))
		session.last[0](True)
		self.program("curl")
		self.close(session, "")
		self.assertEqual(session.last[2][1], [logic.all_lists_line(self.script, self.output)])

	def test_a_feed_without_curl_is_said_and_not_tried_again(self):
		session, menu = self.refused()
		session.last[0](True)
		menu.console = {"text": Text("Unknown package 'curl'.\nExecution finished!!")}
		session.last[3]["finishedCallback"]()
		self.assertIn("Finished with an error", menu.console["text"].text)
		self.close(session, "Unknown package 'curl'.\n")
		self.assertIs(session.last[1], MessageBox)
		self.assertEqual(session.last[2][1], MessageBox.TYPE_ERROR)
		session.last[0]()
		self.assertIs(session.last[1], ChoiceBox)

	def test_without_opkg_nothing_is_offered(self):
		"""DreamOS has no opkg: the console said what is missing."""
		session, _menu = self.refused(opkg=False)
		self.assertIs(session.last[1], ChoiceBox)

	def test_another_error_offers_nothing(self):
		self.program("opkg")
		session, menu = self.menu(self.withcron)
		menu.run("update")
		self.close(session, "ERROR: no network connection (wget)\n")
		self.assertIs(session.last[1], ChoiceBox)

	def test_the_menu_never_skips_the_certificate_check(self):
		for line in [logic.command_line(c) for c in logic.COMMANDS] + [logic.all_lists_line(), logic.install_curl_line()]:
			self.assertNotIn(" -k", line)


class Text(object):
	"""The ScrollLabel and the StaticText of the console."""

	def __init__(self, text=""):
		self.text = text

	def getText(self):
		return self.text

	def setText(self, text):
		self.text = text

	def appendText(self, text):
		self.text += text


class TestTheEndOfTheConsole(Folder):
	"""OpenATV 6.4 in Dutch ends every console with "!! De volledige back-up is gereed !!" (the full backup is done)."""

	IMAGE = {"Execution finished!!": "!! De volledige back-up is gereed !!"}

	def setUp(self):
		Folder.setUp(self)
		self.had = getattr(builtins, "_", None)
		builtins._ = lambda text: self.IMAGE.get(text, text)

	def tearDown(self):
		if self.had is None:
			del builtins._
		else:
			builtins._ = self.had
		Folder.tearDown(self)

	def console(self, output, end, **more):
		"""The console after a run, as the image leaves it when it calls finishedCallback."""
		session, menu = self.menu()
		menu.run("update")
		with open(self.output, "w") as f:
			f.write(output)
		console = dict(text=Text("Voortgang:\n\n" + output + end), **more)
		menu.console = console
		session.last[3]["finishedCallback"]()
		return console

	def test_the_plugin_says_itself_that_the_run_is_finished(self):
		console = self.console("installed 210 satellites\n", "\n!! De volledige back-up is gereed !!",
			summary_description=Text("\n!! De volledige back-up is gereed !!"))
		self.assertEqual(console["text"].text, "Voortgang:\n\ninstalled 210 satellites\n\nFinished. Exit closes this window.")
		self.assertEqual(console["summary_description"].text, "Finished. Exit closes this window.")

	def test_an_error_is_named_at_the_end(self):
		console = self.console("ERROR: no network\n", "!! De volledige back-up is gereed !!")
		self.assertTrue(console["text"].text.endswith("no network\nFinished with an error, see above. Exit closes this window."))

	def test_another_text_of_the_image_stays(self):
		"""OpenATV 7 and later: "Command finished.", in the right words in every language."""
		console = self.console("unchanged\n", "Command finished.")
		self.assertTrue(console["text"].text.endswith("unchanged\nCommand finished."))

	def test_a_console_that_is_different_never_stops_the_plugin(self):
		for console in (None, {}, {"text": object()}):
			session, menu = self.menu()
			menu.run("update")
			menu.console = console
			session.last[3]["finishedCallback"]()

	def test_the_console_is_the_one_the_session_opened(self):
		session, menu = self.menu()
		menu.run("status")
		self.assertIs(menu.console, session.dialog)


class TestWeeklyUpdate(Folder):
	def test_without_crontab_it_says_not_available_and_changes_nothing(self):
		session, menu = self.menu()
		menu.entries()
		menu.chosen(("x", "schedule"))
		self.assertIs(session.last[1], MessageBox)
		self.assertEqual(session.last[2][1], MessageBox.TYPE_INFO)
		self.assertIn("not available", session.last[2][0])
		session.last[0]()
		self.assertIs(session.last[1], ChoiceBox)

	def test_off_asks_to_switch_it_on_and_runs_cron(self):
		self.crontab("0 3 * * * /usr/bin/other\n")
		session, menu = self.menu(self.withcron)
		menu.open()
		self.assertIn("off", session.last[3]["list"][4][0])
		menu.chosen(("x", "schedule"))
		self.assertEqual(session.last[2][1], MessageBox.TYPE_YESNO)
		session.last[0](True)
		self.assertIs(session.last[1], Console)
		self.assertIn(" cron 2>&1", session.last[2][1][0])

	def test_a_crontab_that_is_not_utf8_does_not_stop_the_menu(self):
		"""Python 3 could not read it: the error went through to enigma2, which stops with a crash log."""
		path = os.path.join(self.withcron, "crontab")
		with open(path, "wb") as f:
			f.write(b"#!/bin/sh\ncat <<'END'\n# K\xfcche\n17 4 * * 0 /x/channel-lists-update.sh -q # channel-lists-update.sh\nEND\n")
		os.chmod(path, 0o755)
		session, menu = self.menu(self.withcron)
		menu.open()
		self.assertIn(": on", session.last[3]["list"][4][0])

	def test_on_asks_to_switch_it_off_and_runs_uncron(self):
		self.crontab("17 4 * * 0 /usr/lib/x/channel-lists-update.sh -q # channel-lists-update.sh\n")
		session, menu = self.menu(self.withcron)
		menu.open()
		self.assertIn(": on", session.last[3]["list"][4][0])
		menu.chosen(("x", "schedule"))
		session.last[0](True)
		self.assertIn(" uncron 2>&1", session.last[2][1][0])

	def test_no_goes_back_to_the_menu(self):
		self.crontab("")
		session, menu = self.menu(self.withcron)
		menu.open()
		menu.chosen(("x", "schedule"))
		session.last[0](False)
		self.assertIs(session.last[1], ChoiceBox)


class TestLogic(unittest.TestCase):
	def test_cron_job_needs_the_marker_at_the_end_and_skips_comments(self):
		self.assertIsNone(logic.cron_job("# 1 2 * * * x # channel-lists-update.sh\n5 1 * * * /usr/bin/other\n"))
		self.assertEqual(logic.cron_job("5 1 * * 3 /a/channel-lists-update.sh -q # channel-lists-update.sh\n"),
			"5 1 * * 3 /a/channel-lists-update.sh -q # channel-lists-update.sh")
		self.assertIsNone(logic.cron_job(None))

	def test_the_marker_and_the_restart_line_are_those_of_the_script(self):
		with open(SCRIPT) as f:
			text = f.read()
		self.assertIn('CRON_MARK="channel-lists-update.sh"', text)
		self.assertIn('job="$1 $2 * * $3 $(cron_command "$self") $opts # $CRON_MARK"', text)
		self.assertIn('log "%s: $RESTART"' % logic.RESTART_LINE, text)
		accepted = re.search(r"\t(update\|[a-z|]+)\) ;;", text).group(1).split("|")
		for command in logic.COMMANDS:
			self.assertIn(command, accepted)

	def test_shell_quote_keeps_a_path_one_word(self):
		self.assertEqual(logic.shell_quote("/a b/it's"), "'/a b/it'\\''s'")
		out = subprocess.check_output(["/bin/sh", "-c", "printf %s " + logic.shell_quote("/a b/it's")])
		self.assertEqual(out.decode("utf-8"), "/a b/it's")

	def test_unknown_commands_are_refused(self):
		self.assertRaises(ValueError, logic.command_line, "frobnicate")

	def test_the_command_line_runs_the_script_and_keeps_its_output(self):
		tmp = tempfile.mkdtemp()
		try:
			script = os.path.join(tmp, "s p.sh")
			with open(script, "w") as f:
				f.write("echo got \"$1\"\necho to stderr >&2\n")
			output = os.path.join(tmp, "out")
			shown = subprocess.check_output(["/bin/sh", "-c", logic.command_line("status", script, output)])
			self.assertEqual(shown.decode("utf-8"), "got status\nto stderr\n")
			self.assertEqual(logic.read_output(output), "got status\nto stderr\n")
		finally:
			shutil.rmtree(tmp)

	def test_read_output_without_a_file_is_empty(self):
		self.assertEqual(logic.read_output(os.path.join(ROOT, "no-such-file")), "")


def mo(catalogue):
	"""A GNU .mo file (UTF-8) with these texts (Python 2 and 3)."""
	items = sorted([(b"", b"Content-Type: text/plain; charset=UTF-8\n")] +
		[(k.encode("utf-8"), v.encode("utf-8")) for k, v in catalogue.items()])
	ids = b"".join(k + b"\0" for k, _v in items)
	strs = b"".join(v + b"\0" for _k, v in items)
	start = 7 * 4 + 16 * len(items)
	offsets, o = [], 0
	for k, _v in items:
		offsets += [len(k), start + o]
		o += len(k) + 1
	soffsets, o = [], 0
	for _k, v in items:
		soffsets += [len(v), start + len(ids) + o]
		o += len(v) + 1
	head = struct.pack("Iiiiiii", 0x950412de, 0, len(items), 7 * 4, 7 * 4 + 8 * len(items), 0, 0)
	return head + struct.pack("%di" % len(offsets), *offsets) + struct.pack("%di" % len(soffsets), *soffsets) + ids + strs


class TestTranslations(Stubbed):
	def setUp(self):
		Stubbed.setUp(self)
		self.tmp = tempfile.mkdtemp()

	def tearDown(self):
		shutil.rmtree(self.tmp)
		Stubbed.tearDown(self)

	def test_without_a_translation_the_text_stays_english(self):
		i18n.set_language("xx_XX", self.tmp)
		self.assertEqual(i18n._("Restore the lists"), "Restore the lists")

	def test_a_compiled_catalogue_is_used_for_the_language_of_enigma2(self):
		folder = os.path.join(self.tmp, "nl", "LC_MESSAGES")
		os.makedirs(folder)
		with open(os.path.join(folder, i18n.DOMAIN + ".mo"), "wb") as f:
			f.write(mo({"Restore the lists": u"Lijsten terugzetten \u00e9"}))
		self.assertTrue(i18n.set_language("nl_NL", self.tmp))
		expected = u"Lijsten terugzetten \u00e9"
		self.assertEqual(i18n._("Restore the lists"), expected if sys.version_info[0] >= 3 else expected.encode("utf-8"))

	def test_the_plugin_follows_the_language_of_enigma2(self):
		del LANGUAGE.callbacks[:]
		descriptors = plugin.Plugins()
		self.assertEqual(descriptors[0].kwargs["name"], "Channel Lists Update Lite")
		self.assertEqual(len(LANGUAGE.callbacks), 1)


class TestPython2Compatible(unittest.TestCase):
	def sources(self):
		for name in SOURCES:
			with open(os.path.join(PLUGIN, name), "rb") as f:
				yield name, f.read().decode("utf-8")

	def test_every_file_compiles_on_this_python(self):
		for name, text in self.sources():
			compile(text.encode("utf-8"), name, "exec")

	def test_no_f_strings(self):
		for name, text in self.sources():
			tree = ast.parse(text.encode("utf-8"), name)
			joined = getattr(ast, "JoinedStr", None)
			if joined is not None:
				self.assertFalse([n for n in ast.walk(tree) if isinstance(n, joined)], name)
			self.assertFalse(re.search(r"""(?<![A-Za-z0-9_])[fF][rR]?["']""", text), name)

	def test_only_modules_that_python_2_and_enigma2_images_have(self):
		for name, text in self.sources():
			for node in ast.walk(ast.parse(text.encode("utf-8"), name)):
				if isinstance(node, ast.Import):
					modules = [alias.name for alias in node.names]
				elif isinstance(node, ast.ImportFrom):
					modules = [node.module or ""] if node.level == 0 else []
				else:
					continue
				for module in modules:
					self.assertIn(module.split(".")[0], FETCH_IMPORTS if name == "fetch.py" else ALLOWED_IMPORTS, "%s imports %s" % (name, module))

	def test_every_module_starts_with_the_future_imports(self):
		for name, text in self.sources():
			if name != "__init__.py":
				self.assertIn("from __future__ import absolute_import, division, print_function", text, name)


if __name__ == "__main__":
	unittest.main()
