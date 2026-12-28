"""clients/shell/channel-lists-update.sh: the shell script that updates satellites.xml, cables.xml and terrestrial.xml
(images without the plugin)."""
import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "clients" / "shell" / "channel-lists-update.sh"
LIB = ROOT / "clients" / "shell" / "lists-common.sh"
BUNDLE = ROOT / "clients" / "shell" / "bundle.sh"
GOOD = (ROOT / "tests" / "data" / "oe-alliance-satellites.xml").read_text()
SHELLS = [s for s in ("sh", "dash", "busybox") if shutil.which(s)]


def shell_cmd(shell):
	return ["busybox", "sh"] if shell == "busybox" else [shell]


@pytest.fixture(params=SHELLS)
def box(request, tmp_path):
	"""A fake receiver file system under tmp_path/root, the image's satellites.xml in /etc/tuxbox."""
	root = tmp_path / "root"
	(root / "etc" / "tuxbox").mkdir(parents=True)
	(root / "etc" / "enigma2").mkdir(parents=True)
	(root / "etc" / "tuxbox" / "satellites.xml").write_text(GOOD)
	(tmp_path / "tmpfs").mkdir()
	box = {"root": root, "shell": request.param, "tmp": tmp_path, "log": tmp_path / "update.log"}
	return box


def base_env(box, **extra):
	return dict(os.environ, SATUPD_ROOT=str(box["root"]), SATUPD_LOG=str(box["log"]),
		SATUPD_TMP=str(box["tmp"] / "tmpfs"), SATUPD_CRONTAB=str(box.get("crontab", "crontab")), **extra)


def source_dir(box, text):
	"""A folder for -s with this satellites.xml (no SHA256SUMS: a folder of its own may come without)."""
	n = len(list(box["tmp"].glob("src*")))
	folder = box["tmp"] / f"src{n}"
	folder.mkdir()
	(folder / "satellites.xml").write_text(text)
	return folder


def run(box, *args, source=None, script=SCRIPT):
	"""Run the script; source: the text of satellites.xml in a folder given with -s (the box has no nim_sockets: the
	tuners are unknown, so the default auto handles satellites.xml only)."""
	cmd = shell_cmd(box["shell"]) + [str(script)] + list(args)
	if source is not None:
		cmd += ["-s", str(source_dir(box, source))]
	return subprocess.run(cmd, capture_output=True, text=True, env=base_env(box))


def oea(box):
	(box["root"] / "usr" / "lib").mkdir(parents=True, exist_ok=True)
	(box["root"] / "usr" / "lib" / "enigma.info").write_text("distro=openatv\n")


def newer(text=GOOD):
	"""A valid satellites.xml that differs a little: one extra transponder."""
	return text.replace("<transponder ", '<transponder frequency="10714000" symbol_rate="22000000" polarization="0" fec_inner="0" />\n\t\t<transponder ', 1)


def test_syntax_in_every_shell():
	for shell in SHELLS:
		assert subprocess.run(shell_cmd(shell) + ["-n", str(SCRIPT)]).returncode == 0, shell


def test_oe_a_image_gets_its_own_file_and_keeps_the_image_file(box):
	oea(box)
	r = run(box, source=newer())
	assert r.returncode == 0, r.stdout + r.stderr
	own = box["root"] / "etc" / "enigma2" / "satellites.xml"
	assert own.read_text() == newer()
	assert (box["root"] / "etc" / "tuxbox" / "satellites.xml").read_text() == GOOD
	assert "restart the GUI" in r.stdout
	assert "installed" in box["log"].read_text()
	# restore: the own file goes, the image's file is used again
	r = run(box, "restore")
	assert r.returncode == 0 and not own.exists()
	assert (box["root"] / "etc" / "tuxbox" / "satellites.xml").read_text() == GOOD


@pytest.mark.parametrize("marker", ["vti", "dreamos", "none"])
def test_other_images_write_tuxbox_and_keep_the_original(box, marker):
	if marker == "vti":
		(box["root"] / "etc" / "vtiversion.info").write_text("VTi 15\n")
	elif marker == "dreamos":
		(box["root"] / "var" / "lib" / "dpkg").mkdir(parents=True)
		(box["root"] / "var" / "lib" / "dpkg" / "status").write_text("Package: enigma2\n")
	system = box["root"] / "etc" / "tuxbox" / "satellites.xml"
	r = run(box, source=newer())
	assert r.returncode == 0, r.stdout + r.stderr
	assert system.read_text() == newer()
	assert (box["root"] / "etc" / "tuxbox" / "satellites.xml.orig").read_text() == GOOD
	assert not (box["root"] / "etc" / "enigma2" / "satellites.xml").exists()
	# a second update keeps the first original, the backup is the previous version
	r = run(box, source=newer(newer()))
	assert r.returncode == 0
	assert (box["root"] / "etc" / "tuxbox" / "satellites.xml.orig").read_text() == GOOD
	assert (box["root"] / "etc" / "tuxbox" / "satellites.xml.channel-lists-update.bak").read_text() == newer()
	r = run(box, "restore")
	assert r.returncode == 0 and system.read_text() == GOOD
	assert not (box["root"] / "etc" / "tuxbox" / "satellites.xml.orig").exists()


@pytest.mark.parametrize("bad,reason", [
	("<?xml version='1.0'?>\n<satellites>\n<sat name='x' position='1'>\n</sat>\n</satellites>\n", "at least 50"),
	("not xml at all\n", "not an XML file"),
	(GOOD.replace("</satellites>", ""), "incomplete"),
	(GOOD.replace("<satellites>", '<!DOCTYPE x [<!ENTITY a "b">]>\n<satellites>', 1), "DOCTYPE"),
	(GOOD.replace('symbol_rate="2127000" ', "", 1), "without a symbol rate"),
	(GOOD.replace('polarization="3" ', "", 1), "without a polarization"),
	(GOOD.replace('frequency="4152000" ', 'frequency="x" ', 1), "without a frequency"),
], ids=["few-satellites", "not-xml", "incomplete", "doctype", "no-symbol-rate", "no-polarization", "bad-frequency"])
# Short ids: the whole file in an id ends up in PYTEST_CURRENT_TEST, too large for the environment of a subprocess (E2BIG).
def test_bad_downloads_are_refused_and_nothing_changes(box, bad, reason):
	oea(box)
	r = run(box, source=bad)
	assert r.returncode == 1 and reason in r.stdout, r.stdout
	assert not (box["root"] / "etc" / "enigma2" / "satellites.xml").exists()
	assert not [p for p in (box["root"] / "etc" / "enigma2").iterdir()]  # no temporary file left


@pytest.mark.parametrize("bad,reason", [
	(GOOD.replace('position="-1771"', 'position="-17710"', 1), "valid name or position"),
	(GOOD.replace('position="-1771"', 'position="W177"', 1), "valid name or position"),
	(GOOD.replace('frequency="4152000" ', 'frequency="4152" ', 1), "outside the C, Ku and Ka bands"),
	(GOOD.replace("</sat>", "", 1), "missing </sat>"),
	(GOOD.replace('symbol_rate="2127000" ', 'symbol_rate="2127" ', 1), "symbol rate 2127"),
	(GOOD.replace('polarization="3" ', 'polarization="7" ', 1), "polarization 7"),
], ids=["position-shifted", "position-text", "frequency-mhz", "no-end-of-sat", "symbol-rate-ksps", "polarization"])
def test_values_and_structure_of_satellites_are_checked_as_the_plugin_does(box, bad, reason):
	"""The shell script checks what the plugin checks with a parser, in awk: a position within -1802..1802, the
	frequency in kHz in the C, Ku or Ka band, symbol rate and polarization in range, and every <sat> closed."""
	oea(box)
	r = run(box, source=bad)
	assert r.returncode == 1 and reason in r.stdout, r.stdout
	assert not (box["root"] / "etc" / "enigma2" / "satellites.xml").exists()


@pytest.mark.parametrize("name", ["oe-alliance-satellites.xml", "openpli-satellites.xml"])
def test_real_satellite_lists_pass_the_value_checks(box, name):
	oea(box)
	r = run(box, "-f", source=(ROOT / "tests" / "data" / name).read_text())
	assert r.returncode == 0, r.stdout + r.stderr


@pytest.mark.parametrize("decl", ['encoding="ISO-8859-1"', "encoding='UTF-16'"])
def test_only_utf8_downloads_are_accepted(box, decl):
	"""Grep sees a DOCTYPE only in an ASCII-compatible file; a declared encoding other than UTF-8 is refused."""
	oea(box)
	r = run(box, source=GOOD.replace('encoding="UTF-8"', decl, 1))
	assert r.returncode == 1 and "UTF-8" in r.stdout, r.stdout
	assert not (box["root"] / "etc" / "enigma2" / "satellites.xml").exists()


def test_a_utf16_download_is_refused(box):
	oea(box)
	folder = box["tmp"] / "utf16"
	folder.mkdir()
	path = folder / "satellites.xml"
	path.write_bytes(b"\xff\xfe" + GOOD.replace('encoding="UTF-8"', 'encoding="UTF-16"', 1).replace(
		"<satellites>", '<!DOCTYPE s [<!ENTITY e "x">]><satellites>', 1).encode("utf-16-le"))
	r = subprocess.run(shell_cmd(box["shell"]) + [str(SCRIPT), "-s", str(folder)], capture_output=True, text=True,
		env=base_env(box))
	assert r.returncode == 1, r.stdout
	assert not (box["root"] / "etc" / "enigma2" / "satellites.xml").exists()


def test_too_large_is_refused(box):
	oea(box)
	r = run(box, source=GOOD + "<!--" + "x" * 2100000 + "-->\n")
	assert r.returncode == 1 and "more than" in r.stdout


def fewer_transponders(text=GOOD):
	"""text without the first half of its transponders."""
	lines = text.splitlines(keepends=True)
	tps = [i for i, l in enumerate(lines) if "<transponder" in l]
	return "".join(l for i, l in enumerate(lines) if i not in set(tps[: len(tps) // 2]))


def test_large_deviation_is_refused_unless_forced(box):
	"""Against a list that the script installed: the deviation rules apply."""
	oea(box)
	lines = GOOD.splitlines(keepends=True)
	tps = [i for i, l in enumerate(lines) if "<transponder" in l]
	fewer = fewer_transponders()
	assert run(box, source=GOOD).returncode == 0  # the script's own list now
	r = run(box, source=fewer)
	assert r.returncode == 1 and "more than 25% fewer" in r.stdout
	r = run(box, "-f", source=fewer)
	assert r.returncode == 0 and (box["root"] / "etc" / "enigma2" / "satellites.xml").read_text() == fewer
	end = GOOD.rindex("</sat>")  # the copies go into the last <sat>: a transponder outside a <sat> is refused itself
	double = GOOD[:end] + "".join(lines[t] for t in tps) * 2 + GOOD[end:]
	r = run(box, source=double)
	assert r.returncode == 1 and "more than twice" in r.stdout


def test_identical_and_dry_run_change_nothing(box):
	oea(box)
	r = run(box, "-n", source=newer())
	assert r.returncode == 0 and "would install" in r.stdout
	assert not (box["root"] / "etc" / "enigma2" / "satellites.xml").exists()
	run(box, source=newer())
	own = box["root"] / "etc" / "enigma2" / "satellites.xml"
	before = own.stat().st_mtime_ns
	r = run(box, source=newer())
	assert r.returncode == 0 and "unchanged" in r.stdout and own.stat().st_mtime_ns == before


def half_cp(box, tmp_path):
	"""A cp that, like one on a full flash, writes half of the file and returns 1 for a copy into /etc/tuxbox other than
	the new satellites.xml (the backups); any other copy is the real cp."""
	if box["shell"] == "busybox":
		pytest.skip("busybox sh runs its own cp applet, not the fake one in PATH")
	bin_dir = tmp_path / "bin"
	bin_dir.mkdir(exist_ok=True)
	real = shutil.which("cp")
	(bin_dir / "cp").write_text(
		'#!/bin/sh\nfor last in "$@"; do :; done\nfor src in "$@"; do case $src in -*) ;; *) break ;; esac; done\n'
		'case $last in */etc/tuxbox/.satellites.xml.[0-9]*) ;; */etc/tuxbox/*)\n'
		'  n=$(wc -c < "$src"); head -c $((n / 2)) "$src" > "$last"; exit 1 ;; esac\n'
		'exec %s "$@"\n' % real)
	(bin_dir / "cp").chmod(0o755)
	return base_env(box, PATH=f"{bin_dir}:{os.environ.get('PATH', '/usr/bin:/bin')}")


def test_a_failed_copy_leaves_no_half_backup_and_restore_gives_the_original(box, tmp_path):
	"""A cp on a full flash wrote half a .orig, the next run kept it and -r put it back. The backups are written
	through a temporary file that is removed when the copy fails; the image's file stays as it was."""
	tuxbox = box["root"] / "etc" / "tuxbox"
	system = tuxbox / "satellites.xml"
	source = source_dir(box, newer())
	r = subprocess.run(shell_cmd(box["shell"]) + [str(SCRIPT), "-s", str(source)], capture_output=True, text=True,
		env=half_cp(box, tmp_path))
	assert r.returncode == 1 and "could not keep the original" in r.stdout, r.stdout
	assert sorted(p.name for p in tuxbox.iterdir()) == ["satellites.xml"]  # no .orig, .bak or temporary file
	assert system.read_text() == GOOD
	# a later update with room on the flash keeps the original, and -r restores it byte for byte
	r = run(box, source=newer())
	assert r.returncode == 0, r.stdout + r.stderr
	assert (tuxbox / "satellites.xml.orig").read_bytes() == GOOD.encode()
	r = run(box, "restore")
	assert r.returncode == 0 and system.read_bytes() == GOOD.encode()
	assert sorted(p.name for p in tuxbox.iterdir()) == ["satellites.xml"]


def test_a_failed_copy_of_the_backup_leaves_no_half_backup(box, tmp_path):
	tuxbox = box["root"] / "etc" / "tuxbox"
	assert run(box, source=newer()).returncode == 0
	(tuxbox / "satellites.xml.channel-lists-update.bak").unlink()
	source = source_dir(box, newer(newer()))
	r = subprocess.run(shell_cmd(box["shell"]) + [str(SCRIPT), "-s", str(source)], capture_output=True, text=True,
		env=half_cp(box, tmp_path))
	assert r.returncode == 1 and "could not make the backup" in r.stdout, r.stdout
	assert sorted(p.name for p in tuxbox.iterdir()) == ["satellites.xml", "satellites.xml.channel-lists-update.sha1", "satellites.xml.orig"]
	assert (tuxbox / "satellites.xml").read_text() == newer() and (tuxbox / "satellites.xml.orig").read_text() == GOOD


def test_restore_refuses_an_incomplete_original(box):
	"""A .orig without </satellites> (left by an older version of the script on a full flash) is not put back."""
	tuxbox = box["root"] / "etc" / "tuxbox"
	assert run(box, source=newer()).returncode == 0
	half = GOOD[:len(GOOD) // 2]
	(tuxbox / "satellites.xml.orig").write_text(half)
	r = run(box, "restore")
	assert r.returncode == 1 and "incomplete" in r.stdout, r.stdout
	assert (tuxbox / "satellites.xml").read_text() == newer() and (tuxbox / "satellites.xml.orig").read_text() == half


def test_restore_when_nothing_was_written(box):
	oea(box)
	r = run(box, "restore")
	assert r.returncode == 0 and "nothing to restore for satellites.xml" in r.stdout and "restart" not in r.stdout


def test_folder_option_and_settings_file(box):
	"""-d DIR: the folder of all lists; DIR= in the settings file does the same, an option wins."""
	target = box["tmp"] / "elsewhere"
	target.mkdir()
	r = run(box, "-d", str(target), source=newer())
	assert r.returncode == 0 and (target / "satellites.xml").read_text() == newer()
	other = box["tmp"] / "other"
	other.mkdir()
	(box["root"] / "etc" / "channel-lists-update.conf").write_text(f"URL=file:///nowhere\nDIR={other}\r\n")
	r = run(box, source=newer())
	assert r.returncode == 0 and (other / "satellites.xml").read_text() == newer()
	r = run(box, "-d", str(target), source=newer(newer()))
	assert r.returncode == 0 and (target / "satellites.xml").read_text() == newer(newer())
	r = run(box, "-d", str(box["tmp"] / "missing"), source=newer())
	assert r.returncode == 1 and "does not exist" in r.stdout


def test_quiet_writes_only_the_log(box):
	oea(box)
	r = run(box, "-q", source=newer())
	assert r.returncode == 0 and r.stdout == "" and "installed" in box["log"].read_text()


def test_cron_install_and_remove(box):
	store = box["tmp"] / "crontab.txt"
	store.write_text("0 3 * * * /usr/bin/something\n")
	fake = box["tmp"] / "fakecrontab"
	fake.write_text(f'#!/bin/sh\nif [ "$1" = -l ]; then cat "{store}"; else cat > "{store}"; fi\n')
	fake.chmod(0o755)
	box["crontab"] = fake
	r = run(box, "cron")
	assert r.returncode == 0, r.stdout + r.stderr
	text = store.read_text()
	assert "/usr/bin/something" in text and "channel-lists-update.sh -q" in text
	import re
	job = next(line for line in text.splitlines() if "channel-lists-update.sh" in line)
	m = re.match(r"^(\d+) (\d+) \* \* (\d)$", job.split(" /", 1)[0])
	assert m and 0 <= int(m.group(1)) < 60 and 1 <= int(m.group(2)) <= 5 and 0 <= int(m.group(3)) <= 6, job  # spread: 01:00-06:00, any day
	assert job.endswith(" -q # channel-lists-update.sh"), job  # the marker by which the job is found again
	run(box, "cron")
	assert len([line for line in store.read_text().splitlines() if "channel-lists-update" in line]) == 1  # installing twice keeps one job
	r = run(box, "uncron")
	assert r.returncode == 0 and "channel-lists-update" not in store.read_text() and "/usr/bin/something" in store.read_text()


@pytest.mark.parametrize("args,text", [
	(["-z"], ""),
	(["-r"], ""),  # the options -r, -t and -x of earlier versions are gone (restore, cron, uncron, -d, -l); -c and -C
	# are the countries of the lists now
	(["-x"], ""),
	(["-t", "/tmp/x.xml"], ""),
	(["frobnicate"], "unknown command 'frobnicate'"),
	(["status", "restore"], "one command at a time"),
], ids=["unknown", "old-r", "old-x", "old-t", "command", "two-commands"])
def test_wrong_usage_shows_usage(box, args, text):
	r = run(box, *args)
	assert r.returncode == 2 and "Usage" in r.stdout and text in r.stdout, r.stdout


@pytest.mark.parametrize("code,text", [("22", "answered with an error"), ("22 404", "(404)"), ("22 429", "(429)"),
	("22 503", "(503)"), ("60", "https does not work")])
def test_download_errors_are_explained(box, tmp_path, code, text):
	"""A fake curl that fails like a server without the file (HTTP 404), one that is too busy, or a box without certificates."""
	oea(box)
	bin_dir = tmp_path / "bin"
	bin_dir.mkdir()
	code, _, http = code.partition(" ")
	(bin_dir / "curl").write_text(f"#!/bin/sh\nprintf '{http}'\nexit {code}\n")
	(bin_dir / "curl").chmod(0o755)
	env = base_env(box, PATH=f"{bin_dir}:{os.environ.get('PATH', '/usr/bin:/bin')}")
	r = subprocess.run(shell_cmd(box["shell"]) + [str(SCRIPT), "-n"], capture_output=True, text=True, env=env)
	assert r.returncode == 1 and text in r.stdout, r.stdout
	assert ("try again later" in r.stdout) == (http in ("429", "503")), r.stdout
	assert "not public" not in r.stdout


@pytest.mark.parametrize("downloader", ["curl", "wget"])
@pytest.mark.parametrize("status", [404, 429, 503])
def test_the_status_of_a_real_server_is_named(box, tmp_path, downloader, status):
	if not shutil.which(downloader) or (box["shell"] == "busybox" and downloader == "wget"):
		pytest.skip("no " + downloader)
	import http.server
	import threading

	class Handler(http.server.BaseHTTPRequestHandler):
		def do_GET(self):
			self.send_error(status)

		def log_message(self, *a):
			pass
	server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
	threading.Thread(target=server.serve_forever, daemon=True).start()
	try:
		env = base_env(box, SATUPD_DOWNLOADER=downloader, no_proxy="127.0.0.1", NO_PROXY="127.0.0.1")
		r = subprocess.run(shell_cmd(box["shell"]) + [str(SCRIPT), "-n", "-u", "http://127.0.0.1:%d" % server.server_port],
			capture_output=True, text=True, env=env)
	finally:
		server.shutdown()
		server.server_close()
	assert r.returncode == 1 and "(%d)" % status in r.stdout, r.stdout + r.stderr
	assert ("try again later" in r.stdout) == (status != 404), r.stdout


# --- SHA256SUMS next to the download --------------------------------------------------------------------------------

OWN_URL = "https://example.org/o/r/results/satellites.xml"


def served(box, tmp_path, files, url=OWN_URL, args=()):
	"""A fake curl that serves files from a folder by the last part of the URL (exit 22, like HTTP 404, otherwise).
	url None: the default source of the script (no -u)."""
	oea(box)
	serve = tmp_path / "serve"
	serve.mkdir()
	for name, text in files.items():
		(serve / name).write_text(text)
	bin_dir = tmp_path / "bin"
	bin_dir.mkdir()
	(bin_dir / "curl").write_text(
		'#!/bin/sh\nout=""; url=""\n'
		'while [ $# -gt 0 ]; do case $1 in -o) out=$2; shift 2 ;; --max-time|--max-filesize) shift 2 ;; -*) shift ;; *) url=$1; shift ;; esac; done\n'
		f'f="{serve}/${{url##*/}}"\n[ -f "$f" ] || exit 22\ncp "$f" "$out"\n')
	(bin_dir / "curl").chmod(0o755)
	env = base_env(box, PATH=f"{bin_dir}:{os.environ.get('PATH', '/usr/bin:/bin')}")
	args = ([] if url is None else ["-u", url]) + list(args)
	return subprocess.run(shell_cmd(box["shell"]) + [str(SCRIPT)] + args, capture_output=True, text=True, env=env)


def sha256_text(text):
	import hashlib
	return hashlib.sha256(text.encode()).hexdigest()


def test_download_matching_sha256sums_is_installed(box, tmp_path):
	sums = f"{'0' * 64}  changes.json\n{sha256_text(newer())}  satellites.xml\n"
	r = served(box, tmp_path, {"satellites.xml": newer(), "SHA256SUMS": sums})
	assert r.returncode == 0 and "matches SHA256SUMS" in r.stdout, r.stdout
	assert (box["root"] / "etc" / "enigma2" / "satellites.xml").read_text() == newer()


def test_download_that_differs_from_sha256sums_is_refused(box, tmp_path):
	r = served(box, tmp_path, {"satellites.xml": newer(), "SHA256SUMS": f"{sha256_text(GOOD)}  satellites.xml\n"})
	assert r.returncode == 1 and "does not match SHA256SUMS" in r.stdout, r.stdout
	assert not (box["root"] / "etc" / "enigma2" / "satellites.xml").exists()
	assert not [p for p in (box["root"] / "etc" / "enigma2").iterdir()]  # no temporary file left


def test_lists_that_are_published_during_the_download_are_fetched_once_more(box, tmp_path):
	"""The plugin tries twice: the list of before with the checksums of the new results."""
	files = {"satellites.xml": GOOD, "satellites.xml.next": newer(), "SHA256SUMS": f"{sha256_text(newer())}  satellites.xml\n"}
	(tmp_path / "bin").mkdir()
	oea(box)
	serve = tmp_path / "serve"
	serve.mkdir()
	for name, text in files.items():
		(serve / name).write_text(text)
	curl = tmp_path / "bin" / "curl"
	curl.write_text('#!/bin/sh\nout=""; url=""\n'
		'while [ $# -gt 0 ]; do case $1 in -o) out=$2; shift 2 ;; -w|--max-time|--max-filesize) shift 2 ;; -*) shift ;; *) url=$1; shift ;; esac; done\n'
		f'f="{serve}/${{url##*/}}"\n[ -f "$f" ] || exit 22\ncp "$f" "$out"\n[ ! -f "$f.next" ] || mv "$f.next" "$f"\n')
	curl.chmod(0o755)
	env = base_env(box, PATH=f"{curl.parent}:{os.environ.get('PATH', '/usr/bin:/bin')}")
	r = subprocess.run(shell_cmd(box["shell"]) + [str(SCRIPT), "-u", OWN_URL], capture_output=True, text=True, env=env)
	assert r.returncode == 0 and "once more" in r.stdout, r.stdout
	assert (box["root"] / "etc" / "enigma2" / "satellites.xml").read_text() == newer()


UNUSABLE_SUMS = [(None, "no SHA256SUMS next to satellites.xml"),
	(f"{'1' * 64}  changes.json\n", "SHA256SUMS has no line for satellites.xml"),
	("<html>Not Found</html>\n", "SHA256SUMS has no line for satellites.xml")]


@pytest.mark.parametrize("sums,note", UNUSABLE_SUMS, ids=["missing", "no-line", "unreadable"])
def test_a_source_of_its_own_without_a_usable_sha256sums_gets_the_content_checks(box, tmp_path, sums, note):
	files = {"satellites.xml": newer()}
	if sums:
		files["SHA256SUMS"] = sums
	r = served(box, tmp_path, files)
	assert r.returncode == 0 and note in r.stdout and "only the content was checked" in r.stdout, r.stdout
	assert (box["root"] / "etc" / "enigma2" / "satellites.xml").read_text() == newer()
	# and a broken download is still refused by the content checks
	again = tmp_path / "again"
	again.mkdir()
	r = served(box, again, {"satellites.xml": "not xml\n"})
	assert r.returncode == 1 and "not an XML file" in r.stdout


@pytest.mark.parametrize("sums,note", UNUSABLE_SUMS, ids=["missing", "no-line", "unreadable"])
def test_the_default_source_without_a_usable_sha256sums_is_refused(box, tmp_path, sums, note):
	"""As in the plugin: the default source always publishes SHA256SUMS, so without a usable one nothing is
	installed (also not with -f)."""
	files = {"satellites.xml": newer()}
	if sums:
		files["SHA256SUMS"] = sums
	r = served(box, tmp_path, files, url=None)
	assert r.returncode == 1 and note in r.stdout and "the default source always publishes it" in r.stdout, r.stdout
	assert not list((box["root"] / "etc" / "enigma2").iterdir())


def test_the_default_source_set_in_the_settings_file_is_the_default_source(box, tmp_path):
	conf = box["root"] / "etc" / "channel-lists-update.conf"
	conf.write_text("URL=https://raw.githubusercontent.com/kevinrossnl/dvb-tuning/results/formats/enigma2/satellites.xml\n")
	r = served(box, tmp_path, {"satellites.xml": newer()}, url=None)
	assert r.returncode == 1 and "no SHA256SUMS next to satellites.xml" in r.stdout, r.stdout


def test_the_default_source_with_matching_sha256sums_is_installed(box, tmp_path):
	r = served(box, tmp_path, {"satellites.xml": newer(), "SHA256SUMS": f"{sha256_text(newer())}  satellites.xml\n"},
		url=None)
	assert r.returncode == 0 and "matches SHA256SUMS" in r.stdout, r.stdout
	assert (box["root"] / "etc" / "enigma2" / "satellites.xml").read_text() == newer()


def test_the_default_source_without_a_sha256_tool_is_refused(box, tmp_path):
	"""Without sha256sum and openssl the sum can not be checked: for the default source that is an error too."""
	if box["shell"] == "busybox":
		pytest.skip("busybox sh finds its own sha256sum applet")
	bin_dir = tmp_path / "bin"
	bin_dir.mkdir()
	for tool in ("awk", "sed", "grep", "head", "tail", "wc", "date", "cat", "cmp", "cp", "mv", "rm", "chmod", "sync",
			"mktemp", "dirname", "basename", "tr", "mkdir", "rmdir", "dd", "sh", "dash"):
		where = shutil.which(tool)
		if where:
			(bin_dir / tool).symlink_to(where)
	serve = tmp_path / "serve"
	serve.mkdir()
	(serve / "satellites.xml").write_text(newer())
	(serve / "SHA256SUMS").write_text(f"{sha256_text(newer())}  satellites.xml\n")
	(bin_dir / "curl").write_text(
		'#!/bin/sh\nout=""; url=""\n'
		'while [ $# -gt 0 ]; do case $1 in -o) out=$2; shift 2 ;; --max-time|--max-filesize) shift 2 ;; -*) shift ;; *) url=$1; shift ;; esac; done\n'
		f'f="{serve}/${{url##*/}}"\n[ -f "$f" ] || exit 22\ncp "$f" "$out"\n')
	(bin_dir / "curl").chmod(0o755)
	oea(box)
	env = base_env(box, PATH=str(bin_dir))
	r = subprocess.run([str(bin_dir / box["shell"]), str(SCRIPT)], capture_output=True, text=True, env=env)
	assert r.returncode == 1 and "no sha256sum or openssl" in r.stdout, r.stdout
	assert not (box["root"] / "etc" / "enigma2" / "satellites.xml").exists()
	r = subprocess.run([str(bin_dir / box["shell"]), str(SCRIPT), "-u", OWN_URL], capture_output=True, text=True, env=env)
	assert r.returncode == 0 and "only the content was checked" in r.stdout, r.stdout


# --- the download lands on tmpfs first, BusyBox wget without certificate check, sync, a bounded log -------------------

def fake_wget(box, tmp_path, body_cmd, busybox=False, sums=None):
	"""A fake wget (GNU, or BusyBox without certificate checks) whose output is body_cmd; curl hidden. sums: a file
	served as SHA256SUMS."""
	if box["shell"] == "busybox":
		pytest.skip("busybox sh runs its own wget and sync applets, not the fake ones in PATH")
	oea(box)
	bin_dir = tmp_path / "bin"
	bin_dir.mkdir(exist_ok=True)
	help_text = "BusyBox v1.36.1 multi-call binary." if busybox else "GNU Wget 1.21, a non-interactive network retriever."
	(bin_dir / "wget").write_text(
		'#!/bin/sh\nout=""\nfor a in "$@"; do case $a in --help) echo "%s"; exit 0 ;; esac; done\n'
		'url=""\nwhile [ $# -gt 0 ]; do case $1 in -O) out=$2; shift 2 ;; -T) shift 2 ;; -*) shift ;; *) url=$1; shift ;; esac; done\n'
		'case $url in */SHA256SUMS) [ -n "%s" ] && cat "%s"; exit 0 ;; esac\n'
		'if [ "$out" = "-" ]; then %s; else %s > "$out"; fi\n' % (help_text, sums or "", sums or "", body_cmd, body_cmd))
	(bin_dir / "wget").chmod(0o755)
	(bin_dir / "sync").write_text('#!/bin/sh\necho sync >> "%s"\n' % (tmp_path / "trace"))
	(bin_dir / "sync").chmod(0o755)
	return dict(base_env(box, PATH=f"{bin_dir}:{os.environ.get('PATH', '/usr/bin:/bin')}"), SATUPD_DOWNLOADER="wget",
		SATUPD_TMP=str(tmp_path / "tmpfs"))


def test_a_huge_download_never_reaches_the_flash(box, tmp_path):
	"""wget has no size limit and wrote straight into /etc/enigma2: a large answer could fill the flash. The download
	goes to tmpfs, cut at 2 MB + 1 byte, and is refused there."""
	env = fake_wget(box, tmp_path, "head -c 5000000 /dev/zero")
	r = subprocess.run(shell_cmd(box["shell"]) + [str(SCRIPT)], capture_output=True, text=True, env=env)
	assert r.returncode == 1 and "more than 2097152" in r.stdout, r.stdout
	assert not list((box["root"] / "etc" / "enigma2").iterdir()) and not list((tmp_path / "tmpfs").iterdir())


def test_busybox_wget_without_certificate_check_is_refused(box, tmp_path):
	data = ROOT / "tests" / "data" / "oe-alliance-satellites.xml"
	sums = tmp_path / "sums"
	sums.write_text(f"{sha256_text(GOOD)}  satellites.xml\n")
	env = fake_wget(box, tmp_path, "cat '%s'" % data, busybox=True, sums=sums)
	r = subprocess.run(shell_cmd(box["shell"]) + [str(SCRIPT)], capture_output=True, text=True, env=env)
	assert r.returncode == 1 and "can not check the certificate" in r.stdout and "-k" in r.stdout, r.stdout
	assert not (box["root"] / "etc" / "enigma2" / "satellites.xml").exists()
	r = subprocess.run(shell_cmd(box["shell"]) + [str(SCRIPT), "-k"], capture_output=True, text=True, env=env)
	assert r.returncode == 0 and "without a certificate check" in r.stdout, r.stdout
	assert (box["root"] / "etc" / "enigma2" / "satellites.xml").exists()
	assert "sync" in (tmp_path / "trace").read_text()


def test_busybox_wget_is_refused_once_not_per_list(box, tmp_path):
	env = fake_wget(box, tmp_path, "true", busybox=True)
	(box["root"] / "proc" / "bus").mkdir(parents=True)
	(box["root"] / "proc" / "bus" / "nim_sockets").write_text(NIM_BOTH)
	r = subprocess.run(shell_cmd(box["shell"]) + [str(SCRIPT)], capture_output=True, text=True, env=env)
	assert r.returncode == 1 and r.stdout.count("can not check the certificate") == 1, r.stdout
	assert not list((tmp_path / "tmpfs").iterdir())


def test_sync_before_the_file_is_moved_into_place():
	"""The list and its backups are written with copy_whole of lists-common.sh: copied, compared, synced, renamed."""
	assert 'copy_whole "$DL" "$TARGET"' in SCRIPT.read_text()
	body = LIB.read_text().split("copy_whole() {", 1)[1]
	assert body.index("sync") < body.index('mv -f "$cw_tmp" "$2"')


def test_the_log_stays_small(box):
	oea(box)
	box["log"].write_text("old line\n" * 20000)
	r = run(box, "-n", source=newer())
	assert r.returncode == 0
	lines = box["log"].read_text().splitlines()
	assert len(lines) <= 510 and "would install" in lines[-1]


# --- cables.xml and terrestrial.xml, the lists for the tuners of the box (auto) or of -l, per image ------------------------------------------------

def network_xml(kind, n=12, tps=3, start=0, names=None):
	"""A cables.xml or terrestrial.xml as the results branch has it: n providers or regions with tps transponders each."""
	root, elem = ("cables", "cable") if kind == "cables" else ("locations", "terrestrial")
	lines = ['<?xml version="1.0" encoding="UTF-8"?>', "<!--", "\tFile created on a test day", "-->", f"<{root}>"]
	for i in range(n):
		name = names[i] if names else f"Network {start + i}"
		lines.append(f'\t<{elem} name="{name}" flags="5">')
		for j in range(tps):
			if kind == "cables":
				lines.append(f'\t\t<transponder frequency="{114000 + 8000 * j}" symbol_rate="6900000" fec_inner="0" modulation="3" />')
			else:
				lines.append(f'\t\t<transponder centre_frequency="{474000000 + 8000000 * j}" bandwidth="0" constellation="3" system="1" />')
		lines.append(f"\t</{elem}>")
	lines.append(f"</{root}>")
	return "\n".join(lines) + "\n"


FILES = {"cables": "cables.xml", "terrestrial": "terrestrial.xml"}
NIM_BOTH = "NIM Socket 0:\n\tType: DVB-S2\n\tName: BCM4506 (internal)\nNIM Socket 1:\n\tType: DVB-T2\n\tMode 0: DVB-T2\n\tMode 1: DVB-C\n\tName: Si2168\n"
NIM_SAT = "NIM Socket 0:\n\tType: DVB-S2\n\tName: BCM4506 (internal)\nNIM Socket 1:\n\tType: DVB-S2X\n"
NIM_CABLE = "NIM Socket 0:\n\tType: DVB-C\n\tName: Tuner C\n"
NIM_TERRESTRIAL = "NIM Socket 0:\n\ttype: dvb-t\n\tName: Philips TU1216\n"


def image(box, marker, nim=NIM_BOTH):
	"""The image's files of a receiver: marker oea, vti, dreamos or other, the image's cables.xml and terrestrial.xml in
	/etc/tuxbox, and its /proc/bus/nim_sockets (None: no such file)."""
	root = box["root"]
	if marker == "oea":
		oea(box)
	elif marker == "vti":
		(root / "etc" / "vtiversion.info").write_text("VTi 15.0\n")
	elif marker == "dreamos":
		(root / "var" / "lib" / "dpkg").mkdir(parents=True)
		(root / "var" / "lib" / "dpkg" / "status").write_text("Package: enigma2\n")
	elif marker == "openpli-issue":
		(root / "etc" / "issue").write_text("openpli 9.0 %h\n")
	for kind, name in FILES.items():
		(root / "etc" / "tuxbox" / name).write_text(network_xml(kind))
	if nim is not None:
		(root / "proc" / "bus").mkdir(parents=True, exist_ok=True)
		(root / "proc" / "bus" / "nim_sockets").write_text(nim)


def lists_dir(box, files, sums=True, name="lists"):
	"""A folder for -s DIR with the files (name: text) and, with sums, their SHA256SUMS."""
	folder = box["tmp"] / name
	folder.mkdir(exist_ok=True)
	for fname, text in files.items():
		(folder / fname).write_text(text)
	if sums:
		(folder / "SHA256SUMS").write_text("".join(f"{sha256_text(text)}  {fname}\n" for fname, text in files.items()))
	return folder


def all_new():
	return {"satellites.xml": newer(), "cables.xml": network_xml("cables", tps=4), "terrestrial.xml": network_xml("terrestrial", tps=4)}


def target_dir(box, marker):
	return box["root"] / "etc" / ("enigma2" if marker in ("oea", "openpli-issue") else "tuxbox")


@pytest.mark.parametrize("nim,installed", [
	(NIM_BOTH, {"satellites.xml", "cables.xml", "terrestrial.xml"}),
	(NIM_SAT, {"satellites.xml"}),
	(NIM_CABLE, {"cables.xml"}),
	(NIM_TERRESTRIAL, {"terrestrial.xml"}),
	(None, {"satellites.xml"}),
	("", {"satellites.xml"}),
	("NIM Socket 0:\n\tType: ISDB-T\n", set()),
], ids=["multi-standard", "satellite-only", "cable-only", "terrestrial-lower-case", "no-nim-sockets", "empty-nim-sockets",
	"unknown-type"])
def test_the_default_is_the_lists_for_the_tuners_of_the_box(box, nim, installed):
	"""auto: satellites.xml with a satellite tuner, cables.xml with a cable tuner, terrestrial.xml with a terrestrial
	tuner. Tuners unknown (no or an empty nim_sockets): satellites.xml only, with a note; tuners known but none of
	these: nothing to do."""
	image(box, "oea", nim=nim)
	r = run(box, "-s", str(lists_dir(box, all_new())))
	assert r.returncode == 0, r.stdout + r.stderr
	enigma2 = box["root"] / "etc" / "enigma2"
	for name in ("satellites.xml", "cables.xml", "terrestrial.xml"):
		assert (enigma2 / name).exists() == (name in installed), name
		if name not in installed:
			assert f"using {box['tmp']}/lists/{name}" not in r.stdout
	if nim in (None, ""):
		assert "tuners of this box are unknown" in r.stdout and "only satellites.xml" in r.stdout
	elif not installed:
		assert "nothing to update" in r.stdout and "restart" not in r.stdout
	if installed:
		assert r.stdout.count("restart the GUI") == 1 and r.stdout.rstrip().endswith("/sbin/init 4; sleep 3; /sbin/init 3")


def test_restore_of_a_list_the_image_did_not_have(box):
	image(box, "vti", nim=NIM_BOTH)
	(box["root"] / "etc" / "tuxbox" / "terrestrial.xml").unlink()  # an image without a terrestrial.xml of its own
	assert run(box, "-l", "terrestrial", "-s", str(lists_dir(box, all_new()))).returncode == 0
	r = run(box, "restore", "-l", "terrestrial")
	assert r.returncode == 0 and "(the image has no terrestrial.xml of its own)" in r.stdout, r.stdout
	assert not list((box["root"] / "etc" / "tuxbox").glob("terrestrial.xml*"))


def test_lists_named_with_l_are_installed_also_without_a_tuner(box):
	"""-l (or LISTS=) is an explicit choice: the list is installed also without a tuner for it, with a note."""
	image(box, "oea", nim=NIM_SAT)
	r = run(box, "-l", "cables,terrestrial", "-s", str(lists_dir(box, all_new())))
	assert r.returncode == 0, r.stdout
	enigma2 = box["root"] / "etc" / "enigma2"
	assert (enigma2 / "cables.xml").exists() and (enigma2 / "terrestrial.xml").exists()
	assert not (enigma2 / "satellites.xml").exists()
	assert "no cable tuner; cables.xml is installed because -l asks for it" in r.stdout
	(box["root"] / "etc" / "channel-lists-update.conf").write_text("LISTS=satellites\n")
	r = run(box, "-s", str(lists_dir(box, all_new())))
	assert r.returncode == 0 and (enigma2 / "satellites.xml").exists() and "cables" not in r.stdout, r.stdout
	r = run(box, "-l", "auto", "-n", "-s", str(lists_dir(box, all_new())))  # the option wins over the settings file
	assert r.returncode == 0 and "satellites.xml" in r.stdout and "cables" not in r.stdout


def test_restore_handles_every_list_whatever_the_tuners(box):
	"""restore without -l: every list the script wrote, also one whose tuner is gone since."""
	image(box, "vti", nim=NIM_BOTH)
	assert run(box, "-s", str(lists_dir(box, all_new()))).returncode == 0
	(box["root"] / "proc" / "bus" / "nim_sockets").write_text(NIM_SAT)
	r = run(box, "restore")
	assert r.returncode == 0, r.stdout
	tuxbox = box["root"] / "etc" / "tuxbox"
	assert (tuxbox / "cables.xml").read_text() == network_xml("cables") and not list(tuxbox.glob("*.orig"))
	assert (tuxbox / "satellites.xml").read_text() == GOOD
	assert "restart the GUI" in r.stdout


@pytest.mark.parametrize("marker", ["oea", "openpli-issue", "vti", "dreamos", "other"])
@pytest.mark.parametrize("kind", ["cables", "terrestrial"])
def test_network_file_installed_and_restored_per_image(box, kind, marker):
	image(box, marker)
	name = FILES[kind]
	new = all_new()[name]
	target = target_dir(box, marker) / name
	r = run(box, "-l", kind, "-s", str(lists_dir(box, all_new())))
	assert r.returncode == 0 and "matches SHA256SUMS" in r.stdout, r.stdout
	assert target.read_text() == new
	label = "providers" if kind == "cables" else "regions"
	assert f"installed 12 {label}, 48 transponders" in r.stdout
	assert ("systemctl restart enigma2" if marker == "dreamos" else "/sbin/init 4; sleep 3; /sbin/init 3") in r.stdout
	assert not (target_dir(box, marker) / "satellites.xml.orig").exists()  # satellites.xml not touched
	image_file = box["root"] / "etc" / "tuxbox" / name
	if marker in ("oea", "openpli-issue"):
		assert image_file.read_text() == network_xml(kind)  # the image's file is never changed
	else:
		assert (box["root"] / "etc" / "tuxbox" / f"{name}.orig").read_text() == network_xml(kind)
	# a second update keeps the original and backs up the previous version
	newer_again = network_xml(kind, tps=5)
	r = run(box, "-l", kind, "-s", str(lists_dir(box, {name: newer_again}, name="again")))
	assert r.returncode == 0, r.stdout
	assert (target.parent / f"{name}.channel-lists-update.bak").read_text() == new
	r = run(box, "restore", "-l", kind)
	assert r.returncode == 0, r.stdout
	if marker in ("oea", "openpli-issue"):
		assert not target.exists()
	else:
		assert target.read_text() == network_xml(kind) and not (box["root"] / "etc" / "tuxbox" / f"{name}.orig").exists()
	assert image_file.read_text() == network_xml(kind)


def test_all_installs_every_file_and_restores_every_file(box):
	image(box, "vti")
	r = run(box, "-l", "all", "-s", str(lists_dir(box, all_new())))
	assert r.returncode == 0, r.stdout
	tuxbox = box["root"] / "etc" / "tuxbox"
	for name, text in all_new().items():
		assert (tuxbox / name).read_text() == text
		assert (tuxbox / f"{name}.orig").exists()
	r = run(box, "restore", "-l", "all")
	assert r.returncode == 0
	assert (tuxbox / "satellites.xml").read_text() == GOOD and (tuxbox / "cables.xml").read_text() == network_xml("cables")
	assert not list(tuxbox.glob("*.orig"))


@pytest.mark.parametrize("kind", ["cables", "terrestrial"])
def test_network_checksum_mismatch_is_refused(box, kind):
	image(box, "oea")
	name = FILES[kind]
	folder = lists_dir(box, {name: network_xml(kind, tps=4)}, sums=False)
	(folder / "SHA256SUMS").write_text(f"{sha256_text(network_xml(kind))}  {name}\n")
	r = run(box, "-l", kind, "-s", str(folder))
	assert r.returncode == 1 and f"{name} does not match SHA256SUMS" in r.stdout, r.stdout
	assert not list((box["root"] / "etc" / "enigma2").iterdir())


@pytest.mark.parametrize("kind", ["cables", "terrestrial"])
def test_network_files_from_the_default_source(box, tmp_path, kind):
	"""The default source: cables.xml and terrestrial.xml come from the folder of satellites.xml and need their line in
	SHA256SUMS; a half download (cut before the closing element) is refused."""
	name = FILES[kind]
	new = network_xml(kind, tps=4)
	image(box, "oea")
	r = served(box, tmp_path, {name: new, "SHA256SUMS": f"{sha256_text(new)}  {name}\n"}, url=None, args=["-l", kind, "-c", "all"])
	assert r.returncode == 0 and "matches SHA256SUMS" in r.stdout, r.stdout
	assert "formats/enigma2/" + name in r.stdout
	assert (box["root"] / "etc" / "enigma2" / name).read_text() == new


@pytest.mark.parametrize("kind", ["cables", "terrestrial"])
def test_network_file_without_its_line_in_sha256sums_is_refused_for_the_default_source(box, tmp_path, kind):
	name = FILES[kind]
	image(box, "oea")
	r = served(box, tmp_path, {name: network_xml(kind, tps=4), "SHA256SUMS": f"{sha256_text(newer())}  satellites.xml\n"},
		url=None, args=["-l", kind, "-c", "all"])
	assert r.returncode == 1 and f"SHA256SUMS has no line for {name}" in r.stdout, r.stdout
	assert not (box["root"] / "etc" / "enigma2" / name).exists()


@pytest.mark.parametrize("kind", ["cables", "terrestrial"])
def test_half_a_network_download_is_refused(box, tmp_path, kind):
	name = FILES[kind]
	full = network_xml(kind, tps=4)
	half = full[: len(full) // 2]
	image(box, "oea")
	r = served(box, tmp_path, {name: half, "SHA256SUMS": f"{sha256_text(full)}  {name}\n"}, url=None, args=["-l", kind])
	assert r.returncode == 1 and "does not match SHA256SUMS" in r.stdout, r.stdout
	again = tmp_path / "own"
	again.mkdir()
	r = served(box, again, {name: half}, args=["-l", kind])  # a source of its own without SHA256SUMS
	assert r.returncode == 1 and "incomplete" in r.stdout, r.stdout
	assert not list((box["root"] / "etc" / "enigma2").iterdir())


@pytest.mark.parametrize("kind", ["cables", "terrestrial"])
def test_network_deviation_limits(box, kind):
	"""As the plugin: against a list that the script installed, more than 10 % of the networks missing, 25 % fewer or
	more than twice the transponders is refused."""
	image(box, "oea")
	name = FILES[kind]
	target = box["root"] / "etc" / "enigma2" / name

	def go(text, *extra):
		folder = lists_dir(box, {name: text}, name=f"d{len(list(box['tmp'].glob('d*')))}")
		return run(box, "-l", kind, "-s", str(folder), *extra)

	r = go(network_xml(kind, tps=4))  # the first list of the script (48 transponders, 12 names)
	assert r.returncode == 0 and target.exists(), r.stdout
	lost = network_xml(kind, n=12, tps=4, start=2)  # 2 of the 12 names on the box are missing
	r = go(lost)
	assert r.returncode == 1 and "2 of the 12" in r.stdout and "more than 10%" in r.stdout, r.stdout
	assert target.read_text() == network_xml(kind, tps=4)
	renamed = lost  # the same two entries under another name, with the old one next to it
	for i, old in ((12, "Network 0"), (13, "Network 1")):
		renamed = renamed.replace(f'name="Network {i}" flags="5"', f'name="Network {i}" flags="5" id="x:{i}" oldnames="Before|{old}"')
	r = go(renamed, "-n")
	assert r.returncode == 0 and "refused" not in r.stdout, r.stdout
	r = go(network_xml(kind, tps=2))  # 24 transponders instead of 48
	assert r.returncode == 1 and "more than 25% fewer" in r.stdout, r.stdout
	r = go(network_xml(kind, tps=10))  # 120 transponders against 48
	assert r.returncode == 1 and "more than twice" in r.stdout, r.stdout
	r = go(network_xml(kind, tps=8))  # 96
	assert r.returncode == 0, r.stdout
	r = go(network_xml(kind, tps=25))  # 300 against 96: refused
	assert r.returncode == 1 and "more than twice" in r.stdout, r.stdout
	r = go(network_xml(kind, tps=25), "-f")
	assert r.returncode == 0 and target.read_text() == network_xml(kind, tps=25)


@pytest.mark.parametrize("kind,bad,reason", [
	("cables", network_xml("cables", n=5), "5 providers, at least 10 expected"),
	("terrestrial", network_xml("terrestrial", n=5), "5 regions, at least 10 expected"),
	("cables", network_xml("cables", names=["A"] * 2 + [f"N{i}" for i in range(10)]), "a name used twice (A)"),
	("cables", network_xml("cables").replace('<cable name="Network 3" ', "<cable ", 1), "1 of the 12 <cable> elements have no name"),
	("cables", network_xml("cables").replace('frequency="114000" ', 'frequency="0" ', 1), "1 transponders without a frequency"),
	("cables", network_xml("cables").replace('symbol_rate="6900000" ', "", 1), "1 transponders without a symbol rate"),
	("terrestrial", network_xml("terrestrial").replace('centre_frequency="474000000" ', "", 1), "without a centre frequency"),
	("terrestrial", network_xml("terrestrial").replace("<locations>", "<satellites>").replace("</locations>", "</satellites>"), "no <locations> element"),
	("cables", network_xml("cables").replace("<cables>", '<!DOCTYPE c [<!ENTITY e "x">]>\n<cables>'), "DOCTYPE"),
], ids=["few-providers", "few-regions", "name-twice", "no-name", "zero-frequency", "no-symbol-rate", "no-centre-frequency",
	"wrong-root", "doctype"])
def test_bad_network_files_are_refused(box, kind, bad, reason):
	image(box, "oea")
	r = run(box, "-l", kind, "-s", str(lists_dir(box, {FILES[kind]: bad}, sums=False)))
	assert r.returncode == 1 and reason in r.stdout, r.stdout
	assert not list((box["root"] / "etc" / "enigma2").iterdir())


def test_a_refused_file_does_not_stop_the_others(box):
	image(box, "oea")
	files = all_new()
	files["cables.xml"] = network_xml("cables", n=3)
	r = run(box, "-l", "all", "-s", str(lists_dir(box, files)))
	assert r.returncode == 1 and "at least 10 expected" in r.stdout, r.stdout
	enigma2 = box["root"] / "etc" / "enigma2"
	assert (enigma2 / "satellites.xml").exists() and (enigma2 / "terrestrial.xml").exists()
	assert not (enigma2 / "cables.xml").exists()


def test_restore_refuses_an_incomplete_network_original(box):
	image(box, "dreamos")
	tuxbox = box["root"] / "etc" / "tuxbox"
	assert run(box, "-l", "cables", "-s", str(lists_dir(box, all_new()))).returncode == 0
	(tuxbox / "cables.xml.orig").write_text(network_xml("cables")[:300])
	r = run(box, "restore", "-l", "cables")
	assert r.returncode == 1 and "incomplete (no </cables>)" in r.stdout, r.stdout
	assert (tuxbox / "cables.xml").read_text() == all_new()["cables.xml"]


@pytest.mark.parametrize("args,text", [
	(["-l", "satellite"], "unknown list 'satellite'"),
	(["-l", ","], "-l needs"),
	(["-l", "auto,cables"], "-l auto can not be combined"),
	(["-s", "/etc/hostname"], "-s needs a folder"),
], ids=["unknown", "empty", "auto-and-more", "source-file"])
def test_wrong_use_of_lists(box, args, text):
	r = run(box, *args)
	assert r.returncode == 2 and text in r.stdout and "Usage" in r.stdout, r.stdout


def fake_crontab(box, text=""):
	store = box["tmp"] / "crontab.txt"
	store.write_text(text)
	fake = box["tmp"] / "fakecrontab"
	fake.write_text(f'#!/bin/sh\nif [ "$1" = -l ]; then cat "{store}"; else cat > "{store}"; fi\n')
	fake.chmod(0o755)
	box["crontab"] = fake
	return store


def test_cron_job_repeats_the_options_of_the_command_line(box):
	"""-l, -u, -d and -k go into the job; without -l the job decides by the tuners at every run (auto)."""
	store = fake_crontab(box)
	r = run(box, "cron", "-l", "all", "-k", "-u", "https://example.org/lists", "-d", "/media/hdd/lists")
	assert r.returncode == 0, r.stdout
	job = store.read_text().strip()
	assert job.endswith("channel-lists-update.sh -q -l all -u https://example.org/lists -d /media/hdd/lists -k # channel-lists-update.sh"), job
	assert run(box, "-f", "cron").returncode == 0
	job = store.read_text().strip()
	assert job.endswith("channel-lists-update.sh -q # channel-lists-update.sh") and job.count("\n") == 0, job
	r = run(box, "cron", "-u", "https://example.org/a%20b")
	assert r.returncode == 2 and "channel-lists-update.conf" in r.stdout and "%20" not in store.read_text(), r.stdout


def test_status_shows_image_tuners_lists_and_cron(box):
	image(box, "oea", nim=NIM_CABLE)
	store = fake_crontab(box)
	store.write_text("17 4 * * 0 /usr/bin/channel-lists-update.sh -q # channel-lists-update.sh\n")
	r = run(box, "status")
	assert r.returncode == 0, r.stdout
	assert "OE-A" in r.stdout and str(box["root"] / "etc" / "enigma2") in r.stdout
	assert "satellite no, cable yes, terrestrial no" in r.stdout
	assert "update handles (auto): cables" in r.stdout
	assert "cables.xml: the image's" in r.stdout and "cron: 17 4 * * 0" in r.stdout
	assert run(box, "-s", str(lists_dir(box, all_new()))).returncode == 0
	log = box["log"].read_text()
	r = run(box, "status")
	assert box["log"].read_text() == log  # status writes nothing to the log
	assert "cables.xml: " + str(box["root"] / "etc" / "enigma2" / "cables.xml") + ", written by this script (48 transponders" in r.stdout, r.stdout


# --- the image's own list is no reference for the deviation rules (VTi 16, OpenATV 6.4) ------------------------------------

VTI_REGIONS = ["Europe, Middle East, Africa: DVB-T Frequencies", "Russia (Europe DVB-T/T2)", "Australia: DVB-T",
	"Germany: DVB-T2", "Italy: DVB-T", "United Kingdom: DVB-T/T2", "Spain: DVB-T"]


@pytest.mark.parametrize("marker", ["vti", "oea"])
def test_the_first_update_over_the_image_list_needs_no_force(box, marker):
	"""The image's lists differ a lot from ours (VTi 16: a satellites.xml of 2016 with 4590 transponders against 3355;
	its 7 terrestrial regions under other names; OpenATV 6.4: 22 of the 114 provider names of its cables.xml renamed).
	The deviation rules catch a broken list of the project, so they apply only against a list that the script or the
	plugin installed: the first update installs without -f (after the checks of the download) and keeps the original."""
	image(box, marker)
	tuxbox = box["root"] / "etc" / "tuxbox"
	(tuxbox / "terrestrial.xml").write_text(network_xml("terrestrial", n=7, names=VTI_REGIONS))
	old_names = [f"Provider {i}" for i in range(20)]
	(tuxbox / "cables.xml").write_text(network_xml("cables", n=20, names=old_names))
	renamed = old_names[:16] + [f"Provider {i} (new name)" for i in range(16, 20)]  # 4 of 20 missing: 20 %
	sats = fewer_transponders()
	new = {"satellites.xml": sats, "cables.xml": network_xml("cables", n=20, names=renamed),
		"terrestrial.xml": network_xml("terrestrial", tps=4)}
	r = run(box, "-n", "-l", "all", "-s", str(lists_dir(box, new, name="first")))
	assert r.returncode == 0 and r.stdout.count("would install") == 3 and "refused" not in r.stdout, r.stdout
	r = run(box, "-l", "all", "-s", str(lists_dir(box, new, name="first")))
	assert r.returncode == 0 and "refused" not in r.stdout, r.stdout
	assert r.stdout.count("is not a list of this project") == 3, r.stdout
	target = target_dir(box, marker)
	assert (target / "satellites.xml").read_text() == sats
	if marker == "vti":
		assert (tuxbox / "satellites.xml.orig").read_text() == GOOD
		assert (tuxbox / "terrestrial.xml.orig").read_text() == network_xml("terrestrial", n=7, names=VTI_REGIONS)
	else:
		assert (tuxbox / "satellites.xml").read_text() == GOOD  # never changed on OE-A
	# Now the lists are the script's own: the deviation rules hold again.
	worse = {"satellites.xml": fewer_transponders(sats), "cables.xml": network_xml("cables", n=12),
		"terrestrial.xml": network_xml("terrestrial", tps=1)}
	r = run(box, "-l", "all", "-s", str(lists_dir(box, worse, name="worse")))
	assert r.returncode == 1 and r.stdout.count("refused:") == 3 and "not a list of this project" not in r.stdout, r.stdout
	assert (target / "satellites.xml").read_text() == sats
	r = run(box, "restore", "-l", "all")
	assert r.returncode == 0
	assert run(box, "-l", "satellites", "-s", str(lists_dir(box, {"satellites.xml": sats}, name="again"))).returncode == 0


def plugin_state(box, kind, text):
	"""The plugin installed text as /etc/enigma2/<kind>.xml: its state.json has the sha1 of the file."""
	import hashlib
	import json
	work = box["root"] / "etc" / "enigma2" / "channellistsupdate"
	work.mkdir(parents=True, exist_ok=True)
	(work / "state.json").write_text(json.dumps({kind: {"installed_sha": hashlib.sha1(text.encode()).hexdigest()}}, indent=1, sort_keys=True))


def test_a_list_of_the_plugin_counts_as_ours_a_list_of_the_user_does_not(box):
	image(box, "oea")
	target = box["root"] / "etc" / "enigma2" / "cables.xml"
	installed = network_xml("cables", tps=4)
	target.write_text(installed)
	lost = {"cables.xml": network_xml("cables", tps=4, start=2)}  # 2 of 12 names missing
	plugin_state(box, "cables", installed)
	r = run(box, "-l", "cables", "-s", str(lists_dir(box, lost, name="a")))
	assert r.returncode == 1 and "2 of the 12" in r.stdout and target.read_text() == installed, r.stdout
	plugin_state(box, "cables", "something else")  # the file is no longer the one the plugin installed
	r = run(box, "-l", "cables", "-s", str(lists_dir(box, lost, name="b")))
	assert r.returncode == 0 and "is not a list of this project" in r.stdout and "kept as" in r.stdout, r.stdout
	assert (box["root"] / "etc" / "enigma2" / "cables.xml.orig").read_text() == installed


def test_no_crontab_is_said_clearly_and_changes_nothing(box):
	"""VTi has no crontab command and no crond: cron and uncron say so (exit 0), status shows it."""
	box["crontab"] = box["tmp"] / "no-such-crontab"
	for cmd in ("cron", "uncron"):
		r = run(box, cmd)
		assert r.returncode == 0 and "not available on this image" in r.stdout and "ERROR" not in r.stdout, r.stdout
	r = run(box, "status")
	assert r.returncode == 0 and "cron: not available on this image" in r.stdout, r.stdout


def test_busybox_wget_with_k_notes_it_once_for_all_lists(box, tmp_path):
	"""OpenPLi 9.2: the note about -k came once per list (the download of each list runs in a subshell)."""
	served = lists_dir(box, all_new(), name="served")
	env = fake_wget(box, tmp_path, 'cat "%s/$(basename "$url")"' % served, busybox=True, sums=served / "SHA256SUMS")
	(box["root"] / "proc" / "bus").mkdir(parents=True)
	(box["root"] / "proc" / "bus" / "nim_sockets").write_text(NIM_BOTH)
	r = subprocess.run(shell_cmd(box["shell"]) + [str(SCRIPT), "-k", "-c", "all"], capture_output=True, text=True, env=env)
	assert r.returncode == 0 and r.stdout.count("installed ") == 3, r.stdout
	assert r.stdout.count("without a certificate check") == 1, r.stdout


def test_the_restart_hint_names_init_with_its_path(box):
	"""OpenATV 6.4: in an ssh shell without a login /sbin is not on the PATH, so "init 4" was not found."""
	oea(box)
	r = run(box, source=newer())
	assert r.stdout.rstrip().endswith("restart the GUI to read the lists again: /sbin/init 4; sleep 3; /sbin/init 3"), r.stdout
	(box["root"] / "usr" / "sbin").mkdir(parents=True)
	(box["root"] / "usr" / "sbin" / "init").write_text("#!/bin/sh\n")
	(box["root"] / "usr" / "sbin" / "init").chmod(0o755)
	r = run(box, source=newer(newer()))
	assert r.stdout.rstrip().endswith("/usr/sbin/init 4; sleep 3; /usr/sbin/init 3"), r.stdout


def test_one_run_at_a_time(box):
	(box["tmp"] / "tmpfs" / "channel-lists-update.lock").mkdir()
	r = run(box, source=newer())
	assert r.returncode == 1 and "another run is busy" in r.stdout, r.stdout
	(box["tmp"] / "tmpfs" / "channel-lists-update.lock").rmdir()
	r = run(box, source=newer())
	assert r.returncode == 0 and not (box["tmp"] / "tmpfs" / "channel-lists-update.lock").exists()


def test_a_url_of_satellites_xml_means_its_folder(box, tmp_path):
	image(box, "oea", nim=NIM_SAT)
	r = served(box, tmp_path, {"satellites.xml": newer(), "SHA256SUMS": f"{sha256_text(newer())}  satellites.xml\n"},
		url="https://example.org/o/r/results/")
	assert r.returncode == 0 and "downloading https://example.org/o/r/results/satellites.xml" in r.stdout, r.stdout


# --- one file to install: the release inlines lists-common.sh ---------------------------------------------------------

def bundled(tmp_path):
	out = tmp_path / "release" / "channel-lists-update.sh"
	out.parent.mkdir()
	r = subprocess.run(["sh", str(BUNDLE)], capture_output=True, text=True)
	assert r.returncode == 0, r.stderr
	out.write_text(r.stdout)
	return out


def test_the_bundled_script_needs_no_other_file(box, tmp_path):
	script = bundled(tmp_path)
	text = script.read_text()
	assert "inlined by bundle.sh" in text and "fetch_quiet()" in text and '. "$LIB"' not in text
	assert subprocess.run(shell_cmd(box["shell"]) + ["-n", str(script)]).returncode == 0
	image(box, "vti", nim=NIM_BOTH)
	r = run(box, "-s", str(lists_dir(box, all_new())), script=script)
	assert r.returncode == 0 and r.stdout.count("installed ") == 3, r.stdout
	r = run(box, "restore", script=script)
	assert r.returncode == 0 and (box["root"] / "etc" / "tuxbox" / "satellites.xml").read_text() == GOOD
	assert run(box, "-h", script=script).stdout == run(box, "-h").stdout


def test_without_lists_common_the_script_says_so(box, tmp_path):
	alone = tmp_path / "alone" / "channel-lists-update.sh"
	alone.parent.mkdir()
	shutil.copy(SCRIPT, alone)
	r = run(box, "status", script=alone)
	assert r.returncode == 1 and "lists-common.sh not found" in r.stdout


def test_shellcheck_when_installed():
	if not shutil.which("shellcheck"):
		pytest.skip("shellcheck not installed (the lint job runs it)")
	r = subprocess.run(["shellcheck", "-x", str(SCRIPT), str(LIB), str(BUNDLE)], capture_output=True, text=True)
	assert r.returncode == 0, r.stdout


# --- BusyBox images without head -c and without the command builtin (OpenPLi 9.2, NI) ----------------------------------

RECEIVERS = ROOT / "tests" / "data" / "receivers"
NO_COMMAND = 'command() { echo "sh: command: not found" >&2; return 127; }; . "$0"'
LIMITED_TOOLS = ("awk", "sed", "grep", "tail", "wc", "date", "cat", "cmp", "cp", "mv", "rm", "chmod", "sync", "mktemp",
	"dirname", "basename", "tr", "mkdir", "rmdir", "ls", "sort", "dd", "openssl", "sh", "dash", "busybox", "head")


def limited_env(box, tmp_path, programs=None):
	"""The tools of a BusyBox image as found on real boxes: a head without -c (BusyBox head built without
	FEATURE_FANCY_HEAD: OpenPLi 9.2, NI), no sha256sum (NI: openssl instead), no which, no curl; programs: fake ones
	(name: body). BusyBox sh runs its own applets (head with -c, sha256sum) instead of those in PATH."""
	bin_dir = tmp_path / "limited-bin"
	bin_dir.mkdir()
	for tool in LIMITED_TOOLS:
		where = shutil.which(tool)
		if where and tool != "head":
			(bin_dir / tool).symlink_to(where)
	(bin_dir / "head").write_text(
		'#!%s\nfor a in "$@"; do case $a in -c*) echo "head: invalid option -- \'c\'" >&2; exit 1 ;; esac; done\n'
		'exec %s "$@"\n' % (shutil.which("dash") or "/bin/sh", shutil.which("head")))
	(bin_dir / "head").chmod(0o755)
	for name, body in (programs or {}).items():
		(bin_dir / name).write_text(f"#!{shutil.which('dash') or '/bin/sh'}\n" + body)
		(bin_dir / name).chmod(0o755)
	return base_env(box, PATH=str(bin_dir))


def run_limited(box, env, *args, script=SCRIPT):
	"""Run the script in a shell whose command builtin is missing (the ash of NI)."""
	return subprocess.run(shell_cmd(box["shell"]) + ["-c", NO_COMMAND, str(script)] + list(args), capture_output=True,
		text=True, env=env)


def openpli92(box):
	root = box["root"]
	(root / "etc" / "issue").write_text((RECEIVERS / "openpli92-vusolo4k" / "issue").read_text())
	(root / "proc" / "bus").mkdir(parents=True, exist_ok=True)
	(root / "proc" / "bus" / "nim_sockets").write_text((RECEIVERS / "openpli92-vusolo4k" / "nim_sockets").read_text())


def test_no_head_c_and_no_command_v():
	"""BusyBox head of OpenPLi 9.2 and NI has no -c, the ash of NI no command builtin: the scripts use head_bytes and
	have of lists-common.sh."""
	for path in (SCRIPT, LIB):
		text = path.read_text()
		assert "head -c" not in text and "command -v" not in text, path


def test_the_shell_does_without_head_c_and_command(box, tmp_path):
	"""The fake head and the missing command builtin fail as on the boxes."""
	env = limited_env(box, tmp_path)
	r = subprocess.run(shell_cmd(box["shell"]) + ["-c", NO_COMMAND + "; command -v ls", str(LIB)], capture_output=True,
		text=True, env=env)
	assert r.returncode == 127
	if box["shell"] != "busybox":
		r = subprocess.run(["head", "-c", "1", str(LIB)], capture_output=True, text=True, env=env)
		assert r.returncode == 1 and "invalid option" in r.stderr


def test_a_local_folder_on_an_openpli92_box(box, tmp_path):
	openpli92(box)
	env = limited_env(box, tmp_path)
	r = run_limited(box, env, "-s", str(lists_dir(box, all_new())))
	assert r.returncode == 0, r.stdout + r.stderr
	assert "checksum of satellites.xml matches SHA256SUMS" in r.stdout, r.stdout
	assert (box["root"] / "etc" / "enigma2" / "satellites.xml").read_text() == newer()
	# satellite tuners only: cables.xml and terrestrial.xml are left alone
	assert not (box["root"] / "etc" / "enigma2" / "cables.xml").exists()
	assert not (box["root"] / "etc" / "enigma2" / "terrestrial.xml").exists()
	r = run_limited(box, env, "status")
	assert r.returncode == 0 and "satellite yes, cable no, terrestrial no" in r.stdout, r.stdout
	r = run_limited(box, env, "restore")
	assert r.returncode == 0 and not (box["root"] / "etc" / "enigma2" / "satellites.xml").exists(), r.stdout


BUSYBOX_WGET = ('for a in "$@"; do case $a in --help) echo "BusyBox v1.33.2 multi-call binary."; exit 0 ;; esac; done\n'
	'url=""\nwhile [ $# -gt 0 ]; do case $1 in -O) shift 2 ;; -T) shift 2 ;; -*) shift ;; *) url=$1; shift ;; esac; done\n'
	'f="%s/${url##*/}"\n[ -f "$f" ] || exit 8\ncat "$f"\n')


def test_a_download_with_busybox_wget_on_an_openpli92_box(box, tmp_path):
	"""With -k: the download through BusyBox wget, cut with head_bytes (head -c ended in SIGPIPE, "wget error 141")."""
	if box["shell"] == "busybox":
		pytest.skip("busybox sh runs its own wget applet, not the fake one in PATH")
	openpli92(box)
	serve = lists_dir(box, all_new(), name="serve")
	env = limited_env(box, tmp_path, {"wget": BUSYBOX_WGET % serve})
	r = run_limited(box, env)
	assert r.returncode == 1 and r.stdout.count("can not check the certificate") == 1, r.stdout
	r = run_limited(box, env, "-k")
	assert r.returncode == 0 and "matches SHA256SUMS" in r.stdout and "141" not in r.stdout, r.stdout
	assert (box["root"] / "etc" / "enigma2" / "satellites.xml").read_text() == newer()


def test_a_huge_download_is_cut_without_head_c(box, tmp_path):
	if box["shell"] == "busybox":
		pytest.skip("busybox sh runs its own wget applet, not the fake one in PATH")
	openpli92(box)
	env = limited_env(box, tmp_path, {"wget": BUSYBOX_WGET.replace('cat "$f"', "dd if=/dev/zero bs=1000000 count=5 2>/dev/null") % tmp_path})
	(tmp_path / "satellites.xml").write_text("x")
	r = run_limited(box, env, "-k")
	assert r.returncode == 1 and "more than 2097152" in r.stdout, r.stdout
	assert not list((box["root"] / "etc" / "enigma2").iterdir()) and not list((tmp_path / "tmpfs").iterdir())


def test_head_bytes_is_exact_for_files_and_pipes(tmp_path):
	"""head_bytes N [FILE]: the first N bytes, from a file or a pipe (dd; a pipe gives short reads); a missing file fails."""
	data = tmp_path / "data"
	data.write_bytes(bytes(range(256)) * 300)
	cases = [(f'head_bytes 1000 "{data}"', 1000), (f'cat "{data}" | head_bytes 1000', 1000),
		(f'cat "{data}" | head_bytes 99999', 99999), (f'head_bytes 99999 "{data}"', 99999),
		(f'(printf ab; sleep 0.2; printf cd) | head_bytes 3', None)]
	for shell in SHELLS:
		for how, n in cases:
			r = subprocess.run(shell_cmd(shell) + ["-c", f'. "{LIB}"; {how}'], capture_output=True)
			want = b"abc" if n is None else data.read_bytes()[:n]
			assert r.returncode == 0 and r.stdout == want, (shell, how, r.stdout[:20])
		r = subprocess.run(shell_cmd(shell) + ["-c", f'. "{LIB}"; head_bytes 5 "{tmp_path}/missing"'], capture_output=True)
		assert r.returncode != 0 and r.stdout == b"", shell


@pytest.mark.parametrize("receiver", ["openatv801-vuduo4k", "openatv801-vuuno4kse"])
def test_dvb_s2x_fbc_tuners_of_real_receivers_count_as_satellite_tuners(box, receiver):
	"""/proc/bus/nim_sockets of a VU+ Duo4K (16 sockets) and a VU+ Uno4K SE (8 sockets) with OpenATV 8.0.1: every
	socket is "Type: DVB-S2X" (FBC). auto updates satellites.xml only; cables.xml and terrestrial.xml are left alone."""
	image(box, "oea", nim=(RECEIVERS / receiver / "nim_sockets").read_text())
	r = run(box, "status")
	assert r.returncode == 0 and "satellite yes, cable no, terrestrial no" in r.stdout, r.stdout
	r = run(box, "-s", str(lists_dir(box, all_new())))
	assert r.returncode == 0, r.stdout + r.stderr
	enigma2 = box["root"] / "etc" / "enigma2"
	assert (enigma2 / "satellites.xml").read_text() == newer()
	assert not (enigma2 / "cables.xml").exists() and not (enigma2 / "terrestrial.xml").exists()


# --- only the line "File created on" differs ------------------------------------------------------------------------

def recreated(text, stamp):
	"""The same list written again at another moment: only its line "File created on ..." differs."""
	import re
	new, n = re.subn(r"File created on [^\n]*", "File created on " + stamp, text, count=1)
	assert n == 1
	return new


def test_a_list_that_differs_only_in_its_created_line_is_unchanged(box):
	oea(box)
	own = box["root"] / "etc" / "enigma2" / "satellites.xml"
	bak = box["root"] / "etc" / "enigma2" / "satellites.xml.channel-lists-update.bak"
	assert run(box, source=GOOD).returncode == 0
	second = newer()
	assert run(box, source=second).returncode == 0
	assert own.read_text() == second and bak.read_text() == GOOD
	again = recreated(second, "Saturday, 19th of December 2026 13:38:10 [UTC]")
	assert again != second
	for args in (["-n"], []):
		r = run(box, *args, source=again)
		assert r.returncode == 0 and "unchanged" in r.stdout and "install" not in r.stdout, r.stdout
	assert own.read_text() == second  # the installed file stays
	assert bak.read_text() == GOOD  # the backup still holds the list before the last real change
	assert not list((box["tmp"] / "tmpfs").iterdir())  # no comparison files left behind
	# a real change next to a new time stamp is installed
	r = run(box, source=recreated(newer(second), "Sunday, 20th of December 2026 01:00:00 [UTC]"))
	assert r.returncode == 0 and "installed" in r.stdout and bak.read_text() == second


@pytest.mark.parametrize("kind", ["cables", "terrestrial"])
def test_a_network_file_that_differs_only_in_its_created_line_is_unchanged(box, kind):
	image(box, "oea")
	name = FILES[kind]
	head = '<?xml version="1.0" encoding="UTF-8"?>\n<!--\n\tFile created on %s\n-->\n'
	first = network_xml(kind, tps=4).replace('<?xml version="1.0" encoding="UTF-8"?>\n', head % "Friday, 18th of December 2026 13:00:00 [UTC]", 1)
	assert first != network_xml(kind, tps=4)
	assert run(box, "-l", kind, "-s", str(lists_dir(box, {name: first}, name="one"))).returncode == 0
	target = target_dir(box, "oea") / name
	assert target.read_text() == first
	again = recreated(first, "Saturday, 19th of December 2026 13:38:14 [UTC]")
	r = run(box, "-l", kind, "-s", str(lists_dir(box, {name: again}, name="two")))
	assert r.returncode == 0 and "unchanged" in r.stdout, r.stdout
	assert target.read_text() == first and not (target.parent / f"{name}.channel-lists-update.bak").exists()


# --- the cron job is found by its marker, not by the text channel-lists-update ----------------------------------------

PLUGIN_CRON = "37 2 * * 3 /usr/bin/channel-lists-update --tool cron 2>&1 | logger -t channel-lists-update"
NEUTRINO_CRON = "37 2 * * 3 /var/tuxbox/plugins/channel-lists-update-neutrino.sh -q # channel-lists-update-neutrino.sh"


def jobs(store, path):
	return [line for line in store.read_text().splitlines() if f" {path} " in line + " "]


def copy_as(box, name):
	"""The script under another file name (as a user may save it), the shared functions next to it."""
	folder = box["tmp"] / "elsewhere"
	folder.mkdir(exist_ok=True)
	shutil.copy(SCRIPT, folder / name)
	shutil.copy(LIB, folder / "lists-common.sh")
	return folder / name


def test_cron_under_another_file_name_keeps_one_job_and_uncron_removes_it(box):
	store = fake_crontab(box, "0 3 * * * /usr/bin/something\n")
	script = copy_as(box, "clu.sh")
	for _ in range(2):
		r = run(box, "cron", script=script)
		assert r.returncode == 0, r.stdout + r.stderr
	assert len(jobs(store, script)) == 1, store.read_text()  # not added twice
	r = run(box, "status", script=script)
	assert f"cron: {jobs(store, script)[0]}" in r.stdout
	r = run(box, "uncron", script=script)
	assert r.returncode == 0 and "weekly job removed" in r.stdout
	assert store.read_text().splitlines() == ["0 3 * * * /usr/bin/something"]
	r = run(box, "uncron", script=script)
	assert r.returncode == 0 and "job removed" not in r.stdout and "nothing removed" in r.stdout, r.stdout
	assert store.read_text().splitlines() == ["0 3 * * * /usr/bin/something"]


def test_cron_uncron_and_status_leave_the_plugin_and_neutrino_lines_alone(box):
	others = ["0 3 * * * /usr/bin/something", PLUGIN_CRON, NEUTRINO_CRON]
	store = fake_crontab(box, "\n".join(others) + "\n")
	r = run(box, "status")
	assert "cron: no weekly job" in r.stdout, r.stdout  # the plugin's upload line is not the job of this script
	r = run(box, "uncron")
	assert r.returncode == 0 and "job removed" not in r.stdout, r.stdout
	assert store.read_text().splitlines() == others
	assert run(box, "cron").returncode == 0
	lines = store.read_text().splitlines()
	assert lines[:3] == others and len(lines) == 4 and lines[3].endswith("# channel-lists-update.sh")
	assert run(box, "uncron").returncode == 0
	assert store.read_text().splitlines() == others


def test_a_job_of_an_older_version_without_marker_is_replaced(box):
	"""Older versions wrote the job without the marker: a line whose command is this script itself is its job."""
	script = copy_as(box, "channel-lists-update.sh")
	old = f"40 1 * * 5 {script} -q"
	store = fake_crontab(box, f"0 3 * * * /usr/bin/something\n{PLUGIN_CRON}\n{old}\n")
	r = run(box, "status", script=script)
	assert f"cron: {old}" in r.stdout
	assert run(box, "cron", script=script).returncode == 0
	lines = store.read_text().splitlines()
	assert old not in lines and len(jobs(store, script)) == 1 and lines[:2] == ["0 3 * * * /usr/bin/something", PLUGIN_CRON]
	store.write_text(f"{PLUGIN_CRON}\n{old}\n")
	r = run(box, "uncron", script=script)
	assert r.returncode == 0 and "weekly job removed" in r.stdout
	assert store.read_text().splitlines() == [PLUGIN_CRON]


# --- restore names what it puts back --------------------------------------------------------------------------------

def test_restore_of_a_file_that_was_there_before_does_not_call_it_the_images(box):
	"""On an OE-A image the file in /etc/enigma2 before the first update is not the image's (that one stays in
	/etc/tuxbox): it may be the plugin's or the user's own. restore says it put back the file of before the first update."""
	oea(box)
	own = box["root"] / "etc" / "enigma2" / "satellites.xml"
	before = newer(newer())
	own.write_text(before)
	assert run(box, source=newer()).returncode == 0
	r = run(box, "restore")
	assert r.returncode == 0 and own.read_text() == before
	assert "image's" not in r.stdout and "satellites.xml of before the first update" in r.stdout, r.stdout


@pytest.mark.parametrize("marker", ["oea", "vti"])
def test_previous_puts_back_the_version_before_the_last_update_once(box, marker):
	"""previous: the backup of the last update goes back; the list stays one of this script, a second previous has
	nothing left, and restore still goes back to the lists of before the first update."""
	if marker == "oea":
		oea(box)
	else:
		(box["root"] / "etc" / "vtiversion.info").write_text("VTi 16\n")
	target = box["root"] / "etc" / ("enigma2" if marker == "oea" else "tuxbox") / "satellites.xml"
	assert run(box, source=newer()).returncode == 0
	assert run(box, source=newer(newer())).returncode == 0
	assert target.read_text() == newer(newer())
	r = run(box, "previous", "-n")
	assert r.returncode == 0 and "would put back" in r.stdout and target.read_text() == newer(newer()), r.stdout
	r = run(box, "previous")
	assert r.returncode == 0 and "put back the previous satellites.xml" in r.stdout, r.stdout
	assert r.stdout.count("restart the GUI") == 1
	assert target.read_text() == newer()
	assert not (target.parent / "satellites.xml.channel-lists-update.bak").exists()
	assert "nothing to put back for cables.xml" in r.stdout  # every list, also those the box has no tuner for
	r = run(box, "previous")
	assert r.returncode == 0 and "nothing to put back for satellites.xml" in r.stdout and "restart" not in r.stdout
	assert "written by this script" in run(box, "status").stdout
	assert run(box, "restore").returncode == 0
	assert (box["root"] / "etc" / "tuxbox" / "satellites.xml").read_text() == GOOD
	if marker == "oea":
		assert not target.exists()


def test_previous_refuses_an_incomplete_backup(box):
	oea(box)
	assert run(box, source=newer()).returncode == 0
	assert run(box, source=newer(newer())).returncode == 0
	bak = box["root"] / "etc" / "enigma2" / "satellites.xml.channel-lists-update.bak"
	bak.write_text(newer()[:1000])
	r = run(box, "previous", "-l", "satellites")
	assert r.returncode == 1 and "incomplete" in r.stdout, r.stdout
	assert (box["root"] / "etc" / "enigma2" / "satellites.xml").read_text() == newer(newer())


def test_source_in_the_settings_file_is_a_local_folder_and_the_option_wins(box):
	"""SOURCE= as -s: a local folder instead of the download (for a box without access to the default source, and the
	plugin that starts the script without options); -s on the command line wins."""
	oea(box)
	folder = source_dir(box, newer())
	(box["root"] / "etc" / "channel-lists-update.conf").write_text(f"SOURCE={folder}\r\n")
	r = run(box)
	assert r.returncode == 0 and f"using {folder}/satellites.xml" in r.stdout, r.stdout
	assert (box["root"] / "etc" / "enigma2" / "satellites.xml").read_text() == newer()
	assert f"source: {folder};" in run(box, "status").stdout
	r = run(box, source=newer(newer()))
	assert r.returncode == 0 and (box["root"] / "etc" / "enigma2" / "satellites.xml").read_text() == newer(newer())


def test_the_lock_of_a_run_that_was_killed_is_taken_over(box):
	"""After kill -9 or too little memory nothing removed the folder: every weekly run said "busy" until a restart."""
	lock = box["tmp"] / "tmpfs" / "channel-lists-update.lock"
	gone = subprocess.Popen(["true"])
	gone.wait()
	for pid, code in ((os.getpid(), 1), (gone.pid, 0)):
		lock.mkdir(exist_ok=True)
		(lock / "pid").write_text("%d\n" % pid)
		r = run(box, source=newer())
		assert r.returncode == code and ("another run is busy" in r.stdout) == (code == 1), r.stdout
	assert not list((box["tmp"] / "tmpfs").iterdir())


def test_a_log_that_can_not_be_written_gives_no_error_lines(box):
	"""The first run as a user, the next one with sudo: some systems let root not write into that file in /tmp."""
	oea(box)
	box["log"] = box["tmp"] / "no-folder" / "update.log"
	r = run(box, source=newer())
	assert r.returncode == 0 and r.stderr == "", r.stderr


# --- a run that is killed (closed pipe, dropped ssh session) leaves no lock behind ----------------------------------

def _killed_by_pipe(cmd, env):
	"""Runs cmd with its output into a pipe that is closed after the first line (like "| head -n 1"); p.err: what it
	wrote on stderr."""
	p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
	p.stdout.readline()
	p.stdout.close()
	p.err = p.stderr.read().decode()
	p.wait(timeout=60)
	return p


def _killed_by_hup(cmd, env, lock):
	"""Runs cmd and sends SIGHUP to the shell while it holds the lock (an ssh session that drops)."""
	import signal
	import time
	p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
	for _ in range(300):
		if lock.exists():
			break
		time.sleep(0.02)
	assert lock.exists()
	p.send_signal(signal.SIGHUP)
	p.wait(timeout=60)
	return p


def test_a_run_killed_by_a_closed_pipe_leaves_no_lock(box):
	lock = box["tmp"] / "tmpfs" / "channel-lists-update.lock"
	cmd = shell_cmd(box["shell"]) + [str(SCRIPT), "-s", str(source_dir(box, newer()))]
	p = _killed_by_pipe(cmd, base_env(box))
	# quiet: no "write error: Broken pipe" (BusyBox) or "echo: I/O error" (dash) on stderr
	assert p.err == "", p.err
	assert not lock.exists()
	assert [p.name for p in (box["tmp"] / "tmpfs").iterdir()] == []
	r = run(box, source=newer(newer()))
	assert "another run is busy" not in r.stdout, r.stdout


@pytest.mark.parametrize("program", ["mkdir", "mktemp"])
def test_a_hangup_while_the_lock_or_a_work_file_is_made_leaves_neither(box, tmp_path, program):
	"""The signal comes when the folder or file is there, but the script does not know that yet."""
	if box["shell"] == "busybox":
		pytest.skip("busybox sh runs its own applets, not the fake ones in PATH")
	oea(box)
	bin_dir = tmp_path / "bin"
	bin_dir.mkdir()
	(bin_dir / program).write_text(f'#!/bin/sh\n{shutil.which(program)} "$@"; rc=$?\n'
		'case $* in *channel-lists-update.*) kill -HUP $PPID ;; esac\nexit $rc\n')
	(bin_dir / program).chmod(0o755)
	r = subprocess.run(shell_cmd(box["shell"]) + [str(SCRIPT), "-s", str(source_dir(box, newer()))], capture_output=True, text=True,
		env=base_env(box, PATH=f"{bin_dir}:{os.environ.get('PATH', '/usr/bin:/bin')}"))
	assert r.returncode == 1 and "installed" not in r.stdout, r.stdout + r.stderr
	assert [p.name for p in (box["tmp"] / "tmpfs").iterdir()] == []


def test_a_run_killed_by_a_hangup_leaves_no_lock(box, tmp_path):
	oea(box)
	serve = tmp_path / "serve"
	serve.mkdir()
	(serve / "satellites.xml").write_text(newer())
	bin_dir = tmp_path / "bin"
	bin_dir.mkdir()
	(bin_dir / "curl").write_text(  # slow: the hangup comes while the download runs
		'#!/bin/sh\nout=""; url=""\n'
		'while [ $# -gt 0 ]; do case $1 in -o) out=$2; shift 2 ;; --max-time|--max-filesize) shift 2 ;; -*) shift ;; *) url=$1; shift ;; esac; done\n'
		f'sleep 1\nf="{serve}/${{url##*/}}"\n[ -f "$f" ] || exit 22\ncp "$f" "$out"\n')
	(bin_dir / "curl").chmod(0o755)
	env = base_env(box, PATH=f"{bin_dir}:{os.environ.get('PATH', '/usr/bin:/bin')}")
	lock = box["tmp"] / "tmpfs" / "channel-lists-update.lock"
	_killed_by_hup(shell_cmd(box["shell"]) + [str(SCRIPT), "-u", OWN_URL], env, lock)
	assert not lock.exists()
	r = run(box, source=newer(newer()))
	assert "another run is busy" not in r.stdout, r.stdout


# --- one try per file and a bounded download time (a server that does not answer held the lock for ~40 minutes) ------

GNU_WGET = ('for a in "$@"; do case $a in --help) echo "GNU Wget 1.21.4, a non-interactive network retriever."; exit 0 ;; esac; done\n'
	'echo "$*" >> "%s/wget-args"\n'
	'url=""\nwhile [ $# -gt 0 ]; do case $1 in -O|-T|-t) shift 2 ;; -*) shift ;; *) url=$1; shift ;; esac; done\n'
	'%s\nf="%s/${url##*/}"\n[ -f "$f" ] || exit 8\ncat "$f"\n')
STRICT_BUSYBOX_WGET = ('for a in "$@"; do case $a in --help) echo "BusyBox v1.36.1 multi-call binary."; exit 0 ;;\n'
	'--tries*|-t) echo "wget: unrecognized option \'$a\'" >&2; exit 1 ;; esac; done\n'
	'url=""\nwhile [ $# -gt 0 ]; do case $1 in -O|-T) shift 2 ;; -*) shift ;; *) url=$1; shift ;; esac; done\n'
	'f="%s/${url##*/}"\n[ -f "$f" ] || exit 8\ncat "$f"\n')


def test_gnu_wget_tries_each_file_once(box, tmp_path):
	"""GNU wget tries 20 times by default; with -T 120 a server that does not answer kept the run (and its lock) for
	about 40 minutes. Every call has --tries=1."""
	if box["shell"] == "busybox":
		pytest.skip("busybox sh runs its own wget applet, not the fake one in PATH")
	openpli92(box)
	serve = lists_dir(box, all_new(), name="serve")
	env = limited_env(box, tmp_path, {"wget": GNU_WGET % (tmp_path, "", serve)})
	r = run_limited(box, env)
	assert r.returncode == 0 and "matches SHA256SUMS" in r.stdout, r.stdout + r.stderr
	calls = (tmp_path / "wget-args").read_text().splitlines()
	assert calls and all("--tries=1" in c for c in calls), calls


def test_busybox_wget_gets_no_tries_option(box, tmp_path):
	"""BusyBox wget has no --tries (and tries once): the option would make every download fail."""
	if box["shell"] == "busybox":
		pytest.skip("busybox sh runs its own wget applet, not the fake one in PATH")
	openpli92(box)
	serve = lists_dir(box, all_new(), name="serve")
	env = limited_env(box, tmp_path, {"wget": STRICT_BUSYBOX_WGET % serve})
	r = run_limited(box, env, "-k")
	assert r.returncode == 0 and "matches SHA256SUMS" in r.stdout, r.stdout + r.stderr


@pytest.mark.parametrize("form", ["coreutils", "old-busybox", "none"])
def test_a_server_that_does_not_answer_ends_the_run_in_time(box, tmp_path, form):
	"""A wget that hangs is stopped after SATUPD_DL_TIMEOUT seconds by timeout (both forms: `timeout N` and the -t N of
	BusyBox before 1.30), the run fails with the reason and leaves no lock; without timeout the run still works."""
	if box["shell"] == "busybox":
		pytest.skip("busybox sh runs its own wget and timeout applets, not the fake ones in PATH")
	openpli92(box)
	serve = lists_dir(box, all_new(), name="serve")
	hang = "exec sleep 30" if form != "none" else ""
	programs = {"wget": GNU_WGET % (tmp_path, hang, serve), "sleep": 'exec %s "$@"\n' % shutil.which("sleep")}
	real = shutil.which("timeout")
	if form == "coreutils":
		programs["timeout"] = 'exec %s "$@"\n' % real
	elif form == "old-busybox":
		programs["timeout"] = ('[ "$1" = -t ] || { echo "timeout: can\'t execute \'$1\'" >&2; exit 127; }\n'
			'n=$2; shift 2\nexec %s "$n" "$@"\n' % real)
	env = limited_env(box, tmp_path, programs)
	env["SATUPD_DL_TIMEOUT"] = "2"
	r = subprocess.run(shell_cmd(box["shell"]) + ["-c", NO_COMMAND, str(SCRIPT)], capture_output=True, text=True,
		env=env, timeout=25)
	if form == "none":
		assert r.returncode == 0, r.stdout + r.stderr
		return
	assert r.returncode == 1 and "no answer" in r.stdout and "2 seconds" in r.stdout, r.stdout + r.stderr
	assert not list((tmp_path / "tmpfs").iterdir())  # lock and download gone
	assert not (box["root"] / "etc" / "enigma2" / "satellites.xml").exists()


@pytest.mark.parametrize("downloader", ["wget", "curl"])
def test_a_server_that_does_not_answer_is_waited_for_once(box, tmp_path, downloader):
	"""The index (index.json) comes first: a server that does not answer it is not asked again for the list, so the run
	ends after one download timeout, not two (with the default 150 seconds the run took about 300)."""
	if box["shell"] == "busybox":
		pytest.skip("busybox sh runs its own wget and timeout applets, not the fake ones in PATH")
	openpli92(box)
	serve = lists_dir(box, all_new(), name="serve")
	if downloader == "wget":
		programs = {"wget": GNU_WGET % (tmp_path, "exec sleep 30", serve), "timeout": 'exec %s "$@"\n' % shutil.which("timeout"),
			"sleep": 'exec %s "$@"\n' % shutil.which("sleep")}
	else:
		programs = {"curl": 'echo "$*" >> "%s/curl-args"\nexit 28\n' % tmp_path}
	env = limited_env(box, tmp_path, programs)
	env["SATUPD_DL_TIMEOUT"] = "3"
	env["SATUPD_DOWNLOADER"] = downloader
	start = time.monotonic()
	r = subprocess.run(shell_cmd(box["shell"]) + ["-c", NO_COMMAND, str(SCRIPT), "-u", "http://192.0.2.1/lists"],
		capture_output=True, text=True, env=env, timeout=40)
	took = time.monotonic() - start
	calls = (tmp_path / ("%s-args" % downloader)).read_text().splitlines()
	assert r.returncode == 1 and "no answer" in r.stdout, r.stdout + r.stderr
	assert len(calls) == 1 and calls[0].rstrip().endswith("index.json"), calls
	if downloader == "wget":
		assert took < 5.5, took
	assert not list((tmp_path / "tmpfs").iterdir())


# The watcher of BusyBox timeout: a process of its own that looks once a second whether the command still runs, with every
# open file of the caller. This stand-in stays 3 seconds, so the test does not depend on the moment.
WATCHED_TIMEOUT = ('case $1 in -*) echo "timeout: unrecognized option \'$1\'" >&2; exit 1 ;; esac\n'
	'shift\n%s 3 < /dev/null > /dev/null 2>&1 &\nexec "$@"\n')


@pytest.mark.parametrize("form", ["stand-in", "busybox"])
def test_the_lock_of_the_plugin_is_free_as_soon_as_a_run_with_a_download_ends(box, tmp_path, form):
	"""The watcher of BusyBox timeout kept the lock of the plugin (fd 9) for up to a second after the run: a restore right
	after an update, or the plugin in that second, was refused as "another run is busy"."""
	if box["shell"] == "busybox":
		pytest.skip("busybox sh runs its own wget applet, not the fake one in PATH")
	if not shutil.which("flock") or (form == "busybox" and not shutil.which("busybox")):
		pytest.skip("no flock or no BusyBox on this system")
	openpli92(box)
	lock = box["root"] / "etc" / "enigma2" / "channellistsupdate" / "lock"
	lock.parent.mkdir(parents=True)
	serve = lists_dir(box, all_new(), name="serve")
	timeout = WATCHED_TIMEOUT % shutil.which("sleep") if form == "stand-in" else (
		# the command with its path: some builds of BusyBox else start their own wget, not the fake one in PATH
		'case $1 in -*) exec %s timeout "$@" ;; esac\nn=$1; c=$2; shift 2\nexec %s timeout "$n" "%s/$c" "$@"\n'
		% (shutil.which("busybox"), shutil.which("busybox"), tmp_path / "limited-bin"))
	env = limited_env(box, tmp_path, {"wget": GNU_WGET % (tmp_path, "", serve), "timeout": timeout,
		"flock": 'exec %s "$@"\n' % shutil.which("flock")})
	# into a file: the watcher also has the output, and reading a pipe to its end would wait for it
	said = tmp_path / "said"
	for command in ("update", "restore"):
		with open(said, "w") as out:
			code = subprocess.run(shell_cmd(box["shell"]) + ["-c", NO_COMMAND, str(SCRIPT), command], stdout=out,
				stderr=subprocess.STDOUT, env=env).returncode
		assert code == 0 and "busy" not in said.read_text(), (command, said.read_text())
	assert (tmp_path / "wget-args").exists() and lock.exists()


def test_a_real_wget_against_a_server_that_never_answers(box, tmp_path):
	"""The real wget of the test system (GNU wget on the CI runners) against a local server
	that accepts the connection and never answers: the run ends after SATUPD_DL_TIMEOUT seconds with the reason, and
	the lock is gone (a second run is not "busy")."""
	import socket
	if not shutil.which("wget"):
		pytest.skip("no wget on this system")
	oea(box)
	srv = socket.socket()
	srv.bind(("127.0.0.1", 0))
	srv.listen(8)
	url = "http://127.0.0.1:%d/lists" % srv.getsockname()[1]
	try:
		env = base_env(box, SATUPD_DOWNLOADER="wget", SATUPD_DL_TIMEOUT="3")
		for _ in range(2):
			r = subprocess.run(shell_cmd(box["shell"]) + [str(SCRIPT), "-k", "-u", url], capture_output=True, text=True,
				env=env, timeout=40)
			assert r.returncode == 1 and "busy" not in r.stdout, r.stdout + r.stderr
			assert "no answer" in r.stdout or "failed" in r.stdout, r.stdout
	finally:
		srv.close()
	assert not list((box["tmp"] / "tmpfs").iterdir())


# --- the default source answers 404 (its lists moved): the message says what to do -------------------------------------

@pytest.mark.parametrize("downloader", ["curl", "wget"])
def test_an_error_of_the_default_source_names_a_source_of_your_own(box, tmp_path, downloader):
	"""The error of the default source names -u, URL= in the settings file and -s; an address of your own gets the short message."""
	if box["shell"] == "busybox":
		pytest.skip("busybox sh runs its own wget applet, not the fake one in PATH")
	oea(box)
	bin_dir = tmp_path / "bin"
	bin_dir.mkdir()
	body = {"curl": "exit 22\n",
		"wget": 'for a in "$@"; do case $a in --help) echo "GNU Wget 1.21.4"; exit 0 ;; esac; done\nexit 8\n'}[downloader]
	(bin_dir / downloader).write_text("#!/bin/sh\n" + body)
	(bin_dir / downloader).chmod(0o755)
	env = base_env(box, PATH=f"{bin_dir}:{os.environ.get('PATH', '/usr/bin:/bin')}", SATUPD_DOWNLOADER=downloader)
	r = subprocess.run(shell_cmd(box["shell"]) + [str(SCRIPT)], capture_output=True, text=True, env=env)
	assert r.returncode == 1 and "default source" in r.stdout and "not public" not in r.stdout, r.stdout
	assert "-u URL" in r.stdout and "URL=" in r.stdout and "-s DIR" in r.stdout, r.stdout
	r = subprocess.run(shell_cmd(box["shell"]) + [str(SCRIPT), "-u", "https://example.org/lists"], capture_output=True,
		text=True, env=env)
	assert r.returncode == 1 and "the server answered with an error" in r.stdout, r.stdout
	assert "default source" not in r.stdout, r.stdout


# --- the CA bundle of the image is passed on (NI and Tango's Neutrino: curl error 60 without it) ----------------------

@pytest.mark.parametrize("downloader", ["curl", "wget"])
def test_the_ca_bundle_of_the_image_is_given_to_the_downloader(box, tmp_path, downloader):
	"""NI-Neutrino has /etc/ssl/certs/ca-certificates.crt but no /etc/ssl/cert.pem and no hash links: curl's default
	store found no issuer (error 60). The bundle is passed with --cacert (curl) or --ca-certificate (GNU wget);
	SATUPD_CA=none leaves it to the default store."""
	if box["shell"] == "busybox":
		pytest.skip("busybox sh runs its own wget applet, not the fake one in PATH")
	openpli92(box)
	serve = lists_dir(box, all_new(), name="serve")
	bundle = tmp_path / "ca-certificates.crt"
	bundle.write_text("-----BEGIN CERTIFICATE-----\n")
	calls = tmp_path / "calls"
	if downloader == "curl":
		body = ('echo "$*" >> "%s"\nout=""; url=""\nwhile [ $# -gt 0 ]; do case $1 in -o) out=$2; shift 2 ;; '
			'--max-time|--max-filesize|--cacert) shift 2 ;; -*) shift ;; *) url=$1; shift ;; esac; done\n'
			'f="%s/${url##*/}"\n[ -f "$f" ] || exit 22\ncat "$f" > "$out"\n' % (calls, serve))
	else:
		body = GNU_WGET.replace('"%s/wget-args"', '"%s"') % (calls, "", serve)
	for ca, expected in ((str(bundle), {"curl": f"--cacert {bundle}", "wget": f"--ca-certificate={bundle}"}[downloader]),
			("none", None)):
		calls.unlink(missing_ok=True)
		bin_dir = tmp_path / f"bin-{downloader}-{'none' if ca == 'none' else 'ca'}"
		bin_dir.mkdir()
		(bin_dir / downloader).write_text(f"#!{shutil.which('dash') or '/bin/sh'}\n" + body)
		(bin_dir / downloader).chmod(0o755)
		env = base_env(box, PATH=f"{bin_dir}:{os.environ.get('PATH', '/usr/bin:/bin')}", SATUPD_DOWNLOADER=downloader, SATUPD_CA=ca)
		r = subprocess.run(shell_cmd(box["shell"]) + [str(SCRIPT), "-n"], capture_output=True, text=True, env=env)
		assert r.returncode == 0, r.stdout + r.stderr
		made = calls.read_text().splitlines()
		assert made, r.stdout
		if expected:
			assert all(expected in line for line in made), made
		else:
			assert not any("--cacert" in line or "--ca-certificate" in line for line in made), made


def test_cron_on_an_image_with_crontab_but_without_its_folder_says_cron_is_not_available(box):
	"""OpenPLi 7.3 has the crontab applet but no crond and no crontabs folder: "crontab: can't change directory to
	'/etc/cron/crontabs'" and "could not write the crontab". The message now says what it means and what to do."""
	fake = box["tmp"] / "fakecrontab"
	fake.write_text("#!/bin/sh\nif [ \"$1\" = -l ]; then echo \"crontab: can't change directory to '/etc/cron/crontabs'\" >&2; exit 1; fi\n"
		"cat > /dev/null\necho \"crontab: can't change directory to '/etc/cron/crontabs'\" >&2\nexit 1\n")
	fake.chmod(0o755)
	box["crontab"] = fake
	r = run(box, "cron")
	assert r.returncode == 1 and "cron is not available on this image" in r.stdout and "/etc/cron/crontabs" in r.stdout, r.stdout
	assert "by hand" in r.stdout
	# another failure keeps the short message, with what crontab said
	fake.write_text("#!/bin/sh\nif [ \"$1\" = -l ]; then exit 0; fi\ncat > /dev/null\necho 'crontab: disk full' >&2\nexit 1\n")
	r = run(box, "cron")
	assert r.returncode == 1 and "could not write the crontab" in r.stdout and "disk full" in r.stdout, r.stdout


def test_the_weekly_job_of_a_script_that_is_not_executable_runs_it_with_sh(box):
	"""Saved without chmod 755 and started with "sh": cron could not run it, every week again, without a word."""
	store = fake_crontab(box)
	script = copy_as(box, "clu.sh")
	script.chmod(0o644)
	assert run(box, "cron", script=script).returncode == 0
	job = store.read_text().splitlines()
	assert len(job) == 1 and f" * * {job[0].split()[4]} /bin/sh {script} -q " in job[0], job
	script.chmod(0o755)
	assert run(box, "cron", script=script).returncode == 0
	job = store.read_text().splitlines()
	assert len(job) == 1 and f" * * {job[0].split()[4]} {script} -q " in job[0], job
	assert run(box, "uncron", script=script).returncode == 0 and store.read_text().strip() == ""
