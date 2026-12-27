"""receiver: the optional update of satellites.xml from the results branch (download, checks, backups, restore)."""
import hashlib
import json
import os
import urllib.parse

import pytest

from test_receiver import PLUGIN, RECEIVER, TOKEN, load, settings

up = load("channel_lists_update_sat", os.path.join(RECEIVER, "channel_lists_update.py"))
sl = load("scanlogic_sat", os.path.join(PLUGIN, "scanlogic.py"))
DATA = os.path.join(os.path.dirname(__file__), "..", "..", "data")
with open(os.path.join(DATA, "oe-alliance-satellites.xml"), "rb") as f:
	OE = f.read()  # File created on Friday, 27th of October 2026
with open(os.path.join(DATA, "openpli-satellites.xml"), "rb") as f:
	PLI = f.read()  # File created on 2026-12-11T08:33:33


class Server:
	"""Answers the raw file requests of GitHub (contents API with Accept raw) and Forgejo (raw API)."""

	def __init__(self, body=PLI, status=200, private=False, changes=None):
		self.body, self.status, self.private, self.changes = body, status, private, changes
		self.requests = []

	def __call__(self, method, url, headers, body, timeout):
		self.requests.append((method, url, dict(headers)))
		if self.private and "Authorization" not in headers:
			return 404, b'{"message": "Not Found"}'
		if "changes.json" in url:
			return (200, self.changes) if self.changes is not None else (404, b'{"message": "Not Found"}')
		if url.split("?", 1)[0].endswith("/SHA256SUMS"):
			return sums_of(self.body)
		return self.status, self.body


def sums_of(body, name="satellites.xml"):
	"""The SHA256SUMS of the results branch, listing body as name."""
	return 200, ("%s  %s\n" % (hashlib.sha256(body).hexdigest(), name)).encode()


def raw(body):
	"""A transport that answers every file with body and SHA256SUMS with its sum."""
	return lambda method, url, *a: sums_of(body) if url.split("?", 1)[0].endswith("/SHA256SUMS") else (200, body)


def paths(tmp_path):
	"""target: /etc/enigma2/satellites.xml (absent at first), image: the image's /etc/tuxbox/satellites.xml."""
	image = tmp_path / "tuxbox" / "satellites.xml"
	image.parent.mkdir()
	image.write_bytes(OE)
	target = tmp_path / "enigma2" / "satellites.xml"
	target.parent.mkdir()
	work = tmp_path / "enigma2" / "channellistsupdate"
	return str(target), str(work), str(work / "state.json"), str(image)


def test_download_github_uses_raw_without_a_token():
	"""The download goes to raw.githubusercontent.com without the token (a public repository needs none, and it
	does not count against the API rate limit); the token is sent nowhere else than the API."""
	srv = Server()
	s = settings(upstream="org/dvbgen")
	assert up.download_satellites(s, srv) == PLI
	method, url, headers = srv.requests[0]
	assert url == "https://raw.githubusercontent.com/org/dvbgen/refs/heads/results/formats/enigma2/satellites.xml"
	assert "Authorization" not in headers and len(srv.requests) == 1


def test_a_private_repository_is_read_through_the_api_with_the_token():
	srv = Server(private=True)
	assert up.download_satellites(settings(upstream="org/dvbgen"), srv) == PLI
	assert "Authorization" not in srv.requests[0][2]
	method, url, headers = srv.requests[1]
	parts = urllib.parse.urlsplit(url)
	assert parts.netloc == "api.github.com" and parts.path == "/repos/org/dvbgen/contents/formats/enigma2/satellites.xml"
	assert urllib.parse.parse_qs(parts.query) == {"ref": ["results"]}
	assert headers["Accept"] == "application/vnd.github.raw" and headers["Authorization"] == "Bearer " + TOKEN


def test_download_of_a_custom_source_always_goes_to_github():
	srv = Server()
	s = settings(server="https://forgejo.example.org", provider="forgejo")  # settings of an older version: ignored
	up.download_satellites(dict(s, token=TOKEN), srv, "history:out/satellites.xml")
	url = srv.requests[0][1]
	assert url == "https://raw.githubusercontent.com/tester/dvbgen/refs/heads/history/out/satellites.xml"
	assert "Authorization" not in srv.requests[0][2]


def test_download_without_token_sends_no_authorization():
	srv = Server()
	up.download_satellites(settings(token=""), srv)
	assert "Authorization" not in srv.requests[0][2]
	with pytest.raises(up.UploadError, match="404"):
		up.download_satellites(settings(token=""), Server(private=True))


@pytest.mark.parametrize("source", ["results", "../x:satellites.xml", "results:/etc/passwd", "results:a b"])
def test_odd_sources_are_refused(source):
	if source == "results":
		assert up.satellites_source(source) == ("results", "formats/enigma2/satellites.xml")
		return
	with pytest.raises(up.UploadError, match="invalid satellites.xml source"):
		up.satellites_source(source)


def test_the_token_never_appears_in_an_error():
	with pytest.raises(up.UploadError) as e:
		up.download_satellites(settings(), Server(status=401))
	assert TOKEN not in str(e.value)


@pytest.mark.parametrize("data, problem", [
	(b"<satellites><sat", "not well-formed"),
	(b"<transponders/>", "root element"),
	(b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><satellites/>', "DOCTYPE"),
	(b"<satellites>" + b'<sat name="x" position="10"><transponder frequency="1" symbol_rate="1" polarization="0"/></sat>' * 10 + b"</satellites>", "at least 50"),
	(b"<satellites>" + b'<sat name="x" position="10"><transponder frequency="1" polarization="0"/></sat>' * 60 + b"</satellites>", "symbol_rate"),
	(b"<satellites>" + b'<sat position="10"/>' * 60 + b"</satellites>", "name or position"),
	(b" " * (2 * 1024 * 1024 + 1), "more than"),
], ids=["not-well-formed", "root", "doctype", "few-satellites", "no-symbol-rate", "no-name", "too-large"])
def test_validation_refuses_unusable_files(data, problem):
	with pytest.raises(up.UploadError, match=problem):
		up.validate_satellites(data)


def test_validation_of_real_files():
	info = up.validate_satellites(OE)
	assert info["satellites"] >= 200 and info["transponders"] > 3000 and info["created"] == "2026-10-27"
	assert up.validate_satellites(PLI)["created"] == "2026-12-11"


def test_install_goes_next_to_the_image_file_which_is_never_changed(tmp_path):
	target, work, state, image = paths(tmp_path)
	r = up.install_satellites(PLI, target, work, state, now=1000, image=image)
	assert r["action"] == "installed"
	assert open(target, "rb").read() == PLI and open(image, "rb").read() == OE
	assert not os.path.exists(os.path.join(work, "satellites.xml.previous"))  # there was no file of ours yet
	assert not os.path.exists(os.path.join(work, "satellites.xml.package"))
	assert not [n for n in os.listdir(os.path.dirname(target)) if n not in ("satellites.xml", "channellistsupdate")]  # no temporary file
	sat = json.load(open(state))["satellites"]
	assert sat["installed_sha"] == hashlib.sha1(PLI).hexdigest() and sat["active"] is False and sat["time"] == 1000
	assert up.satellites_pending(state)
	assert up.install_satellites(PLI, target, work, state, image=image)["action"] == "unchanged"
	newer = PLI.replace(b"<satellites>", b"<satellites>\n", 1)
	up.install_satellites(newer, target, work, state, image=image)
	assert open(os.path.join(work, "satellites.xml.previous"), "rb").read() == PLI
	assert open(image, "rb").read() == OE


def test_install_keeps_other_state(tmp_path):
	target, work, state, image = paths(tmp_path)
	os.makedirs(work)
	json.dump({"scan": {"ok": True, "message": "x"}}, open(state, "w"))
	up.install_satellites(PLI, target, work, state, image=image)
	data = json.load(open(state))
	assert data["scan"]["message"] == "x" and "satellites" in data


def test_the_state_remembers_the_last_ten_installed_lists(tmp_path):
	target, work, state, image = paths(tmp_path)
	for n in range(12):
		up.install_satellites(PLI.replace(b"<satellites>", b"<satellites>" + b"\n" * n, 1), target, work, state, now=1000 + n, image=image)
	kept = json.load(open(state))["installs"]
	assert [e["time"] for e in kept] == list(range(1011, 1001, -1)) and {e["kind"] for e in kept} == {"satellites"}
	assert kept[0]["message"].startswith("installed (")


def test_dry_run_changes_nothing(tmp_path):
	target, work, state, image = paths(tmp_path)
	r = up.install_satellites(PLI, target, work, state, dry_run=True, image=image)
	assert r["action"] == "would install" and not os.path.exists(target) and not os.path.exists(work)


def test_deviation_applies_only_against_a_list_of_this_project(tmp_path):
	"""The image's own list (often years old, other names) is no reference: the first installation over it needs no
	--force. Against a list that this tool installed the deviation rules apply."""
	small = PLI[:PLI.index(b"\t<sat ", len(PLI) // 3)] + b"</satellites>\n"  # about a third of the positions
	assert up.deviation(up.validate_satellites(small), OE)  # what the image's file would have refused
	(tmp_path / "first").mkdir()
	target, work, state, image = paths(tmp_path / "first")
	r = up.install_satellites(small, target, work, state, image=image)  # the image's file is in use
	assert r["action"] == "installed" and r["unchecked"] == "the image's file" and "forced" not in r
	assert up.install_satellites(small, target, work, state, image=image)["action"] == "unchanged"
	target, work, state, image = paths(tmp_path)
	r = up.install_satellites(PLI, target, work, state, image=image)
	assert r["action"] == "installed" and "unchecked" not in up.install_satellites(PLI, target, work, state, image=image)
	with pytest.raises(up.SatellitesDeviation, match="enigma2 reads now"):
		up.install_satellites(small, target, work, state, image=image)  # compared with our own list
	assert open(target, "rb").read() == PLI


def test_a_file_in_etc_enigma2_that_is_not_ours_is_no_reference(tmp_path):
	"""The user's own file (or one of a settings package) is kept as .own; it is replaced without the deviation rules.
	A file that the shell script installed (its mark next to it) counts as ours."""
	target, work, state, image = paths(tmp_path)
	small = PLI[:PLI.index(b"\t<sat ", len(PLI) // 3)] + b"</satellites>\n"
	open(target, "wb").write(OE)
	r = up.install_satellites(small, target, work, state, image=image)
	assert r["action"] == "installed" and r["unchecked"] == "a file not installed by this project" and r["own_kept"]
	os.remove(state)
	open(target, "wb").write(OE)
	open(target + ".channel-lists-update.bak", "wb").write(OE)
	with pytest.raises(up.SatellitesDeviation):
		up.install_satellites(small, target, work, state, image=image)


def test_a_newer_image_file_is_noted_but_nothing_changes(tmp_path):
	target, work, state, image = paths(tmp_path)
	newer_image = PLI.replace(b"File created on 2026-12-11", b"File created on 2027-01-05", 1)
	open(image, "wb").write(newer_image)
	r = up.install_satellites(PLI, target, work, state, image=image)
	assert r["action"] == "installed" and "newer" in r["note"]
	assert open(image, "rb").read() == newer_image and open(target, "rb").read() == PLI
	assert "newer" in json.load(open(state))["satellites"]["note"]
	assert up.image_newer(OE, image) and not up.image_newer(newer_image, image)


def test_restore_previous_and_image(tmp_path):
	target, work, state, image = paths(tmp_path)
	up.install_satellites(OE, target, work, state, image=image)
	up.install_satellites(PLI, target, work, state, image=image)
	up.mark_satellites_active(state)
	up.restore_satellites("previous", target, work, state)
	assert open(target, "rb").read() == OE
	assert open(os.path.join(work, "satellites.xml.previous"), "rb").read() == PLI  # restoring again goes back
	assert up.satellites_pending(state)
	up.restore_satellites("previous", target, work, state)
	assert open(target, "rb").read() == PLI
	message = up.restore_satellites("image", target, work, state)
	assert "image's satellites.xml is used" in message and not os.path.exists(target) and open(image, "rb").read() == OE
	assert "already reads the image" in up.restore_satellites("image", target, work, state)
	up.restore_satellites("previous", target, work, state)  # undo the removal
	assert open(target, "rb").read() == PLI
	with pytest.raises(up.UploadError, match="previous, image or own"):
		up.restore_satellites("package", target, work, state)  # the name of test versions before 1.0
	with pytest.raises(up.UploadError, match="previous, image or own"):
		up.restore_satellites("other", target, work, state)


def test_restore_without_backup(tmp_path):
	target, work, state, image = paths(tmp_path)
	with pytest.raises(up.UploadError, match="there is no"):
		up.restore_satellites("previous", target, work, state)


def test_update_satellites_end_to_end(tmp_path):
	target, work, state, image = paths(tmp_path)
	out = []
	kw = dict(target=target, workdir=work, state_path=state, out=out.append, image=image, changes_path=os.path.join(work, "changes.json"))
	r = up.update_satellites(settings(), Server(), **kw)
	assert r["action"] == "installed" and any("active after the next restart of the GUI" in line for line in out)
	assert up.update_satellites(settings(), Server(), **kw)["action"] == "unchanged"
	with pytest.raises(up.UploadError, match="root element"):
		up.update_satellites(settings(), Server(body=b"<html/>"), **kw)
	assert open(target, "rb").read() == PLI and open(image, "rb").read() == OE  # a bad download changes nothing


def test_the_default_source_needs_sha256sums(tmp_path):
	"""satellites.xml of the default source (results:formats/enigma2/satellites.xml) is refused when SHA256SUMS can not be read or
	does not list it, like cables.xml and terrestrial.xml; a source of its own may come without SHA256SUMS."""
	target, work, state, image = paths(tmp_path)
	kw = dict(target=target, workdir=work, state_path=state, out=lambda t: None, image=image, changes_path=None)

	def answer(sums):
		return lambda method, url, *a: sums if url.endswith("/SHA256SUMS") else (200, PLI)
	for sums in ((404, b'{"message": "Not Found"}'), (200, b""), sums_of(PLI, "other.xml")):
		for source in (None, "results:formats/enigma2/satellites.xml"):
			with pytest.raises(up.UploadError, match="SHA256SUMS"):
				up.update_satellites(settings(), answer(sums), source=source, **kw)
			assert not os.path.exists(target)
	with pytest.raises(up.UploadError, match="does not match"):
		up.update_satellites(settings(), answer(sums_of(OE)), **kw)
	out = []
	r = up.update_satellites(settings(), answer((404, b"{}")), source="mine:satellites.xml", **dict(kw, out=out.append))
	assert r["action"] == "installed" and any("only the content was checked" in line for line in out)


def test_cli_update_and_restore(tmp_path, monkeypatch):
	target, work, state, image = paths(tmp_path)
	monkeypatch.setattr(up.update_satellites, "__defaults__", (up.urllib_transport, None, target, work, state, False, print, None, False, image,
		os.path.join(work, "changes.json"), None))
	monkeypatch.setattr(up.restore_satellites, "__defaults__", (target, work, state, None))
	conf = tmp_path / "channellistsupdate.conf"
	conf.write_text("[upload]\nprovider = github\nupstream = org/dvbgen\ntoken = %s\n" % TOKEN)
	out = []
	assert up.main(["--config", str(conf), "--update-satellites", "--dry-run"], transport=Server(), out=out.append) == 0
	assert not os.path.exists(target) and "would install" in out[-1]
	assert up.main(["--config", str(conf), "--update-satellites"], transport=Server(), out=out.append) == 0
	assert open(target, "rb").read() == PLI
	saved = json.load(open(os.path.join(work, "changes.json")))  # the command line saves "what's new" too
	assert saved["summary"].startswith("replaces your image's satellites.xml")
	assert up.main(["--config", str(conf), "--restore-satellites", "image"], out=out.append) == 0
	assert not os.path.exists(target) and open(image, "rb").read() == OE


def test_gui_restart_only_when_a_scan_may_run():
	"""The plugin restarts the GUI for a new satellites.xml with the rules of a scan (scanlogic.may_run)."""
	assert not sl.may_run(1000, False, False, [], 120)[0]  # not in standby
	assert not sl.may_run(1000, True, True, [], 120)[0]  # recording
	assert not sl.may_run(1000, True, False, [1100], 120)[0]  # timer soon
	assert sl.may_run(1000, True, False, [], 120)[0]


def test_first_installation_says_it_replaces_the_image_file(tmp_path):
	"""Before: "What's new: No changes" after the first installation, which compared two runs of the repository."""
	target, work, state, image = paths(tmp_path)
	changes_path = os.path.join(work, "changes.json")
	kw = dict(target=target, workdir=work, state_path=state, out=lambda t: None, image=image, changes_path=changes_path)
	r = up.update_satellites(settings(), Server(changes=b'{"summary": "No changes."}'), **kw)
	assert r["action"] == "installed" and r["first"]
	c = json.load(open(changes_path))
	assert c["summary"] == "replaces your image's satellites.xml (%d satellites, %d transponders)" % (r["satellites"], r["transponders"])


def test_later_installations_save_the_repository_changes(tmp_path):
	target, work, state, image = paths(tmp_path)
	changes_path = os.path.join(work, "changes.json")
	open(target, "wb").write(OE)  # a satellites.xml of this project is there already
	kw = dict(target=target, workdir=work, state_path=state, out=lambda t: None, image=image, changes_path=changes_path)
	body = json.dumps({"generated": "2026-12-13 14:35 UTC", "summary": "2 satellites changed", "satellites": []}).encode()
	r = up.update_satellites(settings(), Server(changes=body), force=True, **kw)
	assert r["action"] == "installed" and not r["first"]
	assert json.load(open(changes_path))["summary"] == "2 satellites changed"
	# no changes.json in the repository: an old one is removed, nothing stale is shown
	open(target, "wb").write(OE)
	up.update_satellites(settings(), Server(), force=True, **kw)
	assert not os.path.exists(changes_path)


def fake_proc(tmp_path, pid=321, comm="enigma2", btime=1700000000, ticks=50000, hz=None):
	"""A /proc with one process: started btime + ticks / CLK_TCK seconds after the epoch."""
	proc = tmp_path / "proc"
	(proc / str(pid)).mkdir(parents=True)
	(proc / str(pid) / "comm").write_text(comm + "\n")
	fields = ["S"] + ["0"] * 18 + [str(ticks)] + ["0"] * 20  # field 22 (starttime) is the 20th after ") "
	(proc / str(pid) / "stat").write_text("%d (%s) %s\n" % (pid, comm, " ".join(fields)))
	(proc / "stat").write_text("cpu  1 2 3 4\nbtime %d\nprocesses 99\n" % btime)
	return str(proc)


def test_enigma2_start_time_from_proc(tmp_path):
	proc = fake_proc(tmp_path)
	hz = os.sysconf("SC_CLK_TCK")
	assert up.enigma2_started(proc, own_pid=1) == pytest.approx(1700000000 + 50000 / hz)  # found by name
	assert up.enigma2_started(proc, own_pid=321) == pytest.approx(1700000000 + 50000 / hz)  # the plugin's own process
	other = fake_proc(tmp_path / "x", comm="python3")
	assert up.enigma2_started(other, own_pid=1) is None
	assert up.enigma2_started(str(tmp_path / "missing")) is None


def test_a_restart_of_the_gui_from_the_menu_makes_the_installation_active(tmp_path):
	"""Before: only a GUI restart made by the plugin cleared "after the next GUI restart"; after a restart from the
	menu (or a reboot) the line stayed. Now the start time of the running enigma2 decides."""
	target, work, state, image = paths(tmp_path)
	up.install_satellites(PLI, target, work, state, now=1000, image=image)
	assert json.load(open(state))["satellites"]["installed_time"] == 1000
	assert up.satellites_pending(state, started=900.0)  # enigma2 runs since before the installation
	assert not json.load(open(state))["satellites"]["active"]
	assert not up.satellites_pending(state, started=1001.5)  # enigma2 started again after it
	assert json.load(open(state))["satellites"]["active"] is True  # saved: also right without /proc later
	assert not up.satellites_pending(state)
	up.restore_satellites("image", target, work, state, now=2000)
	assert up.satellites_pending(state, started=1001.5)
	assert not up.satellites_pending(state, started=2003.0)


def test_a_check_without_changes_keeps_the_installation_time(tmp_path):
	"""The plugin stamps "time" again after an unchanged update; the moment of installing must not move with it."""
	target, work, state, image = paths(tmp_path)
	up.install_satellites(PLI, target, work, state, now=1000, image=image)
	data = json.load(open(state))
	data["satellites"]["time"] = 5000  # the next check, nothing changed
	json.dump(data, open(state, "w"))
	assert not up.satellites_pending(state, started=1500.0)


def test_satellites_loaded_without_a_start_time():
	assert up.satellites_loaded({}) and up.satellites_loaded({"active": True})
	assert not up.satellites_loaded({"ok": True, "active": False, "time": 10})
	assert up.satellites_loaded({"ok": True, "active": False, "time": 10}, started=11)  # older states: "time"


def test_the_changes_of_the_repository_are_read_under_the_new_name_only(tmp_path):
	"""satellites-changes.json next to satellites.xml; changes-satellites.json and changes.json (the names of before)
	are not read any more."""
	target, work, state, image = paths(tmp_path)
	changes_path = os.path.join(work, "changes.json")
	open(target, "wb").write(OE)
	kw = dict(target=target, workdir=work, state_path=state, out=lambda t: None, image=image, changes_path=changes_path)
	names = {"satellites-changes.json": "new name", "changes-satellites.json": "name of before", "changes.json": "oldest name"}

	class Some(Server):
		def __call__(self, method, url, headers, body, timeout):
			self.requests.append((method, url, dict(headers)))
			for name, summary in names.items():
				if url.endswith("/" + name):
					if name in self.changes:
						return 200, json.dumps({"summary": summary, "satellites": []}).encode()
					return 404, b"{}"
			if url.endswith("/SHA256SUMS"):
				return sums_of(self.body)
			return self.status, self.body

	srv = Some(changes=tuple(names))
	up.update_satellites(settings(), srv, force=True, **kw)
	assert json.load(open(changes_path))["summary"] == "new name"
	assert not any(u.endswith(("/changes.json", "/changes-satellites.json")) for _, u, _ in srv.requests)
	assert up.REPO_CHANGES == {"satellites": "satellites-changes.json", "cables": "cables-changes.json",
		"terrestrial": "terrestrial-changes.json", "atsc": "atsc-changes.json"}
	open(target, "wb").write(OE)
	srv = Some(changes=("changes-satellites.json", "changes.json"))
	up.update_satellites(settings(), srv, force=True, **kw)
	assert not os.path.exists(changes_path)  # only the names of before: nothing saved
	assert not any(u.endswith(("/changes.json", "/changes-satellites.json")) for _, u, _ in srv.requests)


# --- the settings file ----------------------------------------------------------------------------------------------------

def test_the_example_settings_are_the_defaults(monkeypatch):
	"""Who copies the example must not switch something on by that, such as the right to change workflow files."""
	monkeypatch.syspath_prepend(PLUGIN)
	import layout
	import scanlogic
	with open(os.path.join(RECEIVER, "channellistsupdate.conf.example"), encoding="utf-8") as f:
		s, sections = up.parse_config(f.read())
	assert s == up.normalize({}) and up.github_scope(s) == "public_repo"
	assert scanlogic.scan_settings(sections["scan"]) == scanlogic.scan_settings({})
	assert layout.sat_settings(sections) == layout.sat_settings({})


@pytest.mark.parametrize("line", ["token = xyz", "token: xyz", "Token = xyz", "TOKEN :xyz"])
def test_the_token_is_emptied_in_every_form_the_settings_take(tmp_path, line):
	path = tmp_path / "c.conf.broken"
	path.write_text("[upload]\ntoken_file = /x\n" + line + "\nname = a\n")
	assert up.parse_config(path.read_text())[0]["token"] == "xyz"
	assert up.empty_token(str(path)) is True
	assert "xyz" not in path.read_text() and "token_file = /x\n" in path.read_text() and "name = a\n" in path.read_text()
	assert up.empty_token(str(path)) is False


# --- a server that does not answer ------------------------------------------------------------------------------------------

def test_a_server_that_does_not_answer_is_asked_once_per_run(tmp_path, monkeypatch):
	"""Three lists waited three times for the timeout of a server that is away."""
	state = tmp_path / "work" / "state.json"
	state.parent.mkdir()
	monkeypatch.setattr(up, "SAT_STATE", str(state))
	monkeypatch.setenv("CHANNELLISTSUPDATE_LOCK", str(tmp_path / "work" / "lock"))
	monkeypatch.setattr(up, "tuner_deliveries", lambda *a: {"cable", "terrestrial"})
	conf, asked, out = tmp_path / "c.conf", [], []
	conf.write_text("[upload]\nupstream = org/lists\n")

	def away(method, url, headers, body, timeout):
		asked.append(url)
		raise TimeoutError("timed out")
	assert up.main(["--config", str(conf), "--update-cables", "--update-terrestrial", "--update-satellites"], away, out.append) == 1
	assert len(asked) == 1, asked
	saved = json.loads(state.read_text())
	for kind in ("cables", "terrestrial", "satellites"):
		assert saved[kind]["ok"] is False and "could not reach" in saved[kind]["message"]
