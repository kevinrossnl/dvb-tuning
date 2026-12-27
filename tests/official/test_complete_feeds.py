"""A complete, fresh official terrestrial list (FeedSource.complete) that voted in this run and passes the guard
makes the lines that only the open lists (oe-alliance, OpenPLi, dtv-scan-tables) give in the regions it lists
unconfirmed; they leave through the normal retention (dvbgen/official/complete.py)."""
import dataclasses
import json
import os
import re
from datetime import date, timedelta

import pytest

from dvbgen import networks as nw, report_pages
from dvbgen.official import common, complete, registry, vote
from dvbgen.official import network_feed as feed

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
# se-teracom (one multiplex in Sweden, declared), nl-rdi, ie-2rn and hu-nmhh are marked complete; the tests below mark
# hu-nmhh complete in their own registry as well (so they do not depend on its module).
MARKED = "hu-nmhh"
SE = "se-teracom"


@pytest.fixture(autouse=True)
def marked_complete(monkeypatch):
	monkeypatch.setitem(registry.BY_NAME, MARKED, dataclasses.replace(registry.BY_NAME[MARKED], complete=True))


def region(name, country, mhz_list):
	rows = "".join(f'\t\t<transponder centre_frequency="{m * 1000000}" bandwidth="0"{extra} />\n' for m, extra in
		((m if isinstance(m, tuple) else (m, "")) for m in mhz_list))
	return f'\t<terrestrial name="{name}" flags="5" countrycode="{country}">\n{rows}\t</terrestrial>\n'


def xml(*regions):
	return '<?xml version="1.0" encoding="UTF-8"?>\n<locations>\n' + "".join(regions) + "</locations>\n"


def channel(mhz):
	return (mhz - 306) // 8


def write_feed(folder, source, sites, fetched=None):
	"""sites: {site name: [MHz]} -> folder/terrestrial/<source>.json, fetched (a date) today by default."""
	s = registry.BY_NAME[source]
	lines = [feed.Line("terrestrial", nw.network_key(s.country, site), site, common.terrestrial_values(channel=channel(m)))
		for site, mhz in sites.items() for m in mhz]
	when = (fetched or date.today()).isoformat()
	(folder / "terrestrial").mkdir(parents=True, exist_ok=True)
	feed.write(str(folder / s.feed), lines, source, "terrestrial", when, source_fetched=when + "T04:00:00Z",
		attribution="Source: " + source)


def run(tmp_path, monkeypatch, sources, feeds=None, previous=None, days=3, vote_on="on", max_age=None, tag="out",
		limits=False, baseline=False):
	from dvbgen.__main__ import main
	monkeypatch.setenv(vote.SETTING, vote_on)
	if isinstance(baseline, dict):  # a baseline of its own: {feed path: {"transponders", "networks"}}
		path = tmp_path / f"{tag}-baseline.json"
		path.write_text(json.dumps({"networks": baseline}), encoding="utf-8")
		monkeypatch.setattr(complete, "BASELINE", str(path))
	elif not baseline:  # the small feeds of these tests are far below the real baseline
		monkeypatch.setattr(complete, "BASELINE", str(tmp_path / "no-baseline.json"))
	if max_age is not None:
		monkeypatch.setenv(complete.SETTING, str(max_age))
	else:
		monkeypatch.delenv(complete.SETTING, raising=False)
	args = ["networks", "--delivery", "terrestrial"]
	for name, text in sources.items():
		src = tmp_path / f"{tag}-{name}.xml"
		src.write_text(text, encoding="utf-8")
		args += ["--source", f"terrestrialxml:{name}={src}:{1.5 if name == 'oe-alliance' else 1}"]
	out, report = tmp_path / f"{tag}.xml", tmp_path / f"{tag}.md"
	args += ["--out", str(out), "--report", str(report), "--remove-after-days", str(days)]
	if feeds:
		args += ["--feeds", str(feeds)]
	if limits:
		args += ["--band-limits", os.path.join(ROOT, "curated", "terrestrial", "band-limits.json")]
	if previous:
		prev = tmp_path / f"{tag}-previous.xml"
		prev.write_text(previous, encoding="utf-8")
		args += ["--previous", str(prev), "--state", str(tmp_path / "none.json")]
	pages = tmp_path / f"{tag}-pages"
	pages.mkdir()
	with report_pages.collecting(pages):
		assert main(args) == 0
		text = report.read_text() + "".join(report_pages.markdown(kind, code, parts) for (kind, code), parts in report_pages.pages().items())
	nets = nw.read_output(str(out), "terrestrial")
	return {n.name: [t.centre_frequency // 1000000 for t in n.transponders] for n in nets}, text


def test_se_teracom_and_nl_rdi_are_marked_complete_only_se_teracom_with_a_declared_single_multiplex():
	"""registry.SOURCES, not the registry the fixture changes. Sweden has one multiplex (MUX 1, SVT) since
	January 2026, so one channel per site is the real situation of the Teracom list; it is declared in the module.
	nl-rdi (2026-12-21): every multiplex at every site (5 or 6 channels at each of its 51 sites), a guard baseline, its
	sites are the regions of the open lists (the rest stays as "not known to the list")."""
	assert {s.name for s in registry.SOURCES if s.complete} == {SE, "nl-rdi", "ie-2rn", "hu-nmhh", "pl-uke", "gb-ofcom", "nz-rsm"}
	# every complete feed has a guard baseline: a broken delivery removes nothing
	assert {s.feed for s in registry.SOURCES if s.complete} <= set(json.load(open(complete.BASELINE))["networks"])
	# hu-nmhh: national and local networks; guard baseline
	assert "terrestrial/hu-nmhh.json" in json.load(open(complete.BASELINE))["networks"]
	# pl-uke: complete, declares its local stations of one channel; guard baseline
	assert registry.BY_NAME["pl-uke"].local_sites and registry.BY_NAME["pl-uke"].complete
	assert "terrestrial/pl-uke.json" in json.load(open(complete.BASELINE))["networks"]
	assert "terrestrial/nl-rdi.json" in json.load(open(complete.BASELINE))["networks"]
	# ie-2rn: two multiplexes at each of its 66 sites, every line of the open lists in
	# the 64 regions it shares with them is in it; guard baseline
	assert json.load(open(complete.BASELINE))["networks"]["terrestrial/ie-2rn.json"] == {"transponders": 132, "networks": 66}
	# nz-rsm: the table has every licence of the band at every site; what it does not have was allocated to the Crown
	assert json.load(open(complete.BASELINE))["networks"]["terrestrial/nz-rsm.json"] == {"transponders": 132, "networks": 25}
	assert {s.name for s in registry.SOURCES if s.multiplexes} == {SE}
	declared = registry.BY_NAME[SE].multiplexes
	assert declared.count == 1 and declared.since == "2026-01-12" and declared.url.startswith("https://")
	assert declared.reference
	# not complete: ČTÚ (most sites with one channel, its sites split per licence), the Spanish lists (no local
	# multiplexes), MEO (2022), DVB-T2 HD (no local stations), Levira (MUX4 stopped for the time being: its lines stay)
	for name in ("cz-ctu", "es-mtdfp", "es-mtdfpregional", "pt-meo", "de-dvbt2hd", "ee-levira"):
		assert not registry.BY_NAME[name].complete


def test_a_declaration_is_checked_and_named_with_its_source_and_date_in_the_docs():
	for bad in ({"count": 0}, {"since": "January 2026"}, {"url": "http://example.org"}, {"reference": ""}):
		with pytest.raises(ValueError):
			common.Multiplexes(**{"count": 1, "since": "2026-01-12", "reference": "x", "url": "https://example.org", **bad})
	text = open(os.path.join(ROOT, "docs", "sources", "cables-terrestrial-official.md"), encoding="utf-8").read()
	for s in registry.SOURCES:
		if s.multiplexes:
			assert s.complete and s.delivery == "terrestrial"
			assert s.multiplexes.url in text and s.multiplexes.since in text and f"`{s.name}`" in text


def test_the_maximum_age_is_a_setting_with_a_documented_default():
	assert complete.max_age({}) == complete.DEFAULT_MAX_AGE_DAYS == 45
	assert complete.max_age({complete.SETTING: "30"}) == 30
	assert complete.max_age({complete.SETTING: "x"}) == 45 and complete.max_age({complete.SETTING: "-1"}) == 45
	results = open(os.path.join(ROOT, ".github", "workflows", "results.yml"), encoding="utf-8").read()
	assert "COMPLETE_FEED_MAX_AGE_DAYS: ${{ vars.COMPLETE_FEED_MAX_AGE_DAYS || '45' }}" in results


HU = "Szeged"


def hu_sources():
	return {"dtv-scan-tables": xml(region(f"Hungary, {HU}", "HUN", [482, 610, 650]),
		region("Hungary, Pecs", "HUN", [522, 538]))}


def test_lines_only_the_open_lists_give_in_a_region_of_a_complete_list_leave_and_are_reported(tmp_path, monkeypatch):
	"""Acceptance: official 482; dtv-scan-tables 482, 610, 650 -> 482 only after the retention; the report lists
	610 and 650. A region the list does not know (Pecs) stays as it is."""
	feeds = tmp_path / "feeds"
	write_feed(feeds, "hu-nmhh", {HU: [482], "Sopron": [490]})
	got, report = run(tmp_path, monkeypatch, hu_sources(), feeds)
	assert got[f"Hungary, {HU}"] == [482] and got["Hungary, Pecs"] == [522, 538]
	assert "### Terrestrial: complete official lists (2)" in report
	assert re.search(r"\(HU-[a-z]+\) \| 610 MHz \| not in the complete official list of hu-nmhh \(read [0-9-]{10}\) \| dtv-scan-tables \|", report)
	assert "| 650 MHz | not in the complete official list of hu-nmhh" in report
	assert "| hu-nmhh | HU | used |" in report
	assert "not known to the list (untouched): 1 regions, 2 lines" in report


def test_they_leave_through_the_retention(tmp_path, monkeypatch):
	feeds = tmp_path / "feeds"
	write_feed(feeds, "hu-nmhh", {HU: [482]})
	previous = xml(region(f"Hungary, {HU}", "HUN", [482, 610, 650]))
	kept, report = run(tmp_path, monkeypatch, hu_sources(), feeds, previous=previous, days=3, tag="kept")
	assert kept[f"Hungary, {HU}"] == [482, 610, 650] and "| 610 MHz | day 1 of 3 | not in the complete official list of hu-nmhh" in report
	gone, report = run(tmp_path, monkeypatch, hu_sources(), feeds, previous=previous, days=1, tag="gone")
	assert gone[f"Hungary, {HU}"] == [482]


@pytest.mark.parametrize("case", ["old", "off", "not complete", "guard", "single"])
def test_a_list_that_is_old_does_not_vote_is_not_complete_or_fails_the_guard_removes_nothing(tmp_path, monkeypatch, case):
	feeds = tmp_path / "feeds"
	kw = {}
	if case == "old":
		write_feed(feeds, "hu-nmhh", {HU: [482]}, fetched=date.today() - timedelta(days=31))
		kw["max_age"] = 30
	elif case == "off":
		write_feed(feeds, "hu-nmhh", {HU: [482]})
		kw["vote_on"] = "off"
	elif case == "not complete":  # the Spanish lists lack the local multiplexes
		write_feed(feeds, "es-mtdfp", {"Madrid": [482]})
	elif case == "guard":  # far below the guard's baseline (dvbgen/official/guard-baseline.json): a broken download
		write_feed(feeds, "hu-nmhh", {HU: [482], **{f"Site {i}": [490, 498] for i in range(10)}})
		kw["baseline"] = True
	else:  # nearly every site with a single channel: the list reads one network per site only
		write_feed(feeds, "hu-nmhh", {HU: [482], **{f"Site {i}": [490] for i in range(10)}})
	sources = hu_sources() if case != "not complete" else {"dtv-scan-tables": xml(region("Spain, Madrid", "ESP", [482, 610]))}
	got, report = run(tmp_path, monkeypatch, sources, feeds, **kw)
	if case == "not complete":
		assert got["Spain, Madrid"] == [482, 610] and "| es-mtdfp | ES | not complete |" in report
		return
	assert got[f"Hungary, {HU}"] == [482, 610, 650]
	reason = {"old": "older than 30 days", "off": "did not vote in this run", "guard": "refused by the guard",
		"single": "sites with a single channel"}[case]
	assert reason in report and "### Terrestrial: complete official lists (0)" in report


def test_the_guard_uses_the_baseline_of_the_feed(monkeypatch):
	lines = [feed.Line("terrestrial", f"HU-s{i}", "S", common.terrestrial_values(channel=c)) for i in range(20) for c in (25, 26)]
	assert complete.guard_reason("terrestrial/hu-nmhh.json", lines, {"terrestrial/hu-nmhh.json": {"transponders": 40,
		"networks": 20}}) == ""
	assert "fewer" in complete.guard_reason("terrestrial/hu-nmhh.json", lines, {"terrestrial/hu-nmhh.json": {
		"transponders": 496, "networks": 107}})
	assert complete.single_share(lines) == 0
	assert complete.single_share(lines[::2]) == 1


def test_a_line_another_source_confirms_or_the_list_names_on_another_plp_stays(tmp_path, monkeypatch):
	feeds = tmp_path / "feeds"
	write_feed(feeds, "hu-nmhh", {HU: [482]})
	sources = {"dtv-scan-tables": xml(region(f"Hungary, {HU}", "HUN", [482, 610, 650, (482, ' plp_id="1"')])),
		"oe-alliance": xml(region(f"Hungary, {HU}", "HUN", [482]))}
	got, _ = run(tmp_path, monkeypatch, sources, feeds)
	assert got[f"Hungary, {HU}"] == [482, 482]  # 482 PLP 0 and PLP 1: the list names 482
	# a correction or a receiver scan would be a source outside the open lists: not unconfirmed by the list
	from dvbgen.combine import Config
	from dvbgen.model import Observation, TerrestrialTransponder
	key = nw.network_key("HU", HU)
	found = [Observation(source=s, position=0, satellite=HU, delivery="terrestrial", network=key,
		transponder=TerrestrialTransponder(centre_frequency=610000000)) for s in ("dtv-scan-tables", "corrections")]
	result = nw.combine(found, "terrestrial", Config())
	lines = [feed.Line("terrestrial", key, HU, common.terrestrial_values(channel=channel(482)))]
	used = [{"source": "hu-nmhh", "country": "HU", "lines": lines, "regions": {key}, "date": "2026-12-18"}]
	assert complete.apply(result, used)["unconfirmed"] == [] and result.networks[0].transponders


def test_with_the_band_limits_a_line_above_694_mhz_is_counted_there_once(tmp_path, monkeypatch):
	feeds = tmp_path / "feeds"
	write_feed(feeds, "hu-nmhh", {HU: [482]})
	sources = {"dtv-scan-tables": xml(region(f"Hungary, {HU}", "HUN", [482, 610, 754]))}
	got, report = run(tmp_path, monkeypatch, sources, feeds, limits=True)
	assert got[f"Hungary, {HU}"] == [482]
	assert "### Terrestrial: above the broadcasting band (1)" in report and "### Terrestrial: complete official lists (1)" in report


def test_switched_off_a_feed_of_the_real_registry_removes_nothing(tmp_path, monkeypatch):
	"""A feed that is not marked complete (hu-nmhh is since 2026-12-21; here switched off) removes nothing."""
	monkeypatch.setitem(registry.BY_NAME, MARKED, dataclasses.replace(registry.BY_NAME[MARKED], complete=False))
	feeds = tmp_path / "feeds"
	write_feed(feeds, "hu-nmhh", {HU: [482]})
	got, report = run(tmp_path, monkeypatch, hu_sources(), feeds)
	assert got[f"Hungary, {HU}"] == [482, 610, 650]
	assert "| hu-nmhh | HU | not complete |" in report and "### Terrestrial: complete official lists (0)" in report


# --- a declared number of multiplexes per site (se-teracom: one) ----------

SE_SITES = {"Nacka": [490], **{f"Site {i}": [474 + 8 * (i % 5)] for i in range(11)}}
SE_BASE = {"terrestrial/se-teracom.json": {"transponders": 12, "networks": 12}}


def se_sources():
	return {"dtv-scan-tables": xml(region("Sweden, Nacka", "SWE", [490, 618, 642]), region("Sweden, Other", "SWE", [506]))}


def test_a_feed_with_a_declared_single_multiplex_is_used_although_every_site_has_one_channel(tmp_path, monkeypatch):
	"""Acceptance: one channel at every site of se-teracom (the real situation since January 2026) is no reason
	to refuse it; the lines only the open lists give at its sites leave, a region it does not list stays."""
	feeds = tmp_path / "feeds"
	write_feed(feeds, SE, SE_SITES)
	got, report = run(tmp_path, monkeypatch, se_sources(), feeds, baseline=SE_BASE)
	assert got["Sweden, Nacka"] == [490] and got["Sweden, Other"] == [506]
	assert "| se-teracom | SE | used |" in report
	assert "Nacka (SE-nacka) | 618 MHz | not in the complete official list of se-teracom" in report
	assert "one multiplex per site declared (since 2026-01-12" in report


def test_the_declaration_is_for_its_own_feed_only(tmp_path, monkeypatch):
	"""The same feed without the declaration (and hu-nmhh, which has none) is still refused for its single channels."""
	monkeypatch.setitem(registry.BY_NAME, SE, dataclasses.replace(registry.BY_NAME[SE], multiplexes=None))
	feeds = tmp_path / "feeds"
	write_feed(feeds, SE, SE_SITES)
	got, report = run(tmp_path, monkeypatch, se_sources(), feeds, baseline=SE_BASE)
	assert got["Sweden, Nacka"] == [490, 618, 642] and "100 % of its sites with a single channel" in report


@pytest.mark.parametrize("case", ["stale", "collapse", "no baseline", "off", "fewer than declared"])
def test_a_declared_feed_that_is_broken_or_old_is_still_refused(tmp_path, monkeypatch, case):
	"""The declaration lifts the single-channel rule only: a feed that is stale, lost most of its sites (rows without a
	channel give no site at all), has no baseline to be checked against, did not vote, or has fewer channels than
	declared at most sites is still refused and removes nothing."""
	feeds = tmp_path / "feeds"
	kw = {"baseline": SE_BASE}
	sites = SE_SITES
	if case == "stale":
		write_feed(feeds, SE, sites, fetched=date.today() - timedelta(days=46))
	elif case == "collapse":
		kw["baseline"] = {"terrestrial/se-teracom.json": {"transponders": 561, "networks": 560}}
		write_feed(feeds, SE, sites)
	elif case == "no baseline":
		kw["baseline"] = {}
		write_feed(feeds, SE, sites)
	elif case == "off":
		kw["vote_on"] = "off"
		write_feed(feeds, SE, sites)
	else:  # two multiplexes declared, one channel at every site: the list misses one of them
		monkeypatch.setitem(registry.BY_NAME, SE, dataclasses.replace(registry.BY_NAME[SE],
			multiplexes=dataclasses.replace(registry.BY_NAME[SE].multiplexes, count=2)))
		write_feed(feeds, SE, sites)
	got, report = run(tmp_path, monkeypatch, se_sources(), feeds, **kw)
	assert got["Sweden, Nacka"] == [490, 618, 642] and "### Terrestrial: complete official lists (0)" in report
	reason = {"stale": "older than 45 days", "collapse": "refused by the guard", "no baseline": "no guard baseline",
		"off": "did not vote in this run", "fewer than declared": "100 % of its sites with fewer than the 2 channels declared"}[case]
	assert reason in report
	assert "sites with a single channel" not in report  # the declaration still replaces that rule


def test_declared_check_counts_the_sites_below_the_declared_number():
	lines = [feed.Line("terrestrial", f"SE-s{i}", "S", common.terrestrial_values(channel=21 + i % 3)) for i in range(12)]
	assert complete.fewer_share(lines, 1) == 0
	assert complete.fewer_share(lines, 2) == 1
	assert complete.single_share(lines) == complete.fewer_share(lines, 2) == 1


def test_a_scan_list_of_every_channel_is_no_region_of_the_comparison(tmp_path, monkeypatch):
	"""The list of every channel of a country (dtv-scan-tables "All (HU)", published as
	"Hungary: all possible channels") stays a choice of its own, but is no confirmation: it is neither touched by a
	complete list nor counted among the regions the list does not know."""
	feeds = tmp_path / "feeds"
	write_feed(feeds, "hu-nmhh", {HU: [482], "Sopron": [490]})
	sources = hu_sources()
	sources["dtv-scan-tables"] = sources["dtv-scan-tables"].replace("</locations>",
		region("Hungary: all possible channels", "HUN", [474, 482, 490, 498]) + "</locations>")
	got, report = run(tmp_path, monkeypatch, sources, feeds)
	assert got["Hungary: all possible channels"] == [474, 482, 490, 498]
	assert "not known to the list (untouched): 1 regions, 2 lines" in report


def test_the_table_of_the_feeds_says_which_lists_are_complete():
	"""docs/sources/cables-terrestrial-feeds.md: "yes" exactly for the feeds marked complete. The tables of cable and ATSC have no such
	column: none of those feeds is complete. That every feed has a row is checked in test_source_registry.py."""
	from pathlib import Path
	text = Path(ROOT, "docs", "sources", "cables-terrestrial-feeds.md").read_text(encoding="utf-8")
	cells = [[c.strip() for c in line.strip("|").split(" | ")] for line in text.splitlines() if line.startswith("| `")]
	rows = {r[0].strip("`"): r[2] for r in cells if len(r) == 4}
	assert set(rows) == {s.name for s in registry.SOURCES if s.delivery == "terrestrial"}
	assert {n for n, c in rows.items() if c == "**yes**"} == {s.name for s in registry.SOURCES if s.complete}


def test_no_page_repeats_which_lists_are_complete():
	"""The code, the reports of a run and the table per feed say it. Another page links to them, so the pages can not give different answers."""
	from pathlib import Path
	claim = re.compile(r"\bonly\s+(?:teracom\s+)?\(?`[a-z]{2}-[a-z0-9]+`\)?\s+is\s+(?:marked\s+)?complete|\b(?:feeds|lists) are (?:marked )?complete:", re.I)
	assert claim.search("Only `se-teracom` is marked\ncomplete") and claim.search("Only Teracom (`se-teracom`) is marked complete")
	assert claim.search("**Seven feeds are marked complete: `se-teracom`**")
	assert not [str(p) for p in Path(ROOT, "docs").rglob("*.md") if claim.search(p.read_text(encoding="utf-8"))]
	home = Path(ROOT, "docs", "sources", "cables-terrestrial-feeds.md").read_text(encoding="utf-8")
	assert "results/reports/completeness.md" in home and "`complete=True`" in home


GB = "gb-ofcom"


@pytest.mark.parametrize("case", ["complete", "broken delivery"])
def test_the_ofcom_list_takes_old_lines_out_but_a_broken_delivery_does_not(tmp_path, monkeypatch, case):
	"""gb-ofcom: the lines of the open lists at its sites that Ofcom does not list leave
	(Hannington 562 and 578 MHz); far below its guard baseline it removes nothing."""
	feeds = tmp_path / "feeds"
	sites = {f"Relay {i}": [482, 506, 530] for i in range(20)}
	write_feed(feeds, GB, {"Hannington": [642, 666, 690], **(sites if case == "complete" else {})})
	sources = {"dtv-scan-tables": xml(region("Hannington", "GBR", [562, 578, 642, 666]), region("Elsewhere", "GBR", [562]))}
	got, report = run(tmp_path, monkeypatch, sources, feeds, baseline={"terrestrial/gb-ofcom.json": {"transponders": 63, "networks": 21}})
	assert got["Elsewhere"] == [562]  # a region the list does not know stays
	if case == "complete":
		assert got["Hannington"] == [642, 666, 690] and "| gb-ofcom | GB | used |" in report
	else:
		assert got["Hannington"] == [562, 578, 642, 666, 690] and "refused by the guard" in report


PL = "pl-uke"


def pl_feed(folder):
	"""15 local stations with one channel each (as the UKE licence list has them) and 10 main sites with three."""
	sites = {f"Lokalna {i}": [474 + 8 * (i % 5)] for i in range(15)}
	sites.update({f"Główna {i}": [482, 506, 530] for i in range(10)})
	write_feed(folder, PL, sites)
	return {"terrestrial/pl-uke.json": {"transponders": 45, "networks": 25}}


@pytest.mark.parametrize("case", ["no local sites", "local sites", "local sites without a baseline", "too few main sites"])
def test_a_list_with_many_genuine_one_channel_local_stations_is_used_when_its_module_says_so(tmp_path, monkeypatch, case):
	"""Poland (UKE): 162 of its 236 places are local stations with one channel each, the real situation of a licence
	list. FeedSource.local_sites (the reason, in the module) replaces the single-channel rule by: at least MIN_SITES
	sites with two channels or more, and a guard baseline (a broken list shows as fewer sites or lines)."""
	s = registry.BY_NAME[PL]
	monkeypatch.setitem(registry.BY_NAME, PL, dataclasses.replace(s, complete=True,
		local_sites=None if case == "no local sites" else "local stations with one channel each"))
	feeds = tmp_path / "feeds"
	base = pl_feed(feeds)
	if case == "too few main sites":
		write_feed(feeds, PL, {**{f"Lokalna {i}": [474] for i in range(15)}, **{f"Główna {i}": [482, 506] for i in range(9)}})
	sources = {"dtv-scan-tables": xml(region("Główna 1", "POL", [482, 506, 530, 618]))}
	got, report = run(tmp_path, monkeypatch, sources, feeds, baseline={} if "without" in case else base)
	used = case == "local sites"
	assert ("| pl-uke | PL | used |" in report) is used
	assert (618 in got["Główna 1"]) is not used
	reason = {"no local sites": "60 % of its sites with a single channel",
		"local sites without a baseline": "no guard baseline (needed for a list of local stations)",
		"too few main sites": "fewer than 10 sites with two channels or more"}.get(case)
	if reason:
		assert reason in report
