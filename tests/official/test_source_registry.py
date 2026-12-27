"""The registry of the official sources (dvbgen/official/registry.py) finds the parser modules itself: a new source is a
new module, without a line in a shared file. What belongs to a source is checked here: its test file, its sample and its
rows in the tables of the documentation."""
import dataclasses
import re
import types
from pathlib import Path

import pytest

from dvbgen import official
from dvbgen.official import channelplan, guard, registry
from dvbgen.official.parsers import cables_be_voo, terrestrial_cz_ctu, terrestrial_nz_rsm

from official_samples import samples

ROOT = Path(__file__).resolve().parents[2]
PARSERS = ROOT / "dvbgen" / "official" / "parsers"
DOCS = ROOT / "docs" / "sources"


def module(name, **attributes):
	m = types.ModuleType(f"dvbgen.official.parsers.{name}")
	vars(m).update(attributes)
	return m


def renamed(feed, name, **changes):
	return dataclasses.replace(feed, name=name, **changes)


def test_every_module_with_a_feed_is_a_source():
	written = {n for p in PARSERS.glob("*.py") for n in re.findall(r'^FEED\w* = FeedSource\("([a-z0-9-]+)"', p.read_text(encoding="utf-8"), re.M)}
	assert written == set(registry.BY_NAME) and len(registry.SOURCES) == len(written)
	checks = {p.stem for p in PARSERS.glob("*.py") if re.search(r"^CHECK = Source\(", p.read_text(encoding="utf-8"), re.M)}
	assert len(checks) == len(registry.CHECKS) and official.SOURCES is registry.CHECKS


def test_the_order_of_the_sources_of_before_stays_and_a_new_one_comes_after_them():
	names = [s.name for s in registry.SOURCES]
	assert [n for n in names if n in registry.FIRST] == [n for n in registry.FIRST if n in names]
	assert list(registry.CHECKS)[:4] == ["GB", "CZ", "FI", "ES"]
	new = [module("cables_be_zz", FEED=renamed(cables_be_voo.FEED, "be-zz")), module("cables_be_aa", FEED=renamed(cables_be_voo.FEED, "be-aa"))]
	feeds, checks = registry.discover(new + [cables_be_voo, terrestrial_cz_ctu])
	assert [s.name for s in feeds] == ["cz-ctu", "be-voo", "be-aa", "be-zz"] and list(checks) == ["CZ"]


def test_a_new_module_in_the_folder_is_found_without_another_change(tmp_path, monkeypatch):
	(tmp_path / "found_parsers").mkdir()
	(tmp_path / "found_parsers" / "__init__.py").write_text("")
	(tmp_path / "found_parsers" / "_helper.py").write_text("raise RuntimeError('a helper is not imported')\n")
	(tmp_path / "found_parsers" / "cables_be_new.py").write_text("import dataclasses\nfrom dvbgen.official.parsers import cables_be_voo\n"
		"FEED = dataclasses.replace(cables_be_voo.FEED, name='be-new')\n")
	monkeypatch.syspath_prepend(str(tmp_path))
	import found_parsers
	assert [s.name for s in registry.discover(registry.modules(found_parsers))[0]] == ["be-new"]


@pytest.mark.parametrize("modules, message", [
	([module("cables_be_none")], "no FEED"),
	([module("terrestrial_be_voo", FEED=cables_be_voo.FEED)], "must start with cables_be_"),
	([module("cables_nl_voo", FEED=cables_be_voo.FEED)], "must start with cables_be_"),
	([cables_be_voo, module("cables_be_again", FEED=cables_be_voo.FEED)], "be-voo is there twice"),
	([terrestrial_cz_ctu, module("terrestrial_cz_two", FEED=renamed(terrestrial_cz_ctu.FEED, "cz-two"), CHECK=terrestrial_cz_ctu.CHECK)],
		"second list for the check of CZ"),
	([module("terrestrial_us_fcc", FEED=renamed(terrestrial_nz_rsm.FEED, "us-fcc", country="US"))], "no TV channel plan for the country 'US'")],
	ids=["no feed", "delivery", "country", "twice", "check twice", "no channel plan"])
def test_a_module_that_is_not_right_is_refused(modules, message):
	with pytest.raises(ValueError, match=message):
		registry.discover(modules)


def test_every_terrestrial_country_has_a_channel_plan():
	assert all(channelplan.plan_of(s.country) for s in registry.SOURCES if s.delivery == "terrestrial")


def test_every_source_has_its_own_test_file_and_the_workflow_ones_a_sample():
	for path in PARSERS.glob("[a-z]*.py"):
		name = path.stem.split("_", 1)[1]
		assert (ROOT / "tests" / "official" / f"test_{name}.py").exists(), f"tests/official/test_{name}.py for {path.name}"
	assert set(samples()) >= {s.name for s in registry.WORKFLOW}


def test_the_guard_baseline_is_one_file_with_a_section_per_kind():
	"""The satellite feeds (made and checked by the maintainers' export) and the cable and terrestrial feeds have one
	baseline file, each in its own section; every name is a feed that exists."""
	import json
	doc = json.loads(Path(guard.BASELINE).read_text(encoding="utf-8"))
	assert set(doc) == {"feeds", "networks"}
	assert set(doc["feeds"]) == {"kingofsat.json", "lyngsat.json"}
	assert all(set(c) == {"transponders", "positions"} and min(c.values()) > 0 for c in doc["feeds"].values())
	assert set(doc["networks"]) <= set(registry.FEEDS)
	assert set(guard.read_baseline(guard.BASELINE)) == set(doc["networks"])


# Sources without a lower limit yet, with the reason: a new source whose first whole feed has not been looked at. Take it out
# and add its counts to guard-baseline.json (sources.py baseline) once it is there.
NO_BASELINE_YET = {"th-nbtc": "never read yet: it waits for its key"}


def test_every_source_has_a_lower_limit():
	"""Without one the first feed may have a single line, and a feed may lose a little every week without an end."""
	baseline = guard.read_baseline(guard.BASELINE)
	missing = {s.name for s in registry.SOURCES if s.feed not in baseline}
	assert missing == set(NO_BASELINE_YET), "guard-baseline.json and NO_BASELINE_YET do not fit the sources"
	assert all(reason.strip() for reason in NO_BASELINE_YET.values())


def test_the_feeds_in_this_repository_are_all_read():
	"""A feed that is left out only gives a warning in the run that makes the lists, and its lists are not made."""
	from dvbgen.official import feeds
	said = []
	found = feeds.read_maintainers(str(ROOT / "inputs" / "feeds"), out=said.append)
	assert said == []
	assert set(found) == {s.feed for s in registry.MAINTAINERS if (ROOT / "inputs" / "feeds" / s.feed).exists()}


def test_the_feeds_in_this_repository_are_not_below_their_limit():
	from dvbgen.official import network_feed
	baseline = guard.read_baseline(guard.BASELINE)
	for s in registry.MAINTAINERS:
		path = ROOT / "inputs" / "feeds" / s.feed
		if path.exists() and s.feed in baseline:
			assert guard.compare(network_feed.counts(network_feed.read(str(path))[1]), None, baseline[s.feed]) == "", s.name


# ---------------------------------------------------------------- the tables of the documentation

def rows(page, start, end=None):
	"""The rows (lists of cells) of every table on a page from the heading start to the heading end, without their header lines."""
	text = (DOCS / page).read_text(encoding="utf-8")
	text = text[text.index(f"\n{start}\n"):text.index(f"\n{end}\n") if end else None]
	return [[c.strip() for c in re.split(r"(?<!\\)\|", line.strip("|"))] for line in text.splitlines()
		if line.startswith("|") and "`" in line]


def names(cell):
	return re.findall(r"`([a-z]{2}-[a-z0-9]+)`", cell)


def problems(sources, feeds, takedown, delivered):
	"""What the tables miss or have wrong for the sources, as short texts. feeds: {delivery: rows}."""
	out = []
	found = [(n, kind) for kind, table in feeds.items() for r in table for n in names(r[0])]
	by_hand = [n for r in delivered for n in names(r[1])]
	for s in sources:
		if found.count((s.name, s.delivery)) != 1:
			out.append(f"{s.name}: not once in the {s.delivery} table of cables-terrestrial-feeds.md")
		file = f"`{s.parse.__module__.rsplit('.', 1)[-1]}.py`" if s.parse else ""
		if not any(f"`{s.feed}`" in r[2] and file in r[1] for r in takedown):
			out.append(f"{s.name}: no row with its feed and module in the takedown table")
		if by_hand.count(s.name) != s.maintainers:
			out.append(f"{s.name}: \"Feeds of the maintainers\" does not agree with maintainers={s.maintainers}")
	known = {s.name for s in sources}
	return out + [f"{n}: a row in cables-terrestrial-feeds.md but no source" for n, _ in found if n not in known]


def tables():
	page = "cables-terrestrial-feeds.md"
	return ({"cable": rows(page, "## Cable", "## Terrestrial"), "terrestrial": rows(page, "## Terrestrial", "## ATSC"),
		"atsc": rows(page, "## ATSC", "## Feeds of the maintainers")}, rows("takedown.md", "## When a source asks to stop (takedown)"),
		rows(page, "## Feeds of the maintainers", "## The format"))


def test_the_tables_of_the_documentation_have_every_source():
	"""What the terrestrial table says about complete lists is checked in test_complete_feeds.py; the tables with the terms are generated."""
	assert problems(registry.SOURCES, *tables()) == []


def test_a_missing_or_wrong_row_is_found():
	new = renamed(cables_be_voo.FEED, "be-new")
	assert len(problems([*registry.SOURCES, new], *tables())) == 2
	assert problems([s for s in registry.SOURCES if s.name != "be-voo"], *tables()) == ["be-voo: a row in cables-terrestrial-feeds.md but no source"]
	wrong = [renamed(s, s.name, maintainers=not s.maintainers) if s.name == "be-voo" else s for s in registry.SOURCES]
	assert problems(wrong, *tables()) == ['be-voo: "Feeds of the maintainers" does not agree with maintainers=True']
