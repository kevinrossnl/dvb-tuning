#!/bin/sh
# The lists of this run once more, with the code published last (results workflow, after compare.sh; scripts/results/approval.py says
# when and what follows from it): published_code.sh COMMIT OPEN OUT
# Makes published-code/: the code of COMMIT with inputs/ and curated/ of this checkout, a copy of OPEN and of state/, and the
# output of its own compare.sh. When that fails (new code often comes with a new field in curated/, which older code refuses), once
# more with the curated/ of COMMIT itself; inputs/ is always of now. Then compares it with OUT, the output of the new code. Prints
# hold=true or hold=false; everything else goes to stderr. A compare.sh of COMMIT that fails twice is an answer too, not an error.
set -eu
COMMIT=$1
S=$2
O=$3
T=published-code
rm -rf "$T" approval
mkdir "$T"
git archive "$COMMIT" | tar -x -C "$T"
rm -rf "$T/inputs" "$T/curated"
git archive HEAD inputs curated | tar -x -C "$T"
cp -R "$S" "$T/open"
if [ -d state ]; then cp -R state "$T/state"; else mkdir "$T/state"; fi
lists() { (cd "$T" && rm -rf out && DVBGEN_CODE="$COMMIT" scripts/results/compare.sh open out) >&2; }
if lists; then
	python3 scripts/results/approval.py compare "$O" "$T/out" approval
elif echo "the code published last can not read curated/ of now; once more with its own" >&2
	rm -rf "$T/curated" && git archive "$COMMIT" curated | tar -x -C "$T" && lists; then
	python3 scripts/results/approval.py compare "$O" "$T/out" approval --own-curated
else
	echo "::warning::the code published last ($COMMIT) can not make the lists from the data of now" >&2
	touch "$T/failed"
	python3 scripts/results/approval.py failed approval
fi
