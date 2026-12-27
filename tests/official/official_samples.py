"""Shared by the tests of the official sources (tests/official/): the trimmed copies of the sources in
tests/data/cables-terrestrial/, the raw folder of a run with all of them, and an opener with fixed answers.

The test file of a source names its copies itself (SAMPLES = {"<feed>": "<file or folder>"}), so a new source changes no
file here."""
import ast
import io
import json
import os
import shutil
import urllib.error
from pathlib import Path

from dvbgen.official import feeds, registry

HERE = Path(__file__).resolve().parent
DATA = str(HERE.parent / "data" / "cables-terrestrial")


def data(name, mode="rb"):
	with open(os.path.join(DATA, name), mode, **({} if "b" in mode else {"encoding": "utf-8"})) as f:
		return f.read()


def by_network(lines):
	out = {}
	for l in lines:
		out.setdefault(l.network, []).append(l)
	return out


def folder_files(name):
	folder = os.path.join(DATA, name)
	return {n: os.path.join(folder, n) for n in sorted(os.listdir(folder))}


def samples():
	"""{feed name: file or folder in DATA} of the SAMPLES of every test file here (read, not imported)."""
	found = {}
	for path in sorted(HERE.glob("test_*.py")):
		for node in ast.parse(path.read_text(encoding="utf-8")).body:
			if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "SAMPLES":
				found.update(ast.literal_eval(node.value))
	return found


def raw_dir(tmp_path, monkeypatch, missing=(), errors=None):
	"""A folder as scripts/cables-terrestrial/sources.py fetch leaves it: the sample of every source of the workflow."""
	raw = tmp_path / "raw"
	raw.mkdir(parents=True)
	files = samples()
	index = {"created": "2026-12-14T03:00:00Z", "sources": {}}
	for s in registry.WORKFLOW:
		if s.name in missing:
			index["sources"][s.name] = {"url": s.url, "error": (errors or {}).get(s.name, "HTTP 403")}
			continue
		if s.multi:
			shutil.copytree(os.path.join(DATA, files[s.name]), raw / s.raw)
		else:
			(raw / s.raw).write_bytes(data(files[s.name]))
		index["sources"][s.name] = {"url": s.url, "fetched": "2026-12-14T03:00:00Z"}
	(raw / "index.json").write_text(json.dumps(index))
	monkeypatch.setattr(feeds.fetching, "pdf_text", lambda b: b.decode("utf-8"))  # the samples are the pdftotext output
	return str(raw)


class FakeResponse(io.BytesIO):
	headers = {}  # no Content-Length: the length is not checked

	status = 200

	def __enter__(self):
		return self

	def __exit__(self, *a):
		return False


def opener(pages):
	"""pages: {url: bytes or HTTP status}; records the requests."""
	asked = []

	def open_url(request, timeout):
		asked.append((request.full_url, request.get_header("User-agent")))
		answer = pages.get(request.full_url, 404)
		if isinstance(answer, int):
			raise urllib.error.HTTPError(request.full_url, answer, "x", {}, None)
		return FakeResponse(answer)
	return open_url, asked
