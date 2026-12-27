"""The output check before publishing (dvbgen/checks.py, scripts/satellites/check_output.py)."""
import os
import subprocess
import sys
from pathlib import Path

from dvbgen import checks
from dvbgen.formats import satxml
from dvbgen.model import Satellite, Transponder

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "satellites" / "check_output.py"
KU, C = Transponder(11229000, 0, 22000000), Transponder(3700000, 0, 30000000)


def run(path, *args, env=None):
	return subprocess.run([sys.executable, str(SCRIPT), str(path), *args], capture_output=True, text=True, env=env)


def test_satellite_without_transponders_is_an_error(tmp_path):
	sats = [Satellite(192, "19.2E Astra", 1, [KU]), Satellite(130, "13.0E Hot Bird", 1, [])]
	findings = checks.check(sats)
	assert [(f.level, f.position) for f in findings] == [("error", 130)]
	path = tmp_path / "s.xml"
	path.write_text(satxml.format(sats))
	r = run(path, "--report", str(tmp_path / "README.md"))
	assert r.returncode == 1 and "no transponders" in r.stdout
	assert "## Output check (1)" in (tmp_path / "README.md").read_text()


def test_two_names_on_one_real_position_is_a_warning():
	# The C band of 37.5W is listed at -376: the same real position as the Ku band at -375.
	sats = [Satellite(-376, "37.5W C-band NSS 10", 1, [C]), Satellite(-375, "37.5W Telstar 11N", 1, [KU])]
	findings = checks.check(sats)
	assert [f.level for f in findings] == ["warning"] and "2 different satellite names" in findings[0].text
	# The same satellite on two bands is fine.
	same = [Satellite(-1331, "133.0W C-band Galaxy 33", 1, [C]), Satellite(-1330, "133.0W Ku-band Galaxy 33", 1, [KU])]
	assert checks.check(same) == []


def test_position_in_the_name_must_match_the_entry():
	assert checks.check([Satellite(192, "19.2E Astra", 1, [KU])]) == []
	assert checks.check([Satellite(-1031, "102.9W Ka-band T12", 1, [Transponder(19700000, 0, 27500000)])]) == []
	assert checks.check([Satellite(-1169, "116.9W C-band Eutelsat 117 West", 1, [C])]) != []  # the C band of 116.9W is -1170
	f = checks.check([Satellite(130, "19.2E Astra", 1, [KU])])
	assert len(f) == 1 and "the name says 19.2E, the entry is at 13.0E" in f[0].text


def test_snapshot_and_annotations(tmp_path):
	r = run(ROOT / "tests" / "data" / "openpli-satellites.xml")
	assert r.returncode == 0 and "0 errors" in r.stdout
	path = tmp_path / "s.xml"
	path.write_text(satxml.format([Satellite(130, "13.0E Hot Bird", 1, [])]))
	r = run(path, env={"GITHUB_ACTIONS": "true", "PATH": "/usr/bin:/bin"})
	assert "::error::" in r.stdout


def test_workflow_runs_it_before_publishing():
	text = (ROOT / ".github" / "workflows" / "results.yml").read_text()
	assert text.index("scripts/satellites/check_output.py out/satellites.xml") < text.index("publish_branch.sh latest results")


# --- the receivers' checks before publishing (scripts/checks/previous.py) ---------------------------------------------

PREVIOUS_SCRIPT = ROOT / "scripts" / "checks" / "previous.py"


def run_previous(*args):
	import subprocess
	# the checks as after the launch (no pre-launch flag: curated/launch.json is tested on its own below)
	env = dict(os.environ, GITHUB_ACTIONS="", LAUNCH_FILE=os.devnull)
	return subprocess.run([sys.executable, str(PREVIOUS_SCRIPT), *map(str, args)], capture_output=True, text=True, env=env)


def drop_satellites(data, every):
	"""data without every every-th satellite."""
	from xml.etree import ElementTree
	root = ElementTree.fromstring(data)
	for i, sat in enumerate(list(root.findall("sat"))):
		if i % every == 0:
			root.remove(sat)
	return ElementTree.tostring(root)


def test_check_previous_passes_the_same_file_and_the_first_run(tmp_path):
	snapshot = ROOT / "tests" / "data" / "oe-alliance-satellites.xml"
	r = run_previous(snapshot, snapshot)
	assert r.returncode == 0, r.stdout + r.stderr
	assert run_previous(snapshot, tmp_path / "missing.xml").returncode == 0
	assert run_previous(snapshot).returncode == 0


def test_check_previous_stops_a_big_drop_unless_forced(tmp_path):
	snapshot = (ROOT / "tests" / "data" / "oe-alliance-satellites.xml").read_bytes()
	small = tmp_path / "small.xml"
	small.write_bytes(drop_satellites(snapshot, 3))  # a third of the satellites gone
	prev = tmp_path / "previous.xml"
	prev.write_bytes(snapshot)
	r = run_previous(small, prev)
	assert r.returncode == 1 and "differs too much from the previous version, not published" in r.stdout
	r = run_previous(small, prev, "--force")
	assert r.returncode == 0 and "published anyway (force)" in r.stdout


def _cables(n, tps=2, drop=0):
	"""A cables.xml with n providers of tps transponders each, without the first drop providers."""
	body = "".join(f'\t<cable name="Net {i}" flags="9" countrycode="DEU">\n' + "".join(
		f'\t\t<transponder frequency="{306000 + 8000 * t}" symbol_rate="6900000" fec_inner="0" modulation="5" />\n'
		for t in range(tps)) + "\t</cable>\n" for i in range(drop, n))
	return '<?xml version="1.0" encoding="UTF-8"?>\n<cables>\n' + body + "</cables>\n"


def test_check_previous_checks_cables_and_terrestrial_with_the_limits_of_the_box(tmp_path):
	"""The deviation check of the plugin (network_deviation) before cables.xml and terrestrial.xml are published:
	more than 10 % of the networks missing, more than 25 % fewer or more than twice as many transponders stop it."""
	prev = tmp_path / "previous-cables.xml"
	prev.write_text(_cables(40))
	new = tmp_path / "cables.xml"
	new.write_text(_cables(40))
	assert run_previous(new, prev).returncode == 0
	new.write_text(_cables(40, drop=6))  # 15 % of the providers gone
	r = run_previous(new, prev)
	assert r.returncode == 1 and "6 of the 40 providers" in r.stdout and "not published" in r.stdout
	assert run_previous(new, prev, "--force").returncode == 0
	new.write_text(_cables(40, tps=5))  # 2.5 times the transponders
	r = run_previous(new, prev)
	assert r.returncode == 1 and "more than twice" in r.stdout
	new.write_text('<?xml version="1.0"?>\n<cables>\n\t<cable name="A" flags="9">\n\t</cable>\n</cables>\n')
	r = run_previous(new, prev)
	assert r.returncode == 1 and "receivers would refuse" in r.stdout
	assert run_previous(tmp_path / "cables.xml", tmp_path / "missing.xml").returncode == 1  # still refused: values
	new.write_text(_cables(40))
	assert run_previous(new, tmp_path / "missing.xml").returncode == 0  # first run: values only
	terr = tmp_path / "terrestrial.xml"
	terr.write_text(_cables(40).replace("cables>", "locations>").replace("<cable ", "<terrestrial ").replace("</cable>", "</terrestrial>")
		.replace('symbol_rate="6900000" fec_inner="0" modulation="5"', 'bandwidth="1" constellation="3"')
		.replace(" frequency=", " centre_frequency="))
	r = run_previous(terr, tmp_path / "none.xml")
	assert r.returncode == 0, r.stdout + r.stderr


def _swap_fec(data, every):
	"""data with the FEC of every every-th transponder changed (to 3/4, or 2/3 when it was 3/4)."""
	import re
	count = [0]

	def swap(m):
		count[0] += 1
		if count[0] % every:
			return m.group(0)
		return b'fec_inner="2"' if m.group(1) == b"3" else b'fec_inner="3"'
	return re.sub(rb'fec_inner="(\d+)"', swap, data)


def test_check_previous_stops_mass_value_changes_unless_forced(tmp_path):
	"""A feed with wrong values (FEC swapped) keeps every position and transponder, so the counts pass; more
	than 10 % of the lines with other values stop the publication (--force as the way out), per list."""
	snapshot = (ROOT / "tests" / "data" / "oe-alliance-satellites.xml").read_bytes()
	prev = tmp_path / "previous.xml"
	prev.write_bytes(snapshot)
	new = tmp_path / "satellites.xml"
	new.write_bytes(_swap_fec(snapshot, 2))  # about half of the lines
	r = run_previous(new, prev)
	assert r.returncode == 1 and "with other values" in r.stdout and "%" in r.stdout and "not published" in r.stdout
	assert run_previous(new, prev, "--force").returncode == 0
	new.write_bytes(_swap_fec(snapshot, 20))  # 5 %
	r = run_previous(new, prev)
	assert r.returncode == 0, r.stdout
	cprev = tmp_path / "previous-cables.xml"
	cprev.write_text(_cables(10, tps=4))
	cnew = tmp_path / "cables.xml"
	cnew.write_text(_cables(10, tps=4).replace('modulation="5"', 'modulation="3"', 8))  # 8 of 40 lines: 20 %
	r = run_previous(cnew, cprev)
	assert r.returncode == 1 and "8 of the 40 transponders" in r.stdout
	cnew.write_text(_cables(10, tps=4).replace('modulation="5"', 'modulation="3"', 3))  # 7.5 %
	assert run_previous(cnew, cprev).returncode == 0


def test_results_workflow_checks_cables_and_terrestrial_before_publishing():
	text = (ROOT / ".github" / "workflows" / "results.yml").read_text()
	assert 'scripts/checks/previous.py "out/$f.xml" "open/previous-$f.xml"' in text
	assert text.index('scripts/checks/previous.py "out/$f.xml"') < text.index("publish_branch.sh latest results")


def test_check_previous_refuses_what_receivers_refuse(tmp_path):
	bad = tmp_path / "bad.xml"
	bad.write_bytes(b'<?xml version="1.0"?>\n<!DOCTYPE x>\n<satellites></satellites>\n')
	r = run_previous(bad)
	assert r.returncode == 1 and "receivers would refuse" in r.stdout


def test_results_workflow_checks_before_publishing():
	text = (ROOT / ".github" / "workflows" / "results.yml").read_text()
	assert "scripts/checks/previous.py out/satellites.xml open/previous.xml" in text
	assert text.index("scripts/checks/previous.py") < text.index("publish_branch.sh latest results")
	assert "force:" in text and "inputs.force" in text


# --- cables.xml and terrestrial.xml: frequencies outside the broadcasting bands -------------------------------

NETWORKS_SCRIPT = ROOT / "scripts" / "cables-terrestrial" / "check_output.py"


def _terrestrial_file(path, *mhz):
	from dvbgen.formats import networkxml
	from dvbgen.model import Network, TerrestrialTransponder
	tps = [TerrestrialTransponder(round(m * 1000000)) for m in mhz]
	path.write_text(networkxml.format_terrestrial([Network("HR-all", "All (HR)", "HRV", 5, tps)]), encoding="utf-8")
	return path


def test_a_terrestrial_line_outside_the_bands_stops_the_publication(tmp_path):
	"""The 6.18 MHz line of dtv-scan-tables ("All (HR)", results of 2026-12-18) put straight into the output."""
	from dvbgen.model import TERRESTRIAL, Network, TerrestrialTransponder
	bad = [Network("HR-all", "All (HR)", "HRV", 5, [TerrestrialTransponder(6180000), TerrestrialTransponder(474000000)])]
	findings = checks.check_networks(bad, TERRESTRIAL)
	assert [f.level for f in findings] == ["error"] and "All (HR)" in findings[0].text and "6.18 MHz" in findings[0].text
	path = _terrestrial_file(tmp_path / "terrestrial.xml", 6.18, 474)
	r = subprocess.run([sys.executable, str(NETWORKS_SCRIPT), str(path), "--report", str(tmp_path / "README.md")],
		capture_output=True, text=True)
	assert r.returncode == 1 and "outside" in r.stdout
	assert "## Output check: terrestrial.xml (1)" in (tmp_path / "README.md").read_text()
	for mhz in (5.06, 1007.944, 1645.033, 46.9, 862.1):  # the other impossible lines of that run, and just outside
		assert checks.check_networks([Network("KE-n", "Nairobi", "KEN", 5, [TerrestrialTransponder(round(mhz * 1e6))])],
			TERRESTRIAL), mhz


def test_legitimate_terrestrial_lines_outside_band_iii_and_uhf_pass(tmp_path):
	"""Only impossible values are errors: VHF band I (DTMB in China, 52.5 MHz), DVB-T on a cable network (TELECABLE
	Asturias, 122-466 MHz), the whole 8 MHz raster of oe-alliance's Iceland list (234-466 MHz), band III, UHF up to
	862 MHz and the 6 MHz channels of the ISDB-T countries are all published."""
	from dvbgen.model import TERRESTRIAL, Network, TerrestrialTransponder
	mhz = (47, 52.5, 122, 177.5, 226.5, 234, 466, 473.143, 474, 803.143, 858.167, 862)
	nets = [Network("XX-a", "A", None, 5, [TerrestrialTransponder(round(m * 1e6)) for m in mhz])]
	assert checks.check_networks(nets, TERRESTRIAL) == []
	r = subprocess.run([sys.executable, str(NETWORKS_SCRIPT), str(_terrestrial_file(tmp_path / "terrestrial.xml", *mhz))],
		capture_output=True, text=True)
	assert r.returncode == 0 and "0 errors" in r.stdout, r.stdout + r.stderr


def test_a_cable_line_outside_47_to_999_mhz_stops_the_publication(tmp_path):
	from dvbgen.formats import networkxml
	from dvbgen.model import CABLE, CableTransponder, Network
	good = [Network("DE-a", "A", "DEU", 9, [CableTransponder(f, 6900000, 5) for f in (47000, 51000, 898000, 999999)])]
	assert checks.check_networks(good, CABLE) == []
	for khz in (46000, 1000000, 6180):
		bad = [Network("DE-a", "A", "DEU", 9, [CableTransponder(khz, 6900000, 5)])]
		assert [f.level for f in checks.check_networks(bad, CABLE)] == ["error"], khz
	path = tmp_path / "cables.xml"
	path.write_text(networkxml.format_cables(bad), encoding="utf-8")
	r = subprocess.run([sys.executable, str(NETWORKS_SCRIPT), str(path)], capture_output=True, text=True,
		env={"GITHUB_ACTIONS": "true", "PATH": "/usr/bin:/bin"})
	assert r.returncode == 1 and "::error::" in r.stdout


def test_workflow_checks_cables_and_terrestrial_frequencies_before_publishing():
	text = (ROOT / ".github" / "workflows" / "results.yml").read_text()
	assert 'scripts/cables-terrestrial/check_output.py "out/$f.xml"' in text
	assert text.index("scripts/cables-terrestrial/check_output.py") < text.index("publish_branch.sh latest results")
	assert "scripts/cables-terrestrial/check_output.py" in (ROOT / "scripts" / "results" / "compare.sh").read_text()


def test_before_going_public_missing_regions_are_reported_not_refused(tmp_path):
	"""While curated/launch.json has "pre_launch": true, a cables.xml or terrestrial.xml with many providers or regions gone
	(or far fewer lines) is published with a warning instead of refused; what receivers refuse and mass value changes still stop it, and
	satellites.xml keeps its check. At the launch the flag goes to false (docs/maintainers/when-public.md)."""
	import json
	import subprocess
	prev = tmp_path / "previous-cables.xml"
	prev.write_text(_cables(40))
	new = tmp_path / "cables.xml"
	new.write_text(_cables(40, drop=6))
	launch = tmp_path / "launch.json"

	def run(*args, pre):
		launch.write_text(json.dumps({"about": "test", "format": 1, "pre_launch": pre}))
		env = dict(os.environ, GITHUB_ACTIONS="", LAUNCH_FILE=str(launch))
		return subprocess.run([sys.executable, str(PREVIOUS_SCRIPT), *map(str, args)], capture_output=True, text=True, env=env)
	r = run(new, prev, pre=True)
	assert r.returncode == 0 and "before going public" in r.stdout and "6 of the 40 providers" in r.stdout
	assert run(new, prev, pre=False).returncode == 1
	new.write_text('<?xml version="1.0"?>\n<cables>\n\t<cable name="A" flags="9">\n\t</cable>\n</cables>\n')
	assert run(new, prev, pre=True).returncode == 1  # receivers would refuse it
	snapshot = (ROOT / "tests" / "data" / "oe-alliance-satellites.xml").read_bytes()
	small, sprev = tmp_path / "small.xml", tmp_path / "previous.xml"
	small.write_bytes(drop_satellites(snapshot, 3))
	sprev.write_bytes(snapshot)
	assert run(small, sprev, pre=True).returncode == 1  # satellites.xml: not relaxed


def test_the_launch_flag_is_a_yes_or_no_that_the_launch_page_names():
	import json
	with open(ROOT / "curated" / "launch.json", encoding="utf-8") as f:
		data = json.load(f)
	assert data["format"] == 1 and isinstance(data["pre_launch"], bool)
	text = (ROOT / "docs" / "maintainers" / "when-public.md").read_text(encoding="utf-8")
	assert "curated/launch.json" in text and "pre_launch" in text
