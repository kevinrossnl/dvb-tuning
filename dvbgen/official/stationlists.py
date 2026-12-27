"""The lists of atsc.xml per part of a country ("United States: Ohio, stations", "Canada: Ontario, stations"): the channels on
which a state or province has a licensed station. Those of Mexico have the channels that can be received in a state, also from its
neighbours, and are named after that ("Mexico: Jalisco, receivable channels").

One StationLists per country (UNITED_STATES, CANADA, MEXICO; of()). A list has every channel once, whatever feed or how many
stations give it: a channel is one line of a feed (line()), and the vote joins the lines of the feeds.

A feed that is missing or half must not empty a list. The guard keeps a bad download of the workflow out; unsettled() is the
same for the run that makes the lists: while a feed with a guard baseline is not there, has fewer lists or clearly fewer
lines than its baseline, or did not vote, no line of the lists of its country leaves and no day is counted (retention.keep, hold).
"""
from dataclasses import dataclass

from ..model import ATSC
from ..sources import atsc
from . import guard
from .network_feed import make_line

SUFFIX = ", stations"
RECEIVABLE = ", receivable channels"


@dataclass(frozen=True)
class StationLists:
	country: str  # ISO 3166-1 alpha-2
	title: str  # the country in the names of the lists
	part: str  # what a list is for: "state", "province"
	short: str  # the country in the report
	areas: dict  # postal code -> name
	suffix: str = SUFFIX  # the end of the name of a list: what its channels are

	def name_of(self, area):
		return f"{self.title}: {self.areas[area]}{self.suffix}"

	def channels(self):
		"""The television channels of the country (curated/atsc/plan.json)."""
		return atsc.read_plan()[self.country]

	def line(self, area, channel):
		"""The feed line of a channel in an area; KeyError or ValueError for an area or channel that is none."""
		return make_line(ATSC, self.country, self.name_of(area), {"frequency_hz": atsc.centre(channel),
			"modulation": atsc.MODULATION_8VSB, "system": atsc.SYSTEM_ATSC})

	def keys(self):
		"""{network key: postal code} of the lists."""
		from ..networks import network_key
		return {network_key(self.country, self.name_of(a)): a for a in self.areas}

	def problems(self, lines):
		"""Why the lines (also those that are not for the lists) can not be a feed of these lists, as short texts. A
		line for the lists is on a channel of the plan; one with a status (dvbgen/status.py) may be on any television channel."""
		known, usable, out = self.keys(), {atsc.centre(n) for n in self.channels()}, []
		every = {atsc.centre(n) for first, last, _ in atsc.PLAN for n in range(first, last + 1)}
		for x in lines:
			area = known.get(x.network)
			if area is None or x.name != self.name_of(area):
				out.append(f"{x.network} {x.name!r}: not the list of a {self.part}")
			elif x.values != {"frequency_hz": x.values["frequency_hz"], "modulation": atsc.MODULATION_8VSB, "system": atsc.SYSTEM_ATSC}:
				out.append(f"{x.network}: a line without modulation 6 and system 0")
			elif x.values["frequency_hz"] not in (every if x.status else usable):
				out.append(f"{x.network}: {x.values['frequency_hz']} Hz is not the centre of a television channel")
		return out


UNITED_STATES = StationLists("US", "United States", "state", "the US",
	{"AL": "Alabama", "AK": "Alaska", "AS": "American Samoa", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
	"CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia", "GU": "Guam",
	"HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky",
	"LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
	"MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire",
	"NJ": "New Jersey", "NM": "New Mexico", "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "MP": "Northern Mariana Islands", "OH": "Ohio",
	"OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania", "PR": "Puerto Rico", "RI": "Rhode Island",
	"SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont",
	"VA": "Virginia", "VI": "Virgin Islands", "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming"})
CANADA = StationLists("CA", "Canada", "province", "Canada",
	{"AB": "Alberta", "BC": "British Columbia", "MB": "Manitoba", "NB": "New Brunswick", "NL": "Newfoundland and Labrador",
	"NS": "Nova Scotia", "NT": "Northwest Territories", "NU": "Nunavut", "ON": "Ontario", "PE": "Prince Edward Island",
	"QC": "Quebec", "SK": "Saskatchewan", "YT": "Yukon"})
MEXICO = StationLists("MX", "Mexico", "state", "Mexico",  # the codes of ISO 3166-2, the names in ASCII
	{"AGU": "Aguascalientes", "BCN": "Baja California", "BCS": "Baja California Sur", "CAM": "Campeche", "CHP": "Chiapas", "CHH": "Chihuahua",
	"COA": "Coahuila", "COL": "Colima", "DUR": "Durango", "GUA": "Guanajuato", "GRO": "Guerrero", "HID": "Hidalgo", "JAL": "Jalisco",
	"CMX": "Mexico City", "MIC": "Michoacan", "MOR": "Morelos", "NAY": "Nayarit", "NLE": "Nuevo Leon", "OAX": "Oaxaca", "PUE": "Puebla",
	"QUE": "Queretaro", "ROO": "Quintana Roo", "SLP": "San Luis Potosi", "SIN": "Sinaloa", "SON": "Sonora", "MEX": "State of Mexico",
	"TAB": "Tabasco", "TAM": "Tamaulipas", "TLA": "Tlaxcala", "VER": "Veracruz", "YUC": "Yucatan", "ZAC": "Zacatecas"}, RECEIVABLE)
COUNTRIES = {x.country: x for x in (CANADA, MEXICO, UNITED_STATES)}


def of(country):
	"""The lists of a country; ValueError for a country without them."""
	if country not in COUNTRIES:
		raise ValueError(f"no lists of stations for the country {country!r} (dvbgen/official/stationlists.py)")
	return COUNTRIES[country]


def unsettled(feeds, voted, baseline):
	"""{country: [reason]}: the feeds with a baseline that can not say that a line left. feeds: [(path, header, [Line])] of
	this run; voted: the paths that voted; baseline: guard.read_baseline()."""
	have = {path: lines for path, _, lines in feeds}
	out = {}
	for path, base in sorted(baseline.items()):
		if not path.startswith("atsc/"):
			continue
		lists, lines = of(path[len("atsc/"):].split("-", 1)[0].upper()), have.get(path)
		why = None
		if lines is None:
			why = f"{path} is missing"
		else:
			networks = len({x.network for x in lines})
			if networks < base["networks"] or len(lines) < (1 - guard.MAX_DROP) * base["transponders"]:
				why = (f"{path} is not whole ({len(lines)} lines in {networks} {lists.part}s; the baseline has "
					f"{base['transponders']} in {base['networks']})")
			elif path not in voted:
				why = f"{path} did not vote"
		if why:
			out.setdefault(lists.country, []).append(why)
	return out
