#!/bin/sh
# Check the output of compare.sh and give it the layout of the results branch: finish.sh [--force]
# Run in a folder with open/ and out/. The results workflow does the same in steps of its own for the new code (so a red step
# says what is wrong); this script is for the lists of the code published last, in the folder published_code.sh made, with
# the checks of that code. tests/workflows/test_approval.py keeps the commands of both the same.
# --force: publish although a list differs a lot from the previous version (the input force of a run by hand).
set -eu
FORCE=${1:-}
KINDS=$(python3 -m dvbgen.deliveries folders --networks)
python3 scripts/checks/enigma2_parse.py out/satellites.xml
for f in out/sources/satellites/*.xml; do if [ -f "$f" ]; then python3 scripts/checks/enigma2_parse.py "$f"; fi; done
for k in $KINDS; do
	for f in "out/$k.xml" out/sources/"$k"/*.xml; do
		if [ -f "$f" ]; then python3 scripts/checks/enigma2_parse.py "$f"; fi
	done
done
python3 scripts/checks/services.py out/services
python3 scripts/satellites/check_output.py out/satellites.xml
for f in $KINDS; do
	if [ -f "out/$f.xml" ]; then python3 scripts/cables-terrestrial/check_output.py "out/$f.xml"; fi
done
python3 scripts/checks/previous.py out/satellites.xml open/previous.xml ${FORCE:+"$FORCE"}
for f in $KINDS; do
	if [ -f "out/$f.xml" ]; then python3 scripts/checks/previous.py "out/$f.xml" "open/previous-$f.xml" ${FORCE:+"$FORCE"}; fi
done
python3 scripts/results/layout.py out --previous open
python3 scripts/results/export_format.py --check-all out/formats
python3 scripts/results/source_quality.py out --previous open/previous-results || echo "::warning::no quality report per source in this run"
python3 -m dvbgen run-info finish out --open open --feeds inputs/feeds
python3 scripts/results/version.py sums out
python3 scripts/results/check_published.py out
