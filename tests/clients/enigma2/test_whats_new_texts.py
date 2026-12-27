"""The texts of "What's new" and of the consent screen in every language: the forms for one, the English lines of the
changes files, the points of the list that go on from the line above, and one French word for a scan."""
import re

import pytest

from test_i18n import LANGUAGES, mo_dir, po  # finds the modules of the plugin

import changes
import i18n
import layout

from dvbgen import networks


@pytest.fixture
def use(tmp_path):
	def language(lang):
		assert i18n.set_language(lang, mo_dir(tmp_path, lang))
	yield language
	i18n.set_language(None)


def saved(new, removed, changed, satellites=1):
	return {"generated": "2026-12-22", "summary": "x", "satellites": [], "counts": {"satellites": satellites, "new_transponders": new,
		"removed_transponders": removed, "changed_transponders": changed, "new_satellites": 0, "removed_satellites": 0}}


# --- one and more ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("lang, one, more", [
	("fr", "1 ajouté, 1 supprimé, 1 modifié", "2 ajoutés, 3 supprimés, 4 modifiés"),
	("es", "1 añadido, 1 eliminado, 1 cambiado", "2 añadidos, 3 eliminados, 4 cambiados"),
	("it", "1 aggiunto, 1 rimosso, 1 modificato", "2 aggiunti, 3 rimossi, 4 modificati"),
	("pt_BR", "1 adicionado, 1 removido, 1 alterado", "2 adicionados, 3 removidos, 4 alterados"),
	("sv", "1 tillagd, 1 borttagen, 1 ändrad", "2 tillagda, 3 borttagna, 4 ändrade"),
	("ro", "adăugat: 1, eliminat: 1, modificat: 1", "adăugate: 2, eliminate: 3, modificate: 4"),
	("nl", "1 toegevoegd, 1 verwijderd, 1 gewijzigd", "2 toegevoegd, 3 verwijderd, 4 gewijzigd"),
	("pl", "dodano: 1, usunięto: 1, zmieniono: 1", "dodano: 2, usunięto: 3, zmieniono: 4")],
	ids=["fr", "es", "it", "pt_BR", "sv", "ro", "nl", "pl"])
def test_the_counts_have_a_form_for_one(use, lang, one, more):
	use(lang)
	assert changes.own_counts({"added": 1, "removed": 1, "changed": 1}) == one
	assert changes.own_counts({"added": 2, "removed": 3, "changed": 4}) == more


@pytest.mark.parametrize("lang, one, more", [
	(None, "transponders: 0 new, 0 removed, 1 changed on 1 satellite", "transponders: 0 new, 0 removed, 26 changed on 13 satellites"),
	("nl", "transponders: 0 nieuw, 0 verwijderd, 1 gewijzigd op 1 satelliet", "transponders: 0 nieuw, 0 verwijderd, 26 gewijzigd op 13 satellieten"),
	("fr", "transpondeurs : nouveaux 0, supprimés 0, modifiés 1, satellites : 1", "transpondeurs : nouveaux 0, supprimés 0, modifiés 26, satellites : 13")], ids=["en", "nl", "fr"])
def test_the_summary_of_one_satellite(use, lang, one, more):
	if lang:
		use(lang)
	assert changes.summary_text(saved(0, 0, 1)) == one and changes.summary_text(saved(0, 0, 26, 13)) == more


def test_one_transponder_in_a_file():
	entry = {"installed_sha": "x", "changes": {"transponders_added": 1, "transponders_removed": 0}}
	assert changes.network_line("cables", entry) == "cables.xml: 1 transponder added, 0 removed"


ONE_FORM = {"%(count)d added", "%(count)d removed", "%(count)d changed"}


@pytest.mark.parametrize("lang", LANGUAGES)
def test_a_text_with_several_numbers_has_no_word_that_depends_on_one_of_them(lang):
	"""gettext picks the form by one number only. A language whose words for one and more differ ("1 ajouté", "2 ajoutés")
	names the others as "supprimés 1", after the word."""
	texts = {e["msgid"]: [e["msgstr"]] if e["msgid_plural"] is None else list(e["msgstrs"].values()) for e in po(lang) if e["msgid"]}
	inflects = any(len(set(texts[m])) > 1 for m in ONE_FORM)
	for msgid, forms in texts.items():
		if inflects and msgid.startswith(("transponders: %(new)d", "satellites: %(new)d", "%(file)s: %(added)d transponder ")):
			for text in forms:
				assert not re.search(r"\)d\s+\w", text), text


# --- the lines of the changes files --------------------------------------------------------------------------------

@pytest.mark.parametrize("line, french", [
	("Changed: 11307 H frequency 11305 → 11307", "Modifié : 11307 H fréquence 11305 → 11307"),
	("Changed: 11914 H MIS 5 symbol rate 27500 → 29900, FEC 3/4 → 5/6", "Modifié : 11914 H MIS 5 débit de symboles 27500 → 29900, FEC 3/4 → 5/6"),
	("Changed: 474 MHz code rate HP 2/3 → 3/4, guard interval 1/4 → 9 (unknown)", "Modifié : 474 MHz taux de codage HP 2/3 → 3/4, intervalle de garde 1/4 → 9 (inconnu)"),
	("Changed: 177.5 MHz system DVB-T → DVB-T/T2, lines 2 → 1", "Modifié : 177.5 MHz système DVB-T → DVB-T/T2, lignes 2 → 1"),
	("New: 12188 H (DVB-S2, 29900)", "Nouveau : 12188 H (DVB-S2, 29900)"),
	("Removed: 330 MHz 6900 kS/s", "Supprimé : 330 MHz 6900 kS/s"),
	("Removed from cables.xml.", "Supprimé de cables.xml."),
	("Renamed (was Old system 5.0E).", "Renommé (avant : Old system 5.0E)."),
	("Something of a later version", "Something of a later version")],
	ids=["frequency", "two-fields", "code-rate", "joined", "new", "removed", "file", "renamed", "unknown"])
def test_a_line_of_the_changes_files_in_the_language_of_the_box(use, line, french):
	assert changes.line_text(line) == line
	use("fr")
	assert changes.line_text(line) == french


def test_the_lines_on_the_screen_are_translated(use):
	use("nl")
	sat = {"name": "Astra 28.2E", "position": 282, "added": 0, "removed": 0, "changed": 1, "lines": ["Changed: 11307 H frequency 11305 → 11307"]}
	assert changes.details(dict(saved(0, 0, 1), satellites=[sat]))[-1] == "  Gewijzigd: 11307 H frequentie 11305 → 11307"
	entry = {"installed_sha": "x", "changes": {"transponders_added": 1, "networks": [{"name": "Net", "lines": ["New: 330 MHz 6900 kS/s"]}]}}
	assert changes.network_details({"cables": entry})[-1] == "    Nieuw: 330 MHz 6900 kS/s"


def test_every_field_the_generator_names_is_known():
	"""A new field in the changes files needs its name in the plugin; abbreviations stay as they are."""
	from dvbgen import changes as generated, model, network_changes
	from dvbgen.deliveries import NETWORKS
	names = {label for _attr, label, _show in generated.FIELDS} | {"frequency", network_changes.LINES}
	for cls in (model.CableTransponder, model.TerrestrialTransponder, model.AtscTransponder):
		names |= {networks.field_name(f) for f in cls.__dataclass_fields__}
	assert len(NETWORKS) == 3
	plain = {re.sub(r" (HP|LP)$", "", name) for name in names} - {"FEC", "PLS mode", "PLS code", "T2MI PID", "PLP"}
	assert plain == set(changes.LINE_FIELDS)


# --- the points of the consent screen --------------------------------------------------------------------------------

@pytest.mark.parametrize("lang", [None] + LANGUAGES)
def test_every_point_of_the_consent_screen_starts_with_a_small_letter(use, lang):
	if lang:
		use(lang)
	for source in ("scan", "full", "lamedb"):
		points = [line[2:] for line in layout.consent_text({"scan_schedule": "weekly", "source": source}, 6, (3, 30)).split("\n") if line.startswith("• ")]
		assert len(points) == (3 if source == "scan" else 2)
		assert not [p for p in points if p[0].isupper()], points
		assert not [p for p in points[:-1] if p.endswith((".", "。"))], points


# --- one word ---------------------------------------------------------------------------------------------------

def test_french_calls_a_scan_a_scan():
	"""The French texts said "scan" on the screens and "recherche rapide" in the messages. "Recherche" stays for the channel
	search of enigma2 and the search lists for cable."""
	left = [e["msgstr"] for e in po("fr") if "recherche" in (e["msgstr"] or "").lower()]
	rest = [re.sub(r"(?i)recherche de chaînes|listes de recherche", "", text) for text in left]
	assert left and not [text for text in rest if "recherche" in text.lower()]


# --- damaged data --------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("lines", [5, True, {"a": 1}, "New: x"], ids=str)
def test_lines_that_are_no_list_show_nothing(lines):
	state = {"cables": {"installed_sha": "x", "changes": {"transponders_added": 1, "networks": [{"name": "Cable One", "lines": lines}]}},
		"own_changes": {"satellites": [{"name": "19.2E", "added": 1, "lines": lines}]}}
	assert changes.network_details(state, ["cables"])[1:] == ["  Cable One"]
	assert changes.own_details(state)[1:] == ["19.2E: 1 added"]


def test_changes_nested_too_deep_are_no_changes():
	assert changes.parse(b"[" * 200000) is None
