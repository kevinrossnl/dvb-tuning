"""The full translations are language packs of their own, apart from a few in the package of the plugin; the first
screen and the question about the pack are in the language of the box without it (the core translation)."""
import ast
import gettext
import importlib
import io
import json
import os
import subprocess
import sys
import tarfile
import types

import pytest

from test_screen_names import openatv7  # noqa: F401 (fixture)

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
PLUGIN = os.path.join(ROOT, "clients", "enigma2", "plugin", "ChannelListsUpdate")
sys.path.insert(0, os.path.join(ROOT, "clients", "enigma2"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "release"))

import build_ipk  # noqa: E402
import opkg_index  # noqa: E402
import po_tools  # noqa: E402

LANGUAGES = po_tools.languages()
PACKS = [lang for lang in LANGUAGES if lang not in ("de", "nl")]
FULL, CORE = "ChannelListsUpdate.mo", "ChannelListsUpdateCore.mo"
MAX_CORE = 8 * 1024  # bytes per language


def po(lang):
	with open(po_tools.po_path(lang), encoding="utf-8") as f:
		return {e["msgid"]: e for e in po_tools.parse_po(f.read()) if e["msgid"]}


def lay_out(folder, files):
	"""The .mo files of a package in a locale folder."""
	prefix = build_ipk.TARGET + "/locale/"
	for name, data, _mode in files:
		if data is not None and name.startswith(prefix):
			target = folder / name[len(prefix):]
			target.parent.mkdir(parents=True, exist_ok=True)
			target.write_bytes(data)
	return str(folder)


@pytest.fixture(scope="module")
def packages(tmp_path_factory):
	out = tmp_path_factory.mktemp("dist")
	main = build_ipk.build(str(out))
	return out, main, build_ipk.build_language_packs(str(out))


def contents(path):
	with open(path, "rb") as f:
		m = opkg_index.ar_members(f.read())
	tar = tarfile.open(fileobj=io.BytesIO(m["data.tar.gz"]))
	control = tarfile.open(fileobj=io.BytesIO(m["control.tar.gz"]))
	return {n.name: tar.extractfile(n).read() for n in tar.getmembers() if n.isfile()}, control


# --- the packages -------------------------------------------------------------------------------------------------

def test_the_plugin_has_the_core_of_every_language_and_the_full_translation_of_two(packages):
	files, _control = contents(packages[1])
	base = "./" + build_ipk.TARGET + "/locale/%s/LC_MESSAGES/%s"
	assert {n for n in files if n.endswith(".mo")} == {base % (lang, CORE) for lang in LANGUAGES} | {
		base % (lang, FULL) for lang in ("de", "nl")}
	assert max(len(d) for n, d in files.items() if n.endswith(CORE)) < MAX_CORE


def test_a_pack_per_other_language_with_only_its_translation(packages):
	names = [os.path.basename(p) for p in packages[2]]
	assert len(names) == len(PACKS) == len(set(names))
	version = build_ipk.plugin_version()
	assert "channellistsupdate-locale-pt-br_%s_all.ipk" % version in names
	assert not [n for n in names if n.startswith("enigma2-plugin-")]  # the plugin browsers list those
	assert not [n for n in names if "-locale-nl_" in n or "-locale-de_" in n]
	for lang, path in zip(PACKS, packages[2]):
		files, control = contents(path)
		(name,) = files
		assert name == "./%s/locale/%s/LC_MESSAGES/%s" % (build_ipk.TARGET, lang, FULL)
		assert sorted(control.getnames()) == [".", "./control"]
		fields = opkg_index.control_fields(open(path, "rb").read())
		assert "Depends" not in fields  # else opkg refuses to remove the plugin, for a pack no plugin browser shows
		assert fields["Version"] == version and fields["Architecture"] == "all"


def test_no_file_is_in_two_packages(packages):
	seen = {}
	for path in [packages[1], *packages[2]]:
		for name in contents(path)[0]:
			assert name not in seen, (name, path, seen[name])
			seen[name] = path


def test_the_packs_are_reproducible(packages, tmp_path):
	again = build_ipk.build_language_packs(str(tmp_path))
	assert [open(p, "rb").read() for p in again] == [open(p, "rb").read() for p in packages[2]]


def test_the_feed_lists_the_plugin_and_every_pack(packages):
	out, main, packs = packages
	text = opkg_index.write_index(str(out), [main, *packs])
	stanzas = [dict(line.split(": ", 1) for line in s.splitlines()) for s in text.strip().split("\n\n")]
	assert {s["Package"] for s in stanzas} == {build_ipk.PACKAGE} | {build_ipk.pack_name(lang) for lang in PACKS}
	assert all((out / s["Filename"]).is_file() for s in stanzas)


def test_the_command_line_builds_the_packs_only_on_request(tmp_path):
	script = os.path.join(ROOT, "clients", "enigma2", "build_ipk.py")
	for args, count in (([], 1), (["--language-packs"], 1 + len(PACKS))):
		out = tmp_path / str(count)
		r = subprocess.run([sys.executable, script, str(out), *args], capture_output=True, text=True, check=True)
		assert len(r.stdout.split()) == count == len(list(out.glob("*.ipk")))


def test_the_release_builds_and_indexes_the_packs():
	with open(os.path.join(ROOT, ".github", "workflows", "release.yml"), encoding="utf-8") as f:
		text = f.read()
	assert 'build_ipk.py dist --feed-repo "$FEED_REPO" --language-packs' in text
	assert text.index("--language-packs") < text.index("opkg_index.py dist dist/*.ipk")


# --- the core translation -----------------------------------------------------------------------------------------

@pytest.fixture
def i18n():
	module = importlib.import_module("i18n")
	yield module
	module.set_language(None)


def test_every_core_text_is_a_text_of_the_plugin():
	assert po_tools.core_msgids() <= {m for m, _p, _r in po_tools.extract()}


@pytest.mark.parametrize("lang", LANGUAGES)
def test_every_core_text_is_translated_in_every_core_file(lang):
	files = {name: data for name, data, _mode in build_ipk.locale_files()}
	t = gettext.GNUTranslations(io.BytesIO(files["%s/locale/%s/LC_MESSAGES/%s" % (build_ipk.TARGET, lang, CORE)]))
	entries = po(lang)
	for msgid in po_tools.core_msgids():
		assert entries[msgid]["msgstr"] and t.gettext(msgid) == entries[msgid]["msgstr"], msgid


def test_lookup_full_then_core_then_english(tmp_path, i18n):
	d = lay_out(tmp_path, build_ipk.locale_files())
	assert not i18n.set_language("fr_FR", d)
	assert i18n.missing_pack() == "fr" and not i18n.machine_translated()
	assert i18n._("Update lists") == po("fr")["Update lists"]["msgstr"]
	assert i18n._("Automatic update") == "Automatic update"  # not in the core
	lay_out(tmp_path, build_ipk._mo_files("fr", po_tools.DOMAIN, build_ipk._po("fr")))
	assert i18n.has_translation("fr", d) and i18n.set_language("fr_FR", d)
	assert i18n.missing_pack() is None and i18n.machine_translated()
	assert i18n._("Automatic update") == po("fr")["Automatic update"]["msgstr"]
	os.remove(os.path.join(d, "fr", "LC_MESSAGES", FULL))  # the pack removed: core and English again
	assert not i18n.has_translation("fr", d) and not i18n.set_language("fr_FR", d) and i18n.missing_pack() == "fr"


@pytest.mark.parametrize("code,missing", [("nl_NL", None), ("de_AT", None), ("en_GB", None), (None, None), ("xx", None),
	("pt_BR", "pt_BR"), ("pt_PT", "pt"), ("zh_TW", "zh_HK")])
def test_which_pack_is_missing(tmp_path, i18n, code, missing):
	i18n.set_language(code, lay_out(tmp_path, build_ipk.locale_files()))
	assert i18n.missing_pack() == missing


def test_a_damaged_pack_counts_as_missing(tmp_path, i18n):
	d = lay_out(tmp_path, build_ipk.locale_files())
	for data in (b"", b"\xde\x12\x04\x95", b"not a .mo file, but long enough to read a header"):
		(tmp_path / "fr" / "LC_MESSAGES" / FULL).write_bytes(data)
		assert not i18n.has_translation("fr", d) and not i18n.set_language("fr", d)
		assert i18n._("Close") == po("fr")["Close"]["msgstr"]


# --- languagepack.py ----------------------------------------------------------------------------------------------

@pytest.fixture
def pack():
	return importlib.import_module("languagepack")


def test_the_plugin_and_the_build_name_the_packages_the_same(pack):
	assert [pack.package(lang) for lang in PACKS] == [build_ipk.pack_name(lang) for lang in PACKS]
	for bad in ("", "fr; reboot", "../fr", "--force", "fr_fr"):
		with pytest.raises(ValueError):
			pack.package(bad)


def test_asked_once_per_language(pack, monkeypatch):
	monkeypatch.setattr(pack.i18n, "missing_pack", lambda: "fr")
	state = {}
	assert pack.to_offer(state) == "fr"
	pack.remember(state, "fr")
	assert pack.to_offer(state) is None and state == {"language_pack_asked": ["fr"]}
	monkeypatch.setattr(pack.i18n, "missing_pack", lambda: "it")
	assert pack.to_offer(state) == "it"
	monkeypatch.setattr(pack.i18n, "missing_pack", lambda: None)
	assert pack.to_offer({}) is None


def fake_opkg(tmp_path, monkeypatch, body):
	bin_dir = tmp_path / "bin"
	bin_dir.mkdir()
	script = bin_dir / "opkg"
	script.write_text('#!/bin/sh\necho "$*" >> "%s/calls"\n%s\n' % (tmp_path, body))
	script.chmod(0o755)
	monkeypatch.setenv("PATH", "%s:%s" % (bin_dir, os.environ["PATH"]))


def test_install_counts_the_file_not_the_exit_code(pack, monkeypatch, tmp_path):
	"""opkg update fails when any feed of the image does; the pack can be installed all the same."""
	locale = tmp_path / "locale"
	mo = tmp_path / "fr.mo"
	mo.write_bytes(po_tools.compile_mo(build_ipk._po("fr")))
	target = locale / "fr" / "LC_MESSAGES"
	target.mkdir(parents=True)
	monkeypatch.setattr(pack.i18n, "LOCALE_DIR", str(locale))
	fake_opkg(tmp_path, monkeypatch, 'case "$1" in update) exit 1 ;; install) cp "%s" "%s/%s" ;; esac' % (mo, target, FULL))
	lines = []
	assert pack.install("fr", lines.append) is True
	assert (tmp_path / "calls").read_text().splitlines() == [
		"update", "remove " + build_ipk.pack_name("fr"), "install " + build_ipk.pack_name("fr")]
	assert "exit code 1" in lines[0]


def test_install_without_internet_or_without_opkg(pack, monkeypatch, tmp_path):
	monkeypatch.setattr(pack.i18n, "LOCALE_DIR", str(tmp_path / "locale"))
	fake_opkg(tmp_path, monkeypatch, "echo 'Unknown package'; exit 255")
	assert pack.install("fr") is False
	monkeypatch.setenv("PATH", str(tmp_path / "nothing"))
	lines = []
	assert pack.install("fr", lines.append) is False and len(lines) == 3


# --- the main screen ----------------------------------------------------------------------------------------------

class Session:
	"""Collects what is opened; answer() answers the question that is open."""

	def __init__(self):
		self.opened = []

	def open(self, screen, *args, **kwargs):
		return self.openWithCallback(None, screen, *args, **kwargs)

	def openWithCallback(self, callback, screen, *args, **kwargs):
		self.opened.append((callback, args, kwargs))

	def answer(self, value):
		self.opened[-1][0](value)

	def texts(self):
		return [args[0] for _callback, args, _kwargs in self.opened]


@pytest.fixture
def box(openatv7, monkeypatch, tmp_path):  # noqa: F811
	"""The plugin on a French box with only the files of its own package. jobs: (function, arguments), then
	(callback, errback) of what the plugin gave to a thread."""
	p = openatv7
	module = sys.modules["ChannelListsUpdate.i18n"]
	locale = tmp_path / "locale"
	lay_out(locale, build_ipk.locale_files())
	monkeypatch.setattr(module, "LOCALE_DIR", str(locale))
	monkeypatch.setattr(p, "enigma2_language", lambda: "fr_FR")
	monkeypatch.setattr(p, "in_standby", lambda: False)
	monkeypatch.setattr(p, "is_recording", lambda session: False)
	monkeypatch.setattr(p.uploader, "SATELLITES", str(tmp_path / "none.xml"))
	for name in ("TYPE_YESNO", "TYPE_INFO", "TYPE_ERROR"):
		monkeypatch.setattr(p.MessageBox, name, name, raising=False)
	jobs = []

	def defer(fn, *args):
		jobs.append((fn, args))
		return types.SimpleNamespace(addCallbacks=lambda done, failed: jobs.append((done, failed)))
	monkeypatch.setattr(p.threads, "deferToThread", defer, raising=False)
	module.set_language("fr_FR")
	yield types.SimpleNamespace(p=p, i18n=module, locale=locale, jobs=jobs, state=tmp_path / "state.json", session=Session())
	module.set_language(None)


def labels(screen):
	return [label for label, _element in screen["config"].list]


def fr(msgid):
	return po("fr")[msgid]["msgstr"]


def shown(screen, session):
	"""Every text on the main screen (lines, values, descriptions, status, buttons) and in the messages opened."""
	out = labels(screen) + [str(getattr(element, "value", "")) for _label, element in screen["config"].list]
	out += list(screen.texts.values()) + [screen["status"].getText()]
	out += [screen["key_" + color].getText() for color in screen_colors(screen)]
	out += session.texts() + [text for _c, _a, kwargs in session.opened for text, _v in kwargs.get("list", [])]
	return out


def screen_colors(screen):
	return [color for color in ("red", "green", "yellow", "blue") if "key_" + color in screen]


def test_the_first_screen_uses_only_core_texts(box, monkeypatch):
	"""Every text shown up to the choice of the language: the first screen, both questions and both results, with the
	first question answered with yes and no, without and with a satellites.xml of the user or of the project. A text outside the core translation is marked."""
	p, core = box.p, po_tools.core_msgids()
	for module in (p, p.layout, p.languagepack):
		monkeypatch.setattr(module, "_", lambda text: "core" if text in core else "NOT IN CORE: " + text)
	monkeypatch.setattr(p, "value_element", lambda text: types.SimpleNamespace(value=text))
	seen = []
	for own_file, state in ((False, {}), (True, {}), (True, {"installed_sha": "x"}), (True, {"installed_sha": "x", "satellites": 210, "installed_time": 1})):
		for yes in (True, False):
			for installed in (True, False):
				monkeypatch.setattr(p.uploader, "SATELLITES", __file__ if own_file else __file__ + ".none")
				for path in (p.CONF, str(box.state)):
					if os.path.exists(path):
						os.remove(path)
				box.state.write_text(json.dumps({"satellites": state}))
				session = Session()
				screen = p.MainScreen(session)
				screen.layout_done()
				screen.about()
				screen.first_question()
				seen += shown(screen, session)
				session.answer(yes)
				seen += shown(screen, session)
				session.answer(True)
				seen += shown(screen, session)
				screen.language_pack_done(installed)
				seen += shown(screen, session)
				assert len(session.opened) == 4  # about, the two questions, the result
	assert seen.count("core") > 100
	assert not {text for text in seen if "NOT IN CORE" in text}, "add them to po_tools.CORE_TEXTS"


def test_the_pack_is_offered_after_the_first_question_and_installed(box):
	p, session = box.p, box.session
	screen = p.MainScreen(session)
	screen.first_question()
	assert session.texts() == [fr(p.layout.FIRST_QUESTION)]
	session.answer(False)
	assert session.texts()[1] == fr(p.languagepack.OFFER)
	assert [text for text, _v in session.opened[1][2]["list"]] == [fr(p.languagepack.LABEL), fr("No, not now")]
	assert labels(screen)[-1] == fr("Install the language pack")
	session.answer(True)
	assert screen["status"].getText() == fr(p.languagepack.INSTALLING)
	(fn, args), (done, _failed) = box.jobs
	assert fn is p.languagepack.install and args[0] == "fr"
	assert not box.state.exists()  # a Yes is not kept
	lay_out(box.locale, build_ipk._mo_files("fr", po_tools.DOMAIN, build_ipk._po("fr")))
	done(True)
	assert session.texts()[-1] == fr(p.languagepack.DONE)
	assert len(labels(screen)) == 4 and p._("Automatic update") == fr("Automatic update")  # at once, no GUI restart


def test_not_now_is_remembered_and_the_line_stays(box):
	p, session = box.p, box.session
	screen = p.MainScreen(session)
	screen.offer_language_pack()
	session.answer(False)
	assert not box.jobs
	screen = p.MainScreen(session)
	screen.offer_language_pack()
	assert len(session.opened) == 1  # not asked again
	assert labels(screen)[-1] == fr("Install the language pack")
	screen.current_key = lambda: "language_pack"
	screen.open_current()
	screen.open_current()  # OK twice: one installation
	assert len(box.jobs) == 2 and box.jobs[0][1][0] == "fr"


def test_a_failed_installation_says_so_and_can_be_tried_again(box):
	p, session = box.p, box.session
	screen = p.MainScreen(session)
	screen.install_language_pack("fr")
	box.jobs[1][1](types.SimpleNamespace(value="x"))  # the errback
	text = session.texts()[-1]
	assert fr("Install the language pack") in text and "%(" not in text
	assert session.opened[-1][1][1] == "TYPE_ERROR"
	assert screen["status"].getText() != fr(p.languagepack.INSTALLING)
	assert json.loads(box.state.read_text())["language_pack_asked"] == ["fr"]  # not asked again, the line stays
	screen.install_language_pack("fr")
	assert len(box.jobs) == 4


def test_no_message_when_the_screen_was_closed_meanwhile(box):
	screen = box.p.MainScreen(box.session)
	screen.install_language_pack("fr")
	screen.closed()
	box.jobs[1][0](True)
	assert box.session.opened == []


@pytest.mark.parametrize("code", ["nl_NL", "de_DE", "en_US"])
def test_no_question_and_no_line_for_a_language_that_is_complete(box, code):
	box.i18n.set_language(code)
	screen = box.p.MainScreen(box.session)
	screen.offer_language_pack()
	assert box.session.opened == [] and len(labels(screen)) == 4


def test_the_new_module_needs_no_enigma2():
	with open(os.path.join(PLUGIN, "languagepack.py"), encoding="utf-8") as f:
		tree = ast.parse(f.read())
	names = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
	assert names <= {"re", "subprocess", "i18n"}
