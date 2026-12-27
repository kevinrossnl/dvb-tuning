#!/usr/bin/env python3
"""The searchable data set and the JSON lists by hand (dvbgen/search_data.py, dvbgen/tuning_site.py); the website
makes both itself (python3 -m dvbgen site).

	results/search_data.py library FOLDER            the pinned sql.js of the search page, downloaded when it is not there
	results/search_data.py database RESULTS_DIR FILE the SQLite file from a copy of the results branch
	results/search_data.py json RESULTS_DIR OUT_DIR  json-draft/ in OUT_DIR
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from dvbgen import dataset, search_data, tuning_list, tuning_site  # noqa: E402


def main(argv):
	if len(argv) == 2 and argv[0] == "library":
		try:
			new = search_data.fetch_library(argv[1])
		except (OSError, ValueError) as e:
			print(f"error: {e}", file=sys.stderr)
			return 1
		print(f"{argv[1]}: {search_data.LIBRARY['name']} {search_data.LIBRARY['version']} {'downloaded' if new else 'already there'}")
		return 0
	if len(argv) == 3 and argv[0] in ("database", "json") and os.path.isdir(argv[1]):
		data = dataset.load(argv[1])
		if argv[0] == "database":
			made = search_data.write_database(data, argv[2])
			print(f"{argv[2]}: {made['lines']} lines, {made['bytes'] // 1024} KB")
		else:
			made = tuning_site.write(argv[1], data, argv[2])
			if made is None:
				return 1
			print(f"{argv[2]}/{tuning_list.ROOT}: {made['files']} files, {made['lists']} lists")
		return 0
	print(__doc__, file=sys.stderr)
	return 2


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
