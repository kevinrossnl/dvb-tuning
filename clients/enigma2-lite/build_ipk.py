#!/usr/bin/env python3
"""Builds the package of Channel Lists Update Lite without OpenEmbedded, as clients/enigma2/build_ipk.py does for the
full plugin (same ar and tar writers). Standard library and sh only.

	python3 clients/enigma2-lite/build_ipk.py [OUTDIR] [--version X.Y]
-> OUTDIR/enigma2-plugin-extensions-channellistsupdate-lite_<version>_all.ipk

The package holds the plugin, its translations (compiled from the .po files) and channel-lists-update.sh as one file
(clients/shell/bundle.sh: lists-common.sh inlined), next to the plugin.
"""
import argparse
import importlib.util
import os
import re
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, os.pardir, os.pardir)
PACKAGE = "enigma2-plugin-extensions-channellistsupdate-lite"
TARGET = "usr/lib/enigma2/python/Plugins/Extensions/ChannelListsUpdateLite"
PLUGIN = os.path.join(HERE, "plugin", "ChannelListsUpdateLite")
BUNDLE = os.path.join(ROOT, "clients", "shell", "bundle.sh")
ICON = os.path.join(ROOT, "clients", "enigma2", "plugin", "ChannelListsUpdate", "plugin.png")  # the full plugin's icon


def _load(name, path):
	spec = importlib.util.spec_from_file_location(name, path)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


# Loaded by path, not through sys.path: this file has the same name as the full plugin's build_ipk.py.
full = _load("enigma2_build_ipk", os.path.join(ROOT, "clients", "enigma2", "build_ipk.py"))
i18n_extract = _load("lite_i18n_extract", os.path.join(HERE, "i18n_extract.py"))

# Depends: only enigma2. The plugin runs on Python 2.7 and 3 and imports nothing outside the core of Python (gettext,
# os), which every enigma2 image has; the names of the Python packages differ per image (python-core, python3-core).
CONTROL = """Package: {package}
Version: {version}
Description: Channel Lists Update Lite: a small menu around channel-lists-update.sh that keeps satellites.xml, cables.xml and terrestrial.xml up to date from the dvb-tuning project, for images where the full plugin does not run (Python 2: VTi, OpenATV 6.x, the original Vu+ image)
Section: extra
Priority: optional
Maintainer: dvb-tuning
License: GPL-2.0-or-later
Architecture: all
Depends: enigma2
Source: dvb-tuning
"""

POSTINST = """#!/bin/sh
echo "Channel Lists Update Lite installed: restart the GUI (init 4; init 3) to load it."
exit 0
"""

# Removing the package (not an upgrade) also removes the weekly job of its script, which would otherwise run a file
# that is gone; a job of a copy of the script elsewhere (another path) stays.
PRERM = """#!/bin/sh
case "$1" in
	upgrade) ;;
	*)
		SCRIPT="${{PKG_ROOT}}/{target}/channel-lists-update.sh"
		if [ -f "$SCRIPT" ] && crontab -l 2>/dev/null | grep -F "/{target}/channel-lists-update.sh" >/dev/null; then
			/bin/sh "$SCRIPT" uncron
		fi
		;;
esac
exit 0
"""

# The folder goes as a whole, with the .pyc/.pyo files enigma2 compiled (not on an upgrade). The lists in /etc/enigma2
# or /etc/tuxbox stay as they are; the README says how to put the image's back first.
POSTRM = """#!/bin/sh
case "$1" in
	upgrade) ;;
	*) rm -rf "${{PKG_ROOT}}/{target}" ;;
esac
exit 0
"""


def plugin_version():
	"""VERSION of logic.py: the one place the version of the lite plugin is set."""
	with open(os.path.join(PLUGIN, "logic.py"), encoding="utf-8") as f:
		m = re.search(r'^VERSION = "([0-9]{1,4}(?:\.[0-9]{1,4}){1,3})"$', f.read(), re.M)
	if not m:
		raise SystemExit("no VERSION in logic.py")
	return m.group(1)


def bundled_script():
	"""channel-lists-update.sh as one file, as the release attaches it."""
	return subprocess.run(["sh", BUNDLE], check=True, stdout=subprocess.PIPE).stdout


def read(path):
	with open(path, "rb") as f:
		return f.read()


def data_files(version):
	files = [("", None, 0o755)]
	parts = TARGET.split("/")
	for i in range(1, len(parts) + 1):
		files.append(("/".join(parts[:i]), None, 0o755))
	for name in sorted(os.listdir(PLUGIN)):
		if name.endswith((".py", ".pem")):
			files.append(("%s/%s" % (TARGET, name), read(os.path.join(PLUGIN, name)), 0o644))
	files.append(("%s/plugin.png" % TARGET, read(ICON), 0o644))
	files.append(("%s/channel-lists-update.sh" % TARGET, bundled_script(), 0o755))
	files.append(("%s/package_version" % TARGET, (version + "\n").encode(), 0o644))
	files.append(("%s/LICENSE" % TARGET, read(os.path.join(ROOT, "LICENSE")), 0o644))
	files.append(("%s/locale" % TARGET, None, 0o755))
	for lang in i18n_extract.languages():
		base = "%s/locale/%s/LC_MESSAGES" % (TARGET, lang)
		files += [("%s/locale/%s" % (TARGET, lang), None, 0o755), (base, None, 0o755),
			("%s/%s.mo" % (base, i18n_extract.DOMAIN), i18n_extract.compiled(lang), 0o644)]
	return files


def build(outdir, version=None):
	version = version or plugin_version()
	control = full.tar_gz([("", None, 0o755), ("control", CONTROL.format(package=PACKAGE, version=version).encode(), 0o644),
		("postinst", POSTINST.encode(), 0o755),
		("prerm", PRERM.format(target=TARGET).encode(), 0o755),
		("postrm", POSTRM.format(target=TARGET).encode(), 0o755)])
	os.makedirs(outdir, exist_ok=True)  # NOSONAR - output folder named on the command line by who builds the package
	path = os.path.join(outdir, "%s_%s_all.ipk" % (PACKAGE, version))
	with open(path, "wb") as f:  # NOSONAR - output folder named on the command line, file name of the package and its version
		f.write(full.ar([("debian-binary", b"2.0\n"), ("control.tar.gz", control), ("data.tar.gz", full.tar_gz(data_files(version)))]))
	return path


def main():
	p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
	p.add_argument("outdir", nargs="?", default=".")
	p.add_argument("--version", type=full.package_version, help="1.1, or 1.1~beta1 for a test package (default: VERSION of logic.py)")
	a = p.parse_args()
	print(build(a.outdir, a.version))


if __name__ == "__main__":
	main()
