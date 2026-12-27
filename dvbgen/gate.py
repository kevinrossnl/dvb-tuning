"""The position gate: is a position backed by an active geostationary object or an ITU filing?

Used in three places:
- combine (dvbgen/combine.py): a position that is not in the previous output and has no active object within
  positions.OBJECT_TOLERANCE nor an ITU filing within positions.ITU_TOLERANCE does not go into satellites.xml; it is
  listed in the report as "to review". New positions are aligned to the nearest active object (ITU as fallback) before
  any other reference.
- the receiver pull request check (scripts/checks/receiver_pr.py): transponders on such a position need a review.
- curated/satellites/positions-allowlist.json: positions a maintainer approved (docs/maintainers/); they always pass.
When the data of the position check is not available (no CelesTrak data), the gate is off and that is reported: the old
behaviour, nothing is blocked.
"""
import json
import os
import sys
import tempfile
from dataclasses import dataclass, field

from . import positions
from .model import band, without_band_step

APPROVED_TOLERANCE = 0.05  # degrees: an approved position counts for the same 0.1 degree position only


def real_tenths(position, frequency):
	"""The satellites.xml position (tenths, with the band step) of a transponder back to the real position in tenths."""
	return without_band_step(position, band(frequency))


@dataclass
class Reference:
	"""Active object longitudes and ITU filing longitudes (degrees), None when that source is not available."""
	objects: list = None
	filings: list = None
	object_names: list = None  # [(longitude, name)] for the report
	approved: list = field(default_factory=list)  # degrees
	note: str = ""

	@property
	def active(self):
		"""The gate works only with the CelesTrak data; ITU alone proves no satellite."""
		return self.objects is not None

	def nearest_object(self, degrees):
		return _nearest(self.objects, degrees, positions.OBJECT_TOLERANCE)

	def nearest_filing(self, degrees):
		return _nearest(self.filings, degrees, positions.ITU_TOLERANCE)

	def approved_at(self, degrees):
		return any(positions.difference(a, degrees) <= APPROVED_TOLERANCE + 1e-9 for a in self.approved)

	def backed(self, degrees):
		"""(True/False, why). True also when the position is approved."""
		if self.approved_at(degrees):
			return True, "approved in curated/satellites/positions-allowlist.json"
		o = self.nearest_object(degrees)
		if o is not None:
			return True, f"active object at {positions.degrees_label(o)}"
		f = self.nearest_filing(degrees)
		if f is not None:
			return True, f"ITU filing at {positions.degrees_label(f)}"
		return False, (f"no active object within {positions.OBJECT_TOLERANCE} degree and no ITU filing within "
			f"{positions.ITU_TOLERANCE} degree" if self.filings is not None else
			f"no active object within {positions.OBJECT_TOLERANCE} degree (ITU not checked)")


def _nearest(longitudes, degrees, tolerance):
	if not longitudes:
		return None
	best = min(longitudes, key=lambda lon: positions.difference(lon, degrees))
	return best if positions.difference(best, degrees) <= tolerance + 1e-9 else None


def approved_from_text(text):
	"""Degrees of the approved positions in the text of curated/satellites/positions-allowlist.json
	({"positions": [{"position": 12.5, "approved": "2026-12-13", "note": "..."}]})."""
	return [float(p["position"]) for p in json.loads(text).get("positions", [])]


def read_approved(path):
	if not path or not os.path.exists(path):
		return []
	with open(path, encoding="utf-8") as file:  # NOSONAR - path from the caller (command line or workflow), not from external data
		return approved_from_text(file.read())


def load(celestrak=None, itu=None, approved=None, when=None):
	"""Reference from the files of the position check; a missing or broken file leaves that part None."""
	ref = Reference(approved=read_approved(approved))
	notes = []
	if celestrak and os.path.exists(celestrak):
		try:
			objs = positions.celestrak_objects(celestrak, when)
			ref.objects = [o["longitude"] for o in objs]
			ref.object_names = [(o["longitude"], o["name"]) for o in objs]
			notes.append(f"{len(objs)} active geostationary objects")
		except Exception as error:  # a broken download never stops the run
			notes.append(f"CelesTrak data not readable ({type(error).__name__})")
	else:
		notes.append("no CelesTrak data")
	if itu and os.path.exists(itu):
		try:
			ref.filings = [f["longitude"] for f in positions.itu_filings(itu)]
			notes.append(f"{len(ref.filings)} ITU filings")
		except Exception as error:
			notes.append(f"ITU list not readable ({type(error).__name__})")
	else:
		notes.append("no ITU list")
	ref.note = ", ".join(notes)
	return ref


def load_file(path, approved=None, when=None):
	"""Reference from positions/positions-reference.json of the cache branch (the derived lists, dvbgen/positions.py
	derive_reference); without that file one that is not active."""
	if path and os.path.exists(path):
		try:
			with open(path, encoding="utf-8") as file:
				ref = json.load(file)
			if ref.get("format") != positions.REFERENCE_FORMAT:
				raise ValueError("not a positions reference (scripts/satellites/positions_sources_cached.py makes it)")
		except (OSError, ValueError, AttributeError) as error:
			print(f"{path}: {error}, left out", file=sys.stderr)
			ref = {}
		with tempfile.TemporaryDirectory() as tmp:
			files = {}
			for key, name in (("celestrak", "geo-objects.json"), ("itu", "itu-filings.json")):
				if isinstance(ref.get(key), dict):
					files[key] = os.path.join(tmp, name)
					with open(files[key], "w", encoding="utf-8") as out:
						json.dump(ref[key], out)
			return load(files.get("celestrak"), files.get("itu"), approved, when)
	return Reference(approved=read_approved(approved), note="position check data not available")


def anchor(position, frequency, ref, distance_tenths, candidates):
	"""Where a new position goes: of the positions the sources report in this band within distance_tenths
	(candidates: {position: number of lines}, with the band step), the one nearest to the nearest active object, else
	to the nearest ITU filing; ties go to the position more lines use. Only positions that sources report are chosen:
	the object's momentary longitude moves within its station-keeping box and is never written itself. None when no
	object or filing is near."""
	degrees = real_tenths(position, frequency) / 10.0
	near = [p for p in candidates if abs(p - position) <= distance_tenths] or [position]
	for longitudes, tolerance in ((ref.objects, positions.OBJECT_TOLERANCE), (ref.filings, positions.ITU_TOLERANCE)):
		target = _nearest(longitudes, degrees, max(tolerance, distance_tenths / 10.0))
		if target is not None:
			return min(near, key=lambda p: (round(positions.difference(real_tenths(p, frequency) / 10.0, target), 6),
				-candidates.get(p, 0), abs(p - position), p))
	return None
