"""The French overseas territories: the decisions of the regulator in the daily files of the Official Journal (dvbgen/official/parsers/_jorf.py),
what they change in the plan (terrestrial_fr_jorf.py) and the reading of only the new files (dvbgen/official/journal.py). The decisions here are
made up, in the layout of the real ones."""
import io
import json
import tarfile
from collections import Counter
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from dvbgen.official import feeds as run
from dvbgen.official import journal, registry
from dvbgen.official.common import Stats
from dvbgen.official.parsers import _jorf
from dvbgen.official.parsers import terrestrial_fr_jorf as fr

from test_bg_vivacom import ROOT
from test_bg_vivacom import run as generate

SAMPLES = {"fr-jorf": "jorf-sample.json"}
DAY = "2026-12-24"
NETWORK = ("modifiant la décision n° 2020-813 du 25 novembre 2020 autorisant la société Réseau outre-mer 1 (ROM 1) à utiliser une ressource "
	"radioélectrique pour le multiplexage des programmes diffusés par voie hertzienne terrestre en mode numérique du réseau OM 1 dans les départements d'outre-mer")
ROMU = ("autorisant la société Réseau outre-mer 1 (ROM 1) à utiliser une ressource radioélectrique pour le multiplexage des services diffusés par voie "
	"hertzienne terrestre sur le réseau outre-mer UHD (ROMU)")
RELAY = ("autorisant la commune de Voh (Nouvelle-Calédonie) à utiliser une ressource radioélectrique pour la diffusion des programmes d'éditeurs de services "
	"de télévision par voie hertzienne terrestre en mode numérique sur la zone de Test")
CHANGE = "Les caractéristiques remplacent, pour le site concerné de Mayotte, celles de la décision n° 2020-813.<br/>"


def row(place, site, channel, day="[f]", following="[f]"):
	cells = (place, site, "146", "28 W (1)", channel, day, "[f]", "[f]", following)
	return "<tr>" + "".join(f"<td>\n<br/>{c}</td>" for c in cells) + "</tr>"


def table(*rows):
	return "<div><table><tr><th/><th>PARTIE A</th><th>PARTIE B</th></tr>" + "".join(rows) + "</table></div>"


def article(title, number, content, n=1, cid="1", published="2026-12-01"):
	name = f"JORFARTI{int(cid) * 100 + n:012d}"
	xml = (f'<?xml version="1.0" encoding="UTF-8"?>\n<ARTICLE><META><META_COMMUN><ID>{name}</ID></META_COMMUN></META><CONTEXTE>'
		f'<TEXTE cid="JORFTEXT{int(cid):012d}" date_publi="{published}" num="{number}"><TITRE_TXT c_titre_court="x">Décision n° {number} du 1er décembre 2026 {title}'
		f"</TITRE_TXT></TEXTE></CONTEXTE><BLOC_TEXTUEL><CONTENU><p>{content}</p></CONTENU></BLOC_TEXTUEL></ARTICLE>")
	return f"20261201-000000/jorf/global/article/JORF/ARTI/{name}.xml", xml


def daily(*articles):
	out = io.BytesIO()
	with tarfile.open(fileobj=out, mode="w:gz") as tar:
		for name, xml in articles:
			info = tarfile.TarInfo(name)
			info.size = len(xml.encode())
			tar.addfile(info, io.BytesIO(xml.encode()))
	return out.getvalue()


def read(*articles):
	return json.loads(_jorf.decisions(daily(*articles)))


def lines(kept=(), day=DAY):
	stats = Stats()
	return fr.parse(json.dumps({"read_to": "20261224-010723", "kept": list(kept)}), stats, day=day), stats


def channels(kept=(), day=DAY, where="YT-"):
	out = {}
	for line in lines(kept, day)[0]:
		if line.network.startswith(where):
			out.setdefault(line.name, []).append((line.frequency // 1000 - 306) // 8)
	return {k: sorted(v) for k, v in out.items()}


# ---------------------------------------------------------------- the plan

def test_the_plan_has_every_territory_with_its_networks():
	got, stats = lines()
	assert Counter(line.network[:2] for line in got) == {"GP": 14, "MQ": 25, "GF": 21, "RE": 37, "YT": 13, "PM": 4, "BL": 3, "MF": 2, "WF": 9, "PF": 63, "NC": 72}
	assert Counter(line.values.get("system") for line in got) == {None: 245, 1: 14, 0: 4}  # OM1, ROMU, Martinique local
	assert all(line.values["bandwidth"] == 0 for line in got)
	assert sorted((line.name, line.status) for line in stats.rest) == [("Basse-Terre, La Citerne", "inactive"), ("Deshaies, Piton Sainte-Rose", "inactive"),
		("La Trinité, Morne Pavillon", "planned"), ("Morne à Louis, Pointe-Noire", "inactive"), ("Pointe-à-Pitre, Tour Faidherbe", "inactive")]


@pytest.mark.parametrize("where, name, wanted", [("MQ-", "Fort-de-France, Morne Bigot", [26, 37, 41]), ("NC-", "Bourail, Nessadiou", [46]),
	("NC-", "Nouméa, Mont Coffyn", [41, 45]), ("NC-", "La Tontouta, Païta", [44]), ("NC-", "Kouaoua, Goa N'Doro", [41]), ("NC-", "Voh, Témala", [44]),
	("PF-", "Punaauia, Punarruu Fort Belleau", [45, 48]), ("PF-", "Moorea, Maharepa", [47]), ("RE-", "Le Port, Pointe des Galets", [38]),
	("RE-", "Saint-Pierre, Piton Hyacinthe", [34, 44]), ("YT-", "Mamoudzou, Kaouéni", [41]), ("PM-", "Saint-Pierre, Cap à l'Aigle", [29, 37]),
	("GF-", "Cayenne, Montagne du Tigre", [21, 33]), ("GP-", "Basse-Terre, La Citerne", [33, 36]), ("WF-", "Mata Utu, Mont Afala", [34])])
def test_the_newest_decision_counts(where, name, wanted):
	assert channels(where=where)[name] == wanted


def test_a_plan_that_can_not_be_right_is_refused():
	plan = fr.plan()
	for change in ({"format": 2}, {"stations": []}, {"stations": plan["stations"] + plan["stations"][:1]}, {"decisions": {}}):
		with pytest.raises(ValueError):
			fr.check(dict(plan, **change))
	fr.check(plan)


# ---------------------------------------------------------------- the decisions of a daily file

def test_a_changed_channel_from_its_day_on():
	found = read(article(NETWORK, "2026-900", CHANGE + "L'annexe entre en vigueur à compter du 20 janvier 2027."),
		article(NETWORK, "2026-900", "ANNEXE" + table(row("MAMOUDZOU", "KAWENI", "38 H")), n=2))
	assert found == [{"cid": "JORFTEXT000000000001", "number": "2026-900", "published": "2026-12-01", "kind": "network", "changes": "2020-813", "network": "OM1",
		"rows": [{"territory": "YT", "place": "MAMOUDZOU", "site": "KAWENI", "channel": 38, "from": "2027-01-20"}], "scope": "sites", "new": False}]
	assert channels(found)["Mamoudzou, Kaouéni"] == [41] and channels(found, "2027-01-20")["Mamoudzou, Kaouéni"] == [38]
	assert ("Mamoudzou, Kaouéni", "planned") in [(line.name, line.status) for line in lines(found)[1].rest]


def test_part_b_of_the_table_is_the_next_channel():
	found = read(article(NETWORK, "2026-900", CHANGE + table(row("MAMOUDZOU", "KAWENI", "41 H", "15/02/2027", "38 H [e]"))))
	assert channels(found)["Mamoudzou, Kaouéni"] == [41] and channels(found, "2027-02-15")["Mamoudzou, Kaouéni"] == [38]


def test_a_new_site_only_when_the_decision_adds_it():
	content = "Les caractéristiques {} dans le tableau de la zone Mayotte.<br/>" + table(row("ACOUA", "MLIMA", "35 H"))
	added = read(article(NETWORK, "2026-900", content.format("sont insérées")))
	assert channels(added)["Acoua, Mlima"] == [35]
	with pytest.raises(ValueError, match="2026-900 changes a site that is not known"):
		lines(read(article(NETWORK, "2026-900", content.format("pour les sites concernés remplacent"))))


def test_a_new_table_of_a_whole_network():
	"""It replaces the network in its territories; the other network and the relays stay. One without a territory of before is not understood."""
	known = [t for t in ("GP", "MQ", "GF", "RE", "YT", "PM", "WF", "PF", "NC")]
	names = {"GP": "Guadeloupe", "MQ": "Martinique", "GF": "Guyane", "RE": "La Réunion", "YT": "Mayotte", "PM": "Saint-Pierre-et-Miquelon", "WF": "Wallis-et-Futuna",
		"PF": "Polynésie française", "NC": "Nouvelle-Calédonie"}
	def decision(codes):
		return read(article(ROMU, "2026-901", "Les fréquences mentionnées à l'annexe 1.<br/>EN 302 755 (DVB-T2)<br/>"
			+ "".join(f"<br/>{names[c]}<br/>" + table(row("DZAOUDZI", "LA VIGIE", "36 H")) for c in codes)))
	new = decision(known)
	assert {r["territory"] for r in new[0]["rows"]} == set(known) and new[0]["system"] == 1 and new[0]["network"] == "ROMU"
	assert channels(new)["Dzaoudzi, La Vigie"] == [36, 44]
	assert channels(new, where="RE-")["Saint-Pierre, Piton Hyacinthe"] == [34]
	with pytest.raises(ValueError, match="no table for NC"):
		lines(decision(known[:-1]))


def test_a_relay_of_a_municipality_its_change_and_its_end():
	annex = "dix ans à compter du 1er décembre 2026.<br/>Site de diffusion : Test.<br/>Fréquences : ROM 1, canal {}.<br/>"
	new = read(article(RELAY, "2026-902", annex.format("33")))
	assert channels(new, where="NC-")["Voh, Test"] == [33] and new[0]["until"] == "2036-12-01"
	assert "Voh, Test" not in channels(new, "2036-12-02", where="NC-")
	two = read(article(RELAY, "2026-902", annex.format("33 jusqu'au 31 décembre 2026, puis le canal 44 après cette date")))
	assert channels(two, where="NC-")["Voh, Test"] == [33] and channels(two, "2026-12-31", where="NC-")["Voh, Test"] == [44]
	changed = read(article("modifiant la décision n° 2026-902 du 1er décembre 2026 " + RELAY, "2026-950", "Site de diffusion : Test.<br/>Fréquences : ROM 1, canal 34.", cid="2"))
	assert channels(new + changed, where="NC-")["Voh, Test"] == [34]
	assert "Voh, Test" not in channels(new + changed, "2036-12-02", where="NC-")
	ended = read(article("portant abrogation de la décision n° 2026-902 du 1er décembre 2026 " + RELAY, "2026-960", "Elle est abrogée.", cid="3"))
	assert "Voh, Test" not in channels(new + ended, where="NC-") and len(lines(new + ended)[0]) == len(lines()[0])


def test_a_broadcaster_with_a_frequency_of_its_own():
	title = "autorisant la société Test à utiliser une ressource radioélectrique pour la diffusion par voie hertzienne terrestre du service Test à Mayotte"
	own = read(article(title, "2026-903", "dix ans, à compter du 1er janvier 2026<br/>EN 300 744 (DVB-T)<br/>" + table(row("DZAOUDZI", "LA VIGIE", "39 H"))))
	assert own[0]["kind"] == "service" and channels(own)["Dzaoudzi, La Vigie"] == [24, 39, 44]
	shared = read(article(title, "2026-903", table(row("DZAOUDZI", "LA VIGIE", "44 H"))))  # the table of the multiplex it is in
	assert channels(shared) == channels()
	with pytest.raises(ValueError, match="a part of its channels"):
		lines(read(article(title, "2026-903", table(row("DZAOUDZI", "LA VIGIE", "44 H"), row("KOUNGOU", "LA CARRIERE", "39 H")))))


@pytest.mark.parametrize("title, content, why", [
	(NETWORK, "ANNEXE<br/>Vous pouvez consulter l'intégralité du texte avec ses images à partir de l'extrait du Journal officiel", "no table that can be read"),
	(NETWORK, "remplacent, pour les sites concernés" + table(row("MAMOUDZOU", "KAWENI", "38 H")), "a table without a territory"),
	(RELAY, "Fréquences : à déterminer", "no site or channel"),
	("portant abrogation de la décision n° 2024-41 du 17 janvier 2024 " + ROMU, "Elle est abrogée.", "whole multiplex"),
	(NETWORK, CHANGE + table(row("MAMOUDZOU", "KAWENI", "52 H")), "none from 21 to 48")], ids=["image", "territory", "relay", "end", "channel"])
def test_a_decision_that_is_not_understood_stops_the_feed(title, content, why):
	"""An error, so the previous feed stays; the text names the decision."""
	with pytest.raises(ValueError, match=f"2026-900.*{why}"):
		lines(read(article(title, "2026-900", content)))


@pytest.mark.parametrize("title", [
	"relative à un appel aux candidatures pour un service de télévision par voie hertzienne terrestre à Mayotte",
	"relative à la numérotation des services de télévision par voie hertzienne terrestre en Nouvelle-Calédonie",
	"portant reconduction de l'autorisation d'un service de télévision par voie hertzienne terrestre dans la collectivité de Saint-Martin",
	"autorisant un service de radio par voie hertzienne terrestre en modulation de fréquence à La Réunion",
	"autorisant la commune d'Hannogne-Saint-Martin (Ardennes) à utiliser une ressource radioélectrique pour la diffusion des programmes d'éditeurs par voie hertzienne terrestre",
	"autorisant la société Test à diffuser par voie hertzienne terrestre dans la zone de Lille"],
	ids=["call", "numbering", "renewal", "radio", "mainland commune", "mainland"])
def test_other_decisions_are_none(title):
	assert read(article(title, "2026-900", table(row("LILLE", "BOUVIGNY", "38 H")))) == []


def test_an_old_decision_published_again_changes_nothing():
	again = read(article(NETWORK, "2024-906", CHANGE + table(row("MAMOUDZOU", "KAWENI", "38 H"))),
		article(NETWORK, "2019-1", CHANGE + table(row("MAMOUDZOU", "KAWENI", "39 H")), cid="2", published="2019-01-01"))
	assert len(again) == 2 and channels(again) == channels()


def test_a_daily_file_that_unpacks_to_too_much_is_refused(monkeypatch):
	monkeypatch.setattr(_jorf, "UNPACKED", 100)
	with pytest.raises(ValueError, match="unpacked"):
		read(article(NETWORK, "2026-900", CHANGE))


# ---------------------------------------------------------------- only the new files (journal.py)

STAMPS = ["20261108-210452", "20261109-212854", "20261110-002231"]
NOW = datetime(2026, 12, 29, 4, 23, tzinfo=timezone.utc)


class Journal:
	"""The page with its files, and what was asked."""
	def __init__(self, files, first="Freemium_jorf_global_20261108-140000.tar.gz", broken=()):
		self.files, self.first, self.broken, self.asked = files, first, broken, []

	def get(self, url, limit, robots=True):
		name = url.rsplit("/", 1)[-1]
		self.asked.append(name)
		if not name:
			return "".join(f'<a href="{n}">{n}</a>\n' for n in [self.first, *(f"JORF_{s}.tar.gz" for s in self.files)]).encode()
		if any(b in name for b in self.broken):
			raise OSError("no answer")
		return self.files[name[5:-7]]


@pytest.fixture
def only_jorf(monkeypatch):
	monkeypatch.setattr(registry, "WORKFLOW", (fr.FEED,))


def fetch(tmp_path, name, fetcher, now=NOW, before=None):
	notes = []
	index = run.fetch(str(tmp_path / name), fetcher=fetcher, now=now, requests=str(tmp_path / before / run.REQUESTS if before else tmp_path / "none.json"),
		previous=str(tmp_path / "no.zip"), out_print=notes.append)
	return index["sources"]["fr-jorf"], json.loads((tmp_path / name / run.REQUESTS).read_text(encoding="utf-8"))["sources"]["fr-jorf"], notes


def files():
	return dict(zip(STAMPS, (daily(), daily(article(NETWORK, "2026-900", CHANGE + table(row("MAMOUDZOU", "KAWENI", "38 H")))), daily())))


def test_every_file_is_read_once_and_what_was_found_stays(tmp_path, only_jorf):
	first = Journal(files())
	entry, record, _ = fetch(tmp_path, "one", first)
	assert first.asked == ["", *(f"JORF_{s}.tar.gz" for s in STAMPS)] and "error" not in entry
	assert record["read_to"] == STAMPS[-1] and [d["number"] for d in record["kept"]] == ["2026-900"]
	second = Journal({**files(), "20261228-210000": daily()})
	assert fetch(tmp_path, "same-week", second, before="one")[0]["skipped"] and second.asked == []
	_, record, _ = fetch(tmp_path, "two", second, now=NOW + timedelta(days=7), before="one")
	assert second.asked == ["", "JORF_20261228-210000.tar.gz"] and [d["number"] for d in record["kept"]] == ["2026-900"]
	kept = json.loads((tmp_path / "two" / fr.FEED.raw).read_text(encoding="utf-8"))["kept"]
	assert channels(kept)["Mamoudzou, Kaouéni"] == [38]


def test_a_file_that_fails_is_read_again_the_next_time(tmp_path, only_jorf):
	entry, record, _ = fetch(tmp_path, "one", Journal(files(), broken=[STAMPS[2]]))
	assert "no answer" in entry["error"] and record["read_to"] == STAMPS[1] and len(record["kept"]) == 1
	again = Journal(files())
	_, record, _ = fetch(tmp_path, "two", again, now=NOW + timedelta(days=7), before="one")
	assert again.asked == ["", f"JORF_{STAMPS[2]}.tar.gz"] and record["read_to"] == STAMPS[2] and len(record["kept"]) == 1


def test_a_long_backlog_goes_on_the_next_time():
	notes, entry = [], {}
	journal.fetch(replace(fr.FEED, max_files=2), Journal(files()), entry, notes.append)
	assert entry["read_to"] == STAMPS[1] and notes[-1] == "fr-jorf: 1 files wait for the next run"


def test_files_that_are_gone_are_reported():
	notes = []
	page = Journal({"20270301-210000": daily()}, first="Freemium_jorf_global_20270228-140000.tar.gz")
	journal.fetch(fr.FEED, page, {"read_to": "20270220-210000", "kept": []}, notes.append)
	assert notes[0].startswith("::warning::") and "20270220-210000" in notes[0]
	notes.clear()
	journal.fetch(fr.FEED, Journal(files()), {}, notes.append)  # the archive the plan was made from is on the page
	assert not [n for n in notes if "warning" in n]


def test_a_page_without_files_is_an_error():
	with pytest.raises(ValueError, match="no files on the page"):
		journal.fetch(fr.FEED, Journal({}), {}, print)


# ---------------------------------------------------------------- the lists

def test_every_territory_has_its_own_list(tmp_path, monkeypatch):
	root = tmp_path / "root"
	(root / "inputs" / "feeds" / "terrestrial").mkdir(parents=True)
	(root / "curated").symlink_to(ROOT / "curated")
	run.feed.write(str(root / "inputs" / "feeds" / fr.FEED.feed), lines()[0], "fr-jorf", "terrestrial", DAY)
	monkeypatch.setattr("test_bg_vivacom.ROOT", root)
	got, _ = generate(tmp_path, monkeypatch, modules=[fr])
	for name, count in {"Guadeloupe": 10, "Martinique": 11, "French Guiana": 11, "Réunion": 15, "Mayotte": 5, "Saint Pierre and Miquelon": 4, "Saint Barthélemy": 1,
			"Saint Martin": 2, "Wallis and Futuna": 7, "French Polynesia": 19, "New Caledonia": 26}.items():
		assert len(got[f"{name}: channels in use"]) == count, name
	assert "French Polynesia: Îles Marquises, all sites" in got and got["Nouméa, Mont Coffyn"] == [634, 666]
	assert "Lifou, Crodje" not in got  # a site with one channel is only in the list of its territory
