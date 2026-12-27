"""The numbers of a run for the summaries (the front page, reports/<kind>.md): the commands of scripts/results/compare.sh are
separate processes, so each keeps what it counted next to the rows of the report pages (dvbgen/report_pages.py).

	note(kind, **found)   any command of the run: the numbers it knows, as plain JSON values; kind: "cables"
	numbers(kind)         all of them together, before compare.sh removes that folder; {} without any

dvbgen/network_pages.py counted() says what it notes.
"""
import json
import os

from . import deliveries, report_pages


def _path(kind):
	folder = os.environ.get(report_pages.ENV)
	return os.path.join(folder, f"{deliveries.by_folder(kind).folder}-numbers.json") if folder else None


def numbers(kind):
	path = _path(kind)
	if not path or not os.path.exists(path):
		return {}
	with open(path, encoding="utf-8") as f:  # NOSONAR - a folder of compare.sh and a checked kind
		return json.load(f)


def note(kind, **found):
	"""Nothing is kept without the folder of the rows (a command run by hand)."""
	path = _path(kind)
	if not path:
		return
	data = {**numbers(kind), **found}
	with open(path, "w", encoding="utf-8") as f:  # NOSONAR - a folder of compare.sh and a checked kind
		json.dump(data, f, ensure_ascii=False)
