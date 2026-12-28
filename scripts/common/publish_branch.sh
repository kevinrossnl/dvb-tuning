#!/bin/sh
# Publish files on a branch of origin: publish_branch.sh MODE BRANCH MESSAGE PATH=FILE [PATH=FILE ...]
#
# MODE latest:  the branch keeps only the newest version of every file, so it does not grow with every run. Files
#               already in the branch that are not named here stay; named files are replaced. The branch is rebuilt
#               as a chain with one commit per file, each with the date and message of that file's last change,
#               so "when was this file last updated" (the 24-hour cache check) keeps working. Old
#               versions disappear (force push). The old chain is read with one git log and the new one is written
#               with one git fast-import: the time grows linearly with the number of files (thousands in results). A concurrent push is detected (--force-with-lease) and retried.
# MODE history: a normal commit on top of the branch, so every version stays readable. Use only for small text files.
#
# PUBLISH_REPLACE (optional): space-separated folders of the branch whose contents are replaced as a whole: files in them
# that are not named here are removed (for example one file per source or per satellite, where a source or satellite
# can disappear).
#
# Needs push access to origin (in the workflow: the checkout credentials). Missing FILEs are skipped.
# Any other failure (a file that can not be copied, a git step that fails) stops the script before the push, with an
# exit status other than 0; only a rejected push is tried again. Before the push every named file is checked in the
# new tree (same content), and in latest mode the rebuilt chain must hold exactly the tree that was built.
set -eu
# Paths are literal (a name with * or [ is no pattern) and git prints them unquoted (a name with é stays as it is).
export GIT_LITERAL_PATHSPECS=1
TAB=$(printf '\t')
NL='
'
MODE=$1
B=$2
M=$3
shift 3
case $MODE in latest|history) ;; *) echo "mode must be latest or history" >&2; exit 2 ;; esac
NAME="dvbgen results"
MAIL="results@localhost"

START=$PWD  # FILEs may be relative to it
REJECTED=75  # exit status of attempt when only the push was rejected (someone pushed at the same time)

# Runs in a subshell with its own set -e (see the loop at the end): every failing command stops the attempt.
attempt() {
	LIST=""
	NAMED=""
	W=$(mktemp -d)
	REF=""
	trap 'cd "$START"; [ -z "$REF" ] || git update-ref -d "$REF" 2>/dev/null || true
		git worktree remove --force "$W" 2>/dev/null || rm -rf "$W"; rm -f "$LIST" "$LIST.files" "$LIST.old" "$LIST.log" "$LIST.stream" "$NAMED" "$NAMED.paths" "$NAMED.sources" "$NAMED.hashes" "$NAMED.tree"' EXIT
	git config --global --add safe.directory "$W" 2>/dev/null || true
	OLD=""
	# The whole branch: in latest mode one commit per file (a few thousand in results), no older versions. A fetch that fails is treated as a new branch;
	# the push below can then only succeed if the branch really does not exist (lease on "absent", or no fast-forward).
	if git fetch -q origin "+refs/heads/$B:refs/remotes/publish/$B" 2>/dev/null; then
		OLD=$(git rev-parse "refs/remotes/publish/$B")
		git worktree add -q --detach "$W" "$OLD"
	else
		git worktree add -q --detach "$W" HEAD
		(cd "$W" && git rm -rq --cached --ignore-unmatch . >/dev/null)
	fi
	NEW=""
	for D in ${PUBLISH_REPLACE:-}; do
		(cd "$W" && git rm -rq --cached --ignore-unmatch -- "$D" >/dev/null && rm -rf -- "./$D")
		NEW="$NEW $D/"
	done
	# The named files that exist: their paths on the branch and the files they come from, one per line. git gets each list
	# in one go: a git process per file took most of the time of a publication (thousands of files in results).
	NAMED=$(mktemp)
	: > "$NAMED.paths"
	: > "$NAMED.sources"
	MADE=""
	for pair in "$@"; do
		P=${pair%%=*}
		F=${pair#*=}
		case $P in *"$TAB"*|*"$NL"*) echo "$P: a tab or new line in a path is not supported" >&2; exit 1 ;; esac
		case $F in *"$NL"*) echo "$F: a new line in a path is not supported" >&2; exit 1 ;; esac
		[ -f "$F" ] || { echo "skip $P: $F does not exist"; continue; }
		case $P in */*) D=${P%/*} ;; *) D=. ;; esac
		[ "$D" = "$MADE" ] || { mkdir -p "$W/$D"; MADE=$D; }
		cp "$F" "$W/$P"
		case $F in /*) ;; *) F=$START/$F ;; esac
		printf '%s\n' "$P" >> "$NAMED.paths"
		printf '%s\n' "$F" >> "$NAMED.sources"
	done
	cd "$W"
	if [ -s "$NAMED.paths" ]; then
		NEW="$NEW named"
		tr '\n' '\0' < "$NAMED.paths" > "$NAMED"
		git add -f --pathspec-from-file="$NAMED" --pathspec-file-nul  # -f: main's .gitignore may ignore paths of the branch
	fi
	TREE=$(git write-tree)
	if [ -z "$NEW" ] || { [ -n "$OLD" ] && git diff --cached --quiet "$OLD"; }; then
		echo "$B unchanged"
		return 0
	fi
	if [ "$MODE" = history ]; then
		C=$(git -c user.name="$NAME" -c user.email="$MAIL" commit-tree "$TREE" ${OLD:+-p "$OLD"} -m "$M")
		verify "$C"
		git push -q origin "$C:refs/heads/$B" || return $REJECTED
		echo "$B: new commit"
		return 0
	fi
	NOW=$(date -u '+%s')
	# One line per file: date (seconds since 1970), path, message. Changed files get now and MESSAGE; unchanged files
	# keep the date and message of their last commit in the old branch. Everything below reads the history once (one
	# git log over the whole chain, newest first: the first commit that names a path is its last change) and builds
	# the chain in one git fast-import, so the time grows with the number of files, not with its square.
	# (No pipelines here: a failing step inside one would not stop.)
	LIST=$(mktemp)
	git -c core.quotePath=false ls-files -s > "$LIST.files"  # <mode> <hash> <stage>TAB<path>
	: > "$LIST.old"
	: > "$LIST.log"
	if [ -n "$OLD" ]; then
		git -c core.quotePath=false ls-tree -r --full-tree "$OLD" > "$LIST.old"  # <mode> <type> <hash>TAB<path>
		git -c core.quotePath=false log --no-renames --format='%x01%ct%x09%s' --name-only "$OLD" > "$LIST.log"
	fi
	LC_ALL=C NOW=$NOW M=$M awk -F "$TAB" -v LOGF="$LIST.log" -v OLDF="$LIST.old" '
		FILENAME == LOGF {
			if (substr($0, 1, 1) == "\001") { cd = substr($1, 2); cs = substr($0, length($1) + 2); next }
			if ($0 != "" && !($0 in lastd)) { lastd[$0] = cd; lasts[$0] = cs }
			next
		}
		FILENAME == OLDF { split($1, a, " "); old[substr($0, index($0, "\t") + 1)] = a[3]; next }
		{
			p = substr($0, index($0, "\t") + 1)
			split(substr($0, 1, index($0, "\t") - 1), a, " ")
			if (index(p, "\t") || substr(p, 1, 1) == "\"") {
				print p ": a tab, quote, backslash or control character in a path of the branch is not supported" > "/dev/stderr"
				exit 1
			}
			if ((p in old) && old[p] == a[2] && (p in lastd)) print lastd[p] "\t" p "\t" lasts[p] > OUT
			else print ENVIRON["NOW"] "\t" p "\t" ENVIRON["M"] > OUT
		}' OUT="$LIST" "$LIST.log" "$LIST.old" "$LIST.files"
	LC_ALL=C sort -o "$LIST" "$LIST"
	# The chain, oldest file first, each commit adding one file to the tree of the one before it.
	REF=refs/publish-tmp/$B-$$
	LC_ALL=C awk -F "$TAB" -v FILESF="$LIST.files" -v REF="$REF" -v WHO="$NAME <$MAIL>" '
		FILENAME == FILESF {
			split(substr($0, 1, index($0, "\t") - 1), a, " ")
			mh[substr($0, index($0, "\t") + 1)] = a[1] " " a[2]
			next
		}
		FNR == 1 && !started { print "reset " REF; started = 1 }
		{
			d = $1; p = $2; msg = substr($0, length(d) + length(p) + 3)
			print "commit " REF
			print "author " WHO " " d " +0000"
			print "committer " WHO " " d " +0000"
			print "data <<END_OF_PUBLISH_MESSAGE"
			print msg
			print "END_OF_PUBLISH_MESSAGE"
			print "M " mh[p] " " p
			print ""
		}
		END { print "done" }' "$LIST.files" "$LIST" > "$LIST.stream"
	git fast-import --quiet --force --done < "$LIST.stream"
	PARENT=$(git rev-parse -q --verify "$REF^{commit}") || PARENT=""
	git update-ref -d "$REF"
	if [ -z "$PARENT" ]; then
		echo "$B: nothing could be committed" >&2
		exit 1
	fi
	# The chain must end in exactly the tree that was built (no file lost on the way).
	if [ "$(git rev-parse "$PARENT^{tree}")" != "$TREE" ]; then
		echo "$B: the rebuilt branch differs from the files that were built; nothing pushed" >&2
		exit 1
	fi
	verify "$PARENT"
	git push -q --force-with-lease="refs/heads/$B:$OLD" origin "$PARENT:refs/heads/$B" || return $REJECTED
	echo "$B: newest version of every file only ($(git rev-list --count "$PARENT") commits)"
}

# Every named file that exists is in COMMIT with the same content (hashed again from the file it comes from).
verify() {
	git hash-object --stdin-paths < "$NAMED.sources" > "$NAMED.hashes"
	git ls-tree -r -z --full-tree "$1" > "$NAMED"  # <mode> <type> <hash>TAB<path>, no path quoted
	tr '\0' '\n' < "$NAMED" > "$NAMED.tree"
	LC_ALL=C awk -F "$TAB" -v B="$B" -v TREEF="$NAMED.tree" -v HASHF="$NAMED.hashes" '
		FILENAME == TREEF { split($1, a, " "); got[substr($0, index($0, "\t") + 1)] = a[3]; next }
		FILENAME == HASHF { want[++hashes] = $0; next }
		{
			paths++
			if (want[paths] == "" || got[$0] != want[paths]) {
				print B ": " $0 " is not in the new branch as built from its file; nothing pushed" > "/dev/stderr"
				bad = 1
				exit
			}
		}
		END { if (bad || paths != hashes) exit 1 }' "$NAMED.tree" "$NAMED.hashes" "$NAMED.paths"
}

# attempt runs as a plain command in a subshell: inside an && or || list (or an if) set -e would be off for all of it.
for try in 1 2 3; do
	set +e
	(set -e; attempt "$@")
	RC=$?
	set -e
	[ "$RC" -eq 0 ] && exit 0
	if [ "$RC" -ne "$REJECTED" ]; then
		echo "could not update $B: a step failed (exit status $RC); nothing pushed" >&2
		exit 1
	fi
	echo "push to $B rejected (someone pushed at the same time), try $try of 3 failed; retrying"
	sleep 5
done
echo "could not update $B" >&2
exit 1
