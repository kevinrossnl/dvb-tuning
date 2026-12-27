"""The lists that come with an image are not always UTF-8: the cables.xml of OpenATV declares iso-8859-1. A list on the
box is read in the encoding it declares; a download stays UTF-8 only."""
import json
import os

import pytest

from test_atsc_list import atsc
from test_lists_selection import Results, box, cables, ctx, satellites, terrestrial, update
from test_network_files import up

NAME = "Kabel Köln é"
FILES = {"cables": cables, "terrestrial": terrestrial, "atsc": lambda: atsc().decode("utf-8"), "satellites": satellites}
FIRST = {"cables": "DEU provider 1", "terrestrial": "DEU region 1", "atsc": "Canada: all possible channels", "satellites": "13.0E Test"}


def as_image(kind, codec="iso-8859-1", name=NAME, extra=""):
	"""The list with a name that is not ASCII, written and declared in another encoding."""
	text = FILES[kind]()
	assert FIRST[kind] in text or kind == "satellites"
	first = FIRST[kind] if FIRST[kind] in text else text.split('<sat name="', 1)[1].split('"', 1)[0]
	text = text.replace('"%s"' % first, '"%s"' % name, 1)
	head, sep, rest = text.partition("?>")
	assert "encoding=" in head and sep
	return ("<?xml version='1.0' encoding='%s'?>%s%s" % (codec, extra, rest)).encode(codec)


@pytest.mark.parametrize("codec", ["iso-8859-1", "ISO-8859-15", "windows-1252", "UTF-8", "utf8"])
@pytest.mark.parametrize("kind", ["cables", "terrestrial", "atsc"])
def test_a_list_on_the_box_is_read_in_the_encoding_it_declares(kind, codec):
	names, transponders = up.network_summary(as_image(kind, codec), kind)
	assert NAME in names and transponders
	assert NAME in up.network_countries(as_image(kind, codec))


@pytest.mark.parametrize("codec", ["iso-8859-1", "windows-1252"])
def test_the_satellites_of_the_box_too(codec):
	assert up.summary_of(as_image("satellites", codec)) == up.summary_of(satellites().encode("utf-8"))


@pytest.mark.parametrize("kind", ["cables", "terrestrial", "atsc", "satellites"])
def test_a_download_stays_utf8_only(kind):
	with pytest.raises(up.UploadError, match="UTF-8"):
		up.validate_satellites(as_image(kind)) if kind == "satellites" else up.validate_network(as_image(kind), kind)


@pytest.mark.parametrize("data", [
	as_image("cables", extra='<!DOCTYPE cables [<!ENTITY a "b">]>'),
	as_image("cables").replace(b"iso-8859-1", b"no-such-encoding", 1), as_image("cables").replace(b"iso-8859-1", b"hex", 1),
	as_image("cables").replace(b"iso-8859-1", b"utf-16", 1), as_image("cables").replace(b"iso-8859-1", b"utf-8", 1),
	as_image("cables").replace(b"iso-8859-1", b"", 1)],
	ids=["doctype", "unknown", "no-text-encoding", "utf16-declared", "not-what-it-declares", "empty"])
def test_what_can_not_be_read_is_still_no_list(data):
	assert up.network_summary(data, "cables") is None and up.network_countries(data) == {}


def test_a_doctype_hidden_by_the_encoding_is_seen():
	data = as_image("cables", "utf-7", extra="<!DOCTYPE cables []>").replace(b"<!DOCTYPE", b"+ADwAIQ-DOCTYPE")
	assert b"<!DOCTYPE" not in data and up.network_summary(data, "cables") is None


def test_the_proposal_is_the_country_of_the_provider_not_of_the_time_zone(tmp_path):
	"""--suggest-lists on a box that has not updated yet: no table of names, the cables.xml of the image."""
	index = json.loads((Results(tmp_path).folder / "index.json").read_text())
	for name in (NAME, "DEU provider 2"):
		p = up.suggest_networks("cables", index, [name], as_image("cables"), "Europe/Amsterdam", ())
		assert (p["codes"], p["why"], p["unknown"]) == (["de"], "tuner", []), name


@pytest.mark.parametrize("which", ["own", "previous"])
@pytest.mark.parametrize("kind", ["cables", "satellites"])
def test_the_users_own_list_in_another_encoding_goes_back(tmp_path, kind, which):
	"""It was put back, but then refused as a download: the state said nothing of it."""
	folder, work, state = box(tmp_path)
	target, mine = os.path.join(folder, up.file_name(kind)), as_image(kind)
	with open(target, "wb") as f:
		f.write(mine)
	update(kind, Results(tmp_path), tmp_path, ctx({"POSITIONS": "13.0E,19.2E"}, tuners=None))
	assert open(target, "rb").read() != mine
	kw = {"target": target, "workdir": work, "state_path": state}
	text = up.restore_satellites(which, **kw) if kind == "satellites" else up.restore_network(kind, which, **kw)
	assert "restored" in text and open(target, "rb").read() == mine
	assert json.load(open(state))[kind]["ok"] is True


@pytest.mark.parametrize("codec", ["utf-16-be", "utf-16-le", "utf-32-be"])
@pytest.mark.parametrize("declared", ["UTF-8", "UTF-16", ""])
@pytest.mark.parametrize("kind", ["cables", "satellites"])
def test_a_download_with_nul_bytes_is_refused(kind, declared, codec):
	"""UTF-16 without a byte order mark is valid UTF-8 with a NUL before every letter, and the parser took it."""
	text = FILES[kind]().replace(' encoding="UTF-8"', ' encoding="%s"' % declared if declared else "", 1)
	data = text.encode(codec)
	with pytest.raises(up.UploadError, match="UTF-8"):
		up.validate_satellites(data, min_satellites=1) if kind == "satellites" else up.validate_network(data, kind)
	assert (up.summary_of(data) if kind == "satellites" else up.network_summary(data, kind)) is None


def padded(kind, size):
	data = FILES[kind]().encode("utf-8")
	return data + b"<!--" + b"x" * (size - len(data) - 7) + b"-->"


@pytest.mark.parametrize("kind", ["cables", "terrestrial", "atsc", "satellites"])
def test_a_list_on_the_box_has_the_limit_of_putting_one_back(kind):
	"""4 MB, as restore_network: a larger one is not parsed (memory of the box) and counts as not readable."""
	summary = up.summary_of if kind == "satellites" else lambda data: up.network_summary(data, kind)
	assert len(padded(kind, up.MERGED_MAX_BYTES)) == up.MERGED_MAX_BYTES == 4 * 1024 * 1024
	assert summary(padded(kind, up.MERGED_MAX_BYTES))
	assert summary(padded(kind, up.MERGED_MAX_BYTES + 1)) is None
	assert up.network_countries(padded(kind, up.MERGED_MAX_BYTES + 1)) == {}
