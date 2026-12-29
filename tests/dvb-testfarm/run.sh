#!/bin/sh
# The whole series with one command (README.md):
#
#   tests/dvb-testfarm/run.sh [options of pytest]
#
# DEVICES  your devices.yaml for dvb-testfarm (default: devices.yaml next to this file; see devices.example.yaml)
# RESULTS  a checkout of the results branch (default: what origin/results of this clone holds)
# PYTHON   the Python in which dvb-testfarm is installed (default: python3)
# OUT      where the report goes (default: out/testfarm in this clone)
set -eu
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
DEVICES=${DEVICES:-$here/devices.yaml}
OUT=${OUT:-$repo/out/testfarm}
[ -f "$DEVICES" ] || { echo "no $DEVICES: copy devices.example.yaml" >&2; exit 2; }

if [ -z "${RESULTS:-}" ]; then
	RESULTS=$(mktemp -d)
	trap 'rm -rf "$RESULTS"' EXIT
	trap 'exit 130' INT TERM
	# in two steps: sh does not see a failure in the front of a pipe
	git -C "$repo" archive --output="$RESULTS/results.tar" origin/results SHA256SUMS formats/enigma2 formats/neutrino formats/vdr formats/dvbv5 metadata sources services
	tar xf "$RESULTS/results.tar" -C "$RESULTS"
	rm "$RESULTS/results.tar"
fi
mkdir -p "$OUT"
cd "$here"
# farm_guide.py puts its pictures there
export TESTFARM_PICTURES="${TESTFARM_PICTURES:-$OUT/guide}"
# not as --results: pytest does not know that option before it read conftest.py, and takes the folder for tests
TESTFARM_RESULTS=$RESULTS "${PYTHON:-python3}" -m pytest -c pyproject.toml --dut-config "$DEVICES" --dut-report "$OUT" "$@"
