"""Tuner types that find parameters of a carrier themselves: what a lock of such a tuner proves.

A strict demodulator only locks when the request has the right system, modulation and FEC, so its lock confirms them. A
searching one also locks with a wrong request, and what it then reports can be the request again. Its lock proves that the
carrier is there (position, frequency, polarization, symbol rate, stream), not these values, unless the tuner reports what
it measured (AVL6222: the FEC). So for the fields listed
here the lock weighs Config.searched_factor of its weight in the vote (dvbgen/combine.py); the confirmation of the
transponder itself does not change.

The type comes with the receiver scan (scripts/checks/receiver_pr.py): "tuner" in the description for all its lines, or in an
entry of "signal" for that lock (this one goes first): the name the driver gives, for example "Vuplus DVB-S NIM(AVL6222)".
A scan without it, and a type that is not listed, keep their behaviour. By type, never by receiver: a type is added here
after a measurement (tune known carriers with a wrong FEC, modulation and system, see whether it locks and what it reports).
"""
import re

# chip -> the fields its lock does not prove. AVL6222 (December 2026, a DVB-S and two DVB-S2 carriers): locks with a wrong
# FEC, modulation and system, not with a wrong symbol rate; after the lock it reports the real FEC, so that counts in
# full, and repeats the modulation and system of the request.
SEARCHING = {"AVL6222": ("system", "modulation")}
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ()./_+-]{0,39}")  # a tuner name in a scan


def valid(name):
	"""Whether name is a tuner name as a scan may give it."""
	return isinstance(name, str) and NAME.fullmatch(name) is not None


def searched(name):
	"""The fields a lock of a tuner with this name does not prove; () for a type that is not listed, or no name."""
	if not valid(name):
		return ()
	for part in re.split(r"[^A-Z0-9]+", name.upper()):
		if part in SEARCHING:
			return SEARCHING[part]
	return ()
