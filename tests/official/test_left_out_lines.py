"""The rows the official parsers leave out of the lists but keep for the feed with a status (common.left_out, dvbgen/status.py):
what parse() returns does not change, the rest is in Stats.rest."""
import json
from collections import Counter

from dvbgen.official.common import Stats


def both(parse, data):
	"""-> (the lines of the lists, {(name, frequency in kHz): (status, extra)} of the rest); the lines and counts are the same
	for a caller that only counts."""
	stats, counter = Stats(), Counter()
	lines = parse(data, stats)
	assert [vars(line) for line in parse(data, counter)] == [vars(line) for line in lines] and counter == stats
	assert not any(line.status for line in lines)
	return lines, {(line.name, line.frequency): (line.status, line.more.get("extra")) for line in stats.rest}


def test_rtrs_keeps_the_multiplexes_of_other_broadcasters():
	from dvbgen.official.parsers import terrestrial_ru_rtrs as rtrs
	page = "\n".join(["\t".join(rtrs.HEAD), "Тестово\tТестовский\tРТРС-1\t30 (546)", "Тестово\tТестовский\tТВК Пример\t33 (570)",
		"Тестово\tТестовский\tТВК Пример\t-", "Тестово\tТестовский\tРТРС-2\t12 (226)"])
	lines, rest = both(rtrs.parse, {"https://moscow.rtrs.ru/x": page})
	assert [line.frequency for line in lines] == [546000]
	assert rest == {("Тестово", 570000): ("regional", {"multiplex": "ТВК Пример"}), ("Тестово", 226000): ("implausible", None)}


def test_rtr_keeps_analogue_television_but_no_radio():
	from dvbgen.official.parsers import terrestrial_at_rtr as rtr
	row = {k: "" for k in rtr.NEEDED}
	rows = [dict(row, funkst_standort=site, programm_typ=kind, funkst_frequenz=mhz, funkst_channel=channel) for site, kind, mhz, channel in (
		("Linz", rtr.DIGITAL_TV, "514,000", "26"), ("Graz", rtr.DIGITAL_TV, "514,000", "30"), ("Wels", "Fernsehen", "503,250", "25"),
		("Wien", "Analoger Hörfunk", "87,8", ""), ("Wien", "Digitaler Hörfunk", "202,928", "9C"))]
	lines, rest = both(rtr.parse, json.dumps(rows).encode())
	assert [line.name for line in lines] == ["Linz"]
	assert rest == {("Graz", 514000): ("implausible", {"channel": 30}), ("Wels", 503250): ("analogue", None)}


def test_uke_keeps_the_licences_that_are_not_for_the_lists():
	from dvbgen.official.parsers import terrestrial_pl_uke as uke
	base = dict({k: "" for k in uke.COLUMNS}, status=uke.LICENCES[0], mux="MUX 1", mhz="554", channel="31", system="DVB-T2")
	rows = [uke.COLUMNS] + [dict(base, station=station, **change) for station, change in (("Alfa", {}),
		("Beta", {"mux": "eksperymentalny"}), ("Gamma", {"status": "cofnięcie"}), ("Delta", {"mux": "5G Broadcast"}))]
	rows = [";".join(row[k] for k in uke.COLUMNS) for row in rows]
	lines, rest = both(uke.parse, "\n".join(rows).encode("utf-8"))
	assert len(lines) == 1
	assert sorted((name, status) for (name, _), (status, _) in rest.items()) == [("Beta", "test"), ("Delta", "data"), ("Gamma", "inactive")]


def data(name):
	import os
	with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "cables-terrestrial", name), "rb") as f:
		return f.read()


def test_levira_keeps_the_stopped_transmitters():
	from dvbgen.official.parsers import terrestrial_ee_levira as levira
	_, rest = both(levira.parse, data("levira-sample.txt").decode("utf-8"))
	assert rest == {("Tallinn Teletorn", 602000): ("inactive", None), ("Haapsalu Uuemõisa", 602000): ("inactive", None),
		("Ruhnu", 530000): ("implausible", {"channel": 26})}


def test_acma_keeps_the_licences_that_are_not_issued(monkeypatch):
	from dvbgen.official.parsers import terrestrial_au_acma as acma
	rows = [list(acma.COLUMNS)]
	for site, status, mhz in (("Alpha", "Issued", "177.5"), ("Beta", "Expired", "184.5"), ("Gamma", "Issued", "98.1"), ("Delta", "Expired", "")):
		values = {"Area Served": site, "Status": status, "Frequency(MHz)": mhz}
		rows.append([values.get(c, "") for c in acma.COLUMNS])
	monkeypatch.setattr(acma, "xlsx_sheets", lambda _: {acma.SHEET: rows})
	monkeypatch.setattr(acma, "_xlsx", lambda _: b"")
	lines, rest = both(acma.parse, b"")
	assert [line.name for line in lines] == ["Alpha"]
	assert rest == {("Beta", 184500): ("inactive", None), ("Gamma", 98100): ("implausible", None)}


def test_rsm_keeps_the_channels_of_the_crown():
	from dvbgen.official.parsers import terrestrial_nz_rsm as rsm
	_, rest = both(rsm.parse, data("rsm-sample.txt").decode("utf-8"))
	assert rest and {status for status, _ in rest.values()} == {"inactive"}


def test_a_frequency_that_does_not_fit_the_channel_is_kept_as_implausible():
	from dvbgen.official.parsers import cables_at_magenta as magenta
	from dvbgen.official.parsers import terrestrial_lt_rrt as rrt
	from dvbgen.official.parsers import terrestrial_pt_meo as meo
	stations = [{"Canal": 56, "Frequencia": "750-758 MHz"}, {"Canal": 47, "Frequencia": "750-758 MHz"}, {"Canal": 99, "Frequencia": ""}]
	_, rest = both(meo.parse, json.dumps(stations).encode())
	assert rest == {("Portugal", 754000): ("implausible", {"channel": 47})}
	page = data("rrt-sample.html").decode("utf-8")
	m = next(x for x in (rrt.CHANNEL.match(row[0][0]) for t in rrt.html_tables(page) for row in t["rows"] if row and row[0]) if x)
	stats = Stats()
	rrt.parse(page.replace(m.group(0), m.group(0).replace(m.group(2), "999"), 1).encode("utf-8"), stats)
	assert stats["rows left out: no European channel, or the MHz do not fit the channel"] == 1
	assert stats.rest and {(line.status, line.frequency) for line in stats.rest} == {("implausible", 999000)}
	text = data("magenta-sample.txt").decode("utf-8")
	m = next(x for x in map(magenta.FREQ.match, text.replace("\\t", " ").splitlines()) if x)
	_, rest = both(magenta.parse, text.replace(m.group(0), m.group(0).replace(m.group(3), "331000"), 1))
	assert list(rest.values()) == [("implausible", {"mhz": int(m.group(2))})]
