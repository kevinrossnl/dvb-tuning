"""Source: an existing satellites.xml (the previous output, satellites-xml.org, another image's file, ...). A line with a
value that can not exist (dvbgen/plausibility.py) is left out and reported on stderr: in the output it would be an error
that stops the publication of every list."""
import sys
from dataclasses import replace

from ..formats import satxml
from ..model import Observation, normalize_pls
from ..plausibility import impossible_satellites


def observations(path, name):
	out = []
	for sat in satxml.read(path):
		for tp in sat.transponders:
			wrong = impossible_satellites([replace(sat, transponders=[tp])])
			if wrong:
				print(f"{path}: {wrong[0].text}: {', '.join(f.why for f in wrong)}, skipped", file=sys.stderr)
				continue
			out.append(Observation(source=name, position=sat.position, satellite=sat.name, transponder=normalize_pls(tp), index=len(out)))
	return out
