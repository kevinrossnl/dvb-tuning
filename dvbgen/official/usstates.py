"""The lists per state of atsc.xml ("United States: Ohio, stations"): the lists of the US of stationlists.py, by short names.

Two feeds fill the same lists (dvbgen/official/parsers/atsc_us_fcc.py): atsc/us-fcc.json, fetched by the workflow (full power
and Class A), and atsc/us-fcctvq.json, delivered by the maintainers (low power and translators too).

ATSC 3.0: enigma2 has no value for it. The TV Query marks the channels of a state on which every station sends only ATSC 3.0
(status "unsupported"); the API does not know the mark and lists such a channel like any other. The mark decides: atsc3_only()
gives those channels and without() takes them out of the lines of the feeds before they vote.
"""
from . import stationlists
from .stationlists import UNITED_STATES

COUNTRY = UNITED_STATES.country
SUFFIX = stationlists.SUFFIX
MARKS_ATSC3 = "atsc/us-fcctvq.json"  # the feed that knows every station and which of them send only ATSC 3.0
STATES = UNITED_STATES.areas  # the states, the federal district and the territories
MAY_BE_EMPTY = ("AS", "MP")  # territories that may have no licensed station: an answer without one is no error, and no list
name_of, channels, line, keys, problems = (UNITED_STATES.name_of, UNITED_STATES.channels, UNITED_STATES.line,
	UNITED_STATES.keys, UNITED_STATES.problems)


def atsc3_only(feeds, baseline):
	"""{(network key, Hz)}: the channels of a state on which all stations send only ATSC 3.0, as MARKS_ATSC3 marks them. A
	channel it also has as a normal line is none of them, and without a lower limit in the baseline the feed does not count
	yet (vote.plan). feeds: [(path, header, [Line])] read with every status."""
	lines = [x for path, _, found in feeds if path == MARKS_ATSC3 and path in baseline for x in found]
	marked, normal = ({(x.network, x.values["frequency_hz"]) for x in lines if x.status == status} for status in ("unsupported", None))
	return marked - normal


def without(feeds, channels):
	"""The feeds without the lines on channels (atsc3_only)."""
	return [(path, header, [x for x in lines if (x.network, x.values["frequency_hz"]) not in channels]) for path, header, lines in feeds]
