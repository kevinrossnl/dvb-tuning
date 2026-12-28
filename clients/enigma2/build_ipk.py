#!/usr/bin/env python3
"""Builds the plugin package without OpenEmbedded: an .ipk is an ar archive of debian-binary, control.tar.gz and
data.tar.gz. Standard library only.

	python3 clients/enigma2/build_ipk.py [OUTDIR] [--version X.Y] [--feed-repo OWNER/REPO] [--language-packs]
-> OUTDIR/enigma2-plugin-extensions-channellistsupdate_<version>_all.ipk
   and with --language-packs OUTDIR/channellistsupdate-locale-<language>_<version>_all.ipk

The package has the full translation of FULL_LANGUAGES and the small core translation of every language
(docs/plugin/languages.md); every other full translation is a language pack.

The version comes from VERSION in channel_lists_update.py. The package also installs an opkg feed for its own updates
(/etc/opkg/channellistsupdate-feed.conf, a conffile: a user can change or remove it; removing the package removes it), so new
versions arrive with opkg update/upgrade and the software update of the image.
"""
import argparse
import gzip
import io
import os
import re
import tarfile

HERE = os.path.dirname(os.path.abspath(__file__))
COMMON = os.path.join(HERE, os.pardir, "common")  # channel_lists_update.py and the settings example
PACKAGE = "enigma2-plugin-extensions-channellistsupdate"
# Not "enigma2-plugin-...": the plugin browsers of the images list every package with that start, so 43 lines more.
# The plugin itself offers and installs the pack.
PACK_PREFIX = "channellistsupdate-locale-"
TARGET = "usr/lib/enigma2/python/Plugins/Extensions/ChannelListsUpdate"
FULL_LANGUAGES = ("de", "nl")  # in the package of the plugin; every other language has a language pack
MTIME = 1765411200  # fixed, so the same sources give the same package
FEED_REPO = "kevinrossnl/dvb-tuning"  # owner/repo whose GitHub releases are the opkg feed
FEED_CONF = "etc/opkg/channellistsupdate-feed.conf"
FEED_NAME = "channellistsupdate-feed"
FEED_LINE = "src/gz " + FEED_NAME + " https://github.com/{repo}/releases/latest/download\n"


def plugin_version():
	"""VERSION of channel_lists_update.py: the one place the version is set."""
	with open(os.path.join(COMMON, "channel_lists_update.py"), encoding="utf-8") as f:
		# only plain numbers (1.0, 1.0.2): the plugin and the pull request check compare versions as numbers
		m = re.search(r'^VERSION = "([0-9]{1,4}(?:\.[0-9]{1,4}){1,3})"$', f.read(), re.M)
	if not m:
		raise SystemExit("no VERSION in channel_lists_update.py")
	return m.group(1)


def package_version(text):
	"""--version: 1.1 or 1.1.2, or 1.1~beta1 for a test package. opkg sorts "~" before the version itself, so 1.1 comes
	after it as an update; it takes 1.1-beta1 and 1.1b1 for newer than 1.1."""
	if not re.fullmatch(r"[0-9]{1,4}(?:\.[0-9]{1,4}){1,3}(?:~(?:beta|rc)[0-9]{1,3})?", text):
		raise argparse.ArgumentTypeError(f"{text!r}: use 1.1 or 1.1.2, or 1.1~beta1 for a test package")
	return text

# Depends: OE splits the Python standard library into packages (python3-manifest.json of openembedded-core); every part
# the plugin and the tool import is named, so opkg installs what a bare image lacks, plus the CA certificates for https.
CONTROL = """Package: {package}
Version: {version}
Description: Channel Lists Update: keeps satellites.xml, cables.xml and terrestrial.xml up to date from the dvb-tuning project, and can contribute the transponders this receiver finds
Section: extra
Priority: optional
Maintainer: dvb-tuning
License: GPL-2.0-or-later
Architecture: all
Depends: enigma2, python3-core, python3-twisted-core, python3-json, python3-xml, python3-netclient, python3-html, python3-io, python3-crypt, python3-datetime, python3-threading, python3-fcntl, ca-certificates
Source: dvb-tuning
"""

# A language pack: only the .mo file, no scripts. No Depends on the plugin on purpose: opkg refuses to remove a package that
# another one depends on, and the plugin browser, where people remove the plugin, does not show the pack. Removing the
# plugin takes the file of the pack along (POSTRM). Installing a pack never changes the plugin; a text the pack does not
# have (yet) is simply shown in English. opkg upgrades both from the same feed.
PACK_CONTROL = """Package: {package}
Version: {version}
Description: Channel Lists Update: full translation, language {lang}
Section: extra
Priority: optional
Maintainer: dvb-tuning
License: GPL-2.0-or-later
Architecture: all
Source: dvb-tuning
"""

# A removal can stop halfway: once, on a test box, postrm crashed (signal 11, cause unknown) while opkg went on and had the
# package as removed. The compiled files and the feed stayed behind, and enigma2 can load a plugin from compiled files alone.
# A first installation ("install"; an upgrade says "upgrade") clears that away before the new files come. By exact name,
# and only the folder and the feed of this package: the settings, the token and the lists in /etc/enigma2 are not looked
# at. A folder with only locale/ is of a language pack that was installed first. A feed file with anything else in it, also a
# comment, stays as it is: opkg would keep a changed one as the file of the user and put ours next to it as -opkg, and the
# plugin would get no more updates without anyone noticing. Whether the new feed file takes the place of one that was removed
# here is up to opkg: 0.4.4 does that, 0.8.0 and 0.10.0 put a changed one back themselves, with ours next to it as
# .conf-opkg. So the message does not say that the old one is gone.
PREINST = """#!/bin/sh
[ "$1" = install ] || exit 0
DIR="${{PKG_ROOT}}/{target}"
FEED="${{PKG_ROOT}}/{feed}"
if [ -L "$DIR" ] || {{ [ -d "$DIR" ] && [ "$(ls -A "$DIR")" != locale ]; }}; then
	rm -rf "$DIR"
	echo "Channel Lists Update: cleared the plugin folder that an earlier removal left."
fi
if [ -f "$FEED" ] && grep -q '^src/gz {feed_name} ' "$FEED" && ! grep -v '^src/gz {feed_name} [^[:space:]]*[[:space:]]*$' "$FEED" | grep -q '[^[:space:]]'; then
	rm -f "$FEED"
	echo "Channel Lists Update: found the feed file of an earlier removal; opkg may keep it and put the new one next to it (.conf-opkg)."
fi
exit 0
"""

POSTINST = """#!/bin/sh
# The settings contain an access token.
[ -f "${PKG_ROOT}/etc/enigma2/channellistsupdate.conf" ] && chmod 600 "${PKG_ROOT}/etc/enigma2/channellistsupdate.conf"
echo "Channel Lists Update installed: restart the GUI (init 4; init 3) to load it."
exit 0
"""

# The token file (the default, or the user's own token_file) and a token in the settings; the other settings stay. In prerm,
# in every notation the settings file can have ("Token: x"), before opkg removes anything, and again in postrm for when prerm did not run to its end: a postrm that
# crashes would leave the token on the box. The message comes from the one that removed it.
FORGET_TOKEN = """ETC="${{PKG_ROOT}}/etc/enigma2"
		CONF="$ETC/channellistsupdate.conf"
		TOKEN_FILE=/etc/enigma2/channellistsupdate.token
		GONE=""
		# .broken: a settings file that could not be read and was kept.
		for CONF in "$CONF.broken" "$CONF"; do
			[ -f "$CONF" ] || continue
			SET=$(sed -n 's/^[[:space:]]*[Tt][Oo][Kk][Ee][Nn]_[Ff][Ii][Ll][Ee][[:space:]]*[=:][[:space:]]*//p' "$CONF" | tail -n 1 | tr -d '\\r')
			case "$SET" in /*.token) TOKEN_FILE="$SET" ;; esac
			grep -q '^[[:space:]]*[Tt][Oo][Kk][Ee][Nn][[:space:]]*[=:][[:space:]]*[^[:space:]]' "$CONF" && GONE=1
			sed -i 's/^\\([[:space:]]*[Tt][Oo][Kk][Ee][Nn][[:space:]]*[=:]\\).*/\\1/' "$CONF"
		done
		[ -f "${{PKG_ROOT}}$TOKEN_FILE" ] && rm -f "${{PKG_ROOT}}$TOKEN_FILE" && GONE=1
		[ -z "$GONE" ] || echo "Channel Lists Update: the GitHub token was removed from the receiver; revoke it on github.com > Settings (Applications or Personal access tokens)."
"""

# A full scan interrupted by a crash or a power cut is normally restored at the next start of the plugin; when the
# plugin is removed before that, prerm (the plugin files are still there) puts the channel list back.
PRERM = """#!/bin/sh
case "$1" in
	upgrade) ;;
	*)
		if [ -f "${{PKG_ROOT}}/etc/enigma2/channellistsupdate/restore/restore-pending" ]; then
			python3 "${{PKG_ROOT}}/{target}/scanlogic.py" restore --etc "${{PKG_ROOT}}/etc/enigma2" \\
				--restore-dir "${{PKG_ROOT}}/etc/enigma2/channellistsupdate/restore" || echo "Channel Lists Update: restore the channel list by hand (see the README)"
		fi
		# The names of the regions and providers in the tuners go back with the list they belong to (regionchoice.py).
		python3 "${{PKG_ROOT}}/{target}/regionchoice.py" uninstall "${{PKG_ROOT}}/etc/enigma2" "${{PKG_ROOT}}/etc/tuxbox" || true
		;;
esac
case "$1" in
	remove)
		""" + FORGET_TOKEN + """		;;
esac
exit 0
"""

# Removing the package (not an upgrade) also forgets the GitHub token (the token file and a token in the
# settings; the other settings stay). satellites.xml, cables.xml and terrestrial.xml in /etc/enigma2 stay as they are,
# also when they are still the plugin's version (the FAQ says how to put the image's file back), except a cables.xml or
# terrestrial.xml for which the plugin converted the region or provider of a tuner: prerm puts both back.
POSTRM = """#!/bin/sh
# Removing the package removes its feed and its whole folder, including the .pyc files enigma2 compiled (not on an
# upgrade, which keeps both).
case "$1" in
	upgrade) ;;
	*)
		rm -f "${{PKG_ROOT}}/{feed}"
		rm -rf "${{PKG_ROOT}}/{target}"
		""" + FORGET_TOKEN + """		;;
esac
exit 0
"""

WRAPPER = """#!/bin/sh
exec python3 /{target}/channel_lists_update.py "$@"
"""


def tar_gz(files):
	"""files: [(name, bytes, mode)] (directories: data None) -> bytes of a tar.gz with root-owned entries."""
	raw = io.BytesIO()
	with gzip.GzipFile(fileobj=raw, mode="wb", mtime=MTIME) as gz:
		with tarfile.open(fileobj=gz, mode="w", format=tarfile.GNU_FORMAT) as tar:
			for name, data, mode in files:
				info = tarfile.TarInfo("./" + name if name else ".")
				info.mtime, info.uid, info.gid, info.uname, info.gname, info.mode = MTIME, 0, 0, "root", "root", mode
				if data is None:
					info.type = tarfile.DIRTYPE
					tar.addfile(info)
				else:
					info.size = len(data)
					tar.addfile(info, io.BytesIO(data))
	return raw.getvalue()


def ar(members):
	out = [b"!<arch>\n"]
	for name, data in members:
		header = b"%-16s%-12d%-6d%-6d%-8s%-10d`\n" % (name.encode() + b"/", MTIME, 0, 0, b"100644", len(data))
		out += [header, data, b"\n" if len(data) % 2 else b""]
	return b"".join(out)


def read(path):
	with open(path, "rb") as f:
		return f.read()


def _po_tools():
	import sys
	sys.path.insert(0, HERE)
	import po_tools
	return po_tools


def _po(lang):
	po_tools = _po_tools()
	with open(po_tools.po_path(lang), encoding="utf-8") as f:
		return po_tools.parse_po(f.read())


def _mo_files(lang, domain, entries):
	"""locale/<lang>/LC_MESSAGES/<domain>.mo with its folders (the .mo files are built here, not kept in git)."""
	base = f"{TARGET}/locale/{lang}/LC_MESSAGES"
	return [(f"{TARGET}/locale", None, 0o755), (f"{TARGET}/locale/{lang}", None, 0o755), (base, None, 0o755),
		(f"{base}/{domain}.mo", _po_tools().compile_mo(entries), 0o644)]


def locale_files():
	"""The translations in the package of the plugin: the core translation of every language, the full one of
	FULL_LANGUAGES."""
	po_tools = _po_tools()
	out = []
	for lang in po_tools.languages():
		entries = _po(lang)
		out += _mo_files(lang, po_tools.CORE_DOMAIN, po_tools.core_entries(entries))
		if lang in FULL_LANGUAGES:
			out += _mo_files(lang, po_tools.DOMAIN, entries)
	return out


def pack_languages():
	"""The languages with a language pack of their own."""
	return [lang for lang in _po_tools().languages() if lang not in FULL_LANGUAGES]


def pack_name(lang):
	"""The language code as OpenEmbedded writes it in package names: "pt_BR" -> "channellistsupdate-locale-pt-br"
	(languagepack.package on the box)."""
	return PACK_PREFIX + lang.lower().replace("_", "-")


def folders(path):
	"""The entries for the root and every folder of path."""
	parts = path.split("/")
	return [("", None, 0o755)] + [("/".join(parts[:i]), None, 0o755) for i in range(1, len(parts) + 1)]


def unique(files):
	seen = set()
	return [f for f in files if not (f[0] in seen or seen.add(f[0]))]


def write_ipk(outdir, package, version, control, files):
	os.makedirs(outdir, exist_ok=True)  # NOSONAR - output folder named on the command line by who builds the package
	path = os.path.join(outdir, f"{package}_{version}_all.ipk")
	with open(path, "wb") as f:  # NOSONAR - output folder named on the command line, file name of the package and its version
		f.write(ar([("debian-binary", b"2.0\n"), ("control.tar.gz", tar_gz([("", None, 0o755)] + control)),
			("data.tar.gz", tar_gz(unique(files)))]))
	return path


def build_language_packs(outdir, version=None):
	"""One package per language outside FULL_LANGUAGES: only its full translation. -> the paths."""
	version = version or plugin_version()
	out = []
	for lang in pack_languages():
		control = PACK_CONTROL.format(package=pack_name(lang), version=version, lang=lang)
		out.append(write_ipk(outdir, pack_name(lang), version, [("control", control.encode(), 0o644)],
			folders(TARGET) + _mo_files(lang, _po_tools().DOMAIN, _po(lang))))
	return out


def build(outdir, version=None, feed_repo=FEED_REPO):
	version = version or plugin_version()
	if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", feed_repo):
		raise SystemExit(f"feed repository must be owner/repo, not {feed_repo!r}")
	plugin = os.path.join(HERE, "plugin", "ChannelListsUpdate")
	files = folders(TARGET)
	for name in sorted(os.listdir(plugin)):
		if name.endswith((".py", ".png")):
			files.append((f"{TARGET}/{name}", read(os.path.join(plugin, name)), 0o644))
	files += locale_files()
	files.append((f"{TARGET}/channel_lists_update.py", read(os.path.join(COMMON, "channel_lists_update.py")), 0o644))
	files.append((f"{TARGET}/package_version", (version + "\n").encode(), 0o644))  # shown by the plugin and self-test
	# The licence of the plugin travels with it; qrcodegen.py carries its own MIT text.
	files.append((f"{TARGET}/LICENSE", read(os.path.join(HERE, os.pardir, os.pardir, "LICENSE")), 0o644))
	files.append((f"{TARGET}/channellistsupdate.conf.example", read(os.path.join(COMMON, "channellistsupdate.conf.example")), 0o644))
	files += [("usr", None, 0o755), ("usr/bin", None, 0o755), ("usr/bin/channel-lists-update", WRAPPER.format(target=TARGET).encode(), 0o755)]
	files += [("etc", None, 0o755), ("etc/opkg", None, 0o755), (FEED_CONF, FEED_LINE.format(repo=feed_repo).encode(), 0o644)]
	control = [("control", CONTROL.format(package=PACKAGE, version=version).encode(), 0o644),
		("preinst", PREINST.format(target=TARGET, feed=FEED_CONF, feed_name=FEED_NAME).encode(), 0o755),
		("postinst", POSTINST.encode(), 0o755),
		("prerm", PRERM.format(target=TARGET).encode(), 0o755),
		("postrm", POSTRM.format(feed=FEED_CONF, target=TARGET).encode(), 0o755),
		("conffiles", ("/" + FEED_CONF + "\n").encode(), 0o644)]
	return write_ipk(outdir, PACKAGE, version, control, files)


def main():
	p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
	p.add_argument("outdir", nargs="?", default=".")
	p.add_argument("--version", type=package_version, help="1.1, or 1.1~beta1 for a test package (default: VERSION of channel_lists_update.py)")
	p.add_argument("--feed-repo", default=FEED_REPO, help=f"owner/repo of the opkg feed (default {FEED_REPO})")
	p.add_argument("--language-packs", action="store_true", help="also build the package of every language pack")
	p.add_argument("--print-version", action="store_true", help="only print the version")
	a = p.parse_args()
	if a.print_version:
		print(plugin_version())
		return
	print(build(a.outdir, a.version, a.feed_repo))
	if a.language_packs:
		print("\n".join(build_language_packs(a.outdir, a.version)))


if __name__ == "__main__":
	main()
