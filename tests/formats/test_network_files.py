"""receiver: cables.xml and terrestrial.xml from the results branch, like satellites.xml (SHA256SUMS, the enigma2
reading, deviation, backup, restore, one GUI restart for all files), only on a box with such a tuner."""
import hashlib
import json
import os

import pytest

from test_receiver import RECEIVER, TOKEN, load, settings

up = load("channel_lists_update_net", os.path.join(RECEIVER, "channel_lists_update.py"))


def cables(count=12, extra="", per=3, created="Monday, 14th of December 2026 07:16:00 [UTC]"):
	"""An invented cables.xml in the layout of the results (no real provider)."""
	nets = []
	for n in range(count):
		lines = "".join('\t\t<transponder frequency="%d" symbol_rate="6900000" fec_inner="0" modulation="5" />\n'
			% (306000 + 8000 * i) for i in range(per))
		nets.append('\t<cable name="Testnetz %02d" flags="9" countrycode="XXA">\n%s\t</cable>\n' % (n, lines))
	return ('<?xml version="1.0" encoding="UTF-8"?>\n<!--\n\tFile created on %s\n-->\n<cables>\n%s%s</cables>\n'
		% (created, "".join(nets), extra)).encode()


def terrestrial(count=12, per=2):
	nets = []
	for n in range(count):
		lines = "".join('\t\t<transponder centre_frequency="%d" bandwidth="0" constellation="3" system="1" />\n'
			% (474000000 + 8000000 * i) for i in range(per))
		nets.append('\t<terrestrial name="Testregion %02d" flags="5">\n%s\t</terrestrial>\n' % (n, lines))
	return ('<?xml version="1.0" encoding="UTF-8"?>\n<locations>\n%s</locations>\n' % "".join(nets)).encode()


def file_of(url):
	"""The path of a file in a download URL: raw.githubusercontent.com/<owner>/<repo>/refs/heads/<branch>/<path> or the
	contents API (with a token, for a private repository)."""
	if "/contents/" in url:
		return url.split("/contents/", 1)[1].split("?", 1)[0]
	return url.split("/refs/heads/", 1)[1].split("/", 1)[1]


class Server:
	"""The raw files of a branch: files by name, SHA256SUMS made from them unless given."""

	def __init__(self, files, sums=None):
		self.files, self.sums, self.requests = dict(files), sums, []

	def __call__(self, method, url, headers, body, timeout):
		self.requests.append(url)
		name = file_of(url)
		if name.endswith("SHA256SUMS"):
			if self.sums is None:
				text = "".join("%s  %s\n" % (hashlib.sha256(v).hexdigest(), k.rsplit("/", 1)[-1]) for k, v in self.files.items())
				return 200, text.encode()
			return (404, b"{}") if self.sums is False else (200, self.sums)
		return (200, self.files[name]) if name in self.files else (404, b'{"message": "Not Found"}')


def paths(tmp_path, kind="cables"):
	f = up.NETWORK_FILES[kind]["file"]
	(tmp_path / "tuxbox").mkdir(exist_ok=True)
	(tmp_path / "enigma2").mkdir(exist_ok=True)
	work = tmp_path / "enigma2" / "channellistsupdate"
	return {"target": str(tmp_path / "enigma2" / f), "image": str(tmp_path / "tuxbox" / f), "workdir": str(work),
		"state_path": str(work / "state.json")}


# --- reading and checks ---

def test_results_like_files_are_valid():
	info = up.validate_network(cables(), "cables")
	assert (info["networks"], info["transponders"], info["created"]) == (12, 36, "2026-12-14")
	info = up.validate_network(terrestrial(), "terrestrial")
	assert (info["networks"], info["transponders"], info["created"]) == (12, 24, "")


@pytest.mark.parametrize("data, kind, match", [
	(b'<!DOCTYPE x>' + cables(), "cables", "DOCTYPE"),
	(cables().replace(b"<cables>", b"<cablez>").replace(b"</cables>", b"</cablez>"), "cables", "root element"),
	(cables(), "terrestrial", "root element"),
	(cables()[:-20], "cables", "not well-formed"),
	(cables().replace(b'modulation="5"', b'modulation="QAM"', 1), "cables", "would not read it as written"),
	(cables().replace(b'symbol_rate="6900000"', b'symbol_rate="0"', 1), "cables", "enigma2 skips it"),
	(cables().replace(b"Testnetz 01", b"Testnetz 00"), "cables", "used twice"),
	(cables(count=5), "cables", "at least 10"),
	(terrestrial().replace(b'centre_frequency="474000000" ', b"", 1), "terrestrial", "enigma2 skips it"),
	(terrestrial().replace(b'system="1"', b'plp_id="999"', 1), "terrestrial", "plp_id"),
], ids=lambda value: value if isinstance(value, str) else "file")  # the whole file in the id is too long (Python 3.9)
def test_unusable_files_are_refused(data, kind, match):
	with pytest.raises(up.UploadError, match=match):
		up.validate_network(data, kind)


@pytest.mark.parametrize("kind", ["cables", "terrestrial"])
@pytest.mark.parametrize("codec,bom", [("utf-16-le", b"\xff\xfe"), ("utf-16-be", b""), ("utf-32-le", b"\xff\xfe\x00\x00")])
def test_doctype_in_another_encoding_is_refused(kind, codec, bom):
	"""As for satellites.xml: only strict UTF-8, so a DOCTYPE can not hide in UTF-16 or UTF-32."""
	data = (cables() if kind == "cables" else terrestrial()).decode()
	root = "<cables>" if kind == "cables" else "<locations>"
	data = data.replace('encoding="UTF-8"', 'encoding="%s"' % codec[:6].upper(), 1).replace(
		root, '<!DOCTYPE x [<!ENTITY e "x">]>' + root, 1)
	with pytest.raises(up.UploadError):
		up.validate_network(bom + data.encode(codec), kind)


@pytest.mark.parametrize("kind", ["cables", "terrestrial"])
def test_network_files_must_be_plain_utf8(kind):
	data = cables() if kind == "cables" else terrestrial()
	for bad in (b"\xef\xbb\xbf" + data, data.replace(b'encoding="UTF-8"', b'encoding="ISO-8859-1"', 1)):
		with pytest.raises(up.UploadError, match="UTF-8"):
			up.validate_network(bad, kind)


def test_reading_ignores_what_enigma2_ignores():
	data = cables().replace(b'modulation="5" />', b'modulation="5" satfeed="true" />', 1).replace(b'modulation="5"', b'modulation="6"', 1)
	assert up.validate_network(data, "cables")["transponders"] == 36  # odd values of the open sources stay usable


# --- SHA256SUMS ---

def test_download_is_checked_against_sha256sums():
	srv = Server({"cables.xml": cables()})
	data, checked = up.download_verified(settings(), srv, "results", "cables.xml", up.NET_MAX_BYTES)
	assert data == cables() and checked and srv.requests[1].endswith("/refs/heads/results/SHA256SUMS")
	bad = Server({"cables.xml": cables()}, sums=("0" * 64 + "  cables.xml\n").encode())
	with pytest.raises(up.UploadError, match="does not match SHA256SUMS"):
		up.download_verified(settings(), bad, "results", "cables.xml", up.NET_MAX_BYTES)
	assert len(bad.requests) == 4  # tried twice: the branch may have changed between the downloads
	with pytest.raises(up.UploadError, match="not listed"):
		up.download_verified(settings(), Server({"cables.xml": cables()}, sums=b""), "results", "cables.xml", up.NET_MAX_BYTES)
	with pytest.raises(up.UploadError, match="could not be read"):
		up.download_verified(settings(), Server({"cables.xml": cables()}, sums=False), "results", "cables.xml", up.NET_MAX_BYTES)
	data, checked = up.download_verified(settings(), Server({"x/satellites.xml": b"s"}, sums=False), "results", "x/satellites.xml", 10, required=False)
	assert (data, checked) == (b"s", False)  # satellites.xml of a source of its own: only the content checks


@pytest.mark.parametrize("answer", ["network", 429, 503, "mismatch"])
def test_a_passing_problem_with_sha256sums_stays_temporary(answer):
	"""A network error, GitHub's rate limit or a server error on SHA256SUMS, and a mismatch on both tries (the
	branch changed in between), are worth another try: TemporaryError, not a final refusal."""
	srv = Server({"cables.xml": cables()}, sums=("0" * 64 + "  cables.xml\n").encode() if answer == "mismatch" else None)

	def transport(method, url, headers, body, timeout):
		if file_of(url).endswith("SHA256SUMS") and answer != "mismatch":
			if answer == "network":
				raise OSError("connection reset")
			return answer, b'{"message": "busy"}'
		return srv(method, url, headers, body, timeout)
	with pytest.raises(up.TemporaryError):
		up.download_verified(settings(), transport, "results", "cables.xml", up.NET_MAX_BYTES)


def test_second_try_after_the_branch_changed():
	srv = Server({"cables.xml": cables()})
	old = cables(created="Sunday, 13th of December 2026 07:00:00 [UTC]")
	answers = [old]

	def changing(method, url, headers, body, timeout):
		if file_of(url).startswith("cables.xml") and answers:
			srv.requests.append(url)
			return 200, answers.pop()
		return srv(method, url, headers, body, timeout)
	data, checked = up.download_verified(settings(), changing, "results", "cables.xml", up.NET_MAX_BYTES)
	assert data == cables() and checked


def test_sha256sums_format():
	h = "a" * 64
	assert up.parse_sha256sums(("%s  cables.xml\n%s *sources/x.xml\nnonsense\n" % (h, h.upper())).encode()) == {"cables.xml": h, "sources/x.xml": h}


# --- install, deviation, restore ---

def test_install_first_time_backup_and_state(tmp_path):
	p = paths(tmp_path)
	open(p["image"], "wb").write(cables(count=11, per=1))  # the image's file: fewer lines, the results add lists
	r = up.install_network("cables", cables(), now=1000, **p)
	assert r["action"] == "installed" and r["first"] and open(p["target"], "rb").read() == cables()
	state = json.load(open(p["state_path"]))["cables"]
	assert state["active"] is False and state["networks"] == 12 and state["before"] == {"kind": "image"}
	assert state["changes"] == {"replaces_image": True, "networks_added": 1, "networks_removed": 0,
		"transponders_added": 25, "transponders_removed": 0}
	assert open(p["image"], "rb").read() == cables(count=11, per=1)  # the image's file is never written
	assert up.install_network("cables", cables(), **p)["action"] == "unchanged"
	newer = cables(per=4)
	assert up.install_network("cables", newer, now=2000, **p)["action"] == "installed"
	assert open(os.path.join(p["workdir"], "cables.xml.previous"), "rb").read() == cables()
	state = json.load(open(p["state_path"]))["cables"]
	assert state["changes"]["transponders_added"] == 12 and not state["changes"]["replaces_image"]
	assert state["before"]["kind"] == "image"  # the first file still waits for a restart: the image's is in use


def ours(p, kind, data):
	"""data as the file at target that this project installed (the deviation rules apply only against such a file)."""
	os.makedirs(p["workdir"], exist_ok=True)
	with open(p["state_path"], "w") as f:
		json.dump({kind: {"installed_sha": hashlib.sha1(data).hexdigest()}}, f)


def test_deviation_asks_and_force_installs(tmp_path):
	p = paths(tmp_path)
	open(p["target"], "wb").write(cables(count=40))
	ours(p, "cables", cables(count=40))
	with pytest.raises(up.NetworkDeviation) as e:
		up.install_network("cables", cables(count=12), **p)
	assert e.value.details == {"lost": 28, "networks": 40, "transponders": 36, "current_transponders": 120, "file": "cables"}
	assert isinstance(e.value, up.SatellitesDeviation)  # the plugin and the CLI treat it like satellites.xml
	assert open(p["target"], "rb").read() == cables(count=40)
	r = up.install_network("cables", cables(count=12), force=True, **p)
	assert r["action"] == "installed" and "providers" in r["forced"]
	with pytest.raises(up.NetworkDeviation, match="more than twice"):
		up.install_network("cables", cables(count=12, per=8), **p)  # growth counts against a file of this project


def test_the_first_installation_over_the_image_file_is_not_compared(tmp_path):
	"""The image's own cables.xml (older names of the providers) is no reference: only a list that this project
	installed is. OpenATV 6.4: 22 of its 114 provider names are not in ours."""
	p = paths(tmp_path)
	open(p["image"], "wb").write(cables(count=40))
	assert up.network_deviation(up.validate_network(cables(count=12), "cables"), cables(count=40), "cables")
	r = up.install_network("cables", cables(count=12), **p)
	assert r["action"] == "installed" and r["unchecked"] == "the image's file" and "forced" not in r
	assert open(p["image"], "rb").read() == cables(count=40)  # never written
	with pytest.raises(up.NetworkDeviation):
		up.install_network("cables", cables(count=10), **p)  # now against our own list: 2 of 12 missing


def test_dry_run_writes_nothing(tmp_path):
	p = paths(tmp_path)
	assert up.install_network("cables", cables(), dry_run=True, **p)["action"] == "would install"
	assert not os.path.exists(p["target"]) and not os.path.exists(p["workdir"])


def test_restore_previous_and_image(tmp_path):
	p = paths(tmp_path, "terrestrial")
	up.install_network("terrestrial", terrestrial(), **p)
	up.install_network("terrestrial", terrestrial(per=3), **p)
	kw = {k: p[k] for k in ("target", "workdir", "state_path")}
	assert "restored" in up.restore_network("terrestrial", "previous", **kw)
	assert open(p["target"], "rb").read() == terrestrial()
	up.restore_network("terrestrial", "previous", **kw)  # twice goes back again
	assert open(p["target"], "rb").read() == terrestrial(per=3)
	assert "removed" in up.restore_network("terrestrial", "image", **kw)
	assert not os.path.exists(p["target"]) and json.load(open(p["state_path"]))["terrestrial"]["installed_sha"] == ""
	assert "already reads the image's" in up.restore_network("terrestrial", "image", **kw)
	with pytest.raises(up.UploadError):
		up.restore_network("terrestrial", "package", **kw)


# --- the whole update, the tuner, the GUI restart ---

def test_update_only_with_a_tuner(tmp_path):
	p = paths(tmp_path)
	srv = Server({"formats/enigma2/cables.xml": cables(), "formats/enigma2/terrestrial.xml": terrestrial()})
	with pytest.raises(up.NoTuner, match="no cable tuner"):
		up.update_network("cables", settings(), srv, tuners={"satellite"}, **p)
	assert srv.requests == [] and not os.path.exists(p["target"])
	out = []
	r = up.update_network("cables", settings(), srv, tuners={"satellite", "cable"}, out=out.append, **p)
	assert r["action"] == "installed" and "12 providers, 36 transponders" in out[-1]
	assert up.network_kinds({"satellite"}) == [] and up.network_kinds({"cable", "terrestrial"}) == ["cables", "terrestrial"]


def test_file_comes_from_next_to_the_satellites_source(tmp_path):
	p = paths(tmp_path)
	srv = Server({"out/cables.xml": cables()})
	up.update_network("cables", settings(), srv, source="history:out/satellites.xml", tuners={"cable"}, out=lambda t: None, **p)
	assert [r for r in srv.requests if not r.endswith("/SHA256SUMS")][0].endswith("/refs/heads/history/out/cables.xml")
	assert up.network_source("terrestrial") == ("results", "formats/enigma2/terrestrial.xml")


def test_one_restart_for_every_file(tmp_path):
	p = paths(tmp_path)
	state = p["state_path"]
	up.install_network("cables", cables(), now=1000, **p)
	assert up.pending_files(state, started=500) == ["cables"] and up.satellites_pending(state, started=500)
	assert up.pending_files(state, started=1500) == []  # enigma2 restarted after the installation
	up.install_network("cables", cables(per=4), now=2000, **p)
	data = json.load(open(state))
	data["satellites"] = {"ok": True, "active": False, "installed_time": 2000}
	json.dump(data, open(state, "w"))
	assert up.pending_files(state, started=500) == ["satellites", "cables"]
	up.mark_satellites_active(state)  # the plugin restarts the GUI once
	assert up.pending_files(state, started=500) == []


def test_cli_needs_a_tuner_and_pretends_only_in_a_dry_run(tmp_path, monkeypatch):
	conf = tmp_path / "channellistsupdate.conf"
	conf.write_text("[upload]\nupstream = org/dvbgen\ntoken = %s\n" % TOKEN)
	monkeypatch.setattr(up, "tuner_deliveries", lambda path=None: {"satellite"})
	monkeypatch.setattr(up, "network_target", lambda kind: str(tmp_path / ("%s.xml" % kind)))
	monkeypatch.setattr(up, "network_image", lambda kind: str(tmp_path / ("image-%s.xml" % kind)))
	srv = Server({"formats/enigma2/cables.xml": cables(), "formats/enigma2/terrestrial.xml": terrestrial()})
	out = []
	real_lock = up.JobLock
	monkeypatch.setattr(up, "JobLock", lambda *a: pytest.fail("no lock without such a tuner"))
	assert up.main(["--config", str(conf), "--update-cables", "--update-terrestrial"], transport=srv, out=out.append) == 0
	monkeypatch.setattr(up, "JobLock", real_lock)
	assert out[-2:] == ["cables.xml: this box has no cable tuner, nothing to do",
		"terrestrial.xml: this box has no terrestrial tuner, nothing to do"] and srv.requests == []
	assert up.main(["--config", str(conf), "--update-cables", "--pretend-tuner", "cable"], transport=srv, out=out.append) == 2
	assert "only works with --dry-run" in out[-1]
	assert up.main(["--config", str(conf), "--update-cables", "--dry-run", "--pretend-tuner", "cable"], transport=srv, out=out.append) == 0
	assert "would install 12 providers, 36 transponders" in out[-1] and "SHA256SUMS" in out[-1]
	assert not os.path.exists(tmp_path / "cables.xml")  # a dry run writes nothing


def test_what_changed_comes_from_the_changes_file_of_the_results(tmp_path):
	"""After an update (not the first) the box takes "what's new" of cables.xml and terrestrial.xml from
	metadata/cables-changes.json / terrestrial-changes.json of the repository (not under the names of before
	changes-cables.json / changes-terrestrial.json); without it it counts itself, as before."""
	p = paths(tmp_path)
	open(p["target"], "wb").write(cables())
	repo = {"generated": "2026-12-15 04:00 UTC", "delivery": "cable", "summary": "1 provider changed: 3 new transponders on Testnetz 01.",
		"counts": {"networks": 1, "new_networks": 0, "removed_networks": 0, "new_transponders": 3, "removed_transponders": 1,
		"changed_transponders": 2}, "networks": [{"name": "Testnetz 01", "status": "changed", "new": 3, "removed": 1,
		"changed": 2, "lines": ["New: 330 MHz 6900 kS/s"]}]}
	srv = Server({"formats/enigma2/cables.xml": cables(per=4), "metadata/cables-changes.json": json.dumps(repo).encode()})
	up.update_network("cables", settings(), srv, tuners={"cable"}, out=lambda t: None, **p)
	c = json.load(open(p["state_path"]))["cables"]["changes"]
	assert c["from_repository"] is True and c["transponders_added"] == 3 and c["transponders_removed"] == 1
	assert c["transponders_changed"] == 2 and c["generated"] == "2026-12-15 04:00 UTC"
	assert c["networks"] == [{"name": "Testnetz 01", "lines": ["New: 330 MHz 6900 kS/s"]}]
	# only under the name of before (changes-cables.json): not read, counted on the box
	open(p["target"], "wb").write(cables())
	srv = Server({"formats/enigma2/cables.xml": cables(per=4), "metadata/changes-cables.json": json.dumps(repo).encode()})
	up.update_network("cables", settings(), srv, tuners={"cable"}, out=lambda t: None, **p)
	c = json.load(open(p["state_path"]))["cables"]["changes"]
	assert "from_repository" not in c
	assert not any("changes-cables.json" in u for u in srv.requests)
	# without the file of the repository: counted on the box
	open(p["target"], "wb").write(cables())
	up.update_network("cables", settings(), Server({"formats/enigma2/cables.xml": cables(per=5)}), tuners={"cable"}, out=lambda t: None, **p)
	c = json.load(open(p["state_path"]))["cables"]["changes"]
	assert "from_repository" not in c and c["transponders_added"] == 24
	# a dry run reads nothing of it
	srv = Server({"formats/enigma2/cables.xml": cables(per=6), "metadata/cables-changes.json": json.dumps(repo).encode()})
	up.update_network("cables", settings(), srv, tuners={"cable"}, out=lambda t: None, dry_run=True, **p)
	assert not any("cables-changes.json" in u for u in srv.requests)
