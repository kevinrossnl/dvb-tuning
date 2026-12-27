"""mx-ine (dvbgen/official/parsers/atsc_mx_ine.py) and the lists per state of Mexico (dvbgen/official/stationlists.py). The workbooks are made
here, with made-up stations: in the form of the monthly reports of INE, and in that of the catalogue itself (edition of 14 November 2026: a sheet
per state with every station that is seen there, also those of its neighbours)."""
import io
import zipfile
from xml.sax.saxutils import escape

import pytest

from dvbgen.official import feeds, guard, network_feed, stationlists, usstates
from dvbgen.official.common import Stats
from dvbgen.official.parsers import atsc_mx_ine as ine
from dvbgen.sources import atsc

MX = stationlists.MEXICO
HEAD = ["#", "Entidad", "Medio", "Régimen", "Nombre", "Siglas", "Frecuencia / Canal", "Frecuencia / Canal Virtual"]
SPANISH = {"CMX": "Ciudad de México", "MEX": "México", "MIC": "Michoacán", "NLE": "Nuevo León", "QUE": "Querétaro", "SLP": "San Luis Potosí", "YUC": "Yucatán"}


def cell(column, number, value):
	at = f"{chr(65 + column)}{number}"
	if isinstance(value, (int, float)):
		return f'<c r="{at}"><v>{value}</v></c>'
	return f'<c r="{at}" t="inlineStr"><is><t>{escape(value)}</t></is></c>'


def workbook(**sheets):
	"""An XLSX file (bytes): {sheet name: [rows]}."""
	main, rel = "http://schemas.openxmlformats.org/spreadsheetml/2006/main", "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
	data = io.BytesIO()
	with zipfile.ZipFile(data, "w") as z:
		z.writestr("xl/workbook.xml", f'<workbook xmlns="{main}" xmlns:r="{rel}"><sheets>' + "".join(
			f'<sheet name="{n}" sheetId="{i}" r:id="r{i}"/>' for i, n in enumerate(sheets, 1)) + "</sheets></workbook>")
		z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(
			f'<Relationship Id="r{i}" Target="worksheets/sheet{i}.xml"/>' for i in range(1, len(sheets) + 1)) + "</Relationships>")
		for i, rows in enumerate(sheets.values(), 1):
			z.writestr(f"xl/worksheets/sheet{i}.xml", f'<worksheet xmlns="{main}"><sheetData>' + "".join(
				f'<row r="{n}">' + "".join(cell(c, n, v) for c, v in enumerate(row) if v != "") + "</row>" for n, row in enumerate(rows, 1))
				+ "</sheetData></worksheet>")
	return data.getvalue()


def row(state, channel, call="XHAAA-TDT", virtual="5.1", medium="Televisión"):
	return [1, state, medium, "Concesión Comercial", "A Person", call, channel, virtual]


def catalogue(*extra, without=()):
	"""{sheet: rows} of a whole catalogue: a station on channel 20 in every state, and the rows of extra on the sheet of their state (a row
	of no state on that of Sonora)."""
	sheets = {SPANISH.get(c, n): [["Catálogo Nacional 2026-2027"], [], HEAD, row(SPANISH.get(c, n), 20)] for c, n in MX.areas.items() if c not in without}
	for x in extra:
		sheets[x[1] if x[1] in sheets else "Sonora"].append(x)
	return sheets


def parsed(*extra, **kw):
	stats = Stats()
	return ine.parse(workbook(**catalogue(*extra, **kw)), stats), stats


def channels(lines, state):
	return [n for n in MX.channels() if any(x.name == MX.name_of(state) and x.values["frequency_hz"] == atsc.centre(n) for x in lines)]


def test_every_state_has_every_physical_channel_once():
	lines, stats = parsed(row("Jalisco", 35, virtual="28.2"), row("Jalisco", 35, "XHBBB-TDT", "28.3"), row("Jalisco", "7", "XHCCC-TDT", "S/D"),
		row("Jalisco", 98.5, "XHAAA-FM", "", "Radio"))
	assert channels(lines, "JAL") == [7, 20, 35] and len({x.network for x in lines}) == 32 and not stats and not stats.rest
	assert len(lines) == len(network_feed.unique(lines)) == 34 and not MX.problems(lines)
	assert {"Mexico: Mexico City, receivable channels", "Mexico: State of Mexico, receivable channels", "Mexico: Nuevo Leon, receivable channels"} <= {x.name for x in lines}


CATALOGUE = ["N°", "Obligadas a transmitir la pauta de la entidad", "Estado / Domiciliada", "Población / Localidad / Ubicación", "Medio", "Régimen",
	"Nombre del concesionario / \npermisionario", "Siglas", "Banda", "Frecuencia / Canal", "Frecuencia / Canal Virtual", "Nombre de la estación",
	"Tipo de emisora", "Tipo de señal", "Siglas señal origen", "Canal / frecuencia señal origen"]


def station(state, call, channel, virtual, kind="Principal", medium="Televisión", origin=""):
	return ["1", "Sí", state, "A Town", medium, "Concesión Pública", "A Person", call, "TDT", channel, virtual, "A Name", kind, "Original",
		"XHZZZ-TDT" if origin else "", origin]


def by_state(*extra):
	"""The sheets of a catalogue: every state has its own station on channel 20 and sees the one of Jalisco; extra: more rows of Jalisco."""
	top = [["Catálogo de las estaciones de radio y canales de televisión"], ["Emisoras que se ven y escuchan en la entidad"], [], CATALOGUE]
	jalisco = [station("Jalisco", "XHAAA-TDT", "35", "5.1"), station("Jalisco", "XHAAA-TDT", "35.2", "5.2", "Multiprogramación", origin="9.2"),
		station("Jalisco", "XHAAA-FM", "98.5 MHz", "98.5 HD-1", medium="Radio"), *extra]
	names = {c: SPANISH.get(c, n) for c, n in MX.areas.items()}
	sheets = {n: [*top, station(n, f"XH{c}-TDT", "20", "S/D"), *jalisco] for c, n in names.items()}
	# a metropolitan area: two tables on one sheet, of stations that are on the sheets of the states too
	sheets["ZMVM"] = [*top, station("Ciudad de México", "XHCMX-TDT", "20", "S/D"), [], ["Emisoras domiciliadas en el Estado de México"], CATALOGUE, station("México", "XHMEX-TDT", "20", "S/D")]
	return sheets


def test_a_station_counts_in_every_state_that_receives_it():
	"""By the sheet it is on, not by the state it is in; every channel once, and the second programme (35.2) is on the channel of the first."""
	stats = Stats()
	lines = ine.parse(workbook(**by_state()), stats)
	assert all(channels(lines, s) == [20, 35] for s in MX.areas) and len(lines) == 64 and not stats and not stats.rest


def test_a_sheet_of_no_state_makes_no_list_and_may_have_no_station_of_its_own():
	sheets = by_state()
	assert "ZMVM" in sheets and len({x.network for x in ine.parse(workbook(**sheets), Stats())}) == 32
	sheets["ZMVM"].append(station("México", "XHNEW-TDT", "9", "9.1"))
	with pytest.raises(ValueError, match="sheet 'ZMVM' is not of a state and has stations that are on no sheet of a state: XHNEW-TDT"):
		ine.parse(workbook(**sheets), Stats())


def test_a_station_of_a_neighbour_that_is_not_for_the_lists_has_its_status_in_every_state():
	stats = Stats()
	lines = ine.parse(workbook(**by_state(station("Oaxaca", "XHOLD-TDT", "43", "4.1"))), stats)
	assert len(lines) == 64 and len(stats.rest) == 32 and {(x.status, x.values["frequency_hz"]) for x in stats.rest} == {("implausible", atsc.centre(43))}


def test_a_second_programme_without_its_first_one_is_not_read():
	"""28.2 can be the virtual channel in the wrong column."""
	more = [station("Jalisco", f"XHC{n}-TDT", str(n), "6.1") for n in range(10, 30)]
	stats = Stats()
	lines = ine.parse(workbook(**by_state(station("Jalisco", "XHBBB-TDT", "31.2", "31.2"), *more)), stats)
	assert channels(lines, "JAL") == [*range(10, 30), 35] and list(stats.values()) == [1]  # one station, on every sheet
	with pytest.raises(ValueError, match="2 of 35 television stations"):
		ine.parse(workbook(**by_state(station("Jalisco", "XHBBB-TDT", "31.2", "31.2"), station("Jalisco", "XHCCC-TDT", "30.2", "30.2"))), Stats())


@pytest.mark.parametrize("name, state", [("Distrito Federal", "CMX"), ("Estado de México", "MEX"), ("Coahuila de Zaragoza", "COA"),
	("Michoacán de Ocampo", "MIC"), ("Veracruz de Ignacio de la Llave", "VER"), ("SAN LUIS POTOSI ", "SLP")])
def test_the_other_names_of_a_state(name, state):
	sheets = catalogue(without=(state,))
	sheets[name] = [HEAD, row(name, 9)]
	assert channels(ine.parse(workbook(**sheets), Stats()), state) == [9]


def test_what_a_receiver_can_not_find_is_kept_apart():
	lines, stats = parsed(row("Sonora", 5, "XHDDD-TV"), row("Sonora", 6, "XHEEE-TDT", "ATSC 3.0"), row("Sonora", 45, "XHFFF-TDT"), row("Sonora", 20, "XHGGG-TV"))
	assert channels(lines, "SON") == [20]
	assert sorted((x.status, x.values["frequency_hz"]) for x in stats.rest) == [("analogue", atsc.centre(5)), ("implausible", atsc.centre(45)),
		("unsupported", atsc.centre(6))]


def test_the_columns_are_found_by_name_and_radio_on_a_sheet_of_its_own_does_not_count():
	head = ["Siglas", "Canal virtual", "Canal físico", "Canal", "Entidad federativa"]
	sheets = {SPANISH.get(c, n): [head, ["XHAAA-TDT", "11.1", 30, 11, SPANISH.get(c, n)]] for c, n in MX.areas.items()}
	lines = ine.parse(workbook(Radio=[["Entidad", "Siglas", "Frecuencia"], ["Sonora", "XHAAA-FM", 98.5]], **sheets), Stats())
	assert channels(lines, "SON") == [30] and len(lines) == 32


def without_column(name):
	at = HEAD.index(name)
	return workbook(**{n: [[v for i, v in enumerate(r) if i != at] if len(r) > 2 else r for r in rows] for n, rows in catalogue().items()})


@pytest.mark.parametrize("data, message", [
	(b"<html>403</html>", "not a workbook"), (workbook(Notes=[["nothing"]]), "not the whole catalogue"),
	(without_column("Frecuencia / Canal Virtual"), "not the columns"), (without_column("Siglas"), "not the whole catalogue"),
	(workbook(**{**catalogue(), "Sonora": [HEAD + ["Siglas"], row("Sonora", 20)]}), "'siglas' is there twice"),
	(workbook(**catalogue(row("Texas", 9))), "'Texas' is not a state"), (workbook(**catalogue(without=("SON", "SIN", "ZAC"))), "3 of 32 states"),
	(workbook(**catalogue(row("Sonora", "28.2"))), "1 of 33 television stations"), (workbook(**catalogue(row("", 9))), "1 of 33"),
	(workbook(**catalogue(row("Sonora", 9, "Canal 9"))), "1 of 33"), (workbook(**catalogue(row("Sonora", 9, medium="Radio"))), "1 of 33")],
	ids=["a page", "no stations", "no virtual channel", "no call sign", "a column twice", "another state", "states missing", "a virtual channel as the physical one",
		"no state", "no call sign in a row", "a contradiction"])
def test_another_file_is_refused(data, message):
	with pytest.raises(ValueError, match=message):
		ine.parse(data, Stats())


def test_a_row_that_can_not_be_read_is_counted():
	lines, stats = parsed(*(row("Sonora", n) for n in range(2, 32)), row("Sonora", "S/D"))
	assert len(channels(lines, "SON")) == 30 and sum(stats.values()) == 1


def test_a_channel_above_the_plan_does_not_cost_the_whole_feed(tmp_path):
	"""The feed as it is delivered, with the lines that are not for the lists, is taken by the run that makes the lists."""
	lines, stats = parsed(row("Oaxaca", 43, "XHFFF-TDT"))
	(tmp_path / "atsc").mkdir()
	network_feed.write(str(tmp_path / "atsc" / "mx-ine.json"), lines + stats.rest, "mx-ine", "atsc", "2026-12-23")
	said = []
	found = feeds.read_maintainers(str(tmp_path), out=said.append)
	assert said == [] and len(found["atsc/mx-ine.json"][1]) == 33 and len(feeds.normal(found["atsc/mx-ine.json"][1])) == 32


def test_a_line_for_the_lists_is_in_the_plan_and_every_line_on_a_channel():
	above, beside = MX.line("OAX", 43), MX.line("OAX", 20)
	assert len(MX.problems([above])) == 1
	above.status = "implausible"
	assert MX.problems([above]) == []
	beside.values["frequency_hz"] += 1000000
	beside.status = "implausible"
	assert len(MX.problems([beside])) == 1


def test_no_licence_holder_is_in_the_feed(tmp_path):
	lines, stats = parsed(row("Sonora", 5, "XHDDD-TV"))
	path = tmp_path / "mx-ine.json"
	network_feed.write(str(path), lines + stats.rest, "mx-ine", "atsc", "2026-12-23")
	assert "A Person" not in path.read_text() and len(network_feed.read(str(path))[1]) == 32


def test_the_names_give_keys_of_their_own():
	assert len(MX.keys()) == 32 and MX.keys()["MX-nuevoleonreceivablechannels"] == "NLE" and stationlists.of("MX") is MX
	assert not set(MX.keys()) & (set(usstates.keys()) | set(stationlists.CANADA.keys())) and set(ine.STATES.values()) == set(MX.areas)


def test_the_feed_is_of_the_maintainers_and_has_a_lower_limit():
	assert ine.FEED.maintainers and ine.FEED.feed == "atsc/mx-ine.json" and guard.read_baseline(guard.BASELINE)["atsc/mx-ine.json"] == {"transponders": 816, "networks": 32}
