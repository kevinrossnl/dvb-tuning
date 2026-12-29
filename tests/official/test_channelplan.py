"""The TV channel plans per country (dvbgen/official/channelplan.py): numbers, frequencies and bandwidths of Europe,
Australia and New Zealand, a country without a plan is an error, and a feed that does not fit its country is refused."""
from collections import Counter

import pytest

from dvbgen import plausibility
from dvbgen.official import channelplan, common, feeds, network_feed, registry

from official_samples import raw_dir


@pytest.mark.parametrize("country, channel, khz, bandwidth", [
	("DE", 21, 474000, 0), ("DE", 48, 690000, 0), ("DE", 69, 858000, 0), ("PL", 5, 177500, 1), ("PL", 12, 226500, 1),
	("AU", 6, 177500, 1), ("AU", 9, 198500, 1), ("AU", "9A", 205500, 1), ("AU", 10, 212500, 1), ("AU", 12, 226500, 1),
	("AU", 28, 529500, 1), ("AU", 34, 571500, 1), ("AU", 51, 690500, 1),
	("NZ", 25, 506000, 0), ("NZ", 39, 618000, 0), ("NZ", 48, 690000, 0), ("RU", 6, 178000, 0), ("RU", 12, 226000, 0), ("RU", 59, 778000, 0)])
def test_channel_frequency_and_bandwidth_of_a_country(country, channel, khz, bandwidth):
	assert common.uhf_frequency(channel, country) == khz
	assert common.channel_of(khz, country) == channel
	assert common.terrestrial_values(channel=channel, country=country) == {"centre_frequency": khz * 1000, "bandwidth": bandwidth}
	assert common.terrestrial_values(khz=khz, country=country) == {"centre_frequency": khz * 1000, "bandwidth": bandwidth}


@pytest.mark.parametrize("country, channel", [("DE", 4), ("DE", 13), ("DE", 20), ("DE", 70), ("DE", "9A"), ("DE", True), ("DE", None),
	("AU", 5), ("AU", 13), ("AU", 27), ("NZ", 24), ("NZ", 49), ("RU", 5)])
def test_a_channel_the_country_does_not_have(country, channel):
	assert common.uhf_frequency(channel, country) is None
	assert common.terrestrial_values(channel=channel, country=country) is None


def test_the_offset_of_a_transmitter_stays_in_its_channel():
	assert common.channel_of(474166, "GB") == 21 and common.channel_of(473834, "GB") == 21 and common.channel_of(478000, "GB") is None
	assert common.channel_of(191625, "AU") == 8 and common.channel_of(205625, "AU") == "9A"
	assert common.terrestrial_values(khz=474166, country="GB")["centre_frequency"] == 474166000


@pytest.mark.parametrize("country", ["US", "JP", "XX", "", "de", 7])
def test_a_country_without_a_plan_is_an_error_and_not_europe(country):
	for call in (lambda: channelplan.plan_of(country), lambda: common.uhf_frequency(21, country), lambda: common.channel_of(474000, country),
			lambda: common.terrestrial_values(channel=21, country=country)):
		with pytest.raises(channelplan.UnknownCountry, match="no TV channel plan"):
			call()


def test_without_a_country_the_plan_is_the_one_of_europe():
	for channel in range(0, 75):
		assert common.uhf_frequency(channel) == common.uhf_frequency(channel, "DE")
	assert common.channel_of(474000) == 21 and common.channel_of(100000) is None


def test_the_countries_of_the_8_mhz_raster_check_have_an_8_mhz_plan():
	"""dvbgen/plausibility.py has its own list for the check of the UHF raster: the two may not disagree."""
	assert all(channelplan.plan_of(c).bandwidth(474000) == channelplan.BANDWIDTH_8MHZ for c in plausibility.UHF_8MHZ)
	assert all(c in plausibility.UHF_8MHZ for c, plan in channelplan.PLANS.items() if plan in (channelplan.EUROPE, channelplan.EUROPE_UHF))


def line(country, khz, bandwidth):
	return network_feed.make_line("terrestrial", country, "Site", {"centre_frequency": khz * 1000, "bandwidth": bandwidth})


def test_lines_that_do_not_fit_the_country_are_named():
	assert channelplan.problems([line("AU", 571500, 1)], "AU") == [] and channelplan.problems([line("NZ", 506000, 0)], "NZ") == []
	assert channelplan.problems([line("AU", 571500, 0)], "AU") == ["Site: 571.5 MHz with the bandwidth 0, in AU it is 1"]
	assert channelplan.problems([line("NZ", 177500, 1)], "NZ") == ["Site: 177.5 MHz is in no TV band of NZ"]


def test_a_parser_that_uses_the_plan_of_another_country_gives_no_feed(tmp_path, monkeypatch):
	raw = raw_dir(tmp_path, monkeypatch)
	s = registry.BY_NAME["nz-rsm"]
	assert feeds.parse_source(s, raw)[0]
	monkeypatch.setattr(s, "parse", lambda content, stats: [line("NZ", 506000, common.BANDWIDTH_7MHZ)])
	with pytest.raises(ValueError, match="1 lines do not fit the TV channel plan of the country: Site: 506 MHz"):
		feeds.parse_source(s, raw)


def test_a_line_that_is_left_out_has_the_values_of_its_country():
	"""common.any_values: the bandwidth of the country's band, and only the frequency outside its bands."""
	assert common.any_values(571500, "AU") == {"centre_frequency": 571500000, "bandwidth": common.BANDWIDTH_7MHZ}
	assert common.any_values(226500, "PL", system=1) == {"centre_frequency": 226500000, "bandwidth": common.BANDWIDTH_7MHZ, "system": 1}
	assert common.any_values(226000, "RU") == {"centre_frequency": 226000000, "bandwidth": 0}  # band III: 8 MHz there
	assert common.any_values(98100, "AU") == {"centre_frequency": 98100000}
	with pytest.raises(channelplan.UnknownCountry):
		common.any_values(571500, "XX")


def test_the_check_data_follow_the_country():
	data = common.empty()
	common.add(data, "Adelaide", None, 205500, country="AU")
	common.add(data, "Adelaide", 34, country="AU")
	assert data["sites"] == {"Adelaide": {"9A", 34}} and data["frequencies"] == {205500, 571500}


def test_every_sample_fits_the_plan_of_its_country(tmp_path, monkeypatch):
	raw = raw_dir(tmp_path, monkeypatch)
	for s in registry.WORKFLOW:
		if s.delivery == "terrestrial":
			assert channelplan.problems(s.parse(*_content(s, raw)), s.country) == [], s.name


def _content(s, raw):
	import os
	path = os.path.join(raw, s.raw)
	if s.multi:
		return {n: os.path.join(path, n) for n in sorted(os.listdir(path)) if n.endswith("." + s.kind)}, Counter()
	with open(path, "rb") as f:
		data = f.read()
	return data.decode("utf-8") if s.kind == "pdf" else data, Counter()


# Transcribed from the documents, not from channelplan.py: (channel, lowest kHz, highest kHz).
STOCKHOLM_1961 = {21: (470000, 478000), 38: (606000, 614000), 48: (686000, 694000), 49: (694000, 702000), 60: (782000, 790000), 69: (854000, 862000)}
# ITU, Final Acts of the European VHF/UHF Broadcasting Conference (Stockholm 1961), annex 2, chapter 1, 3: 61 channels of 8 MHz
# from 470 MHz, numbered 21 to 81
ECC_REPORT_35 = {  # CEPT ECC Report 35 (2003), annex 1, band III
	"DE": {5: (174000, 181000), 6: (181000, 188000), 7: (188000, 195000), 8: (195000, 202000), 9: (202000, 209000), 10: (209000, 216000),
		11: (216000, 223000), 12: (223000, 230000)},
	"RU": {6: (174000, 182000), 7: (182000, 190000), 8: (190000, 198000), 9: (198000, 206000), 10: (206000, 214000), 11: (214000, 222000), 12: (222000, 230000)}}


@pytest.mark.parametrize("country", ["DE", "RU", "BY"])
def test_the_uhf_channels_are_those_of_stockholm_1961(country):
	for n in range(21, 70):
		low = 470000 + 8000 * (n - 21)
		assert channelplan.PLANS[country].frequency(n) == low + 4000
	for n, (low, high) in STOCKHOLM_1961.items():
		assert channelplan.PLANS[country].frequency(n) == (low + high) // 2


@pytest.mark.parametrize("country", list(ECC_REPORT_35))
def test_band_iii_is_that_of_ecc_report_35(country):
	plan = channelplan.PLANS[country]
	assert {n: plan.frequency(n) for n in range(1, 21) if plan.frequency(n)} == {n: (a + b) // 2 for n, (a, b) in ECC_REPORT_35[country].items()}


def test_the_words_behind_a_name_are_those_enigma2_looks_for():
	assert channelplan.shown("Winter Hill", "GB") == "Winter Hill (Europe DVB-T)"
	assert channelplan.shown("Winter Hill (Europe DVB-T/T2)", "GB") == "Winter Hill (Europe DVB-T/T2)"
	assert channelplan.shown("Taipei", "TW") == "Taipei" and channelplan.shown("Nairobi", "KE") == "Nairobi"  # no plan enigma2 knows
	for country in ("GB", "AU", "NZ", "RU"):
		assert channelplan.plain(channelplan.shown("Site", country)) == "Site"
	assert len({p.id for p in channelplan.PLANS.values()}) == len(set(channelplan.PLANS.values()))


def test_the_page_about_the_plans_has_every_plan_with_its_countries():
	"""docs/how-it-works/channel-plans.md: a new country or plan goes there too."""
	import os
	page = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "docs", "how-it-works", "channel-plans.md")
	with open(page, encoding="utf-8") as f:
		rows = [[c.strip() for c in line.strip().strip("|").split("|")] for line in f if line.startswith("| `")]
	plans = channelplan.PLANS
	assert {(r[0].strip("`"), tuple(r[2].split()), r[3]) for r in rows} == {(p.id, tuple(sorted(c for c in plans if plans[c] is p)), p.words or "none")
		for p in plans.values()}
