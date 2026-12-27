"""Every line of the self-test that the TV shows is in the language of the box; the report for GitHub stays English.
Seen on a test box: the Test screen showed English warnings on top ("security: OpenWebif has no password ...", half
translated "state: repository not found ...") and English details (box, image, python, plugin, multiboot, tuners)."""
import re
import sys

import pytest

from test_compat import full_enigma, load_plugin
from test_i18n import mo_dir, po
from test_user_first import sat_xml, selftest, up

import po_tools  # noqa: E402  (path set by test_i18n)

DATA_ONLY = re.compile(r"(%\([a-z_0-9]+\)[sd]|[\s,:;()\-\u2013\u00d7.+/])*")  # placeholders and punctuation only


def lines_of_every_kind(tmp_path, plugin):
	"""Self-test results of many situations: what selftest.run finds and what the plugin adds from enigma2."""
	info = tmp_path / "enigma.info"
	info.write_text("displaybrand='Vu+'\ndisplaymodel='Solo 4K'\ndisplaydistro='openATV'\nimageversion='8.0.1'\n")
	feed = tmp_path / "feed.conf"
	feed.write_text("src/gz channellistsupdate-feed https://github.com/a/b/releases/latest/download\n")
	cmdline = tmp_path / "cmdline"
	cmdline.write_text("kexec=1 rootsubdir=linuxrootfs0\n")
	state = {"scan": {"time": 1797000000, "ok": True, "message": "26 transponders locked",
		"weak": [["19.2E", "11362", "H", "1.5"]], "weak_count": 3},
		"upload": {"time": 1797000000, "ok": False, "message": "satellites.xml: not found (404)"}}
	out = selftest.run(up.normalize({}), {}, state, lambda *a: (200, sat_xml()), enigma_info=str(info),
		feed_conf=str(feed), space_paths=(str(tmp_path),), cmdline=str(cmdline), startup_dirs=())
	out += selftest.run(up.normalize({}), {}, {}, lambda *a: (404, b""), enigma_info=str(tmp_path / "none"),
		feed_conf=str(tmp_path / "none"), space_paths=(str(tmp_path / "none"),), cmdline=str(tmp_path / "none"),
		startup_dirs=())
	out += plugin.security_results({"token": "x" * 40})
	plugin.openwebif_config = lambda: {"auth": True}
	out += plugin.security_results({"token": "x" * 40})
	sat = {"schedule": "weekly", "weekday": 2, "time": (5, 12), "window": 0}
	sections = {"plugin": {"contribute": "yes"}, "scan": {"schedule": "daily", "time": "05:30", "window": "30"}}
	out += plugin.schedule_results(1797000000, sections, {"satellites": {"ok": True, "active": False}}, sat)
	out += plugin.schedule_results(1797000000, {}, {}, dict(sat, schedule="off"))
	startup = tmp_path / "boot"
	startup.mkdir()
	(startup / "STARTUP_1").write_text("root=/dev/x rootsubdir=linuxrootfs1\n")
	(tmp_path / "cmdline2").write_text("root=/dev/y\n")
	out += selftest.multiboot(str(tmp_path / "cmdline2"), (str(startup),))
	(tmp_path / "cmdline3").write_text("rootsubdir=linuxrootfs2\n")
	out += selftest.multiboot(str(tmp_path / "cmdline3"), ())
	out += plugin.tuner_results()
	(tmp_path / "busybox").write_text("")
	(tmp_path / "wget").symlink_to(tmp_path / "busybox")
	out += selftest.wget(str(tmp_path / "wget"))  # the warning for BusyBox wget
	out += selftest.satellite_tuners({"plugin": {"contribute": "yes"}}, [])  # the scan is on, no tuner has a satellite
	return out


@pytest.fixture
def plugin(monkeypatch):
	p = load_plugin(monkeypatch, full_enigma())
	monkeypatch.setattr(p, "openwebif_config", lambda: {"auth": False})
	monkeypatch.setattr(p.webconfig, "openwebif_auth", lambda conf, secure=False: bool(conf.get("auth")))
	return p


def test_every_line_the_tv_shows_goes_through_the_translation(tmp_path, plugin):
	msgids = {e["msgid"] for e in po_tools.parse_po(open(po_tools.POT, encoding="utf-8").read()) if e.get("msgid")}
	missing = []
	for status, area, text in lines_of_every_kind(tmp_path, plugin):
		template = getattr(text, "template", None)
		if template is None:
			missing.append("%s %s: %s (no template)" % (status, area, text))
		elif template not in msgids and not DATA_ONLY.fullmatch(template):
			missing.append("%s %s: %r (not in the .pot)" % (status, area, template))
	assert not missing, "\n".join(missing)


def test_the_report_stays_english(tmp_path, plugin):
	report = selftest.report_markdown(lines_of_every_kind(tmp_path, plugin))
	for english in ("OpenWebif has no password while an access token is set", "multiboot: kexec, slot 0 (root image)",
			"plugin: version", "last scan: ", "satellites.xml update: weekly on Wednesday at 05:12"):
		assert english in report


def test_the_test_screen_is_dutch_on_a_dutch_box(tmp_path, plugin):
	i18n = sys.modules[plugin.__name__.rsplit(".", 1)[0] + ".i18n"]
	i18n.set_language("nl", mo_dir(tmp_path, "nl"))
	try:
		text = plugin.selftest_screen(lines_of_every_kind(tmp_path, plugin))
	finally:
		i18n.set_language(None)
	for english in ("OpenWebif has no password", "security:", "state:", "WARN ", "FAIL ", "plugin: version", "last scan",
			"weekly on", "slot 0 (root image)", "next chance", "MB free", "satellites.xml downloaded", "never"):
		assert english not in text, english
	for dutch in ("LET OP  beveiliging: OpenWebif heeft geen wachtwoord", "plugin: versie ", "multiboot: kexec, slot 0 (root-image)",
			"planning: update van satellites.xml: wekelijks op woensdag om 05:12", "laatste scan: "):
		assert dutch in text, dutch


def test_dutch_has_every_text_of_the_self_test():
	entries = {e["msgid"]: e for e in po("nl") if e.get("msgid")}
	for area in plugin_areas():
		assert entries.get(area) and "".join(entries[area]["msgstr"] if isinstance(entries[area]["msgstr"], list) else [entries[area]["msgstr"]]), area


def plugin_areas():
	import layout
	return list(layout.SELFTEST_AREAS.values())


def test_dutch_says_ontvanger_not_receiver():
	"""The Dutch texts used "receiver" and "ontvanger" side by side ("deze receiver bedienen"); always "ontvanger"."""
	mixed = []
	for e in po("nl"):
		if not e.get("msgid"):
			continue
		texts = [e["msgstr"]] if not e.get("msgid_plural") else list(e["msgstrs"].values())
		mixed += [t for t in texts if re.search(r"[Rr]eceiver", t)]
	assert not mixed, mixed


@pytest.mark.parametrize("message,english", [
	("satellites.xml.previous restored", "The previous satellites.xml is back; it is used after a GUI restart"),
	("the image's satellites.xml is used again", "The satellites.xml that came with the box is used again after a GUI restart"),
	("satellites.xml.own restored", "Your own satellites.xml is back; it is used after a GUI restart"),
	("cables.xml.previous restored", "The previous cables.xml is back; it is used after a GUI restart"),
	("the image's terrestrial.xml is used again", "The terrestrial.xml that came with the box is used again after a GUI restart"),
	("terrestrial.xml.own restored", "Your own terrestrial.xml is back; it is used after a GUI restart"),
	("installed (210 satellites, 3355 transponders, created 2026-12-19)", "Installed: 210 satellites, 3355 transponders"),
], ids=["previous", "image", "own", "net-previous", "net-image", "net-own", "installed"])
def test_the_saved_messages_of_the_state_are_translated(tmp_path, message, english):
	"""The self-test on the TV showed the message saved in state.json in English ("last satellites.xml update:
	... OK - satellites.xml.previous restored"); the known messages are shown as the translated status texts."""
	import layout
	line = [x for x in selftest.last_runs({"satellites": {"time": 1797000000, "ok": True, "message": message}})
		if (x[2].values or {}).get("message")][0]
	assert layout.selftest_text(line[2]).endswith(english)
	import i18n
	i18n.set_language("nl", mo_dir(tmp_path, "nl"))
	try:
		dutch = layout.selftest_text(line[2])
	finally:
		i18n.set_language(None)
	assert message not in dutch and english not in dutch and dutch.startswith("laatste update van satellites.xml"), dutch
