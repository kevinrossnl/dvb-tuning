"""The language pack of the language of the box (docs/plugin/languages.md): which package it is, whether to offer it,
and installing it with the opkg of the image. No enigma2 here, so it can be tested anywhere.

The package of the plugin holds the full translation of a few languages and a small core translation of all of them
(i18n.CORE_DOMAIN): the first screen and the texts below. The other full translations are a package each.
"""
import re
import subprocess

try:
	from . import i18n
	from .i18n import N_, _
except ImportError:  # loaded as a plain module (tests)
	import i18n
	from i18n import N_, _

PACKAGE = "channellistsupdate-locale-"  # not "enigma2-plugin-...": the plugin browsers would list every language
STATE_KEY = "language_pack_asked"  # state.json: the languages the question was answered for
UPDATE_TIMEOUT = 180  # seconds; opkg update reads every feed of the image
INSTALL_TIMEOUT = 180

OFFER = N_("Most of this plugin is still in English: the language pack for your language is not installed.\n\n"
	"Install it now? The receiver needs an internet connection for this.")
LABEL = N_("Install the language pack")
DESCRIPTION = N_("The plugin is mostly in English until you install the language pack for your language.")
INSTALLING = N_("Installing the language pack...")
DONE = N_("The language pack is installed. The plugin is now in your language.")
FAILED = N_("The language pack could not be installed. Check the internet connection of the receiver and try again "
	"later with \"%(line)s\".")


def package(language):
	"""The package of a language: "pt_BR" -> "channellistsupdate-locale-pt-br"."""
	if not re.match(r"[a-z]{2,3}(_[A-Z]{2})?$", language):
		raise ValueError("not a language code: %r" % language)
	return PACKAGE + language.lower().replace("_", "-")


def to_offer(state):
	"""The language whose pack is missing and was not asked about yet, else None (state: state.json)."""
	language = i18n.missing_pack()
	return language if language and language not in ((state or {}).get(STATE_KEY) or []) else None


def remember(state, language):
	"""Notes in the state that the question was answered for this language: it is asked once."""
	asked = state.get(STATE_KEY)
	state[STATE_KEY] = sorted(set(asked if isinstance(asked, list) else []) | {language})


def failed_text():
	return _(FAILED) % {"line": _(LABEL)}


def _opkg(args, timeout, log):
	"""Runs opkg. Its exit code is only logged: enigma2 may collect the child itself, and opkg update also fails when any
	other feed of the image does. Whether the translation is there afterwards is what counts (install)."""
	try:
		done = subprocess.run(["opkg"] + args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
	except (OSError, subprocess.SubprocessError) as e:
		log("opkg %s: %s" % (args[0], e))
		return
	last = done.stdout.decode("utf-8", "replace").strip().splitlines()[-3:]
	log("opkg %s: exit code %s%s" % (" ".join(args), done.returncode, "".join("\n  " + line for line in last)))


def install(language, log=lambda text: None, opkg=_opkg):
	"""opkg update and install of a pack whose translation is missing (blocks: call it in a thread) -> True when the
	translation is there. Removed first: after the plugin was removed and installed again opkg can still list a pack
	without its file, in a version the feed no longer has (then --force-reinstall fails)."""
	opkg(["update"], UPDATE_TIMEOUT, log)
	opkg(["remove", package(language)], INSTALL_TIMEOUT, log)
	opkg(["install", package(language)], INSTALL_TIMEOUT, log)
	return i18n.has_translation(language)
