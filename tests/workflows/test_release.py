"""Release pieces: the package's own opkg feed, the opkg index of the release and the release notes."""
import gzip
import hashlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tarfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def load(name, path):
	spec = importlib.util.spec_from_file_location(name, path)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


build = load("build_ipk_release", os.path.join(ROOT, "clients", "enigma2", "build_ipk.py"))
index = load("opkg_index", os.path.join(ROOT, "scripts", "release", "opkg_index.py"))
notes = load("release_notes", os.path.join(ROOT, "scripts", "release", "release_notes.py"))


def members(path):
	return index.ar_members(open(path, "rb").read())


def test_version_comes_from_the_upload_tool(tmp_path):
	up = load("upload_for_version", os.path.join(ROOT, "clients", "common", "channel_lists_update.py"))
	assert build.plugin_version() == up.VERSION
	assert os.path.basename(build.build(str(tmp_path))) == f"{build.PACKAGE}_{up.VERSION}_all.ipk"


@pytest.mark.parametrize("script", ["enigma2", "enigma2-lite"])
def test_a_package_gets_a_version_opkg_sorts_right(tmp_path, script):
	"""1.1~beta1 comes before 1.1; 1.1-beta1 and 1.1b1 would come after it, so the box would never get 1.1."""
	def run(version):
		return subprocess.run([sys.executable, os.path.join(ROOT, "clients", script, "build_ipk.py"), str(tmp_path), "--version", version],
			capture_output=True, text=True)
	for version in ("1.1-beta1", "1.1b1", "v1.1", "1.1~", "1"):
		done = run(version)
		assert done.returncode == 2 and "1.1~beta1" in done.stderr, version
	assert not os.listdir(tmp_path)
	done = run("1.1~beta1")
	assert done.returncode == 0, done.stderr
	assert [name for name in os.listdir(tmp_path) if name.endswith("_1.1~beta1_all.ipk")]


def test_the_package_installs_its_feed_as_a_conffile(tmp_path):
	path = build.build(str(tmp_path), feed_repo="org/dvbgen")
	m = members(path)
	control = tarfile.open(fileobj=io.BytesIO(m["control.tar.gz"]))
	assert control.extractfile("./conffiles").read() == b"/etc/opkg/channellistsupdate-feed.conf\n"
	postrm = control.extractfile("./postrm").read().decode()
	assert 'rm -f "${PKG_ROOT}/etc/opkg/channellistsupdate-feed.conf"' in postrm and "upgrade) ;;" in postrm
	assert control.getmember("./postrm").mode & 0o111
	data = tarfile.open(fileobj=io.BytesIO(m["data.tar.gz"]))
	feed = data.extractfile("./etc/opkg/channellistsupdate-feed.conf").read()
	assert feed == b"src/gz channellistsupdate-feed https://github.com/org/dvbgen/releases/latest/download\n"
	assert data.getmember("./etc/opkg/channellistsupdate-feed.conf").mode == 0o644
	default = build.build(str(tmp_path / "d"))
	data = tarfile.open(fileobj=io.BytesIO(members(default)["data.tar.gz"]))
	assert b"kevinrossnl/dvb-tuning" in data.extractfile("./etc/opkg/channellistsupdate-feed.conf").read()
	with pytest.raises(SystemExit):
		build.build(str(tmp_path / "x"), feed_repo="https://evil/x")


def test_the_same_sources_give_the_same_package(tmp_path):
	a = open(build.build(str(tmp_path / "a")), "rb").read()
	b = open(build.build(str(tmp_path / "b")), "rb").read()
	assert a == b


def test_opkg_index_of_the_package(tmp_path):
	path = build.build(str(tmp_path / "dist"))
	text = index.write_index(str(tmp_path / "dist"), [path])
	data = open(path, "rb").read()
	lines = dict(line.split(": ", 1) for line in text.strip().splitlines())
	assert lines["Package"] == build.PACKAGE and lines["Version"] == build.plugin_version()
	assert lines["Architecture"] == "all" and lines["Depends"].startswith("enigma2")
	assert lines["Filename"] == os.path.basename(path) and "/" not in lines["Filename"]
	assert lines["Size"] == str(len(data))
	assert lines["MD5Sum"] == hashlib.md5(data).hexdigest() and lines["SHA256sum"] == hashlib.sha256(data).hexdigest()
	for key in ("Maintainer", "Description"):
		assert lines[key]
	assert gzip.decompress(open(tmp_path / "dist" / "Packages.gz", "rb").read()).decode() == text
	again = open(tmp_path / "dist" / "Packages.gz", "rb").read()
	index.write_index(str(tmp_path / "dist"), [path])
	assert open(tmp_path / "dist" / "Packages.gz", "rb").read() == again  # reproducible


def test_opkg_index_refuses_what_is_not_a_package(tmp_path):
	bad = tmp_path / "x.ipk"
	bad.write_bytes(b"not an archive")
	with pytest.raises(ValueError):
		index.write_index(str(tmp_path), [str(bad)])
	r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "release", "opkg_index.py"), str(tmp_path), str(bad)],
		capture_output=True, text=True)
	assert r.returncode == 1 and "error" in r.stderr


README = """# x

## Changes

- 1.1: second line
  continues here.
- 1.0 (first public version): first.

## Tests
"""


def test_release_notes_of_a_version():
	assert notes.notes("1.1", README) == "1.1: second line continues here."
	assert notes.notes("1.0", README) == "1.0 (first public version): first."
	assert notes.notes("1.2", README) is None and notes.notes("1", README) is None


def test_release_notes_keep_the_items_of_an_entry():
	"""An entry with indented items gives a first line and a list, not one long paragraph."""
	readme = "## Changes\n\n- 2.0: first line\n  goes on.\n  - one\n    two\n  - three\n- 1.9: old\n"
	assert notes.notes("2.0", readme) == "2.0: first line goes on.\n\n- one two\n- three"


def test_release_notes_of_the_real_readme(tmp_path):
	version = build.plugin_version()
	r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "release", "release_notes.py"), "v" + version],
		capture_output=True, text=True)
	assert r.returncode == 0 and r.stdout.startswith(version)
	# the first version names the screens of the plugin as they are, one item per part, and no "Next version" is left
	# for what is already in it
	if version == "1.0":
		for screen in ("Update lists", "Contribute scans", "Test and report a problem", "Advanced", "cables.xml"):
			assert screen in r.stdout, screen
		assert "\n- **Update lists**" in r.stdout and "four screens" not in r.stdout
		readme = open(os.path.join(ROOT, "docs", "plugin", "releases.md"), encoding="utf-8").read()
		assert "- Next version:" not in readme[readme.index("## Changes"):]
	r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "release", "release_notes.py"), "99.9"], capture_output=True, text=True)
	assert r.returncode == 1


def control_scripts(tmp_path):
	m = members(build.build(str(tmp_path)))
	control = tarfile.open(fileobj=io.BytesIO(m["control.tar.gz"]))
	return {name: control.extractfile("./" + name).read().decode() for name in ("preinst", "postinst", "prerm", "postrm")}, control


def run_script(text, root, *args):
	script = root / "script.sh"
	script.write_text(text)
	return subprocess.run(["sh", str(script), *args], env=dict(os.environ, PKG_ROOT=str(root)), capture_output=True, text=True)


def test_the_former_plugin_is_left_alone(tmp_path):
	"""Channel Lists Update takes nothing over from the former plugin (Satellites Update) and touches none of its files;
	its install and remove scripts do not name it, and there is no Conflicts (the opkg index would not carry it)."""
	scripts, control = control_scripts(tmp_path / "pkg")
	text = control.extractfile("./control").read().decode()
	assert "Conflicts:" not in text and "Replaces:" not in text
	for name, script in scripts.items():
		assert "atellites" not in script.replace("satellites.xml", ""), name
	root = tmp_path / "root"
	old = root / "usr/lib/enigma2/python/Plugins/Extensions/SatellitesUpdate"
	(old / "__pycache__").mkdir(parents=True)
	(old / "plugin.pyc").write_bytes(b"x")
	(root / "etc/enigma2/satellitesupdate").mkdir(parents=True)
	(root / "etc/enigma2/satellitesupdate.conf").write_text("[upload]\n")
	before = sorted(str(p.relative_to(root)) for p in root.rglob("*"))
	for name, action in (("preinst", "install"), ("postinst", "configure"), ("prerm", "remove"), ("postrm", "remove")):
		r = run_script(scripts[name], root, action)
		assert r.returncode == 0, r.stderr
	assert sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.name != "script.sh") == before


@pytest.mark.parametrize("action,removed", [("remove", True), ("purge", True), ("upgrade", False)])
def test_postrm_removes_its_own_folder_only_when_removed(tmp_path, action, removed):
	scripts, _ = control_scripts(tmp_path / "pkg")
	root = tmp_path / "root"
	own = root / "usr/lib/enigma2/python/Plugins/Extensions/ChannelListsUpdate"
	(own / "__pycache__").mkdir(parents=True)
	(own / "plugin.pyc").write_bytes(b"x")
	feed = root / "etc/opkg/channellistsupdate-feed.conf"
	feed.parent.mkdir(parents=True)
	feed.write_text("src/gz x y\n")
	r = run_script(scripts["postrm"], root, action)
	assert r.returncode == 0, r.stderr
	assert own.exists() != removed
	assert feed.exists() != removed


FEED = "src/gz channellistsupdate-feed https://github.com/kevinrossnl/dvb-tuning/releases/latest/download\n"
EXTENSIONS = "usr/lib/enigma2/python/Plugins/Extensions"


def leftovers(root):
	"""What a removal left on a test box when its postrm crashed: opkg has the package as removed, its own files are gone,
	the compiled files and the feed are still there. With things of others next to them."""
	own = root / EXTENSIONS / "ChannelListsUpdate"
	(own / "__pycache__").mkdir(parents=True)
	(own / "plugin.pyc").write_bytes(b"x")
	(own / "__pycache__" / "si.cpython-312.pyc").write_bytes(b"x")
	(root / "etc/opkg").mkdir(parents=True)
	(root / "etc/opkg/channellistsupdate-feed.conf").write_text(FEED)
	for name in (EXTENSIONS + "/ChannelListsUpdateLite/plugin.py", EXTENSIONS + "/ChannelListsUpdate2/plugin.py",
			EXTENSIONS + "/SatellitesUpdate/plugin.py", "etc/opkg/channellistsupdate-feed.conf.mine", "etc/opkg/all-feed.conf",
			"etc/enigma2/lamedb", "etc/enigma2/settings", "etc/enigma2/userbouquet.favourites.tv"):
		(root / name).parent.mkdir(parents=True, exist_ok=True)
		(root / name).write_text("of the user\n")
	installed_box(root)
	return own, root / "etc/opkg/channellistsupdate-feed.conf"


def others(root, *ours):
	return {p: p.read_bytes() for p in root.rglob("*") if p.is_file() and p.name != "script.sh" and not any(o == p or o in p.parents for o in ours)}


def test_an_installation_clears_what_a_failed_removal_left(tmp_path):
	"""Only the folder and the feed of this package, by their exact names; the settings, the token and the lists stay."""
	scripts, control = control_scripts(tmp_path / "pkg")
	assert control.getmember("./preinst").mode & 0o111
	root = tmp_path / "root"
	own, feed = leftovers(root)
	before = others(root, own, feed)
	r = run_script(scripts["preinst"], root, "install")
	assert r.returncode == 0, r.stderr
	assert not own.exists() and not feed.exists()
	assert others(root, own, feed) == before and len(before) == 14
	assert "left" in r.stdout


@pytest.mark.parametrize("args", [("upgrade", "1.0"), ("upgrade",), ()])
def test_an_upgrade_clears_nothing(tmp_path, args):
	scripts, _ = control_scripts(tmp_path / "pkg")
	root = tmp_path / "root"
	own, feed = leftovers(root)
	before = others(root)
	assert run_script(scripts["preinst"], root, *args).returncode == 0
	assert others(root) == before and own.exists() and feed.exists()


def test_a_first_installation_has_nothing_to_clear(tmp_path):
	scripts, _ = control_scripts(tmp_path / "pkg")
	root = tmp_path / "root"
	root.mkdir()
	r = run_script(scripts["preinst"], root, "install")
	assert (r.returncode, r.stdout, r.stderr) == (0, "", "")
	assert [p.name for p in root.iterdir()] == ["script.sh"]


def test_a_language_pack_installed_first_stays(tmp_path):
	"""opkg can unpack a language pack before the plugin: a folder with only locale/ is of a pack, not a leftover."""
	scripts, _ = control_scripts(tmp_path / "pkg")
	root = tmp_path / "root"
	mo = root / EXTENSIONS / "ChannelListsUpdate/locale/fr/LC_MESSAGES/ChannelListsUpdate.mo"
	mo.parent.mkdir(parents=True)
	mo.write_bytes(b"x")
	r = run_script(scripts["preinst"], root, "install")
	assert r.returncode == 0 and mo.exists() and r.stdout == ""


@pytest.mark.parametrize("text", ["# mine\n" + FEED, FEED + "src/gz channellistsupdate-feed-2 https://example.org/x\n", "#" + FEED,
	FEED.replace("\n", " # mine\n") + "  x\n", ""], ids=["comment", "another-feed", "switched-off", "two-lines", "empty"])
def test_a_feed_file_with_anything_else_in_it_stays_as_it_is(tmp_path, text):
	"""Changed, opkg would keep it as the file of the user and put ours next to it as -opkg: no updates, and nobody told."""
	scripts, _ = control_scripts(tmp_path / "pkg")
	root = tmp_path / "root"
	_own, feed = leftovers(root)
	feed.write_text(text)
	r = run_script(scripts["preinst"], root, "install")
	assert r.returncode == 0 and feed.read_text() == text and "feed" not in r.stdout


@pytest.mark.parametrize("text", [FEED, FEED * 2, "\n" + FEED + "  \n", FEED.rstrip("\n")], ids=["own", "twice", "empty-lines", "no-newline"])
def test_a_feed_file_with_only_our_line_goes(tmp_path, text):
	scripts, _ = control_scripts(tmp_path / "pkg")
	root = tmp_path / "root"
	_own, feed = leftovers(root)
	feed.write_text(text)
	r = run_script(scripts["preinst"], root, "install")
	assert r.returncode == 0 and not feed.exists()
	# opkg 0.8.0 and 0.10.0 put a changed one back afterwards: no message that it is gone
	(line,) = [x for x in r.stdout.splitlines() if "feed" in x]
	assert "may keep it" in line and ".conf-opkg" in line
	assert not re.search(r"\b(cleared|removed|deleted|gone|replaced)\b", line)


def test_the_faq_says_what_to_do_with_the_feed_file_opkg_puts_next_to_it():
	text = " ".join(open(os.path.join(ROOT, "docs/users/faq.md"), encoding="utf-8").read().split())
	new = "/etc/opkg/channellistsupdate-feed.conf-opkg"
	assert f"mv -f {new} /etc/opkg/channellistsupdate-feed.conf`" in text  # take the new one
	assert f"rm -f {new}`" in text  # keep your own


def test_a_folder_that_is_a_link_loses_only_the_link(tmp_path):
	scripts, _ = control_scripts(tmp_path / "pkg")
	root = tmp_path / "root"
	(root / EXTENSIONS).mkdir(parents=True)
	elsewhere = tmp_path / "usb"
	elsewhere.mkdir()
	(elsewhere / "plugin.py").write_text("x")
	link = root / EXTENSIONS / "ChannelListsUpdate"
	link.symlink_to(elsewhere)
	assert run_script(scripts["preinst"], root, "install").returncode == 0
	assert not link.is_symlink() and (elsewhere / "plugin.py").exists()


def test_the_next_removal_clears_the_leftovers_too(tmp_path):
	"""Also when the installation in between did not (an older package): the folder goes as a whole, with every file."""
	scripts, _ = control_scripts(tmp_path / "pkg")
	root = tmp_path / "root"
	own, feed = leftovers(root)
	etc = {p: p.read_bytes() for p in (root / "etc/enigma2").rglob("*") if p.is_file() and "channellistsupdate" not in p.name}
	for name in ("prerm", "postrm"):
		assert run_script(scripts[name], root, "remove").returncode == 0
	assert not own.exists() and not feed.exists()
	assert all(p.read_bytes() == data for p, data in etc.items())
	assert (root / EXTENSIONS / "ChannelListsUpdateLite/plugin.py").exists() and (root / "etc/opkg/all-feed.conf").exists()


def test_the_scripts_remove_by_exact_name(tmp_path):
	"""No wildcard in what the preinst and the postrm remove."""
	scripts, _ = control_scripts(tmp_path / "pkg")
	found = {name: re.findall(r"\brm -r?f (\S+)", scripts[name]) for name in ("preinst", "postrm")}
	assert found["preinst"] == ['"$DIR"', '"$FEED"'] and len(found["postrm"]) == 3
	assert not any(c in x for names in found.values() for x in names for c in "*?[")
	assert 'DIR="${PKG_ROOT}/%s/ChannelListsUpdate"' % EXTENSIONS in scripts["preinst"]
	assert 'FEED="${PKG_ROOT}/etc/opkg/channellistsupdate-feed.conf"' in scripts["preinst"]


def test_the_release_publishes_the_update_script():
	text = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".github", "workflows", "release.yml")).read()
	assert "sh clients/shell/bundle.sh > dist/channel-lists-update.sh" in text  # one file: lists-common.sh inlined
	assert "dist/channel-lists-update.sh" in text.split("gh release create", 1)[1]
	assert "channel-lists-update.sh" in text.split("SHA256SUMS", 2)[1]


def test_the_release_publishes_the_neutrino_client():
	"""One archive for /var/tuxbox/plugins: the script, the shared functions it sources, the Lua menu and its .cfg."""
	text = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".github", "workflows", "release.yml")).read()
	build = text.split("tar -czf dist/channel-lists-update-neutrino.tar.gz", 1)[1].split("(cd dist", 1)[0]
	for name in ("channel-lists-update-neutrino.sh", "channel-lists-update.lua", "channel-lists-update.cfg",
			"channellistsupdate-neutrino.cron.example", "lists-common.sh"):
		assert name in build, name
	assert "channel-lists-update-neutrino.tar.gz" in text.split("sha256sum --", 1)[1].split("\n", 1)[0]
	assert "dist/channel-lists-update-neutrino.tar.gz" in text.split("gh release create", 1)[1]


# --- removing the package forgets the token; the lists stay as they are ------------------------------------------

def installed_box(root, own=None):
	import hashlib
	etc = root / "etc/enigma2"
	work = etc / "channellistsupdate"
	work.mkdir(parents=True)
	(etc / "channellistsupdate.conf").write_text("[upload]\nname = box1\ntoken = ghp_inline\ntoken_file = /etc/enigma2/channellistsupdate.token\n")
	(etc / "channellistsupdate.token").write_text("ghp_secret\n")
	ours, changed = b"<satellites>ours</satellites>\n", b"<cables>ours</cables>\n"
	(etc / "satellites.xml").write_bytes(ours)
	(etc / "cables.xml").write_bytes(changed + b"<!-- edited by hand -->\n")
	(etc / "terrestrial.xml").write_bytes(b"<locations>ours</locations>\n")
	if own is not None:
		(work / "terrestrial.xml.own").write_bytes(own)
	state = {"satellites": {"installed_sha": hashlib.sha1(ours).hexdigest()},
		"cables": {"installed_sha": hashlib.sha1(changed).hexdigest()},
		"terrestrial": {"installed_sha": hashlib.sha1(b"<locations>ours</locations>\n").hexdigest()}}
	(work / "state.json").write_text(json.dumps(state))
	return etc


def test_removing_the_package_forgets_the_token_and_keeps_the_lists(tmp_path):
	scripts, _ = control_scripts(tmp_path / "pkg")
	root = tmp_path / "root"
	etc = installed_box(root, own=b"<locations>mine</locations>\n")
	lists = {p: p.read_bytes() for p in etc.rglob("*.xml*")}
	r = run_script(scripts["postrm"], root, "remove")
	assert r.returncode == 0, r.stderr
	assert not (etc / "channellistsupdate.token").exists()
	conf = (etc / "channellistsupdate.conf").read_text()
	assert "ghp_inline" not in conf and "name = box1" in conf and "\ntoken =\n" in conf  # the settings stay, the token is empty
	assert "\x01" not in scripts["postrm"] and "\r" not in scripts["postrm"]
	# satellites.xml, cables.xml and terrestrial.xml stay, also when they are still exactly the plugin's version, and so
	# does the user's own file of before (.own); the FAQ says how to put the image's file back
	assert {p: p.read_bytes() for p in etc.rglob("*.xml*")} == lists
	assert len(lists) == 4
	assert "revoke" in r.stdout and "github.com" in r.stdout


def tokens(etc):
	return (etc / "channellistsupdate.token").exists(), "ghp_inline" in (etc / "channellistsupdate.conf").read_text()


def test_the_token_is_gone_before_opkg_removes_anything(tmp_path):
	"""postrm crashed once on a test box; prerm runs first. The message to revoke it comes once, not from both."""
	scripts, _ = control_scripts(tmp_path / "pkg")
	root = tmp_path / "root"
	etc = installed_box(root)
	r = run_script(scripts["prerm"], root, "remove")
	assert r.returncode == 0 and tokens(etc) == (False, False)
	assert "name = box1" in (etc / "channellistsupdate.conf").read_text()
	assert "revoke it on github.com" in r.stdout
	r = run_script(scripts["postrm"], root, "remove")
	assert r.returncode == 0 and "revoke" not in r.stdout


@pytest.mark.parametrize("name", ["prerm", "postrm"])
def test_a_token_in_the_settings_only_is_told_too(tmp_path, name):
	scripts, _ = control_scripts(tmp_path / "pkg")
	root = tmp_path / "root"
	etc = installed_box(root)
	(etc / "channellistsupdate.token").unlink()
	r = run_script(scripts[name], root, "remove")
	assert tokens(etc) == (False, False) and "revoke it on github.com" in r.stdout


@pytest.mark.parametrize("name", ["prerm", "postrm"])
@pytest.mark.parametrize("line", ["token: ghp_inline", "Token = ghp_inline", "\tTOKEN\t:ghp_inline"], ids=["colon", "capital", "both"])
def test_a_token_in_another_notation_goes_too(tmp_path, name, line):
	"""What the settings file may also say (configparser)."""
	scripts, _ = control_scripts(tmp_path / "pkg")
	root = tmp_path / "root"
	etc = installed_box(root)
	(root / "media").mkdir()
	(root / "media/mine.token").write_text("x")
	(etc / "channellistsupdate.conf").write_text("[upload]\nname = token: mine\n%s\nToken_File: /media/mine.token\n" % line)
	r = run_script(scripts[name], root, "remove")
	assert r.returncode == 0 and "revoke it on github.com" in r.stdout
	conf = (etc / "channellistsupdate.conf").read_text()
	assert "ghp_inline" not in conf and "name = token: mine\n" in conf and "Token_File: /media/mine.token\n" in conf
	assert not (root / "media/mine.token").exists()


@pytest.mark.parametrize("name", ["prerm", "postrm"])
def test_a_token_in_the_settings_file_that_was_kept_goes_too(tmp_path, name):
	"""channellistsupdate.conf.broken: settings that could not be read."""
	scripts, _ = control_scripts(tmp_path / "pkg")
	root = tmp_path / "root"
	etc = installed_box(root)
	(etc / "channellistsupdate.token").unlink()
	(etc / "channellistsupdate.conf").write_text("[upload]\nname = box1\n")
	kept = etc / "channellistsupdate.conf.broken"
	kept.write_text("[upload]\nname = box2\ntoken = ghp_inline\n[satellites\n")
	r = run_script(scripts[name], root, "remove")
	assert r.returncode == 0 and "revoke it on github.com" in r.stdout
	assert kept.read_text() == "[upload]\nname = box2\ntoken =\n[satellites\n"


def test_a_token_file_of_the_users_own_place_goes_in_prerm(tmp_path):
	scripts, _ = control_scripts(tmp_path / "pkg")
	root = tmp_path / "root"
	etc = installed_box(root)
	conf = etc / "channellistsupdate.conf"
	conf.write_text(conf.read_text().replace("/etc/enigma2/channellistsupdate.token", "/media/mine.token"))
	(root / "media").mkdir()
	(root / "media/mine.token").write_text("x")
	r = run_script(scripts["prerm"], root, "remove")
	assert r.returncode == 0 and not (root / "media/mine.token").exists() and "revoke" in r.stdout


@pytest.mark.parametrize("name,args", [("prerm", ("upgrade", "1.1")), ("prerm", ("deconfigure",)), ("preinst", ("install",)), ("preinst", ("upgrade", "1.0")), ("postinst", ("configure",))])
def test_the_token_stays_when_nothing_is_removed(tmp_path, name, args):
	scripts, _ = control_scripts(tmp_path / "pkg")
	root = tmp_path / "root"
	etc = installed_box(root)
	assert run_script(scripts[name], root, *args).returncode == 0
	assert tokens(etc) == (True, True)


def test_the_faq_names_every_place_of_the_token():
	text = open(os.path.join(ROOT, "docs", "users", "faq.md"), encoding="utf-8").read()
	part = text.split("**I removed the plugin, but it is still there. What now?**", 1)[1].split("\n**", 1)[0]
	for word in ("channellistsupdate.token", "token =", "channellistsupdate.conf", "token_file", "github.com", "revoke"):
		assert word in part, word


def test_an_upgrade_keeps_the_token_and_the_lists(tmp_path):
	scripts, _ = control_scripts(tmp_path / "pkg")
	root = tmp_path / "root"
	etc = installed_box(root)
	before = {p: p.read_bytes() for p in etc.rglob("*") if p.is_file()}
	r = run_script(scripts["postrm"], root, "upgrade")
	assert r.returncode == 0, r.stderr
	assert {p: p.read_bytes() for p in etc.rglob("*") if p.is_file()} == before
