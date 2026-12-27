"""Source: a generic feed (dvbgen/feed.py), e.g. the processed LyngSat or KingOfSat data contributed by the maintainers."""
from .. import feed


def observations(path, name):
	return feed.read(path, name)
