"""Zimbabwe: the plan of the Government Gazette (dvbgen/official/parsers/terrestrial_zw_baz.py). The rows are made up in the form of the PDF: the licence
area plan with the power between the lines, and the frequency allotment plan with the use of every channel."""
import json
from pathlib import Path

import pytest

from dvbgen.official import channelplan, guard, registry
from dvbgen.official.common import Stats
from dvbgen.official.parsers import terrestrial_zw_baz as baz

ROOT = Path(__file__).resolve().parents[2]
USES = ("Public", "Private", "Reserved 1", "Reserved 2")
SCAN = "Zimbabwe: all possible channels"
PLACES = [f"Place {chr(65 + n // 26)}{chr(65 + n % 26)}" for n in range(baz.SITES)]
CHANNELS = {name: [21 + (n + k * 5) % 28 for k in range(4)] for n, name in enumerate(PLACES)}


def mhz(channel):
	return 306 + 8 * channel


def text(allotted=CHANNELS, licensed=None, frequency=mhz, standard="(DVB-T2) standard", day="23rd May, 2025", second={}, uses=USES):
	out = [f"2171    Zimbabwean Government Gazette, {day}", "General Notice 1008 of 2025.",
		"      NATIONAL DIGITAL TERRESTRIAL TELEVISION BROADCASTING LICENCE AREA PLAN",
		f"  The digital television transmission standard shall be the Second-Generation Digital Video Broadcasting {standard} as provided in", "Schedule (Section 4)."]
	for name, channels in (licensed or allotted).items():
		a, b, c, d = channels
		out += [f"                             {a}     {mhz(a)}                                      Network 3", "                                              1 100    H   113",
			f"          30.00521  -22.1102 {b}     {mhz(b)}      40                      4*4*4*4 Network 4", f"{name}                                      1 100    H   113",
			f"                             {c}     {mhz(c)}      40                      4*4*4*4 Network 5", f"                             {d}     {mhz(d)}               Network 6"]
	out += ["                     Schedule 2", "  FM NATIONAL RADIO BROADCASTING LICENCE AREA PLAN", "  Rutenga   30.49273  -21.1706    21   474", "General Notice 1009 of 2025.",
		"        NATIONAL DIGITAL TERRESTRIAL TELEVISION BROADCASTING FREQUENCY ALLOTMENT PLAN", "Geographic Area     Transmitter Site Information Chan.   Freq (MHz)    Station    Max"]
	for n, (name, channels) in enumerate(allotted.items()):
		for k, (channel, use) in enumerate(zip(channels, uses)):
			first = f"{name} 30.00521   -22.1102" if k == 0 else second.get(name, "") if k == 1 else ""
			out.append(f"{first:<44}{channel}      {frequency(channel)}     {use}{'      40' if k == n % 2 else ''}")
		if n == 20:
			out += ["", f"2184      Zimbabwean Government Gazette, {day}", ""]
	return "\n".join(out + ["              Schedule 2", "  Beitbridge   30.00521  -22.1102   88.5  C 263FM   45"]) + "\n"


def change(name, channels):
	return {**CHANNELS, name: channels}


def test_a_region_per_site_with_the_public_and_the_private_channel():
	stats = Stats()
	lines = baz.parse(text(second={"Place AB": "(Other Name)"}), stats)
	got = {}
	for line in lines:
		got.setdefault(line.name, []).append(line.frequency // 1000)
	assert got.pop(SCAN) == list(range(474, 691, 8))
	assert len(got) == baz.SITES == 48 and got["Place AA"] == [474, 514] and got["Place AB (Other Name)"] == [482, 522]
	assert all(line.values == {"centre_frequency": line.frequency * 1000, "bandwidth": 0, "system": 1} for line in lines)
	assert channelplan.problems(lines, "ZW") == []


def test_the_reserved_channels_are_only_in_the_feed():
	stats = Stats()
	baz.parse(text(), stats)
	kept = [(line.frequency // 1000, line.status) for line in stats.rest if line.name == "Place AA"]
	assert kept == [(554, "planned"), (594, "planned")] and len(stats.rest) == 2 * baz.SITES
	assert all("reserved" in line.note.lower() for line in stats.rest)


def test_a_channel_the_two_plans_do_not_agree_on_is_in_no_list():
	"""Nothing says which of the two is the misprint; the scan list has both."""
	stats = Stats()
	lines = baz.parse(text(change("Place AC", [40, 28, 33, 38]), change("Place AC", [24, 28, 33, 38])), stats)
	assert [line.frequency // 1000 for line in lines if line.name == "Place AC"] == [530]
	assert [(line.frequency // 1000, line.status) for line in stats.rest if line.name == "Place AC"] == [(626, "implausible"), (570, "planned"), (610, "planned")]


def test_a_frequency_that_is_not_the_one_of_its_channel_is_in_no_list():
	stats = Stats()
	allotted = change("Place AC", [30, 28, 33, 38])
	source = text(allotted)
	at = source.index("Place AC 30.00521")
	source = source[:at] + source[at:].replace("546", "576", 1)
	lines = baz.parse(source, stats)
	assert [line.frequency // 1000 for line in lines if line.name == "Place AC"] == [530]
	assert [line.frequency // 1000 for line in stats.rest if line.status == "implausible"] == [576]


@pytest.mark.parametrize("bad", [text(standard="(DVB-T) standard"), text(day="22nd May, 2026"), text({k: v for k, v in CHANNELS.items() if k != "Place AD"}),
	text(change("Place AD", [21, 21, 30, 40])), text(change("Place AD", [21, 49, 30, 40])), text(frequency=lambda c: 307 + 8 * c),
	text(licensed={k: v[::-1] for k, v in CHANNELS.items()}), text(uses=("Public", "Public", "Reserved 1", "Reserved 2")), text(uses=("Public", "Private", "Test", "Reserved 2")),
	text().split("General Notice 1009")[0], "", "<html>403</html>"],
	ids=["no DVB-T2", "another edition", "a site fewer", "a channel twice", "a channel of mobile networks", "another raster", "two plans that differ", "no private channel",
		"another use", "one plan only", "empty", "a page"])
def test_another_document_is_refused(bad):
	with pytest.raises(ValueError):
		baz.parse(bad, Stats())


def test_the_source():
	feed = baz.FEED
	assert feed in registry.MAINTAINERS and feed.feed == "terrestrial/zw-baz.json" and feed.basis == "plan" and not feed.complete
	assert feed.feed in guard.read_baseline(guard.BASELINE)
	ids = {r["id"] for r in json.loads((ROOT / "curated" / "terrestrial" / "region-ids.json").read_text(encoding="utf-8"))["regions"]}
	assert "zw:possible" in ids and "zw:in-use" not in ids and sum(i.startswith("zw:baz:") for i in ids) == baz.SITES
