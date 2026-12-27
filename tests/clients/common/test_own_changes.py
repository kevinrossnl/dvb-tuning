"""What an update changed for the satellites, regions and providers set in the tuners of this box: counted on the box between
the list it had and the new one, kept in state.json until the note on the TV was shown."""
import json

import pytest

from test_lists_selection import Results, box, ctx, terrestrial, update
from test_network_files import up

SETTINGS = "config.Nims.2.dvbt.terrestrial=DEU region 4\nconfig.Nims.1.dvbc.scan_provider=NLD provider 3\n"
DISH = {"positions": [192, 235], "rotor": False, "site": None}


def tp(freq, pol=0, **kw):
	values = dict({"frequency": freq * 1000, "symbol_rate": 27500000, "polarization": pol, "fec_inner": 3, "system": 0, "modulation": 1}, **kw)
	return "<transponder %s/>" % " ".join('%s="%s"' % x for x in values.items())


def sats(**positions):
	"""sats(p192=[...]) -> satellites.xml"""
	rows = "".join('<sat name="%s Test" flags="1" position="%d">%s</sat>' % (k, int(k[1:]), "".join(v)) for k, v in positions.items())
	return ("<satellites>%s</satellites>" % rows).encode()


def found(old, new, tuners=DISH):
	return up.own_changes("satellites", old, new, ctx(tuners=tuners))


def test_only_the_satellites_of_the_tuners():
	old, new = sats(p192=[tp(11000)], p130=[tp(11000)]), sats(p192=[tp(11000), tp(11100)], p130=[tp(12000)])
	(entry,) = found(old, new)
	assert (entry["kind"], entry["name"], entry["short"]) == ("satellites", "p192 Test", "19.2E")
	assert (entry["added"], entry["removed"], entry["changed"]) == (1, 0, 0) and entry["lines"] == ["+ 11100 H 27500"]
	assert found(old, new, None) == [] and found(old, new, {"positions": [], "rotor": False, "site": None}) == []


def test_new_removed_and_changed_transponders():
	old = sats(p192=[tp(11000), tp(11100, 1), tp(11200)])
	new = sats(p192=[tp(11000, symbol_rate=22000000), tp(11200, system=1, modulation=2), tp(11300, 3)])
	(entry,) = found(old, new)
	assert (entry["added"], entry["removed"], entry["changed"]) == (1, 1, 2)
	assert entry["lines"] == ["+ 11300 R 27500", "- 11100 V 27500", "~ 11000 H 22000", "~ 11200 H 27500"]


@pytest.mark.parametrize("a, b", [
	(tp(11000), tp(11002)),  # the tuner finds it: within 2 MHz
	(tp(11000), tp(11000, fec_inner=4)), (tp(11000), tp(11000, symbol_rate=27499000)),
	(tp(11000, modulation=0), tp(11000, modulation=1)),  # it was not known
	(tp(11000), tp(11000, rolloff=1, pilot=2, inversion=1))],
	ids=["2 MHz", "FEC", "symbol rate", "modulation not known before", "rolloff, pilot, inversion"])
def test_what_makes_no_difference_for_reception_is_no_news(a, b):
	assert found(sats(p192=[a]), sats(p192=[b])) == []


def test_streams_on_one_frequency_are_each_their_own():
	a, b = tp(11000, is_id=1, pls_code=5), tp(11000, is_id=2, pls_code=5)
	(entry,) = found(sats(p192=[a]), sats(p192=[a, b]))
	assert (entry["added"], entry["changed"]) == (1, 0)
	(entry,) = found(sats(p192=[a]), sats(p192=[tp(11000, is_id=1, pls_code=6)]))
	assert (entry["added"], entry["removed"], entry["changed"]) == (0, 0, 1)


def test_two_lines_near_each_other_pair_with_the_nearest():
	assert found(sats(p192=[tp(11000), tp(11002)]), sats(p192=[tp(11001), tp(11002)])) == []


def test_a_new_dish_has_nothing_to_compare_with():
	assert found(sats(p192=[tp(11000)]), sats(p192=[tp(11000)], p235=[tp(11000)])) == []


def test_the_west_in_either_form():
	old, new = sats(**{"p-300": [tp(11000)]}), sats(**{"p-300": []})
	for pos in (-300, 3300):
		(entry,) = found(old, new, {"positions": [pos], "rotor": False, "site": None})
		assert (entry["short"], entry["removed"]) == ("30.0W", 1)


def test_a_positioner_counts_the_satellites_with_channels(monkeypatch, tmp_path):
	"""It reaches everything: the user's satellites are those in the channel list."""
	lamedb = tmp_path / "lamedb5"
	lamedb.write_text("eDVB services /5/\nt:00820000:0001:0001,s:11000000:27500000:0:3:130:2:0\nt:eeee0000:0001:0001,t:474000000:0:5:5:3:2:4:4:2\n")
	monkeypatch.setattr(up, "LAMEDB", str(lamedb))
	old, new = sats(p192=[tp(11000)], p130=[tp(11000)]), sats(p192=[], p130=[])
	rotor = {"positions": [], "rotor": True, "site": None}
	assert [e["short"] for e in found(old, new, rotor)] == ["13.0E"]
	assert [e["short"] for e in found(old, new, dict(rotor, positions=[192]))] == ["13.0E", "19.2E"]
	monkeypatch.setattr(up, "LAMEDB", str(tmp_path / "none"))
	assert found(old, new, rotor) == []


def regions(**nets):
	return ("<locations>%s</locations>" % "".join('<terrestrial name="%s">%s</terrestrial>' % (n, "".join(
		'<transponder centre_frequency="%d" bandwidth="0" constellation="3" system="%d"%s/>' % (f * 1000000, s, x) for f, s, x in v))
		for n, v in nets.items())).encode()


def test_the_region_of_the_tuner():
	c = ctx(settings="config.Nims.2.dvbt.terrestrial=Here\n")
	old = regions(Here=[(474, 0, ""), (482, 1, ' plp_id="0"')], There=[(474, 0, "")])
	new = regions(Here=[(474, 1, ""), (482, 1, ' plp_id="0"'), (482, 1, ' plp_id="1"')], There=[])
	(entry,) = up.own_changes("terrestrial", old, new, c)
	assert (entry["kind"], entry["short"], entry["added"], entry["removed"], entry["changed"]) == ("terrestrial", "Here", 1, 0, 1)
	assert entry["lines"] == ["+ 482 MHz", "~ 474 MHz"]
	assert up.own_changes("terrestrial", old, new, ctx()) == []


def test_a_frequency_that_stays_is_not_removed():
	"""A list of a whole country had a DVB-T and a DVB-T2 line on one frequency and has one line now: the frequency is still there."""
	c = ctx(settings="config.Nims.2.dvbt.terrestrial=All\n")
	old = regions(All=[(474, 1, ""), (474, 0, ""), (482, 0, ""), (490, 1, ' plp_id="0"'), (490, 1, ' plp_id="1"')])
	joined = regions(All=[(474, -1, ""), (482, 0, ""), (490, 1, ' plp_id="0"'), (490, 1, ' plp_id="1"')])
	assert up.own_changes("terrestrial", old, joined, c) == []  # enigma2 tries both on it: no news for this box
	one = regions(All=[(474, 0, ""), (490, 1, ' plp_id="0"')])
	(entry,) = up.own_changes("terrestrial", old, one, c)
	assert entry["lines"] == ["- 482 MHz", "- 490 MHz"] and (entry["removed"], entry["changed"]) == (2, 0)  # 490: the other PLP


def test_a_region_with_another_name_now():
	Table = up.regionchoice.Table
	row = {"old": "Old", "kind": "1:1", "new": ["nl:x"], "likely": "nl:x", "cc": "NL"}
	split = {"old": "Big", "kind": "1:n", "new": ["nl:x", "nl:y"], "likely": "nl:x", "cc": "NL"}
	table = Table([row, split], {"nl:x": "New", "nl:y": "Other"})
	c = dict(ctx(settings="config.Nims.2.dvbt.terrestrial=Old\n"), region_tables={"terrestrial": table})
	(entry,) = up.own_changes("terrestrial", regions(Old=[(474, 0, "")]), regions(New=[(474, 0, ""), (482, 0, "")]), c)
	assert (entry["short"], entry["added"]) == ("New", 1)
	c["settings"] = up.tuner_settings("config.Nims.2.dvbt.terrestrial=Big\n")  # split: the plugin asks which one, no numbers
	assert up.own_changes("terrestrial", regions(Big=[(474, 0, "")]), regions(New=[(474, 0, "")], Other=[(482, 0, "")]), c) == []


def test_a_list_that_can_not_be_read_is_no_news():
	assert found(b"<x", sats(p192=[tp(11000)])) == [] and found(None, sats(p192=[tp(11000)])) == []


# --- in state.json ------------------------------------------------------------------------------------------------

def state_of(path):
	return json.load(open(path)).get("own_changes")


def change(results, a, b):
	path = results.folder / "terrestrial.xml"
	path.write_text(path.read_text().replace(a, b))
	from dvbgen import parts
	parts.write(str(results.root), say=lambda text: None)
	results.sums()


def test_an_update_keeps_what_changed_for_this_box(tmp_path):
	"""The first installation replaces another list (nothing to say); a change of another region neither."""
	results, c = Results(tmp_path), ctx({"TERRESTRIAL_COUNTRIES": "de"}, settings=SETTINGS)
	r, _out, target, state = update("terrestrial", results, tmp_path, c)
	assert r["action"] == "installed" and not state_of(state)
	text = terrestrial()
	own = text.split('name="DEU region 4"', 1)[1].split("</terrestrial>", 1)[0]
	line = [x for x in own.splitlines() if "<transponder" in x][0]
	other = text.split('name="DEU region 5"', 1)[1].split("</terrestrial>", 1)[0]
	change(results, other, other.replace([x for x in other.splitlines() if "<transponder" in x][0] + "\n", ""))
	assert update("terrestrial", results, tmp_path, c)[0]["action"] == "installed" and not state_of(state)
	change(results, own, own.replace(line + "\n", ""))
	seen = len(results.requests)
	assert update("terrestrial", results, tmp_path, c)[0]["action"] == "installed"
	(entry,) = state_of(state)["terrestrial"]
	assert (entry["short"], entry["removed"], entry["told"]) == ("DEU region 4", 1, False)
	assert not [u for u in results.requests[seen:] if "changes" in u]  # nothing extra is downloaded for it
	assert "restored" in up.restore_network("terrestrial", "previous", target=target, workdir=box(tmp_path)[1], state_path=state)
	assert not state_of(state).get("terrestrial")


def entry(name="19.2E", **kw):
	return dict({"kind": "satellites", "name": name, "short": name, "added": 0, "removed": 0, "changed": 0, "lines": []}, **kw)


def test_news_waits_until_it_was_told_and_adds_up(tmp_path):
	state = str(tmp_path / "state.json")
	up.keep_own_changes("satellites", [entry(added=1, lines=["+ a"])], state)
	up.keep_own_changes("satellites", [entry(added=2, removed=1, lines=["+ b"]), entry("13.0E", changed=1)], state)
	assert [(e["short"], e["added"], e["removed"], e["changed"], e["lines"]) for e in state_of(state)["satellites"]] == [
		("19.2E", 3, 1, 0, ["+ a", "+ b"]), ("13.0E", 0, 0, 1, [])]
	up.keep_own_changes("satellites", [], state)  # an update without news for this box: the note still has to come
	assert len(state_of(state)["satellites"]) == 2
	up.own_changes_told(state)
	assert all(e["told"] for e in state_of(state)["satellites"])
	up.keep_own_changes("cables", [entry("X", kind="cables", added=1)], state)
	assert len(state_of(state)["satellites"]) == 2  # still what is new in the satellites.xml of now
	up.keep_own_changes("satellites", [entry(added=1)], state)
	assert [(e["short"], e["added"]) for e in state_of(state)["satellites"]] == [("19.2E", 1)]


def test_what_is_kept_stays_small(tmp_path):
	state = str(tmp_path / "state.json")
	for _n in range(3):
		up.keep_own_changes("satellites", [entry("p%d" % i, added=50, lines=["+ %d" % x for x in range(50)]) for i in range(200)], state)
	kept = state_of(state)["satellites"]
	assert len(kept) == up.OWN_ENTRIES and all(len(e["lines"]) <= up.OWN_LINES and e["added"] == 150 for e in kept)


def test_a_failure_never_stops_the_update(tmp_path, monkeypatch):
	results, c = Results(tmp_path), ctx({"TERRESTRIAL_COUNTRIES": "de"}, settings=SETTINGS)
	update("terrestrial", results, tmp_path, c)
	change(results, "DEU region 5", "DEU region 55")
	monkeypatch.setattr(up, "own_changes", lambda *a: 1 / 0)
	assert update("terrestrial", results, tmp_path, c)[0]["action"] == "installed"


def test_the_satellites_of_a_new_list_too(tmp_path):
	results, c = Results(tmp_path), ctx({"POSITIONS": "19.2E,23.5E"}, tuners=DISH)
	assert update("satellites", results, tmp_path, c)[0]["action"] == "installed"
	path = results.folder / "satellites.xml"
	text = path.read_text()
	part = text.split('position="192"', 1)[1].split("</sat>", 1)[0]
	path.write_text(text.replace(part, part.replace('frequency="11092000"', 'frequency="12692000"')))
	from dvbgen import parts
	parts.write(str(results.root), say=lambda text: None)
	results.sums()
	_r, _o, _t, state = update("satellites", results, tmp_path, c)
	(entry_,) = state_of(state)["satellites"]
	assert (entry_["short"], entry_["added"], entry_["removed"]) == ("19.2E", 1, 1)
