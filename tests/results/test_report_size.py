"""The results README stays under GitHub's display limit of 500 KiB, also with many receiver scans: long
folded tables go to files in reports/ (named with the type first, linked from the README), receiver scans are one
column, and Run and "Output check" come first."""
from dvbgen import report
from dvbgen.combine import Config, combine
from dvbgen.model import Observation, Transponder

LIMIT = 500 * 1024


def obs(source, position, freq, name):
	return Observation(source, position, name, Transponder(frequency=freq, polarization=freq // 1000 % 2,
		symbol_rate=27500000, fec_inner=3, system=1, modulation=2))


def big_report():
	lines = []
	for p in range(0, 1800, 10):  # 180 positions
		for f in range(40):
			freq = 10700000 + 50000 * f
			lines += [obs("list-a", p, freq, f"{p} A"), obs("lyngsat", p, freq + (1000 if f % 3 else 0), f"{p} B")]
			if f % 2:
				lines.append(obs("kingofsat", p, freq + 5000000 * 0 + 7000, f"{p} C"))
	receivers = [f"account{i:03d}/box" for i in range(300)]
	for i, r in enumerate(receivers):
		for k in range(30):
			p = 10 * ((i * 7 + k) % 180)
			lines.append(obs(r, p, 10700000 + 50000 * (k % 40) + 300, f"{p} receiver {i}"))
	cfg = Config(weights={"list-a": 1.5, "lyngsat": 1.5, "kingofsat": 1.0, **{r: 3.0 for r in receivers}},
		groups={r: "receivers" for r in receivers})
	text = report.markdown(combine(lines, cfg))
	text += "\n## Run\n\n- Date: today\n\n## Output check (1)\n\n- warning: two names on one position\n"
	return text


def test_the_readme_stays_under_500_kib_with_300_scans(tmp_path):
	text = big_report()
	out = report.arrange(text, [("satellites.xml", "the output")], details=tmp_path)
	assert len(out.encode()) < LIMIT
	moved = sorted(p.name for p in (tmp_path / "reports").iterdir())
	assert moved and all(n.split("-")[0] in ("satellites", "cables", "terrestrial") for n in moved)
	for name in moved:
		assert f"(reports/{name})" in out
		assert (tmp_path / "reports" / name).read_text().startswith("# ")
	assert out.index("## Output check") < out.index("## Per source")
	assert out.count("account") < 400  # receivers are no column or list of their own


def test_a_short_report_stays_as_it_is(tmp_path):
	text = "# Title\n\nSources: a.\n\n## Per source\n\n| x |\n\n## Run\n\n- Date: today\n"
	assert report.arrange(text, None, details=tmp_path) == report.arrange(text, None)
	assert not (tmp_path / "reports").exists()


def test_types_of_the_sections():
	assert report.section_type("## Terrestrial (terrestrial.xml)", "") == "terrestrial"
	assert report.section_type("## Cable feeds of official sources", "") == "cables"
	assert report.section_type("## Something", "### Cable (cables.xml)") == "cables"
	assert report.section_type("## Plausibility: cables.xml (146)", "") == "cables"
	assert report.section_type("## Output check: atsc.xml (1)", "") == "atsc"
	assert report.section_type("## Plausibility: satellites.xml (3)", "### Warnings") == "satellites"
	assert report.section_type("## Fields the sources disagree on (3)", "") == "satellites"
