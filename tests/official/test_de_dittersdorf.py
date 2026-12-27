"""Antennengemeinschaft Dittersdorf (DE cable): the channel list kept by hand (curated/cables/de-dittersdorf.json) and its feed
(dvbgen/official/parsers/cables_de_dittersdorf.py)."""
import json
from collections import Counter
from pathlib import Path

import pytest

from dvbgen.official import network_feed
from dvbgen.official.parsers import cables_de_dittersdorf as dittersdorf

ROOT = Path(__file__).resolve().parents[2]
TEXT = (ROOT / "curated" / "cables" / "de-dittersdorf.json").read_text(encoding="utf-8")
QAM64 = {394, 410, 434, 506, 530, 538, 738}


def values(lines):
	return [(l.network, l.name, l.values, l.tsid, l.nid) for l in lines]


def test_dittersdorf_every_digital_channel_in_use():
	lines = dittersdorf.parse(TEXT, Counter())
	mhz = [l.frequency // 1000 for l in lines]
	assert len(mhz) == 49 and mhz == sorted(set(mhz)) and all(f % 8 == 2 for f in mhz)
	assert {l.frequency // 1000 for l in lines if l.values["modulation"] == 3} == QAM64
	assert {(l.network, l.name, l.values["symbol_rate"]) for l in lines} == {
		("DE-antennengemeinschaftdittersdorf", "Antennengemeinschaft Dittersdorf", 6875000)}
	left_out = {f for freqs in json.loads(TEXT)["left_out"].values() for f in freqs}
	assert not left_out & set(mhz)


def test_the_feed_is_the_one_of_the_file():
	header, lines = network_feed.read(str(ROOT / "inputs" / "feeds" / dittersdorf.FEED.feed))
	assert values(lines) == values(dittersdorf.parse(TEXT, Counter()))
	assert header["generated"] == json.loads(TEXT)["checked"] and header["terms"] == dittersdorf.FEED.terms


def test_another_file_or_a_frequency_that_is_there_twice_is_refused():
	doc = json.loads(TEXT)
	twice = {**doc, "frequencies": {"64": [394], "256": [394]}}
	for bad in ("no json", "[]", json.dumps({**doc, "format": 2}), json.dumps({**doc, "country": "AT"}), json.dumps(twice)):
		with pytest.raises(ValueError):
			dittersdorf.parse(bad, Counter())
