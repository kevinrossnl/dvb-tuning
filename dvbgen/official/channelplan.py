"""The TV channel plans per country: channel number <-> centre frequency and the bandwidth of the band.

A country has exactly one plan (PLANS); a country without one is an error (UnknownCountry), never "as in Europe": the same
frequency is another channel, with another bandwidth, elsewhere. dvbgen/official/registry.py refuses a terrestrial
source whose country has no plan, and dvbgen/official/feeds.py a feed whose lines have a bandwidth or a band that its
country does not use (problems).

| Plan | VHF band III | UHF |
|---|---|---|
| EUROPE | 5-12, 7 MHz (channel 5: 177.5 MHz) | 21-69, 8 MHz (channel 21: 474 MHz) |
| EUROPE_UHF | not used here (8 MHz channels in band III) | as EUROPE |
| AUSTRALIA | 6-9, 9A, 10-12, 7 MHz (channel 6: 177.5 MHz, 9A: 205.5 MHz) | 28-69, 7 MHz (channel 28: 529.5 MHz) |
| NEW_ZEALAND | no digital TV | 25-48, 8 MHz (DTV25: 506 MHz, the raster of Europe) |
| RUSSIA | 6-12, 8 MHz (channel 6: 178 MHz) | as EUROPE |
| TAIWAN | no digital TV | 24-34, 6 MHz (channel 24: 533 MHz) |
| COLOMBIA | no digital TV | 14-36 and 38-51, 6 MHz (channel 14: 473 MHz) |
| THAILAND | no digital TV | 21-48, 8 MHz (channel 26: 514 MHz, the raster of Europe) |
| NAMIBIA | 5-9, 8 MHz (channel 5: 178 MHz) | as EUROPE |

The plans are in terrestrial.xml as well (xml(); docs/how-it-works/channel-plans.md): a region names its plan in the
attribute "channelplan". The receivers of today do not read that; they find the plan by the words "Europe" or "Australia" (OpenATV
also "Zealand") and "DVB-T" in the name of the region (enigma2 lib/python/Tools/Transponder.py). So a region gets those
words behind its name in the file (shown()), where the calculation of enigma2 fits the plan (ChannelPlan.words).

A new country: a line in PLANS, with a new ChannelPlan when its raster is not one of these (tests/official/
test_channelplan.py). Frequencies in kHz.
"""
import re
from dataclasses import dataclass

# enigma2 lib/dvb/frontendparms.h (bandwidth of terrestrial.xml)
BANDWIDTH_8MHZ, BANDWIDTH_7MHZ, BANDWIDTH_6MHZ = 0, 1, 2
BANDWIDTH = {8000: BANDWIDTH_8MHZ, 7000: BANDWIDTH_7MHZ, 6000: BANDWIDTH_6MHZ}
MAX_OFFSET = 500  # kHz between a centre frequency and the middle of its channel (offsets of transmitters)


class UnknownCountry(ValueError):
	pass


@dataclass(frozen=True)
class Band:
	"""One band of a plan: channels first..last, channel n at base + n * width; low..high: its edges."""
	first: int
	last: int
	base: int
	width: int
	low: int
	high: int

	def frequency(self, channel):
		return self.base + channel * self.width if self.first <= channel <= self.last else None

	def channel(self, khz):
		"""The channel of a frequency in the band (offsets up to MAX_OFFSET), else None."""
		if not self.low <= khz <= self.high:
			return None
		n = round((khz - self.base) / self.width)
		return n if self.first <= n <= self.last and abs(khz - (self.base + n * self.width)) <= MAX_OFFSET else None


@dataclass(frozen=True)
class ChannelPlan:
	name: str
	bands: tuple
	extra: tuple = ()  # (channel, kHz) of channels outside the numbers of the bands ("9A")
	words: str = ""  # what enigma2 looks for in the name of a region; "": it has no calculation for this plan

	@property
	def id(self):
		"""The name of the plan in the attribute "channelplan": small letters, digits and hyphens."""
		return re.sub("[^a-z0-9]+", "-", self.name.lower()).strip("-")

	def frequency(self, channel):
		"""The centre frequency of a channel (a number, or the name of an extra one), None for a channel the plan does
		not have."""
		for name, khz in self.extra:
			if channel == name:
				return khz
		if isinstance(channel, bool) or not isinstance(channel, int):
			return None
		return next((f for f in (b.frequency(channel) for b in self.bands) if f is not None), None)

	def channel(self, khz):
		"""The channel of a centre frequency (offsets up to MAX_OFFSET allowed), or None."""
		for name, centre in self.extra:
			if abs(khz - centre) <= MAX_OFFSET:
				return name
		return next((c for c in (b.channel(khz) for b in self.bands) if c is not None), None)

	def bandwidth(self, khz):
		"""enigma2's bandwidth of the band a frequency is in, None outside every band of the plan."""
		return next((BANDWIDTH[b.width] for b in self.bands if b.low <= khz <= b.high), None)


UHF_EUROPE = Band(21, 69, 306000, 8000, 470000, 862000)
EUROPE = ChannelPlan("Europe", (UHF_EUROPE, Band(5, 12, 142500, 7000, 174000, 230000)), words="Europe DVB-T")
EUROPE_UHF = ChannelPlan("Europe, UHF only", (UHF_EUROPE,), words="Europe DVB-T")
AUSTRALIA = ChannelPlan("Australia", (Band(28, 69, 333500, 7000, 526000, 820000), Band(6, 9, 135500, 7000, 174000, 202000),
	Band(10, 12, 142500, 7000, 202000, 230000)), extra=(("9A", 205500),), words="Australia DVB-T")
NEW_ZEALAND = ChannelPlan("New Zealand", (Band(25, 48, 306000, 8000, 502000, 694000),), words="New Zealand DVB-T")
TAIWAN = ChannelPlan("Taiwan", (Band(24, 34, 389000, 6000, 530000, 596000),))
COLOMBIA = ChannelPlan("Colombia", (Band(14, 36, 389000, 6000, 470000, 608000), Band(38, 51, 389000, 6000, 614000, 698000)))
RUSSIA = ChannelPlan("Russia", (UHF_EUROPE, Band(6, 12, 130000, 8000, 174000, 230000)), words="Europe DVB-T")
THAILAND = ChannelPlan("Thailand", (Band(21, 48, 306000, 8000, 470000, 694000),))
NAMIBIA = ChannelPlan("Namibia", (UHF_EUROPE, Band(5, 9, 138000, 8000, 174000, 230000)))

PLANS = {c: EUROPE for c in ("AD AL AT AX BA BE BG CH CY CZ DE DK EE ES FI FO FR GB GI GR HR HU IE IS IT LI LT LU LV MC ME "
	"MK MT NL NO PL PT RO RS SE SI SK SM TR VA XK").split()}
PLANS.update({c: EUROPE_UHF for c in "AM AZ BL BY DZ EH GE GF GP ID IR LS MA MD MF MQ NC PF PM RE TN UA UZ VN WF YT ZA ZW".split()})
PLANS.update({"AU": AUSTRALIA, "CO": COLOMBIA, "NA": NAMIBIA, "NZ": NEW_ZEALAND, "RU": RUSSIA, "TH": THAILAND, "TW": TAIWAN})
TAG = "channelplan"  # the element of a plan in terrestrial.xml
SUFFIXES = tuple(sorted({f" ({p.words})" for p in PLANS.values() if p.words}))


def shown(name, country):
	"""The name of a region in terrestrial.xml: with the words of its plan. A name that has them already stays."""
	plan = PLANS.get(country)
	if plan is None or not plan.words or ("DVB-T" in name and plan.words.split()[0] in name):
		return name
	return f"{name} ({plan.words})"


def plain(name):
	"""The name of a region without what shown() adds."""
	return next((name[:-len(s)] for s in SUFFIXES if name.endswith(s)), name)


def for_lines(country, lines):
	"""The plan of a list: that of its country; for a list of any country EUROPE when every line fits it, else None.
	lines: [(kHz, bandwidth)]."""
	if country:
		return PLANS.get(country)
	return EUROPE if lines and all(EUROPE.channel(khz) is not None and EUROPE.bandwidth(khz) == width for khz, width in lines) else None


def xml(plans):
	"""The blocks <channelplan> of terrestrial.xml, by ID. Without an attribute "name": enigma2 would show it as a region."""
	out = []
	for plan in sorted(set(plans), key=lambda p: p.id):
		out.append(f'\t<channelplan id="{plan.id}">')
		out += [f'\t\t<band first="{b.first}" last="{b.last}" frequency="{(b.base + b.first * b.width) * 1000}" step="{b.width * 1000}" />'
			for b in sorted(plan.bands, key=lambda b: b.low)]
		out += [f'\t\t<channel number="{name}" frequency="{khz * 1000}" />' for name, khz in plan.extra]
		out.append("\t</channelplan>")
	return out


def plan_of(country):
	"""The plan of a country (ISO 3166-1 alpha-2). UnknownCountry without one."""
	try:
		return PLANS[country]
	except (KeyError, TypeError):
		raise UnknownCountry(f"no TV channel plan for the country {country!r} (dvbgen/official/channelplan.py)") from None


def problems(lines, country):
	"""Why terrestrial feed lines do not fit the plan of their country ([] when they do): a frequency outside its bands,
	or a bandwidth that is not the one of the band. The raster is not checked: offsets and test channels exist."""
	plan = plan_of(country)
	out = []
	for line in lines:
		khz = line.values["centre_frequency"] / 1000
		wanted, stated = plan.bandwidth(khz), line.values.get("bandwidth")
		if wanted is None:
			out.append(f"{line.name}: {khz / 1000:g} MHz is in no TV band of {country}")
		elif stated is not None and stated != wanted:
			out.append(f"{line.name}: {khz / 1000:g} MHz with the bandwidth {stated}, in {country} it is {wanted}")
	return out
