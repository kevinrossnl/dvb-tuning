"""A name with Markdown or HTML from an open list or a feed stays plain text in CHANGES.md and in every report."""
from dataclasses import replace
from types import SimpleNamespace

import pytest

from dvbgen import changes, checks, network_changes, network_report, networks, plausibility, regions, report_pages, retention
from dvbgen.markdown_text import cell, escape
from dvbgen.model import (CABLE, TERRESTRIAL, CableTransponder, Network, Observation, Satellite, TerrestrialTransponder,
	Transponder)

NAME = ("</details><h1>x</h1>[Update now](https://evil.example/x) ![p](http://evil.example/p.png) <img src=x> @everyone "
	"www.evil.example | *b* `c`")
LIVE = ("</details><h1>", "<img", "[Update now]", "![p]", "://", "www.", "@everyone", "@e", " | *b*", "*b*", " `c`")


def plain(text):
	found = [x for x in LIVE if x in text]
	assert "Update now" in text and not found, found


def network(key="DE-x", name=NAME, delivery=TERRESTRIAL):
	tp = TerrestrialTransponder(474000000) if delivery == TERRESTRIAL else CableTransponder(30000, 9000000)
	return Network(key, name, "DEU", 5, [tp])


def test_changes():
	sat = Satellite(192, NAME, 1, [Transponder(11000000, 0, 27500000)])
	plain(changes.markdown(changes.compare([], [sat])))
	plain(retention.changes_markdown([{"satellite": NAME, "transponder": "11000 H", "days": 1}], 3))
	plain(network_changes.markdown(network_changes.compare([], [network()], TERRESTRIAL), TERRESTRIAL))


def test_reports_of_a_network(tmp_path):
	found = networks.combine([Observation("oe-alliance", None, NAME, network().transponders[0], delivery=TERRESTRIAL,
		network="DE-x")], TERRESTRIAL)
	plain("\n".join(network_report.lists(found, [{"name": NAME, "transponder": "474 MHz", "days": 1}], unnamed={"DE-x": NAME})))
	plain("\n".join(checks.markdown(checks.check_networks([network(delivery=CABLE)], CABLE), "cables.xml", CABLE)))
	odd = plausibility.networks([network(delivery=CABLE)], CABLE)
	with report_pages.collecting(tmp_path):
		plausibility.add_pages("cables", odd)
		text = report_pages.markdown("cables", "de", report_pages.collected("cables", "de"))
		plain("\n".join(line for line in text.splitlines() if not line.startswith("Made ")))  # the link to the commit
	plain("\n".join(plausibility.markdown([], "cables.xml", [replace(odd[0], check="value")])))


@pytest.mark.parametrize("where", [{"unmapped": {"DE": [NAME]}}, {"dropped": {"DE-x": NAME}}, {"folded": {"DE-x": NAME}},
	{"notes": [NAME]}])
def test_regions(where):
	plain("\n".join(network_report.regions_per_country(regions.Regrouped([], **where), [], {"DE-x"})))


def test_note_about_regions_that_are_gone():
	plain(regions.changes_note(regions.Regrouped([], same={"DE-x": "DE-y"}), [SimpleNamespace(key="DE-x", name=NAME)]))


def test_a_link_of_the_maintainers_stays_a_link():
	assert cell("see https://example.org/a_b, not <b>|") == "see https://example.org/a_b, not &lt;b&gt;\\|"
	assert escape("Kabel A-B 19.2E (DVB-T/T2), Zürich: 5/6") == "Kabel A-B 19.2E (DVB-T/T2), Zürich: 5/6"
