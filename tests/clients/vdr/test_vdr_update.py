"""clients/vdr/channel-lists-update-vdr.sh: channels.conf files of the results branch into VDR's channels.conf, run with
sh, dash and BusyBox sh against a fake results folder (a local copy, -s) and a fake systemctl."""
import hashlib
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from dvbgen.formats import vdr

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "clients" / "vdr" / "channel-lists-update-vdr.sh"
LIB = ROOT / "clients" / "shell" / "lists-common.sh"
EXPECTED = ROOT / "tests" / "data" / "vdr" / "expected"
SHELLS = [s for s in ("sh", "dash", "busybox") if shutil.which(s)]
SERVICES = (":19.2E\n"
	"Das Erste HD;ARD:11494:HC23M5O0P0S1:S19.2E:22000:0:0:0:0:10301:1:1019:0\n"
	"ZDF HD;ZDF:11362:HC23M5O0P0S1:S19.2E:22000:0:0:0:0:11110:1:1011:0\n")
OLD = ":Mine\nMy channel;Me:12188:HC34M2S0:S19.2E:27500:101:102:0:0:1:1:1:0\n"


def shell_cmd(shell):
	return ["busybox", "sh"] if shell == "busybox" else [shell]


def sums(folder, names):
	lines = [f"{hashlib.sha256((folder / n).read_bytes()).hexdigest()}  {n}" for n in names]
	(folder / "SHA256SUMS").write_text("\n".join(lines) + "\n")


def results(path):
	"""A fake results branch: formats/vdr/ from the golden files, a services group, both SHA256SUMS."""
	fmt = path / "formats" / "vdr"
	shutil.copytree(EXPECTED, fmt)
	sums(fmt, sorted(str(p.relative_to(fmt)).replace("\\", "/") for p in fmt.rglob("*") if p.is_file()))
	group = path / "services" / "satellites" / "19.2e"
	group.mkdir(parents=True)
	(group / "channels.conf").write_text(SERVICES)
	(group / "services.json").write_text("{}")
	sums(path, ["services/satellites/19.2e/channels.conf", "services/satellites/19.2e/services.json"])
	return path


def run(tmp_path, *args, shell="sh", systemctl=None, env_extra=None):
	env = {"PATH": "/usr/bin:/bin", "SATUPD_LOG": str(tmp_path / "log"), "SATUPD_TMP": str(tmp_path),
		"SATUPD_SYSTEMCTL": systemctl or str(tmp_path / "no-systemctl")}
	env.update(env_extra or {})
	return subprocess.run(shell_cmd(shell) + [str(SCRIPT), *args], capture_output=True, text=True, env=env)


def fake_systemctl(tmp_path, active=True):
	"""A systemctl that knows the unit vdr and writes what it is asked to tmp_path/systemctl.log."""
	state = tmp_path / "vdr-active"
	if active:
		state.write_text("1")
	path = tmp_path / "systemctl"
	path.write_text(f"""#!/bin/sh
echo "$*" >> {tmp_path}/systemctl.log
case $1 in
	cat) exit 0 ;;
	is-active) [ -f {state} ] && {{ [ "$2" = --quiet ] || echo active; exit 0; }}; [ "$2" = --quiet ] || echo inactive; exit 3 ;;
	stop) rm -f {state}; exit 0 ;;
	start) echo 1 > {state}; exit 0 ;;
esac
""")
	path.chmod(0o755)
	return str(path)


@pytest.mark.parametrize("shell", SHELLS)
def test_list_and_install_replace_with_systemd(tmp_path, shell):
	src = results(tmp_path / "results")
	conf = tmp_path / "channels.conf"
	conf.write_text(OLD)
	r = run(tmp_path, "-s", str(src), "-c", str(conf), "list", shell=shell)
	assert r.returncode == 0, r.stdout + r.stderr
	assert "dvb-s/Astra-1N-1P-19.2E.conf" in r.stdout and "services/satellites/19.2e/channels.conf" in r.stdout
	systemctl = fake_systemctl(tmp_path)
	r = run(tmp_path, "-s", str(src), "-c", str(conf), "install", "Astra-1N-1P", "dvb-c/nl-Ziggo", shell=shell, systemctl=systemctl)
	assert r.returncode == 0, r.stdout + r.stderr
	expected = (EXPECTED / "dvb-s" / "Astra-1N-1P-19.2E.conf").read_text() + (EXPECTED / "dvb-c" / "nl-Ziggo.conf").read_text()
	assert conf.read_text() == expected and vdr.validate(conf.read_text()) == []
	backups = list(tmp_path.glob("channels.conf.*.bak"))
	assert len(backups) == 1 and backups[0].read_text() == OLD
	assert (tmp_path / "systemctl.log").read_text().splitlines()[-2:] == ["stop vdr", "start vdr"]
	assert "1 -> 8 channels (replace)" in r.stdout and "svdrpsend LSTC" in r.stdout
	# the same again: unchanged, VDR is not stopped
	r = run(tmp_path, "-s", str(src), "-c", str(conf), "install", "Astra-1N-1P", "dvb-c/nl-Ziggo", shell=shell, systemctl=systemctl)
	assert r.returncode == 0 and "is unchanged" in r.stdout
	assert (tmp_path / "systemctl.log").read_text().count("stop vdr") == 1


@pytest.mark.parametrize("shell", SHELLS)
def test_append_adds_only_new_channel_ids(tmp_path, shell):
	src = results(tmp_path / "results")
	conf = tmp_path / "channels.conf"
	conf.write_text(OLD + SERVICES.splitlines()[1] + "\n")
	r = run(tmp_path, "-s", str(src), "-c", str(conf), "-m", "append", "-R", "none", "install",
		"services/satellites/19.2e/", shell=shell)
	assert r.returncode == 0, r.stdout + r.stderr
	assert conf.read_text() == OLD + SERVICES.splitlines()[1] + "\n:19.2E\n" + SERVICES.splitlines()[2] + "\n"
	r = run(tmp_path, "-s", str(src), "-c", str(conf), "-m", "append", "-R", "none", "install", "services/satellites/19.2e/",
		shell=shell)
	assert "is unchanged" in r.stdout


def test_dry_run_and_restore(tmp_path):
	src = results(tmp_path / "results")
	conf = tmp_path / "channels.conf"
	conf.write_text(OLD)
	r = run(tmp_path, "-s", str(src), "-c", str(conf), "-n", "-R", "none", "install", "uk-Winter_Hill")
	assert r.returncode == 0 and "would go from 1 to 3 channels" in r.stdout and conf.read_text() == OLD
	r = run(tmp_path, "-s", str(src), "-c", str(conf), "-R", "none", "install", "uk-Winter_Hill")
	assert r.returncode == 0 and conf.read_text() == (EXPECTED / "dvb-t" / "uk-Winter_Hill.conf").read_text()
	r = run(tmp_path, "-c", str(conf), "-R", "none", "restore")
	assert r.returncode == 0, r.stdout + r.stderr
	assert conf.read_text() == OLD
	r = run(tmp_path, "-c", str(conf), "-R", "none", "status")
	assert "channels:      1" in r.stdout


def test_refused_without_a_change(tmp_path):
	src = results(tmp_path / "results")
	conf = tmp_path / "channels.conf"
	conf.write_text(OLD)
	# a file that does not match its checksum
	path = src / "formats" / "vdr" / "dvb-c" / "nl-Ziggo.conf"
	path.write_text(path.read_text().replace("M256", "M64"))
	r = run(tmp_path, "-s", str(src), "-c", str(conf), "-R", "none", "install", "dvb-c/nl-Ziggo")
	assert r.returncode == 1 and "checksum does not match" in r.stdout and conf.read_text() == OLD
	# a name that matches more than one file, or none
	r = run(tmp_path, "-s", str(src), "-c", str(conf), "-R", "none", "install", "Ziggo")
	assert r.returncode == 1 and "matches 2 files" in r.stdout
	r = run(tmp_path, "-s", str(src), "-c", str(conf), "-R", "none", "install", "nothing-like-this")
	assert r.returncode == 1 and "no VDR file matches" in r.stdout
	assert not list(tmp_path.glob("channels.conf.*.bak"))


def test_content_check_without_sums(tmp_path):
	src = tmp_path / "unpacked"
	shutil.copytree(EXPECTED, src)  # an unpacked vdr.tar.gz: no SHA256SUMS
	conf = tmp_path / "channels.conf"
	conf.write_text(OLD)
	r = run(tmp_path, "-s", str(src), "-c", str(conf), "-R", "none", "install", "be-Telenet")
	assert r.returncode == 0 and "only the content check" in r.stdout
	(src / "dvb-c" / "be-Telenet.conf").write_text("# comment\n" + (EXPECTED / "dvb-c" / "be-Telenet.conf").read_text())
	conf.write_text(OLD)
	r = run(tmp_path, "-s", str(src), "-c", str(conf), "-R", "none", "install", "be-Telenet")
	assert r.returncode == 1 and "VDR needs 13" in r.stdout and conf.read_text() == OLD


def test_a_running_vdr_without_systemd_is_not_overwritten(tmp_path):
	src = results(tmp_path / "results")
	conf = tmp_path / "channels.conf"
	conf.write_text(OLD)
	bin_dir = tmp_path / "bin"
	bin_dir.mkdir()
	(bin_dir / "pidof").write_text("#!/bin/sh\n[ \"$1\" = vdr ] && echo 4711\n")
	(bin_dir / "pidof").chmod(0o755)
	env = {"PATH": f"{bin_dir}:/usr/bin:/bin"}
	r = run(tmp_path, "-s", str(src), "-c", str(conf), "-R", "none", "install", "be-Telenet", env_extra=env)
	assert r.returncode == 1 and "stop VDR first" in r.stdout and conf.read_text() == OLD
	r = run(tmp_path, "-s", str(src), "-c", str(conf), "-R", "none", "-f", "install", "be-Telenet", env_extra=env)
	assert r.returncode == 0


def test_a_hangup_while_the_work_folder_is_made_leaves_none(tmp_path):
	"""The signal comes when the folder is there, but the script does not know that yet."""
	bin_dir, tmpfs = tmp_path / "bin", tmp_path / "tmpfs"
	bin_dir.mkdir()
	tmpfs.mkdir()
	(bin_dir / "mktemp").write_text(f'#!/bin/sh\n{shutil.which("mktemp")} "$@"; rc=$?\nkill -HUP $PPID\nexit $rc\n')
	(bin_dir / "mktemp").chmod(0o755)
	run(tmp_path, "list", env_extra={"PATH": f"{bin_dir}:{os.environ['PATH']}", "SATUPD_TMP": str(tmpfs)})
	assert [p.name for p in tmpfs.iterdir()] == []


def test_usage():
	r = subprocess.run(["sh", str(SCRIPT)], capture_output=True, text=True)
	assert r.returncode == 2 and "install NAME" in r.stdout
	r = subprocess.run(["sh", str(SCRIPT), "-m", "merge", "list"], capture_output=True, text=True)
	assert r.returncode == 2


def test_shellcheck_when_installed():
	if not shutil.which("shellcheck"):
		pytest.skip("shellcheck not installed (the lint job runs it)")
	r = subprocess.run(["shellcheck", "-x", str(SCRIPT)], capture_output=True, text=True)
	assert r.returncode == 0, r.stdout
	assert "clients/vdr/channel-lists-update-vdr.sh" in (ROOT / ".github" / "workflows" / "tests.yml").read_text()


@pytest.mark.skipif(not shutil.which("curl"), reason="curl not installed")
def test_download_with_curl(tmp_path):
	"""The download path (-u) with curl and file:// URLs: both SHA256SUMS as the index, the checksum required."""
	src = results(tmp_path / "results")
	conf = tmp_path / "channels.conf"
	conf.write_text(OLD)
	url = f"file://{src}"
	r = run(tmp_path, "-u", url, "-c", str(conf), "-R", "none", "install", "19.2e/channels.conf", "be-Telenet")
	assert r.returncode == 0, r.stdout + r.stderr
	assert conf.read_text() == SERVICES + (EXPECTED / "dvb-c" / "be-Telenet.conf").read_text()
	(src / "formats" / "vdr" / "SHA256SUMS").write_text("")
	r = run(tmp_path, "-u", url, "-c", str(conf), "-R", "none", "install", "be-Telenet")
	assert r.returncode == 1 and "no VDR file matches" in r.stdout  # without SHA256SUMS the branch offers nothing


def test_the_default_source_that_is_not_public_yet_names_a_source_of_your_own(tmp_path):
	"""raw.githubusercontent.com answers 404 for the default source until the repository is public."""
	bin_dir = tmp_path / "bin"
	bin_dir.mkdir()
	(bin_dir / "curl").write_text("#!/bin/sh\nexit 22\n")
	(bin_dir / "curl").chmod(0o755)
	r = run(tmp_path, "list", env_extra={"PATH": f"{bin_dir}:/usr/bin:/bin"})
	assert r.returncode == 1 and "its lists moved" in r.stdout and "-u URL" in r.stdout and "-s DIR" in r.stdout, r.stdout
	r = run(tmp_path, "-u", "https://example.org/results", "list", env_extra={"PATH": f"{bin_dir}:/usr/bin:/bin"})
	assert r.returncode == 1 and "its lists moved" not in r.stdout, r.stdout


def fake_wget(tmp_path, banner):
	"""A wget that serves file:// URLs to -O and says it is GNU or BusyBox wget (--help); its calls go to wget-calls."""
	bin_dir = tmp_path / "bin"
	bin_dir.mkdir(exist_ok=True)
	calls = tmp_path / "wget-calls"
	(bin_dir / "wget").write_text(
		f'#!/bin/sh\nfor a in "$@"; do case $a in --help) echo "{banner}"; exit 0 ;; esac; done\necho "$*" >> "{calls}"\n'
		'out=""; url=""\nwhile [ $# -gt 0 ]; do case $1 in -O) out=$2; shift 2 ;; -T) shift 2 ;; -*) shift ;; *) url=$1; shift ;; esac; done\n'
		'f=${url#file://}\n[ -f "$f" ] || exit 8\nif [ "$out" = - ]; then cat "$f"; else cat "$f" > "$out"; fi\n')
	(bin_dir / "wget").chmod(0o755)
	return {"PATH": f"{bin_dir}:/usr/bin:/bin", "SATUPD_DOWNLOADER": "wget"}, calls


@pytest.mark.parametrize("shell", [s for s in SHELLS if s != "busybox"])  # busybox sh runs its own wget applet
def test_download_with_gnu_wget(tmp_path, shell):
	"""-u with GNU wget: it checks certificates, so no -k; it tries once (--tries=1) instead of its default 20 times."""
	src = results(tmp_path / "results")
	conf = tmp_path / "channels.conf"
	conf.write_text(OLD)
	env, calls = fake_wget(tmp_path, "GNU Wget 1.21.4, a non-interactive network retriever.")
	r = run(tmp_path, "-u", f"file://{src}", "-c", str(conf), "-R", "none", "install", "be-Telenet", shell=shell, env_extra=env)
	assert r.returncode == 0, r.stdout + r.stderr
	assert conf.read_text() == (EXPECTED / "dvb-c" / "be-Telenet.conf").read_text()
	assert "--tries=1" in calls.read_text() and "without a certificate check" not in r.stdout


@pytest.mark.parametrize("shell", [s for s in SHELLS if s != "busybox"])
def test_busybox_wget_needs_k(tmp_path, shell):
	"""BusyBox wget can not check the certificate of the server: refused without -k, with -k downloaded and said so."""
	src = results(tmp_path / "results")
	conf = tmp_path / "channels.conf"
	conf.write_text(OLD)
	env, calls = fake_wget(tmp_path, "BusyBox v1.36.1 (2026-01-01) multi-call binary.")
	args = ["-u", f"file://{src}", "-c", str(conf), "-R", "none", "install", "be-Telenet"]
	r = run(tmp_path, *args, shell=shell, env_extra=env)
	assert r.returncode == 1 and "can not check the certificate" in r.stdout, r.stdout
	assert conf.read_text() == OLD
	r = run(tmp_path, "-k", *args, shell=shell, env_extra=env)
	assert r.returncode == 0 and conf.read_text() == (EXPECTED / "dvb-c" / "be-Telenet.conf").read_text(), r.stdout
	assert "--tries" not in calls.read_text()  # BusyBox wget has no such option


# --- the BusyBox of NI-Neutrino and OpenPLi 9.2: an ash without the command builtin, a head without -c -------------------

NO_COMMAND = 'command() { echo "sh: command: not found" >&2; return 127; }; . "$0"'


def minimal_tools(tmp_path):
	"""A PATH with the usual tools, but a head that refuses -c (as BusyBox head of OpenPLi 9.2) and no sha256sum."""
	bin_dir = tmp_path / "min-bin"
	bin_dir.mkdir()
	sh = shutil.which("dash") or "/bin/sh"
	for tool in ("awk", "sed", "grep", "tail", "wc", "date", "cat", "cmp", "cp", "mv", "rm", "chmod", "sync", "mktemp",
			"dirname", "basename", "tr", "mkdir", "rmdir", "ls", "sort", "dd", "openssl", "sh", "dash", "busybox", "md5sum",
			"cut", "uniq", "touch", "sleep", "head", "expr", "printf", "id", "ln", "find", "xargs", "comm", "tee"):
		where = shutil.which(tool)
		if where and tool != "head":
			(bin_dir / tool).symlink_to(where)
	(bin_dir / "head").write_text(
		'#!%s\nfor a in "$@"; do case $a in -c*) echo "head: invalid option -- \'c\'" >&2; exit 1 ;; esac; done\n'
		'exec %s "$@"\n' % (sh, shutil.which("head")))
	(bin_dir / "head").chmod(0o755)
	return bin_dir


@pytest.mark.parametrize("shell", SHELLS)
def test_a_shell_without_command_and_a_head_without_c(tmp_path, shell):
	"""The VDR script uses neither `command -v` nor `head -c`: it installs, says unchanged and restores with them gone."""
	text = SCRIPT.read_text() + LIB.read_text()
	assert "head -c" not in text and "command -v" not in text
	src = results(tmp_path / "results")
	conf = tmp_path / "channels.conf"
	conf.write_text(OLD)
	bin_dir = minimal_tools(tmp_path)
	env = {"PATH": str(bin_dir), "SATUPD_LOG": str(tmp_path / "log"), "SATUPD_TMP": str(tmp_path),
		"SATUPD_SYSTEMCTL": str(tmp_path / "no-systemctl")}

	def vdr_run(*args):
		return subprocess.run(shell_cmd(shell) + ["-c", NO_COMMAND, str(SCRIPT), *args], capture_output=True, text=True, env=env)

	r = vdr_run("-s", str(src), "-c", str(conf), "-R", "none", "install", "be-Telenet")
	assert r.returncode == 0, r.stdout + r.stderr
	assert "command: not found" not in r.stderr and "invalid option" not in r.stderr, r.stderr
	assert conf.read_text() == (EXPECTED / "dvb-c" / "be-Telenet.conf").read_text()
	r = vdr_run("-s", str(src), "-c", str(conf), "-R", "none", "install", "be-Telenet")
	assert r.returncode == 0 and "is unchanged" in r.stdout, r.stdout + r.stderr
	r = vdr_run("-c", str(conf), "-R", "none", "restore")
	assert r.returncode == 0 and conf.read_text() == OLD, r.stdout + r.stderr


# --- the files of a country -----------------------------------------------------------------------------------------------

def country_results(tmp_path):
	"""results() with a second Dutch terrestrial file that repeats a transponder of the first."""
	src = results(tmp_path / "results")
	fmt = src / "formats" / "vdr"
	(fmt / "dvb-t" / "nl-all.conf").write_text(":All (NL)\n474 MHz;All (NL):474000:B8S0:T:0:0:0:0:0:257:0:0:0\n"
		"482 MHz;All (NL):482000:B8S0:T:0:0:0:0:0:257:0:0:0\n")
	(fmt / "dvb-t" / "nl-area.conf").write_text(":Area\n474 MHz;Area:474000:B8S0:T:0:0:0:0:0:257:0:0:0\n"
		"490 MHz;Area:490000:B8S0:T:0:0:0:0:0:257:0:0:0\n")
	(fmt / "dvb-t" / "nl-same.conf").write_text(":Same\n474 MHz;Same:474000:B8S0:T:0:0:0:0:0:257:0:0:0\n")
	sums(fmt, sorted(str(p.relative_to(fmt)) for p in fmt.rglob("*.conf")))
	return src


@pytest.mark.parametrize("shell", SHELLS)
def test_install_a_country(tmp_path, shell):
	src = country_results(tmp_path)
	conf = tmp_path / "channels.conf"
	conf.write_text(OLD)
	args = ["-s", str(src), "-c", str(conf), "-R", "none"]
	r = run(tmp_path, *args, "list", "--country", "nl", shell=shell)
	names = r.stdout.split()
	assert r.returncode == 0 and "dvb-c/nl-Ziggo.conf" in names and "dvb-t/nl-area.conf" in names, r.stdout
	assert all(n.startswith(("dvb-c/nl-", "dvb-t/nl-")) for n in names)
	assert run(tmp_path, *args, "list", "nl-a", "--country=nl", shell=shell).stdout.split() == ["dvb-t/nl-all.conf", "dvb-t/nl-area.conf"]
	r = run(tmp_path, *args, "install", "--country", "NL", shell=shell)
	assert r.returncode == 0, r.stdout + r.stderr
	text = conf.read_text()
	assert vdr.validate(text) == [] and (EXPECTED / "dvb-c" / "nl-Ziggo.conf").read_text() in text
	# a transponder of two files goes in once, a file that adds nothing leaves no group line
	assert text.count(":474000:") == 1 and ":Area\n490 MHz;Area" in text and ":Same" not in text and "My channel" not in text
	assert "is unchanged" in run(tmp_path, *args, "install", "--country", "nl", shell=shell).stdout


@pytest.mark.parametrize("shell", SHELLS)
def test_several_countries_append_and_a_name(tmp_path, shell):
	src = country_results(tmp_path)
	conf = tmp_path / "channels.conf"
	conf.write_text(OLD)
	r = run(tmp_path, "--country", "gb,nl", "-s", str(src), "-c", str(conf), "-R", "none", "-m", "append", "install",
		"be-Telenet", shell=shell)
	assert r.returncode == 0, r.stdout + r.stderr
	text = conf.read_text()
	assert text.startswith(OLD) and vdr.validate(text) == []
	for part in ("dvb-t/uk-Winter_Hill.conf: ", "dvb-c/be-Telenet.conf: ", "dvb-t/nl-all.conf: "):  # GB is uk in the names
		assert part in r.stdout, r.stdout


@pytest.mark.parametrize("shell", SHELLS)
def test_country_auto_is_the_time_zone(tmp_path, shell):
	src = country_results(tmp_path)
	root = tmp_path / "root"
	(root / "etc").mkdir(parents=True)
	(root / "usr" / "share" / "zoneinfo").mkdir(parents=True)
	(root / "usr" / "share" / "zoneinfo" / "zone.tab").write_text("NL\t+5222+00454\tEurope/Amsterdam\n")
	env = {"SATUPD_ROOT": str(root)}
	r = run(tmp_path, "-s", str(src), "list", "--country", "auto", shell=shell, env_extra=env)
	assert r.returncode == 1 and "none set" in r.stdout
	(root / "etc" / "localtime").symlink_to("/usr/share/zoneinfo/Europe/Amsterdam")
	r = run(tmp_path, "-s", str(src), "list", "--country", "auto", shell=shell, env_extra=env)
	assert r.returncode == 0 and "auto: country nl" in r.stdout and "dvb-t/nl-all.conf" in r.stdout, r.stdout


def test_a_wrong_country_changes_nothing(tmp_path):
	src = country_results(tmp_path)
	conf = tmp_path / "channels.conf"
	conf.write_text(OLD)
	args = ["-s", str(src), "-c", str(conf), "-R", "none"]
	for country, reason in (("xx", "no cable or terrestrial file"), ("nld", "two-letter"), ("nl,x*", "two-letter"), (",", "needs a country")):
		r = run(tmp_path, *args, "install", "--country", country)
		assert r.returncode == 1 and reason in r.stdout, (country, r.stdout)
	for wrong in (["install", "--country"], ["install", "--country="], ["restore", "--country", "nl"], ["install"]):
		assert run(tmp_path, *args, *wrong).returncode == 2, wrong
	assert conf.read_text() == OLD


# --- VDR is always started again, and what the user had is never lost -----------------------------------------------------

def failing(tmp_path, name, body="exit 1\n"):
	"""PATH with a program of this name that fails (or runs body)."""
	bin_dir = tmp_path / "bin"
	bin_dir.mkdir(exist_ok=True)
	(bin_dir / name).write_text("#!/bin/sh\n" + body)
	(bin_dir / name).chmod(0o755)
	return {"PATH": f"{bin_dir}:/usr/bin:/bin"}


def systemctl_calls(tmp_path):
	log = tmp_path / "systemctl.log"
	return [c for c in log.read_text().splitlines() if c.startswith(("stop", "start"))] if log.exists() else []


NO_CP = [s for s in SHELLS if s != "busybox"]  # busybox sh runs its own applets, not the fake ones in PATH


@pytest.mark.parametrize("shell", NO_CP)
def test_vdr_starts_again_when_no_backup_can_be_made(tmp_path, shell):
	src = results(tmp_path / "results")
	conf = tmp_path / "channels.conf"
	conf.write_text(OLD)
	systemctl = fake_systemctl(tmp_path)
	# a full disk: cp leaves half a file
	env = failing(tmp_path, "cp", 'for a in "$@"; do out=$a; done\necho half > "$out"\nexit 1\n')
	r = run(tmp_path, "-s", str(src), "-c", str(conf), "install", "be-Telenet", shell=shell, systemctl=systemctl, env_extra=env)
	assert r.returncode == 1 and "nothing changed" in r.stdout and conf.read_text() == OLD, r.stdout
	assert systemctl_calls(tmp_path) == ["stop vdr", "start vdr"]
	assert sorted(p.name for p in tmp_path.glob("*channels.conf*")) == ["channels.conf"]  # no half copy to restore later


@pytest.mark.parametrize("shell", SHELLS)
def test_vdr_starts_again_after_a_hangup(tmp_path, shell):
	src = results(tmp_path / "results")
	conf = tmp_path / "channels.conf"
	conf.write_text(OLD)
	systemctl = Path(fake_systemctl(tmp_path))
	systemctl.write_text(systemctl.read_text().replace("\tstop)", "\tstop) kill -HUP $PPID;"))
	r = run(tmp_path, "-s", str(src), "-c", str(conf), "install", "be-Telenet", shell=shell, systemctl=str(systemctl))
	assert r.returncode == 1 and conf.read_text() == OLD, r.stdout
	assert systemctl_calls(tmp_path) == ["stop vdr", "start vdr"]


def test_restore_without_a_work_folder_does_not_stop_vdr(tmp_path):
	conf = tmp_path / "channels.conf"
	conf.write_text(OLD)
	(tmp_path / "channels.conf.20260101-000000.bak").write_text(OLD)
	r = run(tmp_path, "-c", str(conf), "restore", systemctl=fake_systemctl(tmp_path),
		env_extra={"SATUPD_TMP": str(tmp_path / "not-there")})
	assert r.returncode == 1 and "no temporary folder" in r.stdout
	assert systemctl_calls(tmp_path) == []


@pytest.mark.parametrize("own", ["News;Plugin:1:IPTV|S=1:I:0:0:0:0:0:1:0:0:0\nABC;ABC:533000:M8:A:0:49=2:52:0:0:3:0:1:0\n", ""],
	ids=["plugin-and-atsc", "empty"])
def test_restore_puts_every_file_of_the_user_back(tmp_path, own):
	"""channels.conf may have channels of a plugin (source I) or ATSC (A), or be empty."""
	src = results(tmp_path / "results")
	conf = tmp_path / "channels.conf"
	conf.write_text(own)
	args = ["-c", str(conf), "-R", "none"]
	assert run(tmp_path, "-s", str(src), *args, "install", "be-Telenet").returncode == 0
	r = run(tmp_path, *args, "restore")
	assert r.returncode == 0 and conf.read_text() == own, r.stdout


@pytest.mark.parametrize("shell", SHELLS)
def test_the_channels_conf_of_before_the_first_install_stays(tmp_path, shell):
	src = results(tmp_path / "results")
	conf, orig = tmp_path / "channels.conf", tmp_path / "channels.conf.orig"
	conf.write_text(OLD)
	args = ["-c", str(conf), "-R", "none"]
	for n in range(6):
		# make the backup older: six installs need not wait for six different seconds
		for b in tmp_path.glob("channels.conf.2*.bak"):
			if not b.name.startswith("channels.conf.2000"):
				b.rename(tmp_path / f"channels.conf.2000010{n + 1}-000000.bak")
		r = run(tmp_path, "-s", str(src), *args, "install", ("be-Telenet", "dvb-c/nl-Ziggo")[n % 2], shell=shell)
		assert r.returncode == 0, r.stdout
	backups = list(tmp_path.glob("channels.conf.*.bak"))
	assert len(backups) == 5 and OLD not in [b.read_text() for b in backups]
	assert orig.read_text() == OLD and str(orig) in run(tmp_path, *args, "status", shell=shell).stdout
	r = run(tmp_path, *args, "restore", "original", shell=shell)
	assert r.returncode == 0 and conf.read_text() == OLD, r.stdout
	# it is channels.conf itself now: the next install keeps what is there then
	r = run(tmp_path, *args, "restore", "original", shell=shell)
	assert r.returncode == 1 and "no original" in r.stdout and conf.read_text() == OLD
	conf.write_text(OLD + SERVICES)
	assert run(tmp_path, "-s", str(src), *args, "install", "be-Telenet", shell=shell).returncode == 0
	assert orig.read_text() == OLD + SERVICES
	assert run(tmp_path, *args, "restore", "something", shell=shell).returncode == 2


def test_two_changes_in_one_second_keep_both_backups(tmp_path):
	src = results(tmp_path / "results")
	conf = tmp_path / "channels.conf"
	conf.write_text(OLD)
	args = ["-c", str(conf), "-R", "none"]
	assert run(tmp_path, "-s", str(src), *args, "install", "be-Telenet").returncode == 0
	assert run(tmp_path, *args, "restore").returncode == 0
	assert conf.read_text() == OLD
	assert [b.read_text() for b in tmp_path.glob("channels.conf.*.bak")] == [(EXPECTED / "dvb-c" / "be-Telenet.conf").read_text()]


@pytest.mark.parametrize("shell", SHELLS)
def test_append_keeps_what_vdr_writes_when_it_stops(tmp_path, shell):
	src = results(tmp_path / "results")
	conf = tmp_path / "channels.conf"
	conf.write_text(OLD)
	new = "Found just now;Me:12188:HC34M2S0:S19.2E:27500:101:102:0:0:2:1:1:0\n"
	systemctl = Path(fake_systemctl(tmp_path))
	systemctl.write_text(systemctl.read_text().replace("\tstop)", f"\tstop) echo '{new.strip()}' >> {conf};"))
	r = run(tmp_path, "-s", str(src), "-c", str(conf), "-m", "append", "install", "be-Telenet", shell=shell, systemctl=str(systemctl))
	assert r.returncode == 0, r.stdout
	assert conf.read_text() == OLD + new + (EXPECTED / "dvb-c" / "be-Telenet.conf").read_text()


@pytest.mark.parametrize("shell", SHELLS)
def test_append_to_a_file_without_a_line_end(tmp_path, shell):
	src = results(tmp_path / "results")
	conf = tmp_path / "channels.conf"
	conf.write_text(OLD.rstrip("\n"))
	args = ["-s", str(src), "-c", str(conf), "-m", "append", "-R", "none", "install", "be-Telenet"]
	assert run(tmp_path, *args, shell=shell).returncode == 0
	assert conf.read_text() == OLD + (EXPECTED / "dvb-c" / "be-Telenet.conf").read_text()
	conf.write_text(conf.read_text().rstrip("\n"))  # nothing to add: no reason to stop VDR
	assert "is unchanged" in run(tmp_path, *args, shell=shell).stdout


def test_a_vdr_started_by_hand_next_to_a_stopped_unit_is_not_overwritten(tmp_path):
	src = results(tmp_path / "results")
	conf = tmp_path / "channels.conf"
	conf.write_text(OLD)
	env = failing(tmp_path, "pidof", '[ "$1" = vdr ] && echo 4711\n')
	args = ["-s", str(src), "-c", str(conf), "install", "be-Telenet"]
	systemctl = fake_systemctl(tmp_path, active=False)
	r = run(tmp_path, *args, systemctl=systemctl, env_extra=env)
	assert r.returncode == 1 and "stop VDR first" in r.stdout and conf.read_text() == OLD, r.stdout
	assert run(tmp_path, "-f", *args, systemctl=systemctl, env_extra=env).returncode == 0
	assert systemctl_calls(tmp_path) == []


@pytest.mark.parametrize("shell", SHELLS)
def test_a_link_stays_a_link(tmp_path, shell):
	src = results(tmp_path / "results")
	real, link = tmp_path / "etc" / "channels.conf", tmp_path / "channels.conf"
	real.parent.mkdir()
	real.write_text(OLD)
	link.symlink_to(Path("etc") / "channels.conf")
	args = ["-c", str(link), "-R", "none"]
	r = run(tmp_path, "-s", str(src), *args, "install", "be-Telenet", shell=shell)
	assert r.returncode == 0 and link.is_symlink(), r.stdout
	assert real.read_text() == (EXPECTED / "dvb-c" / "be-Telenet.conf").read_text()
	assert run(tmp_path, *args, "restore", shell=shell).returncode == 0
	assert link.is_symlink() and real.read_text() == OLD


@pytest.mark.parametrize("shell", SHELLS)
def test_a_clock_that_went_back_keeps_the_order_of_the_backups(tmp_path, shell):
	"""A box without a clock of its own starts in 1970: the backup of that run was the oldest by its name, so it was thrown
	away at once, and restore gave an older channels.conf."""
	if shell == "busybox":
		pytest.skip("busybox sh runs its own date, not the fake one in PATH")
	conf = tmp_path / "channels.conf"
	conf.write_text(OLD)
	(tmp_path / "channels.conf.orig").write_text(OLD)
	for day in range(1, 6):
		(tmp_path / f"channels.conf.2026120{day}-120000.bak").write_text(OLD.replace("My channel", f"Day {day}"))
	bin_dir = tmp_path / "bin"
	bin_dir.mkdir()
	(bin_dir / "date").write_text('#!/bin/sh\ncase $1 in *H%M%S) echo 19700101-000010 ;; *) echo "1970-01-01 00:00:10" ;; esac\n')
	(bin_dir / "date").chmod(0o755)
	src = results(tmp_path / "results")
	r = run(tmp_path, "-s", str(src), "-c", str(conf), "install", "Astra-1N-1P", shell=shell,
		env_extra={"PATH": f"{bin_dir}:/usr/bin:/bin"})
	assert r.returncode == 0, r.stdout + r.stderr
	assert len(list(tmp_path.glob("channels.conf.*.bak"))) == 5
	r = run(tmp_path, "-c", str(conf), "restore", shell=shell)
	assert r.returncode == 0 and conf.read_text() == OLD, r.stdout
