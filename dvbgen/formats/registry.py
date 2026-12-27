"""The format register: every format of the results branch, in one place (docs/maintainers/adding-a-format.md).

Per format: its name (the folder formats/<name>/ on the results branch, <name>/ in the flat output of compare.sh), its
title (in messages and the report), the delivery types it takes, its module (dvbgen/formats/<module>.py with
validate_folder(), archive() and ARCHIVE), the writer (make), the line of the run report, the text of the link in the
report and its entry in formats/README.md. enigma2 is the first entry: the lists themselves, written by the generator
(no writer, no archive).

Read by dvbgen/layout.py (FORMATS, FLAT_FORMATS, OWN_SUMS, FORMATS_README, the archives), dvbgen/published.py
(check_layout), scripts/results/export_format.py (the export and its check), scripts/results/compare.sh (one export per
format, through export_format.py --list) and the results workflow (export_format.py --check-all, the release assets).

The licence filter is not up to a format: export() leaves out the satellite transponders that only restricted sources
have (dvbgen/formats/licence.py) before it calls the writer, and a writer is called without the provenance. A format with
evidence=True gets counts from it instead (dvbgen/formats/evidence.py), as a third argument of its writer.

A writer: make(lists, header) -> ({relative path: text, or bytes for a binary file}, notes). lists: {delivery type: its list} with "satellite"
(model.Satellite) and the network lists (model.Network) the run made and the format takes; a type that is not there was
not made. header is the "File created on" line of satellites.xml (None without it). notes is for the summary (left out
per reason, or None).
"""
import importlib
import os
import re
import shutil
import tarfile
import tempfile
from dataclasses import dataclass, field, replace

from .. import deliveries as kinds
from ..model import SYSTEMS
from ..status import LISTS
from . import evidence, licence, packing

DELIVERIES = ("satellite", "cable", "terrestrial")  # what a format takes when its entry does not say it


@dataclass(frozen=True)
class Format:
	name: str  # formats/<name>/ on the results branch, <name>/ in the flat output of compare.sh
	title: str  # "<title> export: ..." in the report, "no <title> files"
	readme: str  # its entry in formats/README.md
	deliveries: tuple = DELIVERIES
	module: str = None  # dvbgen.formats.<module>: validate_folder(), archive(), ARCHIVE; None: no export (enigma2)
	archive: str = None  # the archive of the folder (module.ARCHIVE)
	make: object = None  # the writer (see above)
	summary: object = None  # summary(files, left_out, notes, out, lists) -> the line of the report
	report: str = None  # the text of the link in the report; {folders}: the folders this run wrote
	folders: dict = field(default_factory=dict)  # delivery -> "<folder>/ from <list>" for {folders} of report
	always: tuple = ()  # folders written also when they stay empty
	# Which lines of the feeds the format is for (dvbgen/status.py); LISTS: the normal ones, what the lists hold.
	# export() works from the lists, so the first format that asks for more also has to give it those lines.
	statuses: tuple = LISTS
	# An experimental format never stops a run: when it can not be made, or its check finds a problem, only its README and
	# the archive with it are published (make_files()), and the report and the log say why.
	experimental: bool = False
	archive_only: bool = False  # published as README.md and the archive, without the loose files (programs on a PC)
	evidence: bool = False  # its writer chooses, and wants to know how well a transponder is known: make(lists, header, evidence)
	use: str = None  # the programs that read it, for the download list of the site and the front page of the results branch ("for ...")

	@property
	def folder(self):
		return f"formats/{self.name}"

	def load(self):
		"""The module of the format."""
		return importlib.import_module(f"{__package__}.{self.module}")


def created_header(path):
	"""The "File created on" line of a satellites.xml (the header of the Neutrino files), or None."""
	with open(path, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
		m = re.search(r"File created on [^\n]*?(?=\s*$)", f.read(4096), re.M)
	return m.group(0) if m else None


# --- the writers and summaries ---------------------------------------------------------------------------------------
def _dvbv5_make(lists, header):
	from . import dvbv5
	files = {f"dvb-s/{name}": text for name, text in dvbv5.export(lists["satellite"]).items()}
	for d in kinds.NETWORKS:
		if d.key in lists:
			files.update({f"{d.dvbv5_folder}/{name}": text
				for name, text in dvbv5.export_networks(lists[d.key], d.key).items()})
	files["README.md"] = dvbv5.README
	return files, None


def _count(files, prefix):
	return sum(1 for name in files if name.startswith(prefix))


def _dvbv5_summary(files, left_out, notes, out, lists):
	text = f"{_count(files, 'dvb-s/')} dvbv5 files written to {out}/dvb-s"
	text += f", {left_out} transponders left out (licence)" if left_out else ""
	for d in kinds.NETWORKS:
		if d.key in lists:
			text += f"; {_count(files, d.dvbv5_folder + '/')} files to {out}/{d.dvbv5_folder}"
	return text


def _neutrino_make(lists, header):
	from . import neutrino
	return neutrino.export(lists, header)


def _neutrino_summary(files, left_out, notes, out, lists):
	text = f"{out}/satellites.xml" + (f", {left_out} transponders left out (licence)" if left_out else "")
	if "cable" in lists:
		text += f"; cables: {_count(files, 'cables')} file(s)"
	if "terrestrial" in lists:
		text += f"; terrestrial: {_count(files, 'terrestrial/')} files in {out}/terrestrial"
	return text


def _vdr_make(lists, header):
	from . import vdr
	return vdr.export(lists)


def _left_text(left_out, notes):
	"""'; left out: 1 licence, 3 scrambled' (empty when nothing is)."""
	left = dict(notes or {})
	if left_out:
		left["licence"] = left_out
	return "; left out: " + ", ".join(f"{n} {reason}" for reason, n in sorted(left.items())) if left else ""


def _vdr_summary(files, left_out, notes, out, lists):
	counts = {folder: _count(files, folder + "/") for folder in ("dvb-s", "dvb-c", "dvb-t")}
	text = ", ".join(f"{n} files to {out}/{folder}" for folder, n in counts.items() if n) or "no transponders"
	return text + _left_text(left_out, notes)


def _dvbviewer_make(lists, header):
	from . import dvbviewer
	return dvbviewer.export(lists["satellite"])


def _dvbviewer_summary(files, left_out, notes, out, lists):
	return f"{sum(1 for name in files if name.endswith('.ini'))} files to {out}" + _left_text(left_out, notes)


def _kaffeine_make(lists, header):
	from . import kaffeine
	return kaffeine.export(lists, header)


def _kaffeine_summary(files, left_out, notes, out, lists):
	text = files.get("scanfile.dvb", "")
	counts = [(text.count(f"\n[{folder}/"), kind) for folder, kind in (("dvb-s", "satellite"), ("dvb-c", "cable"),
		("dvb-t", "terrestrial"))]
	what = ", ".join(f"{n} {kind}" for n, kind in counts if n)
	return (f"{out}/scanfile.dvb with {what} sections" if what else "no transponders") + _left_text(left_out, notes)


def _satlink_make(lists, header):
	from . import satlink
	return satlink.export(lists["satellite"])


def _satlink_summary(files, left_out, notes, out, lists):
	from . import satlink
	if satlink.FILE not in files:
		return "no transponders" + _left_text(left_out, notes)
	satellites = satlink.read(files[satlink.FILE])
	return (f"{out}/{satlink.FILE} with {len(satellites)} satellites and {sum(len(keys) for _, _, keys in satellites)} transponders"
		+ _left_text(left_out, notes))


def _satlook_make(lists, header, known):
	from . import satlook
	return satlook.export(lists["satellite"], header, known)


def _satlook_summary(files, left_out, notes, out, lists):
	from . import satlook
	counts = [f"{len(satlook.read(text)[0])} in {name}" for name, text in files.items() if name.endswith(".smd")]
	return (f"{out}: transponders: {', '.join(counts)}" if counts else "no transponders") + _left_text(left_out, notes)


# --- the register ----------------------------------------------------------------------------------------------------
FORMATS = (
	Format("enigma2", "enigma2", deliveries=kinds.KEYS, use="for receivers with enigma2: the lists above, and the same per country and position", readme="""\
- [enigma2/](enigma2/): `satellites.xml`, `cables.xml`, `terrestrial.xml` and `atsc.xml` for enigma2 receivers (the files the
  plugin Channel Lists Update and `channel-lists-update.sh` install), with their `SHA256SUMS`; the same lists per
  country (`terrestrial/<cc>.xml`, `cables/<cc>.xml`, with `_common.xml` for the lists of every country) and per
  orbital position (`satellites/19.2e.xml`), and `index.json` with every part, its checksum and its counts. Every
  part is a complete file; the common part and the countries in the order of the index give the full list.
"""),
	Format("dvbv5", "dvbv5", module="dvbv5", archive="dvbv5.tar.gz", use="for Linux DVB programs: dvbv5-scan, TVHeadend, VDR", make=_dvbv5_make, summary=_dvbv5_summary,
		always=("dvb-s",), readme="""\
- [dvbv5/](dvbv5/): the same transponders as dvbv5 initial-tuning files (dtv-scan-tables format) for Linux DVB
  programs: dvbv5-scan, TVHeadend, VDR, Kaffeine, w_scan_cpp; `dvbv5.tar.gz` has all of them in one download.
""", report="the same transponders as dvbv5 initial-tuning files for Linux DVB programs: dvbv5-scan, TVHeadend, VDR "
		"({folders}; all in dvbv5.tar.gz)",
		folders={"satellite": "dvb-s/ from satellites.xml", "cable": "dvb-c/ from cables.xml",
			"terrestrial": "dvb-t/ from terrestrial.xml"}),
	Format("neutrino", "Neutrino", module="neutrino", archive="neutrino.tar.gz", use="for receivers with Neutrino", make=_neutrino_make,
		summary=_neutrino_summary, readme="""\
- [neutrino/](neutrino/): the same lists as Neutrino scan lists (gui-neutrino of the Tuxbox-Project and its forks):
  `satellites.xml`, `cables.xml` and one `terrestrial/<country>.xml` per country, for `/var/tuxbox/config`;
  `neutrino.tar.gz` has all of them in one download.
""", report="the same lists as Neutrino scan lists for /var/tuxbox/config: satellites.xml, cables.xml and "
		"terrestrial/<country>.xml (all in neutrino.tar.gz; format: docs/data/formats/neutrino.md of the main branch)"),
	Format("vdr", "VDR", module="vdr", archive="vdr.tar.gz", use="channels.conf files for VDR", make=_vdr_make, summary=_vdr_summary, readme="""\
- [vdr/](vdr/): the same transponders as channels.conf files for VDR (one file per satellite, cable provider and
  terrestrial region, transponder lines from which VDR finds the channels); `vdr.tar.gz` has all of them in one
  download.
""", report="the same transponders as channels.conf files for VDR: dvb-s/, dvb-c/ and dvb-t/, one file per satellite, "
		"cable provider and terrestrial region (all in vdr.tar.gz; format: docs/data/formats/vdr.md of the main branch)"),
	Format("dvbviewer", "DVBViewer/TransEdit", deliveries=("satellite",), module="dvbviewer", archive="dvbviewer.tar.gz", archive_only=True, use="for DVBViewer and TransEdit on Windows",
		make=_dvbviewer_make, summary=_dvbviewer_summary, readme="""\
- [dvbviewer/](dvbviewer/): `dvbviewer.tar.gz`, the satellite transponders as `.ini` transponder lists for the Windows
  program DVBViewer and its tool TransEdit, one file per orbital position (only as this archive). ProgDVB:
  use `enigma2/satellites.xml` (tested with ProgDVB 7.80.2: it reads the list of satellites from it).
""", report="the satellite transponders as .ini transponder lists for DVBViewer and TransEdit, one file per orbital "
		"position (only as dvbviewer.tar.gz; format: docs/data/formats/dvbviewer.md of the main branch)"),
	Format("kaffeine", "Kaffeine", module="kaffeine", archive="kaffeine.tar.gz", archive_only=True, use="scan data for Kaffeine on Linux", make=_kaffeine_make,
		summary=_kaffeine_summary, readme="""\
- [kaffeine/](kaffeine/): `kaffeine.tar.gz`, the same transponders as `scanfile.dvb`, the one file with scan lists of
  the Linux program Kaffeine (only as this archive).
""", report="the same transponders as scanfile.dvb, the scan lists of Kaffeine (only as kaffeine.tar.gz; format: "
		"docs/data/formats/kaffeine.md of the main branch)"),
	Format("satlink", "Satlink ST-6986", deliveries=("satellite",), module="satlink", archive="satlink.tar.gz", experimental=True,
		use="EXPERIMENTAL, for the satellite meter Satlink ST-6986: read its README before you load it", make=_satlink_make,
		summary=_satlink_summary, readme="""\
- [satlink/](satlink/): **experimental**, `user_db.bin` for the satellite meter Satlink ST-6986. It replaces all channels and
  settings of the meter, so read the README of the folder first. `satlink.tar.gz` has all files in one download.
""", report="EXPERIMENTAL: user_db.bin for the satellite meter Satlink ST-6986; read the README of the folder first (all in "
		"satlink.tar.gz; format: docs/data/formats/satlink.md of the main branch)"),
	Format("satlook", "Satlook Micro", deliveries=("satellite",), module="satlook", archive="satlook.tar.gz", experimental=True, evidence=True,
		use="EXPERIMENTAL, for the satellite meters Satlook Micro+, G2 and HD: read its README before you load it", make=_satlook_make,
		summary=_satlook_summary, readme="""\
- [satlook/](satlook/): **experimental**, `.smd` lists for the satellite meters Satlook Micro+, Micro G2 and Micro HD, one per part of
  the world. A list replaces the one in the meter, so read the README of the folder first. `satlook.tar.gz` has all files in one
  download.
""", report="EXPERIMENTAL: .smd lists for the satellite meters Satlook Micro+, Micro G2 and Micro HD, one per part of the world; read "
		"the README of the folder first (all in satlook.tar.gz; format: docs/data/formats/satlook.md of the main branch)"),
)
NAMES = tuple(f.name for f in FORMATS)
EXPORTS = tuple(f for f in FORMATS if f.make is not None)  # the formats written from the lists (all but enigma2)

README_TITLE = "# The lists in every format\n\n"
README_END = """
Every format is made from the same run: the same transponders, the same licence (GPL-2.0-or-later, see the README of
the branch).
"""


def get(name):
	"""The Format of that name; KeyError for another name."""
	for f in FORMATS:
		if f.name == name:
			return f
	raise KeyError(name)


def titles():
	"""'dvbv5, Neutrino, VDR, ... and Kaffeine': the formats written from the lists, for the licence texts."""
	names = [f.title for f in EXPORTS]
	return ", ".join(names[:-1]) + " and " + names[-1]


def formats_readme():
	"""formats/README.md of the results branch."""
	return README_TITLE + "".join(f.readme for f in FORMATS) + README_END


def taken(fmt, lists):
	"""The lists a format takes, in the order of the kinds. lists: {delivery type: list}; a type this project does not
	have is an error, a type the format does not take is left out, None counts as not made."""
	for key in lists:
		kinds.get(key)
	return {key: lists[key] for key in kinds.KEYS if key in fmt.deliveries and lists.get(key) is not None}


def without_streams_of_dvb_s(satellites):
	"""The satellites with no input stream and no physical layer scrambling on a DVB-S line: only DVB-S2 has them, and
	some programs refuse a file with them."""
	def plain(tp):
		if tp.system != SYSTEMS["DVB-S"] or (tp.is_id, tp.pls_mode, tp.pls_code) == (None, None, None):
			return tp
		return replace(tp, is_id=None, pls_mode=None, pls_code=None)
	return [replace(sat, transponders=[plain(tp) for tp in sat.transponders]) for sat in satellites]


def export(fmt, lists, provenance=None, header=None, services=None):
	"""The files of a format: -> ({relative path: text}, satellite transponders left out for their licence, notes).
	lists: {"satellite": [model.Satellite], "cable": [model.Network], ...} (taken()). The licence filter first
	(dvbgen/formats/licence.py), then the writer. services: the folder services/ of the run, for a format with evidence."""
	kept, left_out = licence.without_restricted(lists.get("satellite") or [], provenance)
	known = (evidence.gather(kept, provenance, services),) if fmt.evidence else ()
	files, notes = fmt.make(taken(fmt, {**lists, "satellite": without_streams_of_dvb_s(kept)}), header, *known)
	return files, left_out, notes


def write_files(fmt, directory, files):
	"""Write {relative path: text or bytes} under directory (and the folders the format always has)."""
	for folder in fmt.always:
		os.makedirs(os.path.join(directory, folder), exist_ok=True)  # NOSONAR - path from the caller (command line or workflow), not from external data
	for name, text in files.items():
		path = os.path.join(directory, *name.split("/"))
		os.makedirs(os.path.dirname(path), exist_ok=True)  # NOSONAR - file name made by the format (sanitised), folder from the caller
		with open(path, "wb") as f:  # NOSONAR - file name made by the format (sanitised), folder from the caller
			f.write(text if isinstance(text, bytes) else text.encode("utf-8"))


def make_files(fmt, directory, lists, provenance=None, header=None, services=None):
	"""export(), write_files() and check_files() of a format. -> (the line of the report, problems). An experimental format
	that fails leaves only its README, and has no problems."""
	try:
		files, left_out, notes = export(fmt, lists, provenance, header, services)
		write_files(fmt, directory, files)
		summary, problems = fmt.summary(files, left_out, notes, directory, taken(fmt, lists)), check_files(fmt, directory)[1]
		if not (fmt.experimental and problems):
			return summary, problems
		reason = problems[0]
	except Exception as e:  # any error: that is what experimental means
		if not fmt.experimental:
			raise
		reason = f"{type(e).__name__}: {e}"
	shutil.rmtree(directory, ignore_errors=True)
	write_files(fmt, directory, {"README.md": fmt.load().README})
	return f"experimental, not made in this run ({reason})", []


def report_text(fmt, given):
	"""The text of the link to the folder of a format in the report; given: the delivery types this run wrote
	(besides satellite)."""
	folders = ", ".join(fmt.folders[d] for d in DELIVERIES if d in fmt.folders and (d == "satellite" or d in given))
	return fmt.report.format(folders=folders)


def check_files(fmt, directory):
	"""-> (files checked, problems) of the files of a format as its writer makes them (the module's validate_folder)."""
	return fmt.load().validate_folder(directory)


ARCHIVE_ONLY_FILES = ("README.md", "SHA256SUMS")  # next to the archive of an archive_only format
UNPACKED_MAX = 64 * 1024 * 1024


def check_folder(fmt, directory):
	"""-> (files checked, problems) of the folder of a format as published. archive_only: the archive and its README
	and nothing else; the files are read from the archive."""
	if not fmt.archive_only:
		return check_files(fmt, directory)
	names = sorted(os.listdir(directory))
	problems = [f"{n}: published only inside {fmt.archive}" for n in names if n not in ARCHIVE_ONLY_FILES + (fmt.archive,)]
	if fmt.archive not in names:
		return 0, problems + [f"{fmt.archive}: missing"]
	with tempfile.TemporaryDirectory() as tmp:
		try:
			unpacked = packing.unpack(os.path.join(directory, fmt.archive), fmt.name, tmp, UNPACKED_MAX)
		except (OSError, EOFError, ValueError, tarfile.TarError) as e:
			return 0, problems + [f"{fmt.archive}: not readable ({e})"]
		if "README.md" not in unpacked:
			problems.append(f"{fmt.archive}: no README.md")
		count, found = check_files(fmt, tmp)
	return count, problems + [f"{fmt.archive}: {p}" for p in found]


def archive(fmt, directory):
	"""Write the archive of the folder of a format; for an archive_only format the loose files go afterwards. -> its
	path."""
	path = fmt.load().archive(directory)
	if fmt.archive_only:
		for name in os.listdir(directory):
			if name not in ARCHIVE_ONLY_FILES + (fmt.archive,):
				os.remove(os.path.join(directory, name))  # NOSONAR - a name of this folder itself, folder from the caller
	return path
