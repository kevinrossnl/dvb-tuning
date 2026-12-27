"""The values for a network scan (frequency, symbol rate, modulation, network ID) from the running text of a help page or a guide, for the modules of
providers that publish only those: number() takes one value, line() makes the checked line. Nothing is guessed: a value that is not there, or
there with two different numbers, is a ValueError, and the feed of before stays."""
import re

from ..common import CABLE, QAM, cable_values
from ..network_feed import make_line


def text_of(data):
	return data.decode("utf-8", "replace") if isinstance(data, bytes) else data


def number(text, pattern, what):
	"""The one number the pattern finds in the text ("290.000" and "6,875" without their mark)."""
	found = {int(re.sub(r"[.,]", "", v)) for v in pattern.findall(text)}
	if len(found) != 1:
		raise ValueError(f"{len(found)} different values for the {what} instead of one (has the document changed?)")
	return found.pop()


def line(country, name, khz, rate, qam, nid=None):
	"""One cable line (kHz, kBd); ValueError for values no cable network has."""
	if qam not in QAM or not 110000 <= khz <= 1100000 or not 1000 <= rate <= 7200 or (nid is not None and not 0 < nid <= 0xFFFF):
		raise ValueError(f"{name}: {khz} kHz, {rate} kBd, QAM {qam}, network ID {nid}: no cable transponder")
	return make_line(CABLE, country, name, cable_values(khz, rate, qam), nid=nid)
