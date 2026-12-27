"""CyBC (CY): the table with its transmitters (dvbgen/official/parsers/terrestrial_cy_cybc.py). The rows are made up in the form of the page."""
import json
from pathlib import Path

import pytest

from dvbgen.official import guard, registry
from dvbgen.official.common import Stats
from dvbgen.official.parsers import terrestrial_cy_cybc as cybc, terrestrial_cy_dvbt2 as private

ROOT = Path(__file__).resolve().parents[2]
RADIO = "ΠΕΡΙΟΧΗ\tΠΡΩΤΟ ΠΡΟΓΡΑΜΜΑ\nΒουνό (10KW)\t97.2 MHz\n"
AFTER = "Χαρακτηριστικα\tΠληροφοριες\nDownlink Frequency\t11179 MHz\nΣημειο Εκπομπης\tΚαναλι\nΠόλη της Ελλάδας\t24\n"


def text(rows=(), count=70, head="Σταθμος\tΚαναλι", after=AFTER):
	return "\n".join([RADIO, head, *(f"Χωριό {n}\t22" for n in range(count)), *rows]) + "\n" + after


def test_one_region_with_every_channel_of_the_table():
	"""Not the channel of the transmitters in Greece, two tables further."""
	stats = Stats()
	lines = cybc.parse(text(["Βουνό Α’\t22, 30", "Αλλο\t41"]).encode(), stats)
	assert [(line.name, line.values) for line in lines] == [
		("Cyprus: public broadcaster", {"centre_frequency": mhz * 1000000, "bandwidth": 0}) for mhz in (482, 546, 634)]
	assert stats["stations read"] == 72


@pytest.mark.parametrize("bad", [text(head="Σταθμος\tMHz"), text(count=20), text(["Βουνό\t97.2 MHz"]), text(["Βουνό\t52"]), text(["Βουνό\t"]), text(["\t33"]),
	text([f"Βουνό\t{c}" for c in range(23, 32)]), text() + text(), "", "<html>403</html>"],
	ids=["another heading", "too few stations", "a radio frequency", "a channel of mobile networks", "no channel", "no station", "too many channels", "the table twice", "empty", "a page"])
def test_another_page_is_refused(bad):
	with pytest.raises(ValueError):
		cybc.parse(bad, Stats())


def test_the_source_stands_next_to_the_private_platform():
	feed = cybc.FEED
	assert feed in registry.MAINTAINERS and private.FEED in registry.MAINTAINERS and not feed.complete and feed.feed in guard.read_baseline(guard.BASELINE)
	ids = {r["key"]: r["id"] for r in json.loads((ROOT / "curated" / "terrestrial" / "region-ids.json").read_text(encoding="utf-8"))["regions"]}
	assert ids[cybc.parse(text(), Stats())[0].network].startswith("cy:cybc:")
