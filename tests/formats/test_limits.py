"""One set of limits for the values of a line (dvbgen/model.py): what the output checks let through is good for enigma2 and for
every other format, and a strange value of a source is left out before it can stop the publication."""
import itertools
import os
import subprocess
import sys
from pathlib import Path

import pytest

from dvbgen import network_report, networks, plausibility
from dvbgen.formats import registry
from dvbgen.model import (CABLE, FREQUENCY_LIMITS, SATELLITE, SYMBOL_RATE_LIMITS, TERRESTRIAL, CableTransponder, Network,
	Observation, Satellite, TerrestrialTransponder, Transponder)
from dvbgen.sources import satxml_source

ROOT = Path(__file__).resolve().parents[2]
STREAMS = [{}, {"is_id": -1}, {"is_id": 0}, {"is_id": 255}, {"pls_code": 262142}, {"pls_mode": 1, "pls_code": 1},
	{"pls_mode": 0, "pls_code": 262143}, {"pls_mode": 2, "pls_code": 262142}, {"is_id": 3, "pls_mode": 1, "pls_code": 262142},
	{"t2mi_plp_id": 255, "t2mi_pid": 8191}]


def satellite_lines():
	for frequency, rate in itertools.product(FREQUENCY_LIMITS[SATELLITE], SYMBOL_RATE_LIMITS[SATELLITE]):
		for system, stream in itertools.product((0, 1), STREAMS):
			yield Transponder(frequency, 0, rate, 3, system, 1, **stream)


@pytest.mark.parametrize("fmt", registry.EXPORTS, ids=lambda f: f.name)
def test_what_the_output_check_lets_through_is_good_for_every_format(fmt, tmp_path):
	"""A file per line, because a format can leave a line out (scrambled) but not a neighbour of it."""
	lines = list(satellite_lines())
	satellites = [Satellite(n, f"Sat {n}", 1, [tp]) for n, tp in enumerate(lines)]
	assert plausibility.impossible_satellites(satellites) == []
	cables = [Network(f"DE-c{n}", f"Cable {n}", "DEU", 9, [CableTransponder(f, r)])
		for n, (f, r) in enumerate(itertools.product(FREQUENCY_LIMITS[CABLE], SYMBOL_RATE_LIMITS[CABLE]))]
	terrestrial = [Network(f"DE-t{n}", f"Region {n}", "DEU", 5, [TerrestrialTransponder(1000 * f, plp_id=plp, system=1)])
		for n, (f, plp) in enumerate(itertools.product(FREQUENCY_LIMITS[TERRESTRIAL], (0, 255)))]
	assert not plausibility.impossible_networks(cables, CABLE) and not plausibility.impossible_networks(terrestrial, TERRESTRIAL)
	files, _, _ = registry.export(fmt, {"satellite": satellites, "cable": cables, "terrestrial": terrestrial},
		header="File created on Friday, 18th of December 2026 12:00:00 [UTC]")
	registry.write_files(fmt, str(tmp_path), files)
	count, problems = registry.check_files(fmt, str(tmp_path))
	assert problems == [] and (count or fmt.name in ("satlink", "satlook"))  # only Ku and C band: none of these lines


@pytest.mark.parametrize("wrong", [{"is_id": 256}, {"pls_code": 262143}, {"pls_mode": 1, "pls_code": 300000}, {"pls_mode": 3, "pls_code": 5},
	{"t2mi_plp_id": 256}, {"t2mi_pid": 8192}, {"t2mi_pid": 1000000}, {"symbol_rate": 49999}, {"frequency": 1999999}, {"frequency": 22200001}])
def test_a_strange_value_of_a_list_is_left_out_and_reported(wrong, tmp_path, capsys):
	values = {"frequency": 11000000, "symbol_rate": 22000000, "polarization": 0, "fec_inner": 3, "system": 1, "modulation": 1}
	line = "\t\t<transponder " + " ".join(f'{k}="{v}"' for k, v in {**values, **wrong}.items()) + " />\n"
	good = "\t\t<transponder " + " ".join(f'{k}="{v}"' for k, v in {**values, "frequency": 12000000}.items()) + " />\n"
	path = tmp_path / "list.xml"
	path.write_text(f'<satellites>\n\t<sat name="19.2E Astra" flags="1" position="192">\n{line}{good}\t</sat>\n</satellites>\n')
	assert [o.transponder.frequency for o in satxml_source.observations(str(path), "x")] == [12000000]
	assert "skipped" in capsys.readouterr().err
	# in the output it stops the publication
	r = subprocess.run([sys.executable, str(ROOT / "scripts" / "satellites" / "check_output.py"), str(path)], capture_output=True)
	assert r.returncode == 1


def test_a_cable_frequency_enigma2_divides_by_ten_is_an_error(tmp_path):
	"""enigma2 reads 1002000 kHz as 100.2 MHz."""
	env = {k: v for k, v in os.environ.items() if k != "GITHUB_ACTIONS"}
	path = tmp_path / "cables.xml"
	for khz, code in ((999999, 0), (1002000, 1)):
		path.write_text(networks.write(CABLE, [Network("DE-x", "Kabel X", "DEU", 9, [CableTransponder(khz, 6900000, 5)])]))
		for script in ("cables-terrestrial/check_output.py", "checks/enigma2_parse.py"):
			r = subprocess.run([sys.executable, str(ROOT / "scripts" / script), str(path)], capture_output=True, text=True, env=env)
			assert r.returncode == code, (khz, script, r.stdout)
	assert "1002000" in r.stdout


def test_a_line_no_tuner_receives_is_left_out_of_the_vote():
	def line(source, khz, rate=6900000):
		return Observation(source, 0, "Kabel X", CableTransponder(khz, rate, 5), delivery=CABLE, network="DE-x")
	found = networks.combine([line("oe-alliance", 306000), line("de-x", 1050000), line("oe-alliance", 314000, 69000000)], CABLE)
	assert [t.frequency for n in found.networks for t in n.transponders] == [306000]
	report = "\n".join(network_report.lists(found))
	assert "no tuner receives them" in report and "de-x: DE-x 1050 MHz 6900 kS/s" in report
