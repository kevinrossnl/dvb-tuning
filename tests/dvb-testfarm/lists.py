"""The lists that the fake GitHub offers: a snapshot of the results branch, or a changed copy of it."""
import hashlib
import html
import io
import json
import os
import posixpath
import re
import tarfile

LISTS = "formats/enigma2/"
KINDS = ("satellites", "cables", "terrestrial")
NETWORK = {"satellites": "sat", "cables": "cable", "terrestrial": "terrestrial"}
WANTED = re.compile(r"SHA256SUMS|formats/enigma2/.+|metadata/[a-z]+-(changes|region-map|regions)\.json")


def sha256(data):
	return hashlib.sha256(data).hexdigest()


class Lists:
	"""{path in the results branch: bytes}. A change goes through change() and seal(), so that index.json and SHA256SUMS
	fit the files again, as the results workflow leaves them; without seal() they do not."""

	def __init__(self, files):
		self.files = dict(files)

	@classmethod
	def read(cls, folder):
		files = {}
		for root, _dirs, names in os.walk(folder):
			for name in names:
				path = os.path.join(root, name)
				key = posixpath.join(*os.path.relpath(path, folder).split(os.sep))
				if WANTED.fullmatch(key):
					with open(path, "rb") as f:
						files[key] = f.read()
		if LISTS + "satellites.xml" not in files:
			raise SystemExit("%s is not a checkout of the results branch" % folder)
		return cls(files)

	def copy(self):
		return Lists(self.files)

	def __getitem__(self, name):
		return self.files[LISTS + name]

	def __setitem__(self, name, data):
		self.files[LISTS + name] = data

	def remove(self, name):
		del self.files[LISTS + name]

	def networks(self, kind, name=None):
		"""[(the whole element as text, its name)] of a list."""
		text = self[name or kind + ".xml"].decode()
		return [(m[0], m[1]) for m in re.finditer(r'\t<%s name="([^"]*)".*?</%s>\n' % ((NETWORK[kind],) * 2), text, re.S)]

	def drop(self, kind, keep):
		"""Leave networks out of the full list: keep(number, name) decides."""
		text = self[kind + ".xml"].decode()
		for number, (element, name) in enumerate(self.networks(kind)):
			if not keep(number, name):
				text = text.replace(element, "", 1)
		self[kind + ".xml"] = text.encode()
		return self

	def without_regions(self, ids):
		"""The terrestrial lists as they become when these regions are gone: out of the full list, the list of the country and
		the table of names; a country without any region left has no list any more."""
		data = json.loads(self.files["metadata/terrestrial-regions.json"])
		gone = {r["name"] for r in data["regions"] if r["id"] in ids}
		assert len(gone) == len(ids), "unknown region"
		data["regions"] = [r for r in data["regions"] if r["id"] not in ids]
		self.files["metadata/terrestrial-regions.json"] = json.dumps(data).encode()
		index = json.loads(self["index.json"])
		for path in ["terrestrial.xml"] + ["terrestrial/%s.xml" % code for code in {i.partition(":")[0] for i in ids}]:
			text = self[path].decode()
			for element, name in self.networks("terrestrial", path):
				if html.unescape(name) in gone:
					text = text.replace(element, "", 1)
			self[path] = text.encode()
			if "<terrestrial " not in text:
				self.remove(path)
				index["parts"] = [p for p in index["parts"] if p["path"] != path]
		self["index.json"] = json.dumps(index).encode()
		return self.seal()

	def newer(self, stamp="Thursday, 24th of December 2026 09:00:00 [UTC]"):
		"""The same content of another run: only the line "File created on" differs."""
		for path in list(self.files):
			if path.endswith(".xml"):
				self.files[path] = re.sub(rb"File created on [^\n]*", b"File created on " + stamp.encode(), self.files[path], count=1)
		return self.seal()

	def seal(self):
		index = json.loads(self["index.json"])
		for entry in index["parts"]:
			data = self.files.get(LISTS + entry["path"])
			if data is not None:
				entry.update(self.numbers(entry["kind"], data))
		for kind in KINDS:
			numbers = self.numbers(kind, self[kind + ".xml"])
			index["lists"][kind].update(numbers, current_sha256=numbers["sha256"], current_bytes=numbers["bytes"])
		self["index.json"] = json.dumps(index).encode()
		names = sorted(p[len(LISTS):] for p in self.files if p.startswith(LISTS) and not p.endswith("SHA256SUMS"))
		self["SHA256SUMS"] = "".join("%s  %s\n" % (sha256(self[n]), n) for n in names).encode()
		self.files["SHA256SUMS"] = "".join("%s  %s\n" % (sha256(data), path) for path, data in sorted(self.files.items())
			if path.startswith("metadata/") or path == LISTS + "SHA256SUMS").encode()
		return self

	@staticmethod
	def numbers(kind, data):
		return {"sha256": sha256(data), "bytes": len(data), "networks": len(re.findall(rb"<%s " % NETWORK[kind].encode(), data)),
			"transponders": data.count(b"<transponder ")}

	def archive(self):
		"""A tar.gz with everything under results/."""
		out = io.BytesIO()
		with tarfile.open(fileobj=out, mode="w:gz", compresslevel=1) as tar:
			for path, data in self.files.items():
				info = tarfile.TarInfo("results/" + path)
				info.size = len(data)
				tar.addfile(info, io.BytesIO(data))
		return out.getvalue()
