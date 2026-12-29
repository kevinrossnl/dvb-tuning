"""A terrestrial line of a receiver whose tuner measured nothing: its DVB-T is only what was asked, not a vote."""
import pytest

from dvbgen.model import TERRESTRIAL
from dvbgen.sources import lamedb

HEAD = "eDVB services /5/\n"


def read(*lines):
	text = HEAD + "".join("t:eeee0000:0001:2210,t:%s\n" % x for x in lines)
	return lamedb.parse(text, "someone/box", networks={TERRESTRIAL: ("nl-region", "Region")})


@pytest.mark.parametrize("line,unstated", (
	("530000000:0:5:5:3:2:4:4:2:0:0:0", ("system", "plp_id")),  # DVB-T, the rest auto
	("530000000:0:5:5:3:2:4:4:2:0:1:0", ()),  # DVB-T2: named by the provider, or the line of the list
	("530000000:0:2:0:2:1:0:0:2:0:0:0", ()),  # DVB-T, measured
))
def test_dvb_t_without_a_measurement_is_no_vote(line, unstated):
	(o,) = read(line)
	assert o.unstated == unstated and o.transponder.centre_frequency == 530000000
