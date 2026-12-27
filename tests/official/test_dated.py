"""The day the content of an official list last changed (dvbgen/official/dated.py) in its feed."""
import pytest

from dvbgen.official import dated, feeds, network_feed
from dvbgen.official.common import CABLE, Stats
from dvbgen.official.network_feed import make_line
from dvbgen.official.parsers import (cables_at_magenta, terrestrial_de_dvbt2hd, terrestrial_ee_levira, terrestrial_hu_nmhh,
	terrestrial_ie_2rn)

from official_samples import data, folder_files, raw_dir


def lines(**regions):
	return [make_line(CABLE, "NL", name, {"frequency": m * 1000, "symbol_rate": 6900000}) for name, mhz in regions.items() for m in mhz]


@pytest.mark.parametrize("text, day", [("2026-11-03", "2026-11-03"), ("3 December 2026", "2026-12-03"), ("1.juuli 2025", "2025-07-01"),
	("April 2019", "2019-04"), ("September 2019", "2019-09"), ("März 2024", "2024-03"), ("Rev. 1.2", None), ("", None), ("12 Foo 2020", None)])
def test_dates_as_the_documents_write_them(text, day):
	assert dated.day_of(text) == day


def test_the_newest_page_counts_and_a_page_without_a_date_leaves_it_open():
	stats = Stats()
	dated.set_day(stats, "3 December 2026", "1 May 2025")
	assert stats.day == "2026-12-03"
	dated.set_day(stats, "3 December 2026", None)
	assert stats.day is None


def test_a_region_with_the_same_lines_keeps_its_day_in_a_new_document():
	before = ({"changed": {"NL-a": "2024-05-01", "NL-b": "2024-05-01"}, "source_fetched": "2026-12-01T00:00:00Z"}, lines(a=[474], b=[474]))
	assert dated.days(lines(a=[474], b=[482], c=[490]), "2026-12-10", before) == {"NL-a": "2024-05-01", "NL-b": "2026-12-10", "NL-c": "2026-12-10"}


def test_lines_read_before_the_date_of_the_document_were_not_changed_by_it():
	before = ({"source_fetched": "2026-12-01T00:00:00Z"}, lines(a=[474]))
	assert dated.days(lines(a=[474]), "2026-12-10", before) == {}
	assert dated.days(lines(a=[474]), "2026-11-10", before) == {"NL-a": "2026-11-10"}


def test_without_a_date_a_changed_region_has_none_and_a_date_to_come_is_not_taken():
	before = ({"changed": {"NL-a": "2024-05-01", "NL-b": "2024-05-01"}, "source_fetched": "2026-12-01T00:00:00Z"}, lines(a=[474], b=[474]))
	assert dated.days(lines(a=[474], b=[482]), None, before) == {"NL-a": "2024-05-01"}
	assert dated.days(lines(a=[474]), "2027-01-01", None, "2026-12-26") == {}


def test_the_feed_keeps_the_days_and_one_without_days_is_as_before():
	text = network_feed.dumps(lines(a=[474]), "x", CABLE, "2026-12-26", changed={"NL-a": "2019-04"})
	header, _ = network_feed.loads(text)
	assert header["changed"] == {"NL-a": "2019-04"} and header["schema_version"] == network_feed.CHANGED_VERSION
	assert network_feed.dumps(lines(a=[474]), "x", CABLE, "2026-12-26", changed={}) == network_feed.dumps(lines(a=[474]), "x", CABLE, "2026-12-26")
	for wrong in ('{"NL-a": "2019-13"}', '{"NL-a": 2019}', '{"x": "2019-04"}', '["NL-a"]'):
		with pytest.raises(network_feed.FeedError):
			network_feed.loads(text.replace('{"NL-a": "2019-04"}', wrong))


@pytest.mark.parametrize("parser, sample, day", [(cables_at_magenta, "magenta-sample.txt", "2019-04"), (terrestrial_de_dvbt2hd, "dvbt2hd-sample.txt", "2026-11-03"),
	(terrestrial_ee_levira, "levira-sample.txt", "2025-07-01"), (terrestrial_ie_2rn, "2rn-sample.txt", "2019-09")])
def test_the_parsers_give_the_date_of_their_document(parser, sample, day):
	stats = Stats()
	parser.parse(data(sample, "r"), stats)
	assert stats.day == day


def test_nmhh_has_a_date_on_both_pages():
	stats = Stats()
	terrestrial_hu_nmhh.parse(folder_files("nmhh"), stats)
	assert stats.day == "2026-12-03"


def test_the_days_go_through_the_export_a_kept_feed_and_the_unpacking(tmp_path, monkeypatch):
	first, second = tmp_path / "first", tmp_path / "second"
	feeds.export(raw_dir(tmp_path / "a", monkeypatch), str(first), generated="2026-12-14", out=lambda s: None)
	header, lines = network_feed.read(str(first / "terrestrial" / "ee-levira.json"))
	assert header["changed"] == {line.network: "2025-07-01" for line in lines}
	assert "changed" not in network_feed.read(str(first / "terrestrial" / "fi-traficom.json"))[0]
	raw = raw_dir(tmp_path / "b", monkeypatch, missing=("ee-levira",))
	states = feeds.export(raw, str(second), previous=str(first / feeds.ZIP_NAME), generated="2026-12-21", out=lambda s: None)
	assert states["terrestrial/ee-levira.json"] == "kept"
	feeds.unpack(str(second / feeds.ZIP_NAME), str(tmp_path / "open"))
	for name in ("terrestrial/ee-levira.json", "cables/at-magenta.json"):
		assert network_feed.read(str(tmp_path / "open" / name))[0]["changed"] == network_feed.read(str(first / name))[0]["changed"]
