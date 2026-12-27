"""The region or provider of a tuner across lists with other names (regionchoice.py, plugin.RegionChoice,
docs/plugin/region-choice.md): every scenario, with settings that behave as enigma2's ConfigSelection."""
import hashlib
import importlib.util
import json
import subprocess
import sys
import types

import pytest

from test_compat import PLUGIN_DIR, ROOT, full_enigma, load_plugin

RC_PATH = PLUGIN_DIR / "ChannelListsUpdate" / "regionchoice.py"
spec = importlib.util.spec_from_file_location("regionchoice_under_test", RC_PATH)
rc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rc)

OLD = ["Default", "Oldland all", "Hill (Oldland)", "East A", "East B", "Middle", "Gone", "Other country"]
NEW = ["Default", "Newland: all channels", "Hill", "Newland: East", "Middle North", "Middle South", "Other country"]
MAP = {"format": 1, "source": "test", "countries": {"NL": [
	{"old": "Oldland all", "kind": "1:1", "new": ["nl:in-use"], "likely": "nl:in-use"},
	{"old": "Hill (Oldland)", "kind": "1:1", "new": ["nl:feed:hill"], "likely": "nl:feed:hill"},
	{"old": "East A", "kind": "n:1", "new": ["nl:area:NL-E"], "likely": "nl:area:NL-E"},
	{"old": "East B", "kind": "n:1", "new": ["nl:area:NL-E"], "likely": "nl:area:NL-E"},
	{"old": "Middle", "kind": "1:n", "new": ["nl:feed:mn", "nl:feed:ms"], "likely": "nl:feed:ms"},
	{"old": "Gone", "kind": "dropped", "new": ["nl:in-use"], "likely": "nl:in-use"}]}}
REGIONS = {"format": 1, "regions": [{"id": i, "key": "k", "name": n, "countrycode": "NLD"} for i, n in (
	("nl:in-use", "Newland: all channels"), ("nl:feed:hill", "Hill"), ("nl:area:NL-E", "Newland: East"),
	("nl:feed:mn", "Middle North"), ("nl:feed:ms", "Middle South"))]}


def table(previous=None, regions=REGIONS):
	return rc.build(MAP, regions, previous)


def through(saved, *lists, entry=None, t=None):
	"""saved through the lists that enigma2 loads one after the other -> (name, entry) at the end."""
	for loaded in lists:
		name, entry = rc.decide(saved, loaded, entry, t or table())
		saved = name or saved
	return saved, entry


# --- the decision ---------------------------------------------------------------------------------------------------

def test_1_never_chosen_changes_nothing():
	assert rc.decide(None, NEW, None, table()) == (None, None)


def test_1_a_confirmed_first_entry_is_a_choice():
	first = ["Hill (Oldland)"] + OLD
	assert rc.decide(None, first, None, table(), default_chosen=True) == (None, {"current": "Hill (Oldland)", "by": "user"})
	assert through(None, NEW, entry={"current": "Hill (Oldland)", "by": "user"})[0] == "Hill"


def test_2_one_to_one():
	assert rc.decide("Hill (Oldland)", NEW, None, table()) == (
		"Hill", {"current": "Hill", "other": "Hill (Oldland)", "by": "plugin", "how": "same"})


def test_3_merged_and_exactly_back():
	assert through("East B", NEW)[0] == "Newland: East"
	assert through("East B", NEW, OLD)[0] == "East B" and through("East A", NEW, OLD)[0] == "East A"


def test_4_split_takes_the_country_until_the_answer():
	name, entry = rc.decide("Middle", NEW, None, table())
	assert name == "Newland: all channels" and entry["ask"] == ["Middle South", "Middle North"]  # the likely one first
	assert rc.decide(name, NEW, entry, table()) == (None, entry)  # still asked after a restart
	chosen = rc.answer(entry, "Middle North")
	assert chosen["current"] == "Middle North" and "ask" not in chosen and chosen["other"] == "Middle"
	none = rc.answer(entry, None)
	assert none["current"] == "Newland: all channels" and "ask" not in none
	# the answer survives the way back and forth again
	assert through("Middle North", OLD, NEW, entry=chosen)[0] == "Middle North"


def test_4_split_without_a_country_list_takes_the_likely_one():
	assert rc.decide("Middle", [n for n in NEW if "all" not in n], None, table())[0] == "Middle South"


def test_a_country_with_only_a_scan_list_uses_that():
	"""Cyprus: no list of all channels in use. A country with both keeps the list of the channels in use."""
	regions = {"format": 1, "regions": [{"id": i, "key": "k", "name": n, "countrycode": "CYP"} for i, n in (
		("cy:possible", "Cyprus: all possible channels"), ("cy:dvbt2:famagusta", "Famagusta"), ("nl:possible", "Newland: scan"), ("nl:in-use", "Newland: all channels"))]}
	t = rc.build({"format": 1, "countries": {}}, regions)
	loaded = {"Cyprus: all possible channels", "Newland: scan", "Newland: all channels"}
	assert t.whole_country("cy", loaded) == "Cyprus: all possible channels" and t.whole_country("nl", loaded) == "Newland: all channels"
	assert t.whole_country("cy", {"Other"}) is None
	assert rc.decide("Famagusta", sorted(loaded), None, t)[0] == "Cyprus: all possible channels"
	assert "Cyprus: all possible channels" in t.names_for("Famagusta") and "Newland: scan" not in t.names_for("Newland: all channels")


def test_5_dropped_takes_the_country():
	name, entry = rc.decide("Gone", NEW, None, table())
	assert (name, entry["how"]) == ("Newland: all channels", rc.COUNTRY)
	assert through("Gone", NEW, OLD)[0] == "Gone"


@pytest.mark.parametrize("saved", ["Gone", "Middle"])
def test_7_the_list_of_before_also_has_the_country_list(saved):
	"""Restore puts the region back, also when that list knows the country list the tuner got meanwhile."""
	before = OLD + ["Newland: all channels"]
	name, entry = through(saved, NEW, before)
	assert (name, entry["how"]) == (saved, rc.BACK) and "ask" not in entry
	assert rc.decide(name, before, entry, table()) == (None, entry)  # and it stays
	assert through(name, NEW, before, entry=entry)[0] == saved


def test_7_the_own_choice_of_the_country_list_stays():
	_saved, entry = through("Hill", NEW)
	name, entry = rc.decide("Newland: all channels", NEW, entry, table())
	assert name is None and rc.decide("Newland: all channels", OLD + ["Newland: all channels"], entry, table())[0] is None


def test_a_country_that_has_no_list_any_more_changes_nothing():
	"""Brazil has ISDB-T: its names go to an ID no list has. The tuner keeps its name, and gets it back with the list of the image."""
	t = rc.build({"format": 1, "countries": {"BR": [{"old": n, "kind": "dropped", "new": ["br:all"], "likely": "br:all", "names": ["br:all"]}
		for n in ("Brazil, All Regions. ISDB-T Frequencies", "Brazil: all channels, scan list")]}}, REGIONS)
	for name in ("Brazil, All Regions. ISDB-T Frequencies", "Brazil: all channels, scan list"):
		assert rc.decide(name, NEW, None, t) == (None, {"by": "user", "current": name, "missing": True})
		assert t.names_for(name) == [name] and t.country(name) == "br"
	assert "br:all" not in t.names.values()


def test_7_the_image_list_comes_back_and_ours_again():
	saved, entry = through("Hill (Oldland)", NEW, OLD)
	assert (saved, entry["how"]) == ("Hill (Oldland)", rc.BACK)
	assert through(saved, NEW, entry=entry)[0] == "Hill"


def test_7_the_line_was_lost_while_the_list_lacked_the_name():
	"""The tuner setup saves the first entry (no line in the settings) before the plugin has looked."""
	entry = {"current": "Hill", "other": "Hill (Oldland)", "by": "plugin", "how": "same"}
	assert rc.decide(None, OLD, entry, table())[0] == "Hill (Oldland)"


def test_9_an_older_backup_of_the_settings_with_either_list():
	entry = rc.answer(rc.decide("Middle", NEW, None, table())[1], "Middle North")
	assert rc.decide("Middle", NEW, entry, table())[0] == "Middle North"  # the answer counts, no new question
	assert rc.decide("Middle", OLD, entry, table())[0] is None
	# without anything remembered (a flash): both directions through the table alone
	assert rc.decide("Hill", OLD, None, table())[0] == "Hill (Oldland)"
	assert rc.decide("Hill (Oldland)", NEW, None, table())[0] == "Hill"


def test_9_back_from_a_merged_region_without_memory_asks():
	name, entry = rc.decide("Newland: East", OLD, None, table())
	assert name == "Oldland all" and entry["ask"] == ["East A", "East B"]


def test_9_reset_settings_are_no_choice():
	assert rc.decide(None, NEW, {"current": "Hill", "by": "user"}, table()) == (None, None)


def test_11_renamed_by_the_source_twice_and_back():
	renamed = lambda name: {"format": 1, "regions": [dict(r, name=name) if r["id"] == "nl:feed:hill" else r for r in REGIONS["regions"]]}
	second = rc.build(MAP, renamed("Hill 2"), table())
	third = rc.build(MAP, renamed("Hill 3"), second)
	saved, entry = through("Hill (Oldland)", NEW)
	list3 = ["Hill 3" if n == "Hill" else n for n in NEW]
	saved, entry = through(saved, list3, entry=entry, t=third)  # the box missed the second name
	assert saved == "Hill 3" and entry["other"] == "Hill (Oldland)"
	assert through(saved, OLD, entry=entry, t=third)[0] == "Hill (Oldland)"
	assert rc.decide("Hill 2", list3, None, third)[0] == "Hill 3"


def test_12_the_later_choice_of_the_user_stays():
	_saved, entry = through("East A", NEW)
	name, entry = rc.decide("Hill", NEW, entry, table())
	assert name is None and entry == {"current": "Hill", "by": "user"}
	assert rc.decide("Hill", OLD, entry, table())[0] == "Hill (Oldland)"  # its own way back, not East A


def test_unknown_names_are_kept_and_come_back():
	name, entry = rc.decide("My own list", NEW, None, table())
	assert name is None and entry["missing"] and entry["current"] == "My own list"
	assert rc.decide(None, ["x", "My own list"], entry, table()) == ("My own list", {"by": "user", "current": "My own list"})
	assert rc.decide("My own list", ["x", "My own list"], entry, table()) == (None, {"by": "user", "current": "My own list"})


def test_no_list_loaded_changes_nothing():
	entry = {"current": "Hill", "by": "user"}
	assert rc.decide("Hill", [], entry, table()) == (None, entry)


def test_17_names_in_the_language_of_the_source():
	m = {"format": 1, "countries": {"PL": [{"old": "Lodz", "kind": "1:1", "new": ["pl:area:PL-10"], "likely": "pl:area:PL-10"}]}}
	r = {"format": 1, "regions": [{"id": "pl:area:PL-10", "name": "Polska: Łódzkie, всё"}]}
	t = rc.build(m, r)
	assert rc.decide("Lodz", ["x", "Polska: Łódzkie, всё"], None, t)[0] == "Polska: Łódzkie, всё"


@pytest.mark.parametrize("m, r", [({}, REGIONS), (MAP, {}), (dict(MAP, format=2), REGIONS), (MAP, {"format": 1, "regions": [{"id": "../x", "name": "a"}]}),
	({"format": 1, "countries": {"NL": [{"old": "a\nconfig.x=1", "kind": "1:1", "new": ["nl:in-use"], "likely": "nl:in-use"}]}}, REGIONS),
	({"format": 1, "countries": {"NL": [{"old": "a", "kind": "1:1", "new": [], "likely": "nl:in-use"}]}}, REGIONS)])
def test_a_damaged_table_is_refused(m, r):
	with pytest.raises(ValueError):
		rc.build(m, r)


def test_the_table_of_the_project_is_read_and_works_both_ways():
	with open(ROOT / "curated" / "terrestrial" / "region-map.json", encoding="utf-8") as f:
		data = json.load(f)
	names = {i: n for rows in data["countries"].values() for r in rows for i, n in zip(r["new"], r["names"])}
	t = rc.build(data, {"format": 1, "regions": [{"id": i, "name": n} for i, n in names.items()]})
	new, old = ["Default"] + sorted(names.values()), ["Default"] + [r["old"] for rows in data["countries"].values() for r in rows]
	for rows in data["countries"].values():
		for r in rows:
			if r["old"] in new:
				continue
			name, entry = rc.decide(r["old"], new, None, t)
			assert name in names.values(), r
			assert rc.decide(name, old, entry, t)[0] in (r["old"], None), r
			assert bool(entry.get("ask")) == (r["kind"] == "1:n"), r


# --- the table with the lists -----------------------------------------------------------------------------------------

def results(broken=False, **files):
	"""A fake results branch: {path: bytes} with the root SHA256SUMS."""
	out = {"metadata/terrestrial-region-map.json": json.dumps(MAP).encode(), "metadata/terrestrial-regions.json": json.dumps(REGIONS).encode()}
	out.update(files)
	out["SHA256SUMS"] = "".join("%s  %s\n" % (hashlib.sha256(d).hexdigest(), p) for p, d in out.items()).encode()
	if broken:
		out["metadata/terrestrial-regions.json"] += b" "
	return out


@pytest.fixture
def up(monkeypatch):
	return load_plugin(monkeypatch, full_enigma()).uploader


def transport(up, files, calls):
	def fetch(s, _transport, _branch, path, _limit):
		calls.append(path)
		if path not in files:
			raise up.UploadError("HTTP 404", 404)
		return files[path]
	return fetch


def refresh(up, monkeypatch, tmp_path, files):
	calls, lines = [], []
	monkeypatch.setattr(up, "download_file", transport(up, files, calls))
	t = up.update_region_table("terrestrial", {}, None, "results", "formats/enigma2/terrestrial.xml", str(tmp_path), out=lines.append)
	return t, calls, lines


def test_the_table_comes_with_the_lists_and_only_when_it_changed(up, monkeypatch, tmp_path):
	t, calls, lines = refresh(up, monkeypatch, tmp_path, results())
	assert t and calls == ["SHA256SUMS", "metadata/terrestrial-region-map.json", "metadata/terrestrial-regions.json"] and not lines
	t, calls, _lines = refresh(up, monkeypatch, tmp_path, results())
	assert t and calls == ["SHA256SUMS"]
	assert up.regionchoice.load_table(str(tmp_path), "terrestrial").identity("Hill") == "nl:feed:hill"


def test_a_wrong_checksum_keeps_the_saved_table(up, monkeypatch, tmp_path):
	refresh(up, monkeypatch, tmp_path, results())
	other = json.dumps(dict(REGIONS, about="new")).encode()
	t, calls, lines = refresh(up, monkeypatch, tmp_path, results(broken=True, **{"metadata/terrestrial-regions.json": other}))
	assert t.identity("Hill") and len(calls) == 6 and "SHA256SUMS" in lines[0]


def test_results_without_the_table_change_nothing(up, monkeypatch, tmp_path):
	t, calls, lines = refresh(up, monkeypatch, tmp_path, {"SHA256SUMS": b""})
	assert not t and calls == ["SHA256SUMS"] and not lines and not list(tmp_path.iterdir())


def test_a_list_of_chosen_countries_with_the_new_names_is_not_refused(up):
	"""The tuner still has the old name when the first list of this project is installed."""
	index = {"parts": [{"kind": "terrestrial", "group": "country", "code": "nl", "alpha3": "NLD"}]}
	old = b'<locations><terrestrial name="Default"/><terrestrial name="Hill (Oldland)" countrycode="NLD"/></locations>'
	t = up.regionchoice.build(MAP, REGIONS)
	assert up.suggest_networks("terrestrial", index, ["Hill (Oldland)"], old, "", {}, t)["codes"] == ["nl"]
	assert up.suggest_networks("terrestrial", index, ["Hill (Oldland)"], b"", "", {}, t)["codes"] == ["nl"]  # by the table
	info = {"networks": 1, "transponders": 1, "names": ["Hill"]}
	selection = {"networks": 1, "transponders": 1, "names": ["Hill (Oldland)"]}
	up.check_selection("terrestrial", info, dict(selection, region_table=t))
	with pytest.raises(up.UploadError):
		up.check_selection("terrestrial", info, selection)
	with pytest.raises(up.UploadError):
		up.check_selection("terrestrial", dict(info, names=["Elsewhere"]), dict(selection, region_table=t))


# --- the plugin on enigma2 --------------------------------------------------------------------------------------------

class Setting:
	"""enigma2's ConfigSelection: an unknown saved name gives the first entry, which is not written to the settings."""

	def __init__(self, names, saved=None):
		self.choices, self.saved_value, self.save_forced = list(names), saved, False
		self._value = saved if saved in names else names[0]

	value = property(lambda self: self._value, lambda self, v: setattr(self, "_value", v if v in self.choices else self.choices[0]))

	def save(self):
		self.saved_value = None if self._value == self.choices[0] and not self.save_forced else self._value


class Timer:
	def __init__(self):
		self.callback, self.started = [], []

	def start(self, ms, once=False):
		self.started.append(ms)

	startLongTimer = start


def section(**items):
	return types.SimpleNamespace(**items)


class Box:
	"""One receiver: its settings outlive a restart of the GUI (start), which loads a list."""

	def __init__(self, monkeypatch, tmp_path, form="openatv"):
		self.monkeypatch, self.tmp, self.form = monkeypatch, tmp_path, form
		self.saved, self.cable, self.notes, self.saves = {}, {}, [], 0
		self.recording = self.standby = False
		self.confirmed = False

	def start(self, loaded, cables=()):
		p = self.p = load_plugin(self.monkeypatch, dict(full_enigma(), eTimer=Timer))
		self.monkeypatch.setattr(p, "WORKDIR", str(self.tmp))
		self.monkeypatch.setattr(p, "STATE_FILE", str(self.tmp / "state.json"))
		self.monkeypatch.setattr(p, "is_recording", lambda session: self.recording)
		self.monkeypatch.setattr(p, "in_standby", lambda: self.standby)
		self.monkeypatch.setattr(p, "current_state", lambda: p.uploader.load_json(p.STATE_FILE))
		self.monkeypatch.setattr(p, "guessed_country", lambda: "NL")
		self.monkeypatch.setattr(p, "save_settings_of_enigma2", self.store)
		p.nimmanager.terrestrialsList = [(n, 0, "") for n in loaded]
		p.nimmanager.cablesList = [(n, 0, "") for n in cables]
		mode = section(value="enabled")
		self.nims = []
		for i in range(2):
			t, c = Setting(loaded, self.saved.get(i)), Setting(cables or ["-"], self.cable.get(i))
			ok = section(value=self.confirmed)
			self.nims.append(section(dvbs=section(), dvbt=section(terrestrial=t, configMode=mode, settingsConfigured=ok),
				dvbc=section(scan_provider=c, configMode=mode, settingsConfigured=ok)) if self.form == "openatv"
				else section(terrestrial=t, cable=section(scan_provider=c), configMode=mode))
		p.config.Nims = self.nims
		p.MessageBox = section(TYPE_INFO=1)
		notifications = types.ModuleType("Tools.Notifications")
		notifications.AddNotification = lambda screen, text, *a, **k: self.notes.append(text)
		notifications.AddNotificationWithCallback = lambda answered, screen, **k: self.notes.append((k["title"], k["list"], answered))
		tools = types.ModuleType("Tools")
		tools.Notifications = notifications
		self.monkeypatch.setitem(sys.modules, "Tools", tools)
		self.monkeypatch.setitem(sys.modules, "Tools.Notifications", notifications)
		choice_box = types.ModuleType("Screens.ChoiceBox")
		choice_box.ChoiceBox = object
		self.monkeypatch.setitem(sys.modules, "Screens.ChoiceBox", choice_box)
		self.session = section(dialog_stack=[], current_dialog=None)
		self.choice = p.RegionChoice(self.session)
		self.choice.check()
		return self

	def elements(self):
		return [n.dvbt.terrestrial if self.form == "openatv" else n.terrestrial for n in self.nims]

	def store(self):
		self.saves += 1
		self.saved = {i: e.saved_value for i, e in enumerate(self.elements()) if e.saved_value is not None}
		cables = [(n.dvbc if self.form == "openatv" else n.cable).scan_provider for n in self.nims]
		self.cable = {i: e.saved_value for i, e in enumerate(cables) if e.saved_value is not None}

	def state(self):
		return json.loads((self.tmp / "state.json").read_text())


@pytest.fixture(params=["openatv", "openpli"])
def box(request, monkeypatch, tmp_path):
	(tmp_path / "terrestrial-region-table.json").write_text(json.dumps(table().to_json()))
	return Box(monkeypatch, tmp_path, request.param)


def test_every_tuner_on_its_own_and_only_once(box):
	"""Every tuner gets its new name once, on both forms of the keys."""
	box.saved = {0: "Hill (Oldland)", 1: "East B"}
	box.start(NEW)
	assert box.saved == {0: "Hill", 1: "Newland: East"} and box.saves == 1
	assert [e.value for e in box.elements()] == ["Hill", "Newland: East"]  # enigma2 uses it at once
	assert len(box.notes) == 1 and "Tuner A" in box.notes[0] and "Tuner B" in box.notes[0]
	box.start(NEW)
	assert box.saves == 1 and len(box.notes) == 1


def test_never_chosen_only_gives_a_suggestion(box):
	box.start(NEW)
	assert box.saved == {} and box.saves == 0 and box.notes == []
	lines = [str(t) for _st, _a, t in box.p.selftest.regions(box.state())]
	assert lines[0] == "Tuner A: no region chosen yet. Suggestion: Newland: all channels"


def test_a_first_entry_is_written_so_the_next_list_finds_it(box):
	first = ["Hill"] + NEW[:2]
	box.saved = {0: "Hill (Oldland)"}
	box.start(first)
	assert box.saved == {0: "Hill"}


def test_the_question_once_and_the_answer(box):
	box.saved = {0: "Middle"}
	box.start(NEW)
	assert box.saved == {0: "Newland: all channels"} and len(box.notes) == 1
	title, choices, answered = box.notes.pop()
	assert "Middle was split" in " ".join(title.split()) and max(len(line) for line in title.splitlines()) <= 45 and [c[1] for c in choices] == ["Middle South", "Middle North", None]
	box.recording = True  # it started while the question was open
	answered(choices[1])
	assert box.saved == {0: "Newland: all channels"}
	box.start(NEW)
	assert box.saved == {0: "Newland: all channels"}
	box.recording = False
	box.choice.check()
	assert box.saved == {0: "Middle North"} and box.notes == []
	box.start(NEW)
	assert box.saved == {0: "Middle North"} and box.notes == []


def test_the_question_closed_without_a_choice_stays_away(box):
	box.saved = {0: "Middle"}
	box.start(NEW)
	box.notes.pop()[2](None)
	box.start(NEW)
	assert box.saved == {0: "Newland: all channels"} and box.notes == []


def test_the_image_list_and_back_with_the_note_of_each(box):
	"""The list of the image, the previous list and ours again: the name follows the list each time."""
	box.saved = {0: "East B"}
	for loaded, want in ((NEW, "Newland: East"), (OLD, "East B"), (NEW, "Newland: East")):
		box.start(loaded)
		assert box.saved == {0: want}
	assert len(box.notes) == 3


def test_15_nothing_changes_during_a_recording_or_a_scan(box):
	box.saved = {0: "Hill (Oldland)"}
	box.recording = True
	box.start(NEW)
	assert box.saved == {0: "Hill (Oldland)"} and box.choice.timer.started[-1] == box.p.REGION_RETRY_MS and not box.notes
	box.recording = False
	screen = type("ServiceScan", (), {"__module__": "Screens.ServiceScan"})()
	for where in ("current", "stack", "job"):
		box.session.current_dialog = screen if where == "current" else None
		box.session.dialog_stack = [(screen, True)] if where == "stack" else []
		box.p.active_job.name = "scan" if where == "job" else None
		box.choice.check()
		assert box.saved == {0: "Hill (Oldland)"}, where
	box.p.active_job.name = None
	box.choice.check()
	assert box.saved == {0: "Hill"}


def test_nothing_changes_while_the_old_name_can_not_be_kept(box, capsys):
	"""A full disk: without the old name in state.json there is no exact way back, so the region is converted when there
	is space again. No error in the log of enigma2, one line that says why."""
	box.saved, full = {0: "East B"}, [True]
	load = load_plugin

	def loaded(*args):
		p = load(*args)
		write = p.uploader.write_atomic

		def limited(path, data):
			if full[0]:
				raise OSError(28, "No space left on device")
			return write(path, data)
		box.monkeypatch.setattr(p.uploader, "write_atomic", limited)
		return p
	box.monkeypatch.setitem(globals(), "load_plugin", loaded)
	box.start(NEW)
	out = capsys.readouterr().out
	assert box.saved == {0: "East B"} and box.saves == 0 and box.notes == []
	assert "error in check" not in out and out.count("No space left on device") == 1
	assert box.choice.timer.started[-1] == box.p.REGION_RETRY_MS
	full[0] = False
	box.choice.check()
	assert box.saved == {0: "Newland: East"} and len(box.notes) == 1
	assert box.state()["regions"]["terrestrial"]["0"]["other"] == "East B"
	box.start(OLD)
	assert box.saved == {0: "East B"}  # not East A, which has the same new name


def test_the_note_waits_for_the_end_of_standby(box):
	box.saved, box.standby = {0: "Hill (Oldland)"}, True
	box.start(NEW)
	assert box.saved == {0: "Hill"} and box.notes == []
	box.standby = False
	box.choice.tell()
	assert len(box.notes) == 1
	box.choice.tell()
	assert len(box.notes) == 1


def test_the_notes_of_several_starts_in_standby_are_one_per_tuner(box):
	box.saved, box.standby = {0: "Hill (Oldland)", 1: "East B"}, True
	box.start(NEW)
	box.start(OLD)
	assert not box.state().get("region_notice")  # as it was: nothing to tell
	box.start(NEW)
	box.start(["Hill 2" if n == "Hill" else n for n in NEW])  # "Hill 2" is not in the table: the country list
	box.standby = False
	box.choice.tell()
	assert len(box.notes) == 1 and box.notes[0].splitlines()[0].startswith("Tuner B: the region or provider East B is now")
	assert "Hill (Oldland) is not in this list; Newland: all channels" in box.notes[0]


def test_a_provider_without_a_table_is_kept_and_named(box):
	box.cable = {0: "My provider"}
	box.start(NEW, cables=["First", "Second"])
	assert box.saves == 0 and "My provider is not in the list" in box.notes[0]
	box.start(NEW, cables=["First", "My provider"])
	assert box.cable == {0: "My provider"} and len(box.notes) == 1


def test_a_list_that_is_not_loaded_keeps_what_was_remembered(box):
	box.saved = {0: "East B"}
	box.start(NEW)
	box.p.nimmanager.terrestrialsList = []
	box.choice.check()
	assert box.state()["regions"]["terrestrial"]["0"]["other"] == "East B"


def test_16_only_the_tuner_settings_are_written(box):
	box.saved = {0: "Hill (Oldland)"}
	box.start(NEW)
	assert sorted(f.name for f in box.tmp.iterdir()) == ["state.json", "state.json.lock", "terrestrial-region-table.json"]


def test_18_the_self_test_shows_the_names_and_the_report_does_not(box):
	box.saved = {0: "Hill (Oldland)", 1: "Gone"}
	box.start(NEW)
	results = box.p.selftest.regions(box.state())
	assert [str(t) for _s, _a, t in results] == ["Tuner A: the region or provider Hill (Oldland) is now called Hill.",
		"Tuner B: Gone is not in this list; Newland: all channels is used now."]
	for text in (box.p.selftest.report_markdown(results), json.dumps(box.p.selftest.to_json(results)), box.p.selftest.qr_body(results)):
		assert "Hill" not in text and "Newland" not in text
	assert "<region> is now called <region>" in box.p.selftest.report_markdown(results)


def test_the_conversion_is_no_change_of_the_tuners_for_the_lists(box):
	box.saved = {0: "Hill (Oldland)"}
	(box.tmp / "state.json").write_text(json.dumps({"lists": {"fingerprint": "before"}}))
	prints = iter(["before", "after"])
	real = load_plugin

	def loaded(*a, **k):
		p = real(*a, **k)
		box.monkeypatch.setattr(p, "lists_context", lambda temporary_all=False: {"fingerprint": next(prints)})
		return p
	box.monkeypatch.setitem(globals(), "load_plugin", loaded)
	box.start(NEW)
	assert box.state()["lists"]["fingerprint"] == "after"


# --- a list that something else replaced ------------------------------------------------------------------------------

def test_a_replaced_list_is_put_back_once(box, monkeypatch):
	"""A settings package or a flash took our file away."""
	box.start(NEW)
	p = box.p
	target = box.tmp / "list.xml"
	target.write_bytes(b"ours")
	state = {"regions": {"terrestrial": {"0": {"current": "Hill", "by": "user"}}},
		"terrestrial": {"installed_sha": hashlib.sha1(b"ours").hexdigest()}}
	monkeypatch.setattr(p.uploader, "network_target", lambda kind: str(target))
	monkeypatch.setattr(p, "box_tuners", lambda: {"terrestrial"})
	monkeypatch.setattr(p, "timer_begins", lambda session: [])
	started = []
	monkeypatch.setattr(p, "update_satellites", lambda done, **k: started.append(1))
	box.standby = True
	s = p.Scheduler.__new__(p.Scheduler)
	s.session, s.generation = box.session, 0
	weekly = {"satellites": {"schedule": "weekly"}}
	now = 1800000000
	assert not s.lists_put_back(now, weekly, state)  # it is still ours
	target.write_bytes(b"of a settings package")
	assert not s.lists_put_back(now, {"satellites": {"schedule": "off"}}, state)
	assert not s.lists_put_back(now, weekly, dict(state, regions={}))
	box.standby = False
	assert not s.lists_put_back(now, weekly, state) and not started
	box.standby = True
	assert s.lists_put_back(now, weekly, state) and started == [1]
	assert not s.lists_put_back(now, weekly, dict(state, **box.state()) | {"regions": state["regions"]})  # once for this file


def test_a_replaced_list_stays_without_automatic_updates_also_after_a_change_of_the_tuners(box, monkeypatch):
	box.start(NEW)
	p, target = box.p, box.tmp / "list.xml"
	monkeypatch.setattr(p.uploader, "network_target", lambda kind: str(target) if kind == "terrestrial" else str(box.tmp / "none"))
	monkeypatch.setattr(p, "timer_begins", lambda session: [])
	monkeypatch.setattr(p, "lists_context", lambda temporary_all=False: {"fingerprint": "new"})
	started = []
	monkeypatch.setattr(p, "update_satellites", lambda done, **k: started.append(1))
	state = {"lists": {"fingerprint": "old"}, "terrestrial": {"installed_sha": hashlib.sha1(b"ours").hexdigest(), "selection": "nl"}}
	(box.tmp / "state.json").write_text(json.dumps(state))
	box.standby = True
	s = p.Scheduler.__new__(p.Scheduler)
	s.session, s.generation = box.session, 0
	off = {"satellites": {"schedule": "off"}}
	target.write_bytes(b"of a settings package")
	assert not s.lists_follow_tuners(1800000000, off, state) and not started
	target.write_bytes(b"ours")
	assert s.lists_follow_tuners(1800000000, off, state) and started == [1]  # our own list follows the tuners, as before


# --- the removal of the package ---------------------------------------------------------------------------------------

def xml(names):
	return ("<locations>" + "".join('<terrestrial name="%s"/>' % n for n in names) + "</locations>").encode()


@pytest.fixture
def tree(tmp_path):
	"""/etc of a box with our terrestrial.xml and a converted tuner."""
	etc, tuxbox = tmp_path / "enigma2", tmp_path / "tuxbox"
	work = etc / "channellistsupdate"
	work.mkdir(parents=True)
	tuxbox.mkdir()
	(tuxbox / "terrestrial.xml").write_bytes(xml(OLD))
	(etc / "terrestrial.xml").write_bytes(xml(NEW))
	(etc / "settings").write_bytes("config.misc.x=\udcff\r\nconfig.Nims.0.dvbt.terrestrial=Newland: East\nconfig.Nims.1.terrestrial=Hill\n"
		"config.Nims.0.dvbt.terrestrial_5V=on\n".encode("utf-8", "surrogateescape"))
	(work / "terrestrial-region-table.json").write_text(json.dumps(table().to_json()))
	state = {"terrestrial": {"installed_sha": hashlib.sha1(xml(NEW)).hexdigest()}, "regions": {"terrestrial": {
		"0": {"current": "Newland: East", "other": "East B", "by": "plugin", "how": "same"}, "1": {"current": "Hill", "by": "user"}}}}
	(work / "state.json").write_text(json.dumps(state))
	return tmp_path


def remove(tree):
	out = subprocess.run([sys.executable, "-I", str(RC_PATH), "uninstall", str(tree / "enigma2"), str(tree / "tuxbox")], capture_output=True, text=True)
	assert out.returncode == 0, out.stderr
	return out.stdout


def test_8_the_removal_puts_the_list_and_the_names_back(tree):
	remove(tree)
	etc = tree / "enigma2"
	assert not (etc / "terrestrial.xml").exists() and (etc / "channellistsupdate" / "terrestrial.xml.previous").read_bytes() == xml(NEW)
	assert (etc / "settings").read_bytes() == ("config.misc.x=\udcff\r\nconfig.Nims.0.dvbt.terrestrial=East B\nconfig.Nims.1.terrestrial=Hill (Oldland)\n"
		"config.Nims.0.dvbt.terrestrial_5V=on\n").encode("utf-8", "surrogateescape")
	assert json.loads((etc / "channellistsupdate" / rc.UNINSTALL).read_text()) == {"terrestrial": {"0": "East B", "1": "Hill (Oldland)"}}


def test_8_the_users_own_list_comes_back(tree):
	own = xml(OLD + ["Mine"])
	(tree / "enigma2" / "channellistsupdate" / "terrestrial.xml.own").write_bytes(own)
	remove(tree)
	assert (tree / "enigma2" / "terrestrial.xml").read_bytes() == own


def test_8_the_last_own_list_comes_back_not_the_first(tree):
	later = xml(OLD + ["Mine, later"])
	(tree / "enigma2" / "channellistsupdate" / "terrestrial.xml.own").write_bytes(xml(OLD + ["Mine"]))
	(tree / "enigma2" / "channellistsupdate" / "terrestrial.xml.own-later").write_bytes(later)
	remove(tree)
	assert (tree / "enigma2" / "terrestrial.xml").read_bytes() == later


@pytest.mark.parametrize("change", ["user", "replaced", "no way back"])
def test_8_nothing_is_touched_without_a_reason(tree, change):
	etc = tree / "enigma2"
	state = json.loads((etc / "channellistsupdate" / "state.json").read_text())
	if change == "user":
		state["regions"]["terrestrial"]["0"] = {"current": "Newland: East", "by": "user"}
	elif change == "replaced":
		(etc / "terrestrial.xml").write_bytes(xml(NEW + ["more"]))
	else:
		(tree / "tuxbox" / "terrestrial.xml").write_bytes(xml(["Default"]))
	(etc / "channellistsupdate" / "state.json").write_text(json.dumps(state))
	before = {f: f.read_bytes() for f in tree.rglob("*") if f.is_file()}
	remove(tree)
	assert {f: f.read_bytes() for f in tree.rglob("*") if f.is_file()} == before


def test_8_the_running_enigma2_gets_the_names_too(box):
	box.saved = {0: "East B"}
	box.start(NEW)
	(box.tmp / rc.UNINSTALL).write_text(json.dumps({"terrestrial": {"0": "East B", "7": "x"}}))
	box.p.autostart(1)
	assert box.saved == {0: "East B"} and not (box.tmp / rc.UNINSTALL).exists()
	saves = box.saves
	box.p.autostart(1)  # a normal stop
	assert box.saves == saves


def test_8_a_package_that_is_back_forgets_the_removal(box):
	box.start(NEW)
	(box.tmp / rc.UNINSTALL).write_text("{}")
	box.p.start_region_choice(box.session)
	assert not (box.tmp / rc.UNINSTALL).exists()


def test_the_package_runs_it_before_a_removal_only():
	text = (ROOT / "clients" / "enigma2" / "build_ipk.py").read_text(encoding="utf-8")
	prerm = text[text.index('PRERM = """'):text.index("# Removing the package (not an upgrade)")]
	assert prerm.index("upgrade) ;;") < prerm.index("regionchoice.py\" uninstall")


@pytest.mark.parametrize("codec,found", [("iso-8859-1", ["Köln"]), ("windows-1252", ["Köln"]), ("no-such-encoding", []), ("shift_jis", [])])
def test_the_names_of_a_list_in_another_encoding(tmp_path, codec, found):
	"""The cables.xml of OpenATV declares iso-8859-1; an encoding Python can not read is a list without names, no crash."""
	path = tmp_path / "cables.xml"
	path.write_bytes(('<?xml version="1.0" encoding="%s"?>\n<cables><cable name="Köln"/></cables>' % codec).encode("iso-8859-1"))
	assert rc.list_names(str(path)) == found


def test_a_table_with_the_ids_of_before_still_works():
	"""nl:all and nl:scan were the IDs of the two lists of a country until December 2026: a box can have them in its table."""
	rows = [{"old": "Digitenne", "kind": "1:1", "new": ["nl:all"], "likely": "nl:all"}]
	table = rc.build({"format": 1, "countries": {"NL": rows}},
		{"format": 1, "regions": [{"id": "nl:all", "name": "Netherlands: all channels in use"}, {"id": "nl:scan", "name": "Netherlands: all channels, scan list"}]})
	assert set(table.names) == {"nl:in-use", "nl:possible"}
	new = rc.build({"format": 1, "countries": {}}, {"format": 1, "regions": [
		{"id": "nl:in-use", "name": "Netherlands: channels in use (Europe DVB-T)"}]}, table)
	assert new.find("Netherlands: all channels in use", {"Netherlands: channels in use (Europe DVB-T)"})[0] == "Netherlands: channels in use (Europe DVB-T)"
