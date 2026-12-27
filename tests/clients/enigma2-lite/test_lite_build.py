"""clients/enigma2-lite: the package (build_ipk.py) and the translations (i18n_extract.py) of Channel Lists Update Lite.
Python 3 only (the build runs on a computer); the plugin itself is tested on Python 2.7 and 3 in test_lite_plugin.py."""
import gettext
import importlib.util
import io
import os
import re
import subprocess
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
LITE = ROOT / "clients" / "enigma2-lite"


def load(name, path):
	"""By path: clients/enigma2-lite/build_ipk.py has the name of the full plugin's build script, which other tests
	import from sys.path."""
	spec = importlib.util.spec_from_file_location(name, path)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


build_ipk = load("lite_build_ipk", LITE / "build_ipk.py")
i18n_extract = build_ipk.i18n_extract
po_tools = i18n_extract.po_tools


def ar_members(data):
	assert data[:8] == b"!<arch>\n"
	out, pos = {}, 8
	while pos < len(data):
		header = data[pos:pos + 60]
		name, size = header[:16].decode().strip().rstrip("/"), int(header[48:58].decode())
		out[name] = data[pos + 60:pos + 60 + size]
		pos += 60 + size + (size % 2)
	return out


@pytest.fixture(scope="module")
def package(tmp_path_factory):
	path = build_ipk.build(str(tmp_path_factory.mktemp("ipk")))
	members = ar_members(Path(path).read_bytes())
	data = tarfile.open(fileobj=io.BytesIO(members["data.tar.gz"]))
	control = tarfile.open(fileobj=io.BytesIO(members["control.tar.gz"]))
	return {"path": path, "members": members, "data": data, "control": control}


def control_file(package, name):
	return package["control"].extractfile("./" + name).read().decode()


def test_the_package_has_its_own_name_and_needs_only_enigma2(package):
	assert os.path.basename(package["path"]) == "enigma2-plugin-extensions-channellistsupdate-lite_%s_all.ipk" % build_ipk.plugin_version()
	control = control_file(package, "control")
	assert "Package: enigma2-plugin-extensions-channellistsupdate-lite\n" in control
	assert "Depends: enigma2\n" in control and "Architecture: all\n" in control
	assert list(package["members"]) == ["debian-binary", "control.tar.gz", "data.tar.gz"]


def test_the_package_holds_the_plugin_the_bundled_script_and_the_translations(package):
	data = package["data"]
	target = "./" + build_ipk.TARGET + "/"
	names = set(data.getnames())
	for name in os.listdir(build_ipk.PLUGIN):
		if name.endswith(".py"):
			assert target + name in names
	script = data.getmember(target + "channel-lists-update.sh")
	assert script.mode == 0o755
	body = data.extractfile(script).read()
	assert body == subprocess.run(["sh", str(ROOT / "clients" / "shell" / "bundle.sh")], check=True, capture_output=True).stdout
	assert b"lists-common.sh (inlined by bundle.sh)" in body and b". \"$LIB\"" not in body
	assert target + "plugin.png" in names and target + "LICENSE" in names
	assert data.extractfile(target + "package_version").read().decode() == build_ipk.plugin_version() + "\n"
	for lang in ("nl", "de"):
		mo = data.extractfile("%slocale/%s/LC_MESSAGES/ChannelListsUpdateLite.mo" % (target, lang)).read()
		translation = gettext.GNUTranslations(io.BytesIO(mo))
		assert translation.gettext("Restore the lists") != "Restore the lists"
	assert not [n for n in names if n.endswith((".pyc", ".pyo", ".po", ".pot"))]


def test_the_bundled_script_runs_on_its_own(package, tmp_path):
	path = tmp_path / "channel-lists-update.sh"
	path.write_bytes(package["data"].extractfile("./" + build_ipk.TARGET + "/channel-lists-update.sh").read())
	(tmp_path / "root" / "etc" / "tuxbox").mkdir(parents=True)
	env = dict(os.environ, SATUPD_ROOT=str(tmp_path / "root"), SATUPD_LOG=str(tmp_path / "log"), SATUPD_CRONTAB="no-crontab")
	r = subprocess.run(["sh", str(path), "status"], capture_output=True, text=True, env=env)
	assert r.returncode == 0 and "cron: not available on this image" in r.stdout, r.stdout + r.stderr


@pytest.mark.parametrize("name", ["postinst", "prerm", "postrm"])
def test_the_package_scripts_are_valid_sh(package, name):
	member = package["control"].getmember("./" + name)
	assert member.mode == 0o755
	assert subprocess.run(["sh", "-n"], input=control_file(package, name), text=True).returncode == 0


def test_removing_the_package_removes_only_its_own_weekly_job(package, tmp_path):
	"""prerm (not on an upgrade): the job of the packaged script goes, a job of a copy elsewhere stays."""
	root = tmp_path / "root"
	folder = root / build_ipk.TARGET
	folder.mkdir(parents=True)
	(folder / "channel-lists-update.sh").write_text("#!/bin/sh\necho \"$@\" > \"$(dirname \"$0\")/called\"\n")
	bin_dir = tmp_path / "bin"
	bin_dir.mkdir()
	tab = tmp_path / "tab"
	(bin_dir / "crontab").write_text("#!/bin/sh\ncat %s\n" % tab)
	(bin_dir / "crontab").chmod(0o755)
	env = dict(os.environ, PKG_ROOT=str(root), PATH="%s:%s" % (bin_dir, os.environ["PATH"]))
	prerm = control_file(package, "prerm")
	tab.write_text("1 2 * * 3 /usr/bin/channel-lists-update.sh -q # channel-lists-update.sh\n")
	assert subprocess.run(["sh", "-c", prerm, "prerm", "remove"], env=env).returncode == 0
	assert not (folder / "called").exists()
	tab.write_text("1 2 * * 3 /%s/channel-lists-update.sh -q # channel-lists-update.sh\n" % build_ipk.TARGET)
	assert subprocess.run(["sh", "-c", prerm, "prerm", "upgrade"], env=env).returncode == 0
	assert not (folder / "called").exists()
	assert subprocess.run(["sh", "-c", prerm, "prerm", "remove"], env=env).returncode == 0
	assert (folder / "called").read_text() == "uncron\n"


def test_the_pot_has_every_text_of_the_plugin():
	assert i18n_extract.POT and Path(i18n_extract.POT).read_text(encoding="utf-8") == i18n_extract.pot_text(), \
		"run python3 clients/enigma2-lite/i18n_extract.py"


@pytest.mark.parametrize("lang", ["nl", "de"])
def test_every_text_is_translated_with_the_same_placeholders(lang):
	assert lang in i18n_extract.languages()
	path = Path(i18n_extract.po_path(lang))
	assert path.read_text(encoding="utf-8") == i18n_extract.merged_po(lang), "run python3 clients/enigma2-lite/i18n_extract.py"
	for entry in po_tools.parse_po(path.read_text(encoding="utf-8")):
		if entry["msgid"]:
			assert entry["msgstr"], (lang, entry["msgid"])
			assert "fuzzy" not in entry["flags"]
			assert sorted(po_tools.PLACEHOLDER.findall(entry["msgid"])) == sorted(po_tools.PLACEHOLDER.findall(entry["msgstr"]))


def test_the_version_is_a_plain_number():
	assert re.fullmatch(r"\d+(\.\d+){1,3}", build_ipk.plugin_version())
