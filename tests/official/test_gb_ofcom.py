"""Ofcom (GB): the feed of the maintainers and the check of terrestrial.xml (dvbgen/official/parsers/
terrestrial_gb_ofcom.py). The reader of the check is tested in test_official.py (test_readers)."""
from dvbgen import official
from dvbgen.official import registry
from dvbgen.official.parsers import terrestrial_gb_ofcom as gb_ofcom


def test_ofcom_is_delivered_by_the_maintainers_and_read_by_the_check():
	assert gb_ofcom.FEED in registry.MAINTAINERS and gb_ofcom.FEED.parse is None and gb_ofcom.FEED.feed == gb_ofcom.CHECK.feed
	assert official.SOURCES["GB"] is gb_ofcom.CHECK
