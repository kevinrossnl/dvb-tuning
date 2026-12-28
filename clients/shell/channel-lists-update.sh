#!/bin/sh
# channel-lists-update.sh - keep satellites.xml, cables.xml and terrestrial.xml (and atsc.xml) up to date on any enigma2
# receiver, without Python.
#
# For images where the plugin "Channel Lists Update" does not run (VTi and other Python 2 images, DreamOS, older
# images). It downloads the newest lists of the dvb-tuning project, checks them, keeps a backup and replaces each file in
# one step. It does not scan, upload or restart the GUI.
#
# Usage: channel-lists-update.sh [options] [command]
# Commands:
#   update         download, check and install the lists (the default)
#   status         the image, its tuners, where the lists go, what is installed and the cron job; changes nothing
#   restore        put back the lists of before the first update, or remove the lists this script added (every
#                  list, or those of -l)
#   previous       put back the version of each list before the last update (its backup; every list, or those of -l)
#   cron | uncron  install | remove a weekly cron job (a day and time of its own, 01:00-06:00); on an image
#                  without crontab (VTi) it says so and changes nothing
#   suggest        the choice of the lists per country and position, the proposal and why; changes nothing
#   countries [cables|terrestrial]  the countries the results have lists of (code, name, regions or providers)
#   proposal       the same for the lite plugin, one line per list (kind, choice, proposal, border area, countries;
#                  separated by tabs), and a line for the search lists for cable (search, short or extended); from the
#                  index the last update kept, no download
#   set KEY=VALUE  write a choice of the lists to the settings file (POSITIONS, COUNTRIES, CABLE_COUNTRIES,
#                  TERRESTRIAL_COUNTRIES, SEARCH_LISTS; an empty value removes it: the default)
# Options:
#   -l LISTS  which lists: auto (the default) = the lists for the tuners of this box (/proc/bus/nim_sockets):
#             satellites.xml with a satellite tuner, cables.xml with a cable tuner, terrestrial.xml with a terrestrial
#             tuner, atsc.xml with a tuner for ATSC or QAM-B cable (North America, South Korea). Or satellites, cables,
#             terrestrial, atsc, all, several separated by commas: a list named here is installed also without a tuner
#             for it (all: atsc.xml only with such a tuner)
#   -n  dry run: download and check, change nothing        -f  install even when a list differs a lot from the one
#                                                              this script or the plugin installed before
#   -q  quiet: only the log file, no output (for cron)      -k  allow BusyBox wget, which can not check certificates
#   -u URL    the folder with the lists (default: formats/enigma2 of the results branch of kevinrossnl/dvb-tuning)
#   -s DIR    a local folder with the lists (and their SHA256SUMS) instead of a download
#   -d DIR    where the lists go (default: /etc/enigma2 on OE-A images such as OpenATV, OpenPLi and OpenViX, which
#             read that folder first; /etc/tuxbox on VTi, DreamOS and other images)
#   -c COUNTRIES  the countries of cables.xml and terrestrial.xml: nl,de (several for a border area), auto (the
#             country of the region or provider set in a tuner, else of the time zone; the default) or all
#   -C COUNTRIES, -T COUNTRIES  the same for cables.xml or terrestrial.xml only
#   -p POSITIONS  the satellites: 19.2E,13.0E, auto (the positions of the tuners), all, or a range for a positioner:
#             30W-45E, 60W-75E. Default: all, on a weak box (MIPS or less than 512 MB) auto
#   -e        extended search lists in a cables.xml of chosen countries (every CableBruteforce list, not only Kurz)
# Settings file /etc/channel-lists-update.conf: URL=, LISTS=, DIR=, SOURCE=, POSITIONS=, COUNTRIES=, CABLE_COUNTRIES=,
# TERRESTRIAL_COUNTRIES= and SEARCH_LISTS= (short or extended) lines (as the options; an option wins); only these are
# read, nothing is executed. The plugin and the lite plugin use the same keys.
# Lists per country and position: the results publish every list also in parts (index.json next to the lists). A
# chosen list is put together from the parts on the box, each part checked against the index; a region, provider or
# position set in a tuner is always in it. Without an index (a source of its own, an older branch) the full list.
# atsc.xml is small and has no parts: always the full list.
# A region or provider the new list has under another name (the names of the image's list, or an earlier name of ours)
# is looked up in the table of names of the results (metadata/<list>-region-map.json). The list on the box then has it
# under the name set in the tuner as well, so the tuner keeps working; the setting itself gets the new name when
# enigma2 is stopped, or from the lite plugin at the next start of the GUI (enigma2 writes its settings when it stops).
# A name the table does not know stops a list of chosen countries, as nothing could replace it.
# Every list is checked against the SHA256SUMS of its folder. For the default source a missing SHA256SUMS, or one
# without the list, is an error: that list is not installed. A source of its own (-u, -s) may come without it: then
# only the content checks apply (the log says so). Each list is handled on its own: a refused list does not stop the
# others.
# A list that differs a lot from the current one (more than 10% of the satellites, providers or regions missing, more than
# 25% fewer or more than twice the transponders) is refused unless -f, but only when the current list is one that this
# script or the plugin installed. With chosen countries or positions the numbers of the whole list count (index.json now
# and at the last update), as one region less is an ordinary change in a list of a few. The image's own list (often years old, with other names) is replaced without that
# comparison, after the same checks of the download; it is kept as .orig.
# Exit code 0: installed, unchanged, nothing to do or dry run; 1: refused or failed (for any list); 2: wrong usage.

DEFAULT_URL="https://raw.githubusercontent.com/kevinrossnl/dvb-tuning/results/formats/enigma2"
TAG="channel-lists-update"
TAB=$(printf '\t')
CRON_MARK="channel-lists-update.sh"  # the weekly job ends in "# channel-lists-update.sh", whatever the file name
ROOT=${SATUPD_ROOT:-}
CONF=${SATUPD_CONF:-$ROOT/etc/channel-lists-update.conf}
NIM=${SATUPD_NIM:-$ROOT/proc/bus/nim_sockets}
LOG=${SATUPD_LOG:-/tmp/channel-lists-update.log}
LOG_LINES=500  # the log keeps the last 500 lines
TMPFS=${SATUPD_TMP:-${TMPDIR:-/tmp}}  # the download lands here (RAM) first, never straight on the flash
DOWNLOADER=${SATUPD_DOWNLOADER:-}  # curl or wget; empty: curl when installed
CRONTAB=${SATUPD_CRONTAB:-crontab}
MAX_BYTES=2097152  # per list
SUMS_BYTES=65536
MERGED_BYTES=4194304  # a list put together from its parts (all countries of a frozen full list)
INDEX_BYTES=262144
TABLE_BYTES=1048576  # the table of names of the results
SETTINGS=${SATUPD_SETTINGS:-$ROOT/etc/enigma2/settings}  # enigma2's settings: the regions, providers and positions set
TUNERS_FILE=${SATUPD_TUNERS:-$ROOT/etc/enigma2/channellistsupdate/tuners}  # written by the plugin and the lite plugin
INDEX_CACHE=$ROOT/etc/enigma2/channellistsupdate/index.json  # the index of the last update (for proposal and the lite plugin)
# The names set in a tuner that get another one, one per line: list<TAB>from<TAB>to<TAB>todo or done. todo: the lite
# plugin sets it at the next start of the GUI; done: kept for the way back (restore, previous).
NAMES_FILE=$ROOT/etc/enigma2/channellistsupdate/region-names
MEMINFO=${SATUPD_MEMINFO:-/proc/meminfo}
# The default of the satellite list depends on the box (provisional limits, as the plugin's): MIPS, or less than this
# memory (MemTotal rounded up to a power of two), takes the positions of the tuners.
WEAK_ARCH=mips
WEAK_MB=512

URL=$DEFAULT_URL
LISTS=auto
DIR=""
SOURCE=""
DRY=0
FORCE=0
QUIET=0
INSECURE=0
OPT_L=""  # -l, -u, -d as given on the command line (the cron job repeats them)
OPT_U=""
OPT_D=""
OPT_C=""  # -c, -C, -T, -p, -e: the choice of the lists (the cron job repeats them too)
OPT_CC=""
OPT_TC=""
OPT_P=""
OPT_X=""
POSITIONS=""
COUNTRIES=""
CABLE_COUNTRIES=""
TERRESTRIAL_COUNTRIES=""
SEARCH_LISTS=""
LOCK=""

fail() {
	log "ERROR: $*"
	[ -n "$DL" ] && rm -f "$DL" "$DL.code" "$DL.old" "$DL.new" "$DL.sums" "$DL.cmp-a" "$DL.cmp-b"
	exit 1
}

usage() {
	awk 'NR > 1 && /^#/ { sub(/^# ?/, ""); print; next } NR > 1 { exit }' "$0"
	exit 2
}

usage_error() {
	echo "error: $*"
	usage
}

# A choice of the lists is valid: all, auto, country codes (nl,de) for cables and terrestrial; for satellites
# positions (19.2E or tenths, 192) or a range (30W-45E).
valid_choice() {
	case $2 in all|auto) return 0 ;; "") return 1 ;; esac
	if [ "$1" = satellites ]; then
		echo "$2" | awk -F, 'function pos(t) { return t ~ /^[0-9]+(\.[0-9])?[ew]$/ || t ~ /^-?[0-9]+$/ }
			{ if (NF == 1 && index($1, "-") > 1) { n = split($1, r, "-"); exit !(n == 2 && pos(r[1]) && pos(r[2]) && r[1] ~ /[ew]$/) }
			  for (i = 1; i <= NF; i++) if (!pos($i)) exit 1; exit 0 }'
	else
		echo "$2" | awk -F, '{ for (i = 1; i <= NF; i++) if ($i !~ /^[a-z][a-z]$/) exit 1; exit 0 }'
	fi
}

# The functions shared with the Neutrino client (log, download, SHA256SUMS, whole copies). The release inlines the
# file here, so that the script is one file to install; from a clone it is read next to the script.
# BEGIN lists-common.sh
script_dir=$(cd "$(dirname "$0")" && pwd)
for LIB in "${SATUPD_LIB:-}" "$script_dir/lists-common.sh"; do
	[ -n "$LIB" ] && [ -f "$LIB" ] && break
	LIB=""
done
[ -n "$LIB" ] || { echo "ERROR: lists-common.sh not found next to $0 (install the script of the release, which has it inside)"; exit 1; }
# shellcheck source-path=SCRIPTDIR source=lists-common.sh
. "$LIB"
# END lists-common.sh

conf_get() {
	sed -n "s/^$1=//p" "$CONF" 2>/dev/null | tail -n 1 | tr -d '\r'
}

# Settings file: only these keys are read, nothing is executed.
if [ -f "$CONF" ]; then
	v=$(conf_get URL); [ -n "$v" ] && URL=$v
	v=$(conf_get LISTS); [ -n "$v" ] && LISTS=$v
	v=$(conf_get DIR); [ -n "$v" ] && DIR=$v
	v=$(conf_get SOURCE); [ -n "$v" ] && SOURCE=$v
	POSITIONS=$(conf_get POSITIONS)
	COUNTRIES=$(conf_get COUNTRIES)
	CABLE_COUNTRIES=$(conf_get CABLE_COUNTRIES)
	TERRESTRIAL_COUNTRIES=$(conf_get TERRESTRIAL_COUNTRIES)
	SEARCH_LISTS=$(conf_get SEARCH_LISTS)
fi

# Options may come before and after the command (status -l all).
parse_opts() {
	OPTIND=1
	while getopts "l:nfqku:s:d:c:C:T:p:eh" opt; do
		case $opt in
			c) OPT_C=$OPTARG ;;
			C) OPT_CC=$OPTARG ;;
			T) OPT_TC=$OPTARG ;;
			p) OPT_P=$OPTARG ;;
			e) OPT_X=1 ;;
			l) LISTS=$OPTARG; OPT_L=$OPTARG ;;
			n) DRY=1 ;;
			f) FORCE=1 ;;
			q) QUIET=1 ;;
			k) INSECURE=1 ;;
			u) URL=$OPTARG; OPT_U=$OPTARG ;;
			s) SOURCE=$OPTARG ;;
			d) DIR=$OPTARG; OPT_D=$OPTARG ;;
			*) usage ;;
		esac
	done
	SHIFT=$((OPTIND - 1))
}
parse_opts "$@"
shift "$SHIFT"
CMD=${1:-update}
[ $# -gt 0 ] && shift
ARG=""
case $CMD in
	set|countries) [ $# -gt 0 ] && case $1 in -*) ;; *) ARG=$1; shift ;; esac ;;
esac
parse_opts "$@"
shift "$SHIFT"
[ $# -eq 0 ] || usage_error "one command at a time"
case $CMD in
	update|status|restore|previous|cron|uncron|suggest|countries|proposal|set) ;;
	*) usage_error "unknown command '$CMD' (update, status, restore, previous, cron, uncron, suggest, countries, proposal or set)" ;;
esac

# -u: the folder; a URL of one of the lists means its folder.
URL=${URL%/}
case $URL in */satellites.xml|*/cables.xml|*/terrestrial.xml|*/atsc.xml) URL=${URL%/*} ;; esac
[ -z "$SOURCE" ] || [ -d "$SOURCE" ] || usage_error "-s needs a folder with the lists ($SOURCE is none)"

# -l / LISTS=: auto, or the named lists, always in the order satellites, cables, terrestrial, atsc.
for k in $(echo "$LISTS" | tr ',' ' '); do
	case $k in
		satellites|cables|terrestrial|atsc|all|auto) ;;
		*) usage_error "unknown list '$k' for -l (auto, satellites, cables, terrestrial, atsc or all)" ;;
	esac
done
case ",$LISTS," in
	*,auto,*) [ "$LISTS" = auto ] || usage_error "-l auto can not be combined with other lists" ;;
esac
CHOSEN=""
for k in satellites cables terrestrial; do
	case ",$LISTS," in *",$k,"*|*",all,"*) CHOSEN="$CHOSEN $k" ;; esac
done
# all: the three lists every image has; atsc.xml only when it is named or the box has a tuner for it
case ",$LISTS," in *,atsc,*) CHOSEN="$CHOSEN atsc" ;; *,all,*) has_tuner atsc && CHOSEN="$CHOSEN atsc" ;; esac
[ "$LISTS" = auto ] || [ -n "$CHOSEN" ] || usage_error "-l needs auto, satellites, cables, terrestrial, atsc or all"

# The choice of the lists per country and position (-c, -C, -T, -p) is checked here, before anything is done.
lower() { echo "$1" | tr 'ABCDEFGHIJKLMNOPQRSTUVWXYZ' 'abcdefghijklmnopqrstuvwxyz' | tr -d ' '; }
for pair in "cables:$OPT_C:-c" "cables:$OPT_CC:-C" "terrestrial:$OPT_TC:-T" "satellites:$OPT_P:-p"; do
	k=${pair%%:*}; rest=${pair#*:}; v=${rest%:*}; o=${rest##*:}
	hint="country codes such as nl,de, auto or all"
	[ "$k" = satellites ] && hint="19.2E,13.0E, auto, all or a range such as 30W-45E"
	[ -z "$v" ] || valid_choice "$k" "$(lower "$v")" || usage_error "$o '$v': use $hint"
done

# set KEY=VALUE: one key of the lists in the settings file (the lite plugin saves its choice this way); the other lines
# stay as they are (LC_ALL=C: GNU grep leaves out lines that are not UTF-8).
if [ "$CMD" = set ]; then
	key=${ARG%%=*}
	value=$(lower "${ARG#*=}")
	case $ARG in *=*) ;; *) usage_error "set needs KEY=VALUE, for example set COUNTRIES=nl,de" ;; esac
	case $key in
		POSITIONS) kind=satellites ;;
		COUNTRIES|CABLE_COUNTRIES|TERRESTRIAL_COUNTRIES) kind=cables ;;
		SEARCH_LISTS) kind="" ; case $value in ""|short|extended) ;; *) usage_error "SEARCH_LISTS is short or extended" ;; esac ;;
		*) usage_error "set: unknown key '$key' (POSITIONS, COUNTRIES, CABLE_COUNTRIES, TERRESTRIAL_COUNTRIES or SEARCH_LISTS)" ;;
	esac
	[ -z "$kind" ] || [ -z "$value" ] || valid_choice "$kind" "$value" || usage_error "set: '$value' is no valid value for $key"
	new="$CONF.new.$$"
	settings_with() {
		[ ! -f "$CONF" ] || LC_ALL=C grep -v "^$key=" "$CONF"
		[ -z "$value" ] || echo "$key=$value"
	}
	# compared after it is written: BusyBox grep does not say that the flash is full
	if [ -z "$value" ] && [ ! -f "$CONF" ]; then
		:  # the default already: no settings file is made for it
	elif ! { settings_with > "$new"; } 2>/dev/null || ! settings_with | cmp -s - "$new"; then
		rm -f "$new"
		echo "ERROR: could not write $CONF"
		exit 1
	elif ! LC_ALL=C grep -q '[^[:space:]]' "$new"; then
		# nothing left (the last key back to the default): no empty settings file stays behind
		rm -f "$new"
		if ! rm -f "$CONF"; then
			echo "ERROR: could not remove $CONF"
			exit 1
		fi
	elif ! { chmod 644 "$new" && mv -f "$new" "$CONF"; }; then
		rm -f "$new"
		echo "ERROR: could not write $CONF"
		exit 1
	fi
	if [ -n "$value" ]; then echo "$CONF: $key=$value"; else echo "$CONF: $key removed (the default)"; fi
	exit 0
fi

# OE-A images (OpenATV, OpenPLi, OpenViX, OpenBH, Egami, ...; /usr/lib/enigma.info) read /etc/enigma2/<file> first
# and keep the image's own file in /etc/tuxbox untouched. VTi (/etc/vtiversion.info), DreamOS (dpkg instead of opkg)
# and unknown images get /etc/tuxbox/<file>, the file every enigma2 reads; the image's version is kept as .orig.
image_kind() {
	if [ -f "$ROOT/etc/vtiversion.info" ]; then echo vti; return; fi
	if [ -f "$ROOT/var/lib/dpkg/status" ] && [ ! -f "$ROOT/usr/lib/enigma.info" ]; then echo dreamos; return; fi
	if [ -f "$ROOT/usr/lib/enigma.info" ] || [ -f "$ROOT/etc/enigma.info" ]; then echo oea; return; fi
	if cat "$ROOT/etc/image-version" "$ROOT/etc/issue" 2>/dev/null \
		| grep -qi -E 'openatv|openpli|openvix|openbh|black ?hole|egami|pure2|openspa|teamblue|opendroid|openhdf'; then
		echo oea; return
	fi
	echo other
}

KIND=$(image_kind)
case $KIND in
	oea) KIND_TEXT="OE-A image (OpenATV, OpenPLi, OpenViX, ...)"; LISTS_DIR="$ROOT/etc/enigma2" ;;
	vti) KIND_TEXT="VTi"; LISTS_DIR="$ROOT/etc/tuxbox" ;;
	dreamos) KIND_TEXT="DreamOS"; LISTS_DIR="$ROOT/etc/tuxbox" ;;
	*) KIND_TEXT="other or older image"; LISTS_DIR="$ROOT/etc/tuxbox" ;;
esac
[ -n "$DIR" ] && LISTS_DIR=${DIR%/}

# How the GUI reads the new files: enigma2 reads the lists only when it starts. init with its full path: in an ssh
# shell without a login (OpenATV 6.4) /sbin is not on the PATH.
if [ "$KIND" = dreamos ]; then
	RESTART="systemctl restart enigma2"
else
	INIT=/sbin/init
	for p in /sbin/init /usr/sbin/init /bin/init; do
		[ -x "$ROOT$p" ] && { INIT=$p; break; }
	done
	RESTART="$INIT 4; sleep 3; $INIT 3"
fi

# The lists of update: those of -l / LISTS=, or with auto those for the tuners of the box. Without any tuner line
# satellites.xml only (what every enigma2 reads, and harmless without a satellite tuner), with a note.
AUTO_NOTE=""
if [ "$LISTS" = auto ]; then
	if tuners_known; then
		for k in satellites cables terrestrial atsc; do
			has_tuner "$k" && CHOSEN="$CHOSEN $k"
		done
		[ -n "$CHOSEN" ] || AUTO_NOTE="no satellite, cable, terrestrial or ATSC tuner in $NIM: nothing to update (choose lists with -l)"
	else
		CHOSEN=" satellites"
		AUTO_NOTE="the tuners of this box are unknown ($NIM can not be read): only satellites.xml (choose lists with -l)"
	fi
fi

# Everything that differs per list. K: satellites, cables, terrestrial or atsc.
set_kind() {
	K=$1
	case $K in
		satellites) NAME=satellites.xml; ROOT_TAG=satellites; ELEM=sat; WHAT=satellites; MIN=50 ;;
		cables) NAME=cables.xml; ROOT_TAG=cables; ELEM=cable; WHAT=providers; MIN=10 ;;
		terrestrial) NAME=terrestrial.xml; ROOT_TAG=locations; ELEM=terrestrial; WHAT=regions; MIN=10 ;;
		atsc) NAME=atsc.xml; ROOT_TAG=locations; ELEM=atsc; WHAT=lists; MIN=3 ;;
	esac
	SYSTEM_FILE="$ROOT/etc/tuxbox/$NAME"
	TARGET="$LISTS_DIR/$NAME"
	MARK="$TARGET.$TAG"   # exists when the file at TARGET was written by this script and the user had none there
	BAK="$TARGET.$TAG.bak"
	SELECTION="$TARGET.$TAG.selection"  # the choice of the lists of the list at TARGET (absent: all)
	BAK_SELECTION="$SELECTION.bak"      # the choice of the backup $BAK (absent: all); previous puts it back with it
	WHOLE="$TARGET.$TAG.whole"          # with chosen countries or positions: the numbers of the whole list (whole_now) at the last update
	SUM="$TARGET.$TAG.sha1"  # the sha1 of the list this script put at TARGET (two lines while it replaces one)
	ORIG="$TARGET.orig"  # the first file that was there and is not ours: the image's, or the user's own; never overwritten
	LATER="$TARGET.orig-later"  # the last one that was put there after that
	FILE_URL="$URL/$NAME"
	PLUGIN_TARGET="$ROOT/etc/enigma2/$NAME"  # where the plugin installs its lists, with its state next to them
	PLUGIN_STATE="$ROOT/etc/enigma2/channellistsupdate/state.json"
	PLUGIN_OWN="$ROOT/etc/enigma2/channellistsupdate/$NAME.own"  # the user's own list, as the plugin kept it ($PLUGIN_OWN-later: the last one)
}

# The sha1 of file $1 (the plugin keeps the sha1 of what it installed); empty without sha1sum or openssl.
sha1_of() {
	if have sha1sum; then
		sha1sum "$1" 2>/dev/null | awk '{ print $1 }'  # NOSONAR - the sha1 the plugin keeps of what it installed: change detection, not security
	elif have openssl; then
		openssl dgst -sha1 "$1" 2>/dev/null | awk '{ print $NF }'
	fi
}

# The list at TARGET was installed by this script or by the plugin (its state has the sha1 of the file as installed_sha).
installed_by_us() {
	installed_by_script || installed_by_plugin
}

# This script put the list there: its sha1 is in $SUM. An image without a tool for the sha1 has no $SUM: then the mark, .orig
# or backup next to the list says so.
installed_by_script() {
	[ -f "$TARGET" ] || return 1
	sha=$(sha1_of "$TARGET")
	if [ -f "$SUM" ] && [ -n "$sha" ]; then
		grep -qx "$sha" "$SUM"
	else
		[ -f "$MARK" ] || [ -f "$BAK" ] || { [ -f "$ORIG" ] && [ -z "$sha" ]; }
	fi
}

# remember_sum: the list at TARGET is one of this script. coming_sum: $DL will be, next to the one of before: after a power
# cut the list there is one of ours, whichever it is.
remember_sum() {
	sha=$(sha1_of "$TARGET")
	{ [ -n "$sha" ] && echo "$sha" > "$SUM"; } 2>/dev/null || rm -f "$SUM"
}

coming_sum() {
	sha=$(sha1_of "$DL")
	[ -z "$sha" ] || { echo "$sha" >> "$SUM"; } 2>/dev/null
}

installed_by_plugin() {
	[ "$TARGET" = "$PLUGIN_TARGET" ] && [ -f "$TARGET" ] && [ -f "$PLUGIN_STATE" ] || return 1
	sha=$(sha1_of "$TARGET")
	[ -n "$sha" ] && grep -q "\"installed_sha\": *\"$sha\"" "$PLUGIN_STATE"
}

# state_value KEY DEFAULT: the value of KEY in the state of the plugin for the list at TARGET, DEFAULT without that key;
# nothing when the plugin did not install that list. The state has one key per line.
state_value() {
	[ "$TARGET" = "$PLUGIN_TARGET" ] && [ -f "$TARGET" ] && [ -f "$PLUGIN_STATE" ] || return 0
	awk -v k=" \"$K\": {" -v sha="  \"installed_sha\": \"$(sha1_of "$TARGET")\"" -v key="  \"$1\": \"" -v none="$2" '
		index($0, k) == 1 { on = 1; next }
		on && /^ }/ { exit }
		on && index($0, sha) == 1 { ours = 1; value = none }
		on && ours && index($0, key) == 1 { value = substr($0, length(key) + 1); sub(/".*/, "", value) }
		END { print value }' "$PLUGIN_STATE"
}

# The choice the list at TARGET stands for: that of the state of the plugin when the plugin installed it (after this
# script, whose $SELECTION is then of an earlier list), else $SELECTION; none: all.
list_choice() {
	lc=$(state_value selection all)
	[ -n "$lc" ] || ! installed_by_script || lc=$(cat "$SELECTION" 2>/dev/null)
	echo "${lc:-all}"
}

# The numbers of the whole list, "networks transponders", at the last update of the list at TARGET, in the same way; nothing
# when they are not known. whole_now: those of the index of this run (as whole_counts of the plugin).
list_whole() {
	lw=$(state_value whole none)
	[ -n "$lw" ] || ! installed_by_script || lw=$(cat "$WHOLE" 2>/dev/null)
	echo "$lw" | grep -E '^[1-9][0-9]{0,8} [1-9][0-9]{0,8}$'
}

whole_now() {
	[ -n "$IDX" ] || return 0
	awk -v k="\"$K\": {" '
		function f(key,  p, s) { p = index($0, "\"" key "\": "); if (!p) return ""; s = substr($0, p + length(key) + 4); sub(/[,}].*/, "", s); return s }
		function now(key,  v) { v = f("current_" key); return v == "" ? f(key) : v }  # of a frozen list the plain one is of the frozen file
		index($0, k) == 1 { print now("networks") " " now("transponders"); exit }' "$IDX" | grep -E '^[1-9][0-9]{0,8} [1-9][0-9]{0,8}$'
}

# The file that restore puts back: the last one that was kept, or when that is there already the first one.
own_file() {
	if [ -f "$LATER" ] && ! cmp -s "$LATER" "$TARGET"; then echo "$LATER"
	elif [ -f "$ORIG" ]; then echo "$ORIG"
	fi
}

script_path() {
	case $0 in /*) echo "$0" ;; *) echo "$(cd "$(dirname "$0")" && pwd)/$(basename "$0")" ;; esac
}

# --- lists per country and position ---------------------------------------------------------------------------------

# The tenths of a position: 19.2e -> 192, 30w -> -300, -300 -> -300.
tenths_awk='function tenths(t,  w, e, v) { w = (t ~ /w$/); e = (t ~ /[ew]$/); sub(/[ew]$/, "", t); v = e ? t * 10 : t + 0; v = int(v + (v < 0 ? -0.5 : 0.5)); return w ? -v : v }'

# MIPS, or less than WEAK_MB (MemTotal rounded up to a power of two): weak.
box_strength() {
	arch=${SATUPD_ARCH:-$(uname -m 2>/dev/null)}
	case $arch in "$WEAK_ARCH"*) echo weak; return ;; esac
	awk -v weak="$WEAK_MB" -v arch="$arch" '/^MemTotal:/ { m = int($2 / 1024); n = 1; while (n < m) n *= 2
		if (m && n < weak) print "weak"; else if (arch ~ /^(arm|aarch)/ && n >= 1024) print "strong"; else print "middle"; f = 1; exit }
		END { if (!f) print "middle" }' "$MEMINFO" 2>/dev/null || echo middle
}

# The choice of kind $1 (small letters, no spaces): the option of that list, -c, the settings of that list, COUNTRIES=;
# else the default (auto; satellites: all, on a weak box auto).
choice_of() {
	v=""
	case $1 in
		satellites) for v in "$OPT_P" "$POSITIONS"; do [ -n "$v" ] && break; done
			if [ -z "$v" ]; then
				v=all
				[ "$(box_strength)" = weak ] && v=auto
			fi ;;
		cables) for v in "$OPT_CC" "$OPT_C" "$CABLE_COUNTRIES" "$COUNTRIES" auto; do [ -n "$v" ] && break; done ;;
		atsc) v=all ;;  # no parts: always the full list
		*) for v in "$OPT_TC" "$OPT_C" "$TERRESTRIAL_COUNTRIES" "$COUNTRIES" auto; do [ -n "$v" ] && break; done ;;
	esac
	echo "$v" | tr 'ABCDEFGHIJKLMNOPQRSTUVWXYZ' 'abcdefghijklmnopqrstuvwxyz' | tr -d ' \r'
}

# The parts of kind $1 in index $2, one per line, in the order of the index:
# code<TAB>group<TAB>alpha3<TAB>position<TAB>path<TAB>sha256<TAB>networks<TAB>transponders
index_rows() {
	awk -v k="\"kind\": \"$1\"" '
		function f(key,  p, s) { p = index($0, "\"" key "\": "); if (!p) return ""; s = substr($0, p + length(key) + 4)
			if (substr(s, 1, 1) == "\"") { s = substr(s, 2); return substr(s, 1, index(s, "\"") - 1) }
			sub(/[,}].*/, "", s); return s }
		index($0, k) == 2 { print f("code") "\t" f("group") "\t" f("alpha3") "\t" f("position") "\t" f("path") "\t" f("sha256") "\t" f("networks") "\t" f("transponders") }' "$2"
}

# The value list of a key of a line of the index: "nl": ["be", "de"] in the line "neighbours" -> be de.
index_list() {
	awk -v key="\"$2\": [" 'index($0, "\"neighbours\": {") == 1 { p = index($0, key); if (!p) exit; s = substr($0, p + length(key))
		s = substr(s, 1, index(s, "]") - 1); gsub(/[" ]/, "", s); gsub(/,/, " ", s); print s; exit }' "$1"
}

# index_has_lines FILE: the index has the layout of the results, one part per line, as the functions above read it.
index_has_lines() {
	grep -q '^{"format": 1,' "$1" 2>/dev/null && grep -q '^"parts": \[$' "$1"
}

# index_lines FILE: an index in any other layout of JSON (on one line, as the plugin kept it; indented; the keys in
# another order; \u escapes) in the layout of the results, one part per line. Nothing when it is no whole index of
# format 1. The text between two quotes is one record of awk, so also one line of 200 KB is read in short pieces.
# LC_ALL=C: bytes in every awk.
index_lines() {
	LC_ALL=C awk '
		function hex(s,  i, v, d) { v = 0; for (i = 1; i <= 4; i++) { d = index("0123456789abcdef", tolower(substr(s, i, 1))); if (!d || length(s) < i) return -1; v = v * 16 + d - 1 } return v }
		function utf8(c) {
			if (c < 128) return sprintf("%c", c)
			if (c < 2048) return sprintf("%c%c", 192 + int(c / 64), 128 + c % 64)
			if (c < 65536) return sprintf("%c%c%c", 224 + int(c / 4096), 128 + int(c / 64) % 64, 128 + c % 64)
			return sprintf("%c%c%c%c", 240 + int(c / 262144), 128 + int(c / 4096) % 64, 128 + int(c / 64) % 64, 128 + c % 64)
		}
		# the text of a string as the results write it: only a quote, a backslash and control characters are escaped
		function plain(s,  o, p, e, c, low, n) {
			o = ""
			while ((p = index(s, "\\")) > 0) {
				o = o substr(s, 1, p - 1); e = substr(s, p + 1, 1); n = 2
				if (e == "/") o = o "/"
				else if (e != "u") o = o "\\" e
				else {
					n = 6; c = hex(substr(s, p + 2, 4))
					if (c >= 55296 && c < 56320 && substr(s, p + 6, 2) == "\\u") {
						low = hex(substr(s, p + 8, 4))
						if (low >= 56320 && low < 57344) { c = 65536 + (c - 55296) * 1024 + low - 56320; n = 12 }
					}
					if (c < 32 || (c >= 55296 && c < 57344)) o = o substr(s, p, 6)
					else if (c == 34 || c == 92) o = o "\\" utf8(c)
					else o = o utf8(c)
				}
				s = substr(s, p + n)
			}
			return o s
		}
		# at a key: of the index itself, of "lists" or of a part
		function level() { return depth == 1 || (depth == 2 && top == "lists") || (depth == 3 && top == "parts") }
		function end_value() {
			if (depth == 1) { if (top != "") have[top] = value }
			else if (depth == 2) { if (name != "") list[++lists] = "\"" name "\": " value; name = "" }
			else if (name != "") { if (!(name in part)) order[++names] = name; part[name] = value; name = "" }
			value = ""
		}
		function end_part(  i, k, s) {
			s = ""
			for (i = 1; i <= known; i++) if (fixed[i] in part) { s = s ", \"" fixed[i] "\": " part[fixed[i]]; delete part[fixed[i]] }
			for (i = 1; i <= names; i++) { k = order[i]; if (k in part) { s = s ", \"" k "\": " part[k]; delete part[k] } }
			names = 0
			parts_of[++parts] = "{" substr(s, 3) "}"
		}
		function sign(c) {
			if (c == "{" || c == "[") {
				depth++; iskey = (c == "{")
				if (!(depth == 1 || (depth == 2 && (top == "lists" || top == "parts")) || (depth == 3 && top == "parts"))) value = value c
			} else if (c == "}" || c == "]") {
				if (depth == 3 && top == "parts") { end_value(); end_part() }
				else if (depth == 2 && top == "lists") end_value()
				else if (depth == 1) { end_value(); whole = 1 }
				else if (!(depth == 2 && top == "parts")) value = value c
				depth--; iskey = 0
			} else if (c == ",") {
				iskey = 1
				if (level()) end_value()
				else if (!(depth == 2 && top == "parts")) value = value ", "
			} else {
				iskey = 0
				if (!level()) value = value ": "
			}
		}
		BEGIN { RS = "\""; known = split("kind code group name alpha3 position path sha256 bytes networks transponders", fixed, " ") }
		quoted {
			text = text $0
			for (n = 0; n < length($0) && substr($0, length($0) - n, 1) == "\\"; n++) ;
			if (n % 2) { text = text "\""; next }  # an escaped quote: the string goes on
			quoted = 0
			text = plain(text)
			if (!(iskey && level())) value = value "\"" text "\""
			else if (depth == 1) top = text
			else name = text
			next
		}
		{
			for (i = 1; i <= length($0); i++) {
				c = substr($0, i, 1)
				if (index("{}[],:", c)) sign(c)
				else if (c !~ /[ \t\r\n]/) value = value c
			}
			quoted = 1; text = ""
		}
		END {
			if (!whole || depth || have["format"] != "1" || !("parts" in have)) exit
			print "{\"format\": 1, \"created\": " have["created"] ", \"merge\": " have["merge"] ","
			print "\"lists\": {"
			for (i = 1; i <= lists; i++) print list[i] (i < lists ? "," : "")
			print "},"
			print "\"parts\": ["
			for (i = 1; i <= parts; i++) print parts_of[i] (i < parts ? "," : "")
			print "],"
			print "\"zones\": " (have["zones"] == "" ? "{}" : have["zones"]) ","
			print "\"neighbours\": " (have["neighbours"] == "" ? "{}" : have["neighbours"])
			print "}"
		}' "$1"
}

# load_index FILE: the index of the lists (index.json next to them), checked against their SHA256SUMS, as $IDX (FILE);
# empty when the source has none (or it does not match).
load_index() {
	IDX=$1
	rm -f "$IDX" "$IDX.sums"
	if [ -n "$SOURCE" ]; then
		[ -f "$SOURCE/index.json" ] || { IDX=""; return; }
		head_bytes "$INDEX_BYTES" "$SOURCE/index.json" > "$IDX"
		head_bytes "$SUMS_BYTES" "$SOURCE/SHA256SUMS" > "$IDX.sums" 2>/dev/null
	else
		fetch_quiet "$URL/index.json" "$IDX" "$INDEX_BYTES" || { rm -f "$IDX"; IDX=""; return; }
		fetch_quiet "$URL/SHA256SUMS" "$IDX.sums" "$SUMS_BYTES" || rm -f "$IDX.sums"
	fi
	want=$(sums_line "$IDX.sums" index.json)
	have=$(sha256_of "$IDX")
	rm -f "$IDX.sums"
	if [ -n "$want" ] && [ "$have" = "$want" ] && ! index_has_lines "$IDX"; then
		index_lines "$IDX" > "$IDX.lines"
		mv -f "$IDX.lines" "$IDX"
	fi
	if [ -z "$want" ] || [ "$have" != "$want" ] || ! index_has_lines "$IDX"; then
		rm -f "$IDX"
		IDX=""
	fi
}

# The XML form of a name, as it is in the lists ("&" is "&amp;").
xml_name() {
	printf '%s\n' "$1" | sed 's/&/\&amp;/g; s/"/\&quot;/g; s/</\&lt;/g; s/>/\&gt;/g'
}

# xml_name_in NAME FILE: the XML form of a name as the bytes FILE has for it. Our lists and enigma2's settings are UTF-8,
# but the list of an image may have one byte per character (the cables.xml of OpenATV declares iso-8859-1): there the
# name is converted, not the file (no iconv on a box). LC_ALL=C: bytes in every awk. A character the encoding does not
# have stays as it is, so it is not found.
xml_name_in() {
	enc=$(head -n 1 "$2" 2>/dev/null | LC_ALL=C sed -n "s/.*encoding[[:space:]]*=[[:space:]]*[\"']\([A-Za-z0-9-]*\)[\"'].*/\1/p")
	enc=$(lower "$enc")
	case $enc in
		iso-8859-1|iso-8859-15|windows-1252) ;;
		*) xml_name "$1"; return ;;
	esac
	NAME8=$(xml_name "$1") LC_ALL=C awk -v enc="$enc" '
		function utf8(c) {
			if (c < 2048) return sprintf("%c%c", 192 + int(c / 64), 128 + c % 64)
			return sprintf("%c%c%c", 224 + int(c / 4096), 128 + int(c / 64) % 64, 128 + c % 64)
		}
		# list: "character:byte ..." where the encoding differs from iso-8859-1
		function differ(list,   n, i, a, b) {
			n = split(list, a, " ")
			for (i = 1; i <= n; i++) { split(a[i], b, ":"); if (b[2] > 159) delete byte[utf8(b[2])] }
			for (i = 1; i <= n; i++) { split(a[i], b, ":"); byte[utf8(b[1])] = sprintf("%c", b[2] + 0) }
		}
		BEGIN {
			for (i = 160; i < 256; i++) byte[utf8(i)] = sprintf("%c", i)
			if (enc == "iso-8859-15") differ("8364:164 352:166 353:168 381:180 382:184 338:188 339:189 376:190")
			if (enc == "windows-1252") differ("8364:128 8218:130 402:131 8222:132 8230:133 8224:134 8225:135 710:136 8240:137 352:138 8249:139 338:140 381:142 8216:145 8217:146 8220:147 8221:148 8226:149 8211:150 8212:151 732:152 8482:153 353:154 8250:155 339:156 382:158 376:159")
			s = ENVIRON["NAME8"]
			for (p = 1; p <= length(s); p += n) {
				for (n = 3; n > 1; n--) if (substr(s, p, n) in byte) break
				c = substr(s, p, n)
				if (n > 1) c = byte[c]
				out = out c
			}
			print out }'
}

# The regions (terrestrial), providers (cables) or lists (atsc) set in a tuner, one per line, from enigma2's settings
# (both forms of the keys: OpenATV dvbt./dvbc./atsc., OpenPLi and older none/cable.).
tuner_names() {
	[ -r "$SETTINGS" ] || return 0
	if [ "$1" = terrestrial ]; then
		sed -n 's/^config\.Nims\.[0-9]*\.dvbt\.terrestrial=//p; s/^config\.Nims\.[0-9]*\.terrestrial=//p' "$SETTINGS"
	elif [ "$1" = atsc ]; then
		sed -n 's/^config\.Nims\.[0-9]*\.atsc\.atsc=//p; s/^config\.Nims\.[0-9]*\.atsc=//p' "$SETTINGS"
	else
		sed -n 's/^config\.Nims\.[0-9]*\.dvbc\.scan_provider=//p; s/^config\.Nims\.[0-9]*\.cable\.scan_provider=//p' "$SETTINGS"
	fi | tr -d '\r' | awk 'NF && !seen[$0]++'
}

# The time zone of the box: /etc/timezone, the link /etc/localtime, enigma2's setting.
box_timezone() {
	tz=$(head -n 1 "$ROOT/etc/timezone" 2>/dev/null | tr -d ' \r')
	[ -n "$tz" ] || tz=$(readlink "$ROOT/etc/localtime" 2>/dev/null | sed -n 's|.*zoneinfo/||p')
	[ -n "$tz" ] || tz=$(sed -n 's/^config\.timezone\.val=//p' "$SETTINGS" 2>/dev/null | tr -d '\r' | tail -n 1)
	echo "$tz"
}

# The country of the time zone: zone.tab, else the zones of the index; small letters.
zone_country() {
	[ -n "$1" ] || return 0
	c=$(awk -v z="$1" '!/^#/ && $3 == z { split($1, a, ","); print tolower(a[1]); exit }' "$ROOT/usr/share/zoneinfo/zone.tab" 2>/dev/null)
	[ -n "$c" ] || [ -z "$IDX" ] || c=$(awk -v z="\"$1\": \"" 'index($0, "\"zones\": {") == 1 { p = index($0, z); if (p) print substr($0, p + length(z), 2); exit }' "$IDX")
	echo "$c"
}

# --- the table of names of the results: old name -> the name a region or provider has now

# has_regions: $K has regions or providers that can get another name (atsc.xml keeps the names of its lists).
has_regions() {
	[ "$K" = cables ] || [ "$K" = terrestrial ]
}

# in_list NAME FILE: the list has a region or provider with that name.
in_list() {
	LC_ALL=C grep -qF " name=\"$(xml_name_in "$1" "$2")\"" "$2" 2>/dev/null
}

# The table of $K as $TABLE (once per list), checked against the SHA256SUMS at the top of the results; empty when the
# source has none: then nothing is looked up.
TABLE=""
TABLE_TRIED=""
load_table() {
	[ "$TABLE_TRIED" != "$K" ] || return 0
	TABLE_TRIED=$K
	TABLE=""
	base=$URL
	[ -z "$SOURCE" ] || base=$SOURCE
	case ${base%/} in */formats/enigma2) base=${base%/}; base=${base%/formats/enigma2} ;; *) return 0 ;; esac
	file="metadata/$K-region-map.json"
	rm -f "$DL.table" "$DL.tsums"
	if [ -n "$SOURCE" ]; then
		[ -f "$base/$file" ] && head_bytes "$TABLE_BYTES" "$base/$file" > "$DL.table"
		[ -f "$base/SHA256SUMS" ] && head_bytes "$SUMS_BYTES" "$base/SHA256SUMS" > "$DL.tsums"
	else
		fetch_quiet "$base/$file" "$DL.table" "$TABLE_BYTES" && fetch_quiet "$base/SHA256SUMS" "$DL.tsums" "$SUMS_BYTES"
	fi
	want=$(sums_line "$DL.tsums" "$file")
	have=$(sha256_of "$DL.table" 2>/dev/null)
	rm -f "$DL.tsums"
	if [ -n "$want" ] && [ "$have" = "$want" ] && grep -q '^[[:space:]]*"format": 1,' "$DL.table"; then
		TABLE=$DL.table
	else
		[ ! -s "$DL.table" ] || log "note: the table of names of $NAME does not match its checksum or format: not used"
		rm -f "$DL.table"
	fi
}

# table_row NAME: "kind<TAB>country (small letters)<TAB>new name" of an old name; nothing when the table does not have
# it. The table has one row per line; its first new name is the likeliest. The country is that of the new region: the
# lists of the images have a few providers under another country.
table_row() {
	[ -n "$TABLE" ] || return 0
	WANT=$1 awk '
		function str(s,  o, i, c) { o = ""; for (i = 1; i <= length(s); i++) { c = substr(s, i, 1); if (c == "\"") return o; if (c == "\\") c = substr(s, ++i, 1); o = o c } return "" }
		function f(k,  p) { p = index($0, k); return p ? str(substr($0, p + length(k))) : "" }
		index($0, "{\"old\": \"") && f("{\"old\": \"") == ENVIRON["WANT"] { print f("\"kind\": \"") "\t" substr(f("\"likely\": \""), 1, 2) "\t" f("\"names\": [\""); exit }' "$TABLE"
}

# new_name NAME: the name of its region or provider in the list $DL, or nothing. A region that was split gets the
# list of the whole country (nobody can be asked here), as in the plugin.
new_name() {
	row=$(table_row "$1")
	[ -n "$row" ] || return 0
	to=$(printf '%s\n' "$row" | cut -f 3)
	if [ "$(printf '%s\n' "$row" | cut -f 1)" = 1:n ] && [ -n "$IDX" ]; then
		cc=$(printf '%s\n' "$row" | cut -f 2)
		a3=$(index_rows "$K" "$IDX" | awk -F '\t' -v c="$cc" '$1 == c && $2 == "country" { print $3; exit }')
		# the list of the channels in use: by its ID, or in a list without IDs by its name
		whole=$({ grep "<$ELEM .* id=\"$cc:in-use\"" "$DL" || grep "<$ELEM .*name=\"[^\"]*: \(all \)\{0,1\}channels in use[^\"]*\".*countrycode=\"$a3\"" "$DL"; } |
			sed -n 's/.* name="\([^"]*\)".*/\1/p' | head -n 1 |
			sed 's/&quot;/"/g; s/&lt;/</g; s/&gt;/>/g; s/&amp;/\&/g')
		[ -z "$a3" ] || [ -z "$whole" ] || to=$whole
	fi
	[ -z "$to" ] || ! in_list "$to" "$DL" || printf '%s\n' "$to"
}

# search_list_missing: a name set in a tuner that was in the list of before is not in $DL, under another name either, while
# only the short search list was taken: then it is one of the other search lists.
search_list_missing() {
	grep -q '^cables/_common-short\.xml ' "$DL.plan" || return 1
	while IFS= read -r name; do
		in_list "$name" "$DL" && continue
		load_table
		[ -n "$(new_name "$name")" ] || return 0
	done < "$DL.names"
	return 1
}

# find_names: the names set in a tuner that $DL does not have -> $DL.alias, "from<TAB>to" per line. A name the table does
# not know: refused when it was in the list of before and the list is one of chosen countries, else a note.
find_names() {
	: > "$DL.alias"
	tuner_names "$K" > "$DL.set"
	while IFS= read -r name; do
		in_list "$name" "$DL" && continue
		load_table
		to=$(new_name "$name")
		if [ -n "$to" ]; then
			printf '%s\t%s\n' "$name" "$to" >> "$DL.alias"
		elif [ "$PLAN" = parts ] && grep -qxF -e "$name" "$DL.names"; then
			fail "$NAME: '$name' is set in a tuner but not in the list put together"
		else
			log "note: '$name' is set in a tuner, but $NAME does not have it: choose it again in the tuner setup"
		fi
	done < "$DL.set"
}

# add_names: every region or provider of $DL.alias also under the name set in the tuner, right after itself.
add_names() {
	while IFS="$TAB" read -r from to; do
		log "'$from' (set in a tuner) is '$to' in this $NAME: the list has it under both names"
		FROM=$(xml_name "$from") TO=$(xml_name "$to") awk -v e="$ELEM" '
			{ print }
			index($0, "<" e " ") { on = 0; k = " name=\"" ENVIRON["TO"] "\""; p = index($0, k)
				if (p) { on = 1; copy = substr($0, 1, p - 1) " name=\"" ENVIRON["FROM"] "\"" substr($0, p + length(k)); next } }
			on { copy = copy "\n" $0 }
			on && index($0, "</" e ">") { print copy; on = 0 }' "$DL" > "$DL.with" || fail "could not add the names set in the tuners"
		mv -f "$DL.with" "$DL" || fail "could not add the names set in the tuners"
	done < "$DL.alias"
	nets=$(grep -c "<$ELEM " "$DL")
	tps=$(grep -c '<transponder' "$DL")
}

enigma2_runs() {
	case ${SATUPD_GUI:-} in yes) return 0 ;; no) return 1 ;; esac
	have pidof || return 0  # not known: as if it runs
	pidof enigma2 >/dev/null 2>&1
}

# set_name FROM TO: the tuners of $K set to FROM get TO in enigma2's settings (only while enigma2 is stopped); the other
# lines and the mode of the file stay.
set_name() {
	new="$SETTINGS.$TAG.$$"
	cp -p "$SETTINGS" "$new" 2>/dev/null && FROM=$1 TO=$2 awk -v k="$K" '
		{ line = $0; sub(/\r$/, "", line); p = index(line, "="); key = substr(line, 1, p - 1) }
		p && substr(line, p + 1) == ENVIRON["FROM"] && ((k == "terrestrial" && key ~ /^config\.Nims\.[0-9]+\.(dvbt\.)?terrestrial$/) ||
			(k == "cables" && key ~ /^config\.Nims\.[0-9]+\.(dvbc|cable)\.scan_provider$/)) { print key "=" ENVIRON["TO"]; next }
		{ print }' "$SETTINGS" > "$new" && [ -s "$new" ] && sync && mv -f "$new" "$SETTINGS" && return 0
	rm -f "$new"
	return 1
}

# keep_names: $DL.alias (from<TAB>to) as the names to set of $K in $NAMES_FILE, or set at once when enigma2 is stopped.
# What was done before stays for the way back.
keep_names() {
	state=todo
	if [ -s "$DL.alias" ] && ! enigma2_runs; then
		state="done"
		while IFS="$TAB" read -r from to; do
			if set_name "$from" "$to"; then log "tuner setting of $NAME: '$from' is now '$to'"; else state=todo; fi
		done < "$DL.alias"
	fi
	[ -f "$NAMES_FILE" ] || [ -s "$DL.alias" ] || return 0
	mkdir -p "$(dirname "$NAMES_FILE")" 2>/dev/null
	{ [ -f "$NAMES_FILE" ] && awk -F '\t' -v k="$K" -v a="$DL.alias" '
			BEGIN { while ((getline l < a) > 0) { split(l, x, "\t"); now[x[1]] = 1 } }
			$1 != k || ($4 == "done" && !($2 in now))' "$NAMES_FILE"
		awk -F '\t' -v k="$K" -v s="$state" '{ print k "\t" $1 "\t" $2 "\t" s }' "$DL.alias"; } > "$DL.keep"
	cmp -s "$DL.keep" "$NAMES_FILE" || copy_whole "$DL.keep" "$NAMES_FILE" || log "note: could not write $NAMES_FILE"
}

# names_back FILE: FILE is the list that goes back (restore, previous). A tuner whose name was changed for the list that
# leaves gets its name of before, when FILE has that one.
names_back() {
	has_regions && [ -f "$NAMES_FILE" ] || return 0
	DL="$TMPFS/channel-lists-update.names.$$"
	trap 'rm -f "$DL".*' EXIT
	: > "$DL.alias"
	tuner_names "$K" | while IFS= read -r name; do
		in_list "$name" "$1" && continue
		from=$(WANT=$name awk -F '\t' -v k="$K" '$1 == k && $3 == ENVIRON["WANT"] && $4 == "done" { print $2; exit }' "$NAMES_FILE")
		if [ -n "$from" ] && in_list "$from" "$1"; then
			printf '%s\t%s\n' "$name" "$from" >> "$DL.alias"
		else
			log "note: '$name' is set in a tuner, but the $NAME of before does not have it: choose it again in the tuner setup"
		fi
	done
	awk -F '\t' -v k="$K" '$1 != k' "$NAMES_FILE" > "$DL.left"
	copy_whole "$DL.left" "$NAMES_FILE"
	keep_names
}

# Kind $1 (cables, terrestrial): the countries of the names set in a tuner (found in the list on the box: its
# countrycode, through the alpha-3 codes of the index), one per line; the table of names goes first. The names found in $2
# (for the check).
tuner_countries() {
	current=$TARGET
	[ -f "$current" ] || current=$SYSTEM_FILE
	: > "$2"
	tuner_names "$1" | while IFS= read -r name; do
		cc=$(table_row "$name" | cut -f 2)
		if [ -n "$cc" ]; then
			printf '%s\n' "$name" >> "$2"
			echo "$cc"
			continue
		fi
		line=$(LC_ALL=C grep -F "name=\"$(xml_name_in "$name" "$current")\"" "$current" 2>/dev/null | head -n 1)
		[ -n "$line" ] || continue
		printf '%s\n' "$name" >> "$2"
		a3=$(printf '%s\n' "$line" | LC_ALL=C sed -n 's/.*countrycode="\([A-Za-z]*\)".*/\1/p')
		[ -n "$a3" ] || continue
		index_rows "$1" "$IDX" | awk -F '\t' -v a="$a3" '$3 == toupper(a) { print $1; exit }'
	done | awk '!seen[$0]++'
}

# The positions set in the tuners, one per line (tenths, west negative), or "rotor" for a positioner (every
# position): the tuners file of the plugin or the lite plugin, else enigma2's settings. In the settings, 3600 and 3601
# (automatic, nothing connected) are no positions, and a tuner that follows another one or is not used (configMode
# equal, loopthrough, satposdepends, nothing) has no dish of its own: what is left of its earlier setting is skipped.
tuner_positions() {
	if [ -f "$TUNERS_FILE" ]; then
		awk '/^-?[0-9]+$/ { p = $1 + 0; if (p >= 3600 || p < -1800) next; if (p > 1800) p -= 3600; print p }
			/^rotor/ { print "rotor" }' "$TUNERS_FILE"
		return
	fi
	[ -r "$SETTINGS" ] || return 0
	tr -d '\r' < "$SETTINGS" | awk -F= '
		{ split($1, k, "."); n = k[3]; line[NR] = $0 }
		$1 ~ /^config\.Nims\.[0-9]+\.(dvbs\.)?configMode$/ && $2 ~ /^(nothing|equal|loopthrough|satposdepends)$/ { idle[n] = 1 }
		END { for (i = 1; i <= NR; i++) { split(line[i], f, "="); split(f[1], k, "."); if (!(k[3] in idle)) print line[i] } }' | awk -F= '
		$1 ~ /^config\.Nims\.[0-9]+\.(dvbs\.)?diseqc[ABCD]$/ && $2 ~ /^-?[0-9]+$/ { p = $2 + 0; if (p >= 3600) next; if (p > 1800) p -= 3600; print p }
		$1 ~ /^config\.Nims\.[0-9]+\.(dvbs\.)?advanced\.sat\.[0-9]+\.lnb$/ && $2 != "0" { n = split($1, a, "."); p = a[n - 1] + 0
			if (p > 3600) print "rotor"; else { if (p > 1800) p -= 3600; print p } }
		$1 ~ /^config\.Nims\.[0-9]+\.(dvbs\.)?diseqcMode$/ && $2 ~ /^positioner/ { print "rotor" }
		$1 ~ /\.advanced\.lnb\.[0-9]+\.diseqcMode$/ && $2 == "1_2" { print "rotor" }' | awk '!seen[$0]++'
}

# plan_lists: the parts of $K by the choice, from the index $IDX. Sets PLAN (all or parts), SEL_KEY (the choice in
# $TARGET.$TAG.selection), EXP_NETS and EXP_TPS (the counts of the index) and writes the parts to $DL.plan (path, sha256
# per line) and the names that must be in the list to $DL.names. PLAN_WHY: where the choice comes from.
plan_lists() {
	PLAN=all; SEL_KEY=all; PLAN_WHY=""; EXP_NETS=""; EXP_TPS=""; FROM_TUNER=""
	: > "$DL.plan"; : > "$DL.names"
	choice=$(choice_of "$K")
	valid_choice "$K" "$choice" || { log "note: '$choice' is no valid choice for $NAME; all"; choice=all; }
	if [ -z "$IDX" ]; then
		[ "$choice" = all ] && return 0
		# The default source always has an index: that it can not be read now is no reason to put the list of every
		# country on a box that takes those of one (as in the plugin).
		[ "$URL" = "$DEFAULT_URL" ] && [ -z "$SOURCE" ] &&
			fail "index.json of the lists could not be read or does not match SHA256SUMS: $NAME not updated, try again later (-c all -p all takes the full lists)"
		log "note: the lists have no index of their parts (index.json): the full $NAME"
		return 0
	fi
	index_rows "$K" "$IDX" > "$DL.rows"
	if [ "$choice" = all ]; then
		frozen=$(awk -v k="\"$K\": {" 'index($0, k) == 1 && index($0, "\"frozen\": true") { print "yes" }' "$IDX")
		[ "$frozen" = yes ] || return 0
		awk -F '\t' '$2 == "common" || $2 == "country" || $2 == "position"' "$DL.rows" > "$DL.sel"
		PLAN_WHY="the full $NAME is frozen: put together from its parts"
	elif [ "$K" = satellites ]; then
		tuner_positions > "$DL.tun"
		want=""
		if [ "$choice" = auto ]; then
			if grep -q rotor "$DL.tun" || ! grep -q . "$DL.tun"; then
				log "note: ${NAME}: $(if grep -q rotor "$DL.tun"; then echo "a positioner"; else echo "the positions of the tuners are unknown"; fi): all satellites"
				return 0
			fi
			PLAN_WHY="set in the tuners"
		else
			want=$choice
			PLAN_WHY="chosen"
		fi
		awk -F '\t' -v want="$want" -v tun="$DL.tun" "$tenths_awk"'
			BEGIN { while ((getline l < tun) > 0) if (l ~ /^-?[0-9]+$/) need[l + 0] = 1
				if (want ~ /^[0-9.]+[ew]-[0-9.]+[ew]$/) { split(want, r, "-"); lo = tenths(r[1]); hi = tenths(r[2]); if (lo > hi) { t = lo; lo = hi; hi = t }; range = 1 }
				else if (want != "") { n = split(want, w, ","); for (i = 1; i <= n; i++) need[tenths(w[i])] = 1 } }
			$2 == "position" && (($4 + 0) in need || (range && $4 + 0 >= lo && $4 + 0 <= hi))' "$DL.rows" > "$DL.sel"
	else
		[ -z "$(tuner_names "$K")" ] || load_table
		tuner_countries "$K" "$DL.names" > "$DL.need"
		if [ "$choice" = auto ]; then
			if grep -q . "$DL.need"; then
				PLAN_WHY="set in the tuners"
			else
				c=$(zone_country "$(box_timezone)")
				if [ -z "$c" ] || ! awk -F '\t' -v c="$c" '$2 == "country" && $1 == c { f = 1 } END { exit !f }' "$DL.rows"; then
					log "note: ${NAME}: $(if [ -n "$c" ]; then echo "no list of $(echo "$c" | tr 'abcdefghijklmnopqrstuvwxyz' 'ABCDEFGHIJKLMNOPQRSTUVWXYZ') in the results"; else echo "no country found (no tuner setting, no time zone)"; fi): all countries (choose with -c)"
					return 0
				fi
				echo "$c" > "$DL.need"
				PLAN_WHY="the time zone of the box"
			fi
			want=""
		else
			want=$choice
			PLAN_WHY="chosen"
		fi
		short=$(awk -F '\t' '$2 == "common-short" { print "yes"; exit }' "$DL.rows")
		ext=$( { [ -n "$OPT_X" ] || [ "$ALL_SEARCH" = 1 ] || [ "$SEARCH_LISTS" = extended ]; } && echo yes)
		common=common
		[ "$K" = cables ] && [ "$short" = yes ] && [ "$ext" != yes ] && common="common-short"
		awk -F '\t' -v want=",$want," -v need="$DL.need" -v common="$common" '
			BEGIN { while ((getline l < need) > 0) n[l] = 1 }
			$2 == common || ($2 == "country" && (index(want, "," $1 ",") || ($1 in n)))' "$DL.rows" > "$DL.sel"
		for c in $(echo "$want" | tr ',' ' '); do
			awk -F '\t' -v c="$c" '$2 == "country" && $1 == c { f = 1 } END { exit !f }' "$DL.rows" ||
				log "note: ${NAME}: no list of $(echo "$c" | tr 'abcdefghijklmnopqrstuvwxyz' 'ABCDEFGHIJKLMNOPQRSTUVWXYZ') in the results"
		done
		extra=$(awk -v want=",$want," '$0 != "" && !index(want, "," $0 ",")' "$DL.need" | tr '\n' ' ')
		[ -z "$want" ] || [ -z "$extra" ] || log "note: ${NAME}: also $(echo "$extra" | tr 'abcdefghijklmnopqrstuvwxyz' 'ABCDEFGHIJKLMNOPQRSTUVWXYZ')(set in a tuner)"
		[ -z "$want" ] || FROM_TUNER=$extra  # the countries in the list that come from a tuner, not from the choice
	fi
	if ! awk -F '\t' '$2 == "country" || $2 == "position" { f = 1 } END { exit !f }' "$DL.sel"; then
		log "note: ${NAME}: nothing of the choice in the results: all"
		return 0
	fi
	PLAN=parts
	awk -F '\t' '{ print $5 " " $6 }' "$DL.sel" > "$DL.plan"
	EXP_NETS=$(awk -F '\t' '{ s += $7 } END { print s + 0 }' "$DL.sel")
	EXP_TPS=$(awk -F '\t' '{ s += $8 } END { print s + 0 }' "$DL.sel")
	if [ "$choice" = all ]; then SEL_KEY=all; else SEL_KEY=$(awk -F '\t' '{ printf "%s%s", (NR > 1 ? "," : ""), $1 }' "$DL.sel"); fi
}

# fetch_parts: the parts of $DL.plan into $DL, each checked against its checksum, put together (the head and the root
# of the first, the elements of every part, the closing root), streaming with awk. Returns 1 for a part that does not match
# (MISMATCH says which).
fetch_parts() {
	n=0
	: > "$DL"
	while read -r path sha; do
		n=$((n + 1))
		part="$DL.part"
		if [ -n "$SOURCE" ]; then
			head_bytes $((MAX_BYTES + 1)) "$SOURCE/$path" > "$part" || fail "cannot read $SOURCE/$path"
		else
			fetch "$URL/$path" "$part" "$MAX_BYTES"
		fi
		got=$(sha256_of "$part")
		[ -n "$got" ] || fail "no sha256sum or openssl on this image: the parts of the lists can not be checked; use -c all -p all"
		[ "$got" = "$sha" ] || { MISMATCH="$path does not match index.json of the results"; return 1; }
		if [ "$n" = 1 ]; then
			awk -v r="$ROOT_TAG" '{ print } $0 == "<" r ">" { exit }' "$part" >> "$DL"
		fi
		awk -v r="$ROOT_TAG" '$0 == "</" r ">" { b = 0 } b { print } $0 == "<" r ">" { b = 1 }' "$part" >> "$DL"
		rm -f "$part"
	done < "$DL.plan"
	echo "</$ROOT_TAG>" >> "$DL"
	if [ -n "$FROM_TUNER" ]; then
		# -c nl with a Belgian region in a tuner: "_common nl (chosen), be (from the tuner)"
		log "put together from $n parts: $(awk -F '\t' -v t=" $FROM_TUNER " -v why="$PLAN_WHY" '
			index(t, " " $1 " ") { o = o so $1; so = " "; next } { c = c sc $1; sc = " " }
			END { printf "%s (%s), %s (from the tuner)", c, why, o }' "$DL.sel")"
	else
		log "put together from $n parts: $(awk -F '\t' '{ printf "%s%s", (NR > 1 ? " " : ""), $1 }' "$DL.sel")${PLAN_WHY:+ ($PLAN_WHY)}"
	fi
}

# The countries of kind $1 with names and counts, from the index.
list_countries() {
	index_rows "$1" "$IDX" | awk -F '\t' -v k="$1" -v idx="$IDX" '$2 == "country" {
		n = $1; name = ""
		while ((getline l < idx) > 0) if (index(l, "\"kind\": \"" k "\", \"code\": \"" n "\"")) { p = index(l, "\"name\": \""); s = substr(l, p + 9); name = substr(s, 1, index(s, "\"") - 1); break }
		close(idx); printf "%s  %-28s %6d %s\n", n, name, $7, (k == "cables" ? "providers" : "regions") }'
}

# --- cron, uncron ---------------------------------------------------------------------------------------------------

# An option value for the crontab line: no spaces, quotes or % (cron reads % as a new line).
cron_value() {
	case $2 in
		*[[:space:]]*|*%*|*\"*|*\'*|*\\*) usage_error "$1 can not go into the cron line (spaces, quotes or %): put it in $CONF instead" ;;
	esac
}

CRON_MISSING="not available on this image (no crontab command, as on VTi)"

if [ "$CMD" = cron ] || [ "$CMD" = uncron ]; then
	if ! have "$CRONTAB"; then
		# VTi has no crontab and no crond: nothing to install or remove. Not an error: run the script by hand (or from a
		# timer of the image) instead.
		log "cron: $CRON_MISSING; nothing changed. Run $(basename "$0") by hand to update the lists"
		exit 0
	fi
	# The job of this script is found by its marker (cron_lines); the other lines stay as they are. Read before the
	# crontab is written.
	self=$(script_path)
	mine=$(cron_lines mine "$self")
	current=$(cron_lines others "$self")
	if [ "$CMD" = uncron ]; then
		if [ -z "$mine" ]; then
			log "no weekly job of this script in the crontab: nothing removed"
			exit 0
		fi
		printf '%s\n' "$current" | grep -v '^$' | crontab_write || exit 1  # crontab_write runs in the subshell of the pipe: its fail ends only that
		log "weekly job removed: $mine"
		exit 0
	fi
	# A fixed random moment per box (once, at install): any day, between 01:00 and 06:00, so that not every box asks
	# GitHub at the same minute.
	moment=$(awk 'BEGIN { srand(); m = int(rand() * 300); printf "%d %d %d", m % 60, 1 + int(m / 60), int(rand() * 7) }' 2>/dev/null)
	# shellcheck disable=SC2086  # split into minute, hour and day on purpose
	set -- $moment
	case "$1:$2:$3" in *[!0-9:]*|::*|*::*|:*) set -- 17 4 0 ;; esac
	# The options of this command line that change what a run does; auto (no -l) decides again at every run, so a
	# tuner added later is followed. The settings file is read at every run anyway.
	opts="-q"
	[ -n "$OPT_L" ] && { cron_value -l "$OPT_L"; opts="$opts -l $OPT_L"; }
	[ -n "$OPT_U" ] && { cron_value -u "$OPT_U"; opts="$opts -u $OPT_U"; }
	[ -n "$OPT_D" ] && { cron_value -d "$OPT_D"; opts="$opts -d $OPT_D"; }
	[ -n "$OPT_C" ] && { cron_value -c "$OPT_C"; opts="$opts -c $OPT_C"; }
	[ -n "$OPT_CC" ] && { cron_value -C "$OPT_CC"; opts="$opts -C $OPT_CC"; }
	[ -n "$OPT_TC" ] && { cron_value -T "$OPT_TC"; opts="$opts -T $OPT_TC"; }
	[ -n "$OPT_P" ] && { cron_value -p "$OPT_P"; opts="$opts -p $OPT_P"; }
	[ -n "$OPT_X" ] && opts="$opts -e"
	[ "$INSECURE" = 1 ] && opts="$opts -k"
	[ "$FORCE" = 1 ] && log "note: -f is not put in the cron job (a large change waits for a run by hand)"
	job="$1 $2 * * $3 $self $opts # $CRON_MARK"
	{ printf '%s\n' "$current" | grep -v '^$'; echo "$job"; } | crontab_write || exit 1  # crontab_write runs in the subshell of the pipe: its fail ends only that
	log "weekly job installed: $job"
	exit 0
fi

# --- status ---------------------------------------------------------------------------------------------------------

yes_no() { if has_tuner "$1"; then echo yes; else echo no; fi; }

# atsc.xml matters on this box: a tuner for it, or a list this script installed (-l atsc). Else it is not mentioned.
atsc_here() {
	has_tuner atsc && return 0
	set_kind atsc
	[ -f "$MARK" ] || [ -f "$ORIG" ] || [ -f "$BAK" ]
}

if [ "$CMD" = status ]; then
	echo "image: $KIND_TEXT; the lists go to $LISTS_DIR"
	if tuners_known; then
		echo "tuners ($NIM): satellite $(yes_no satellites), cable $(yes_no cables), terrestrial $(yes_no terrestrial)$(has_tuner atsc && echo ", $(tuner_word atsc) yes")"
	else
		echo "tuners: unknown ($NIM can not be read)"
	fi
	# shellcheck disable=SC2086  # CHOSEN is a list of words
	set -- $CHOSEN
	echo "update handles ($LISTS): ${*:-nothing}"
	[ -n "$AUTO_NOTE" ] && echo "note: $AUTO_NOTE"
	for k in satellites cables terrestrial $(atsc_here && echo atsc); do
		set_kind "$k"
		if installed_by_script; then
			line="$TARGET, written by this script ($(grep -c '<transponder' "$TARGET") transponders"
			[ -f "$BAK" ] && line="$line; previous version $BAK"
			back=$(own_file)
			[ -n "$back" ] && line="$line; restore puts back $back"
			echo "$NAME: $line)"
		elif [ -f "$TARGET" ]; then
			echo "$NAME: $TARGET, not written by this script"
		elif [ -f "$SYSTEM_FILE" ]; then
			echo "$NAME: the image's $SYSTEM_FILE"
		else
			echo "$NAME: none"
		fi
	done
	if have "$CRONTAB"; then
		job=$(cron_lines mine "$(script_path)")
		echo "cron: ${job:-no weekly job (install it with: $(basename "$0") cron)}"
	else
		echo "cron: $CRON_MISSING"
	fi
	echo "lists: satellites $(choice_of satellites), cables $(choice_of cables), terrestrial $(choice_of terrestrial) (box: $(box_strength); details: $(basename "$0") suggest)"
	if [ -n "$SOURCE" ]; then echo "source: $SOURCE; log: $LOG"; else echo "source: $URL; log: $LOG"; fi
	exit 0
fi

# --- proposal, suggest, countries ------------------------------------------------------------------------------------

# proposal: for the lite plugin, without a download: per list "kind<TAB>choice<TAB>proposal<TAB>border area<TAB>countries
# (code=name;...)<TAB>tuner" (tuner: yes or no, empty when the tuners are unknown); satellites: the positions of the
# tuners as the proposal, "rotor" for a positioner. Then "search<TAB>short or extended": the search lists for cable.

# Before the first update there is no index: first_index then writes one with only the countries of Europe, by the code that
# cables.xml and terrestrial.xml name them with, and their time zones (TIMEZONES and NEIGHBOURS of the plugin's countries.py).
FIRST_COUNTRIES="
AND=ad ALB=al ARM=am AUT=at ALA=ax AZE=az BIH=ba BEL=be BGR=bg BLR=by CHE=ch CYP=cy CZE=cz DEU=de DNK=dk EST=ee EGY=eg
ESP=es FIN=fi FRO=fo FRA=fr GBR=gb GEO=ge GGY=gg GIB=gi GRC=gr HRV=hr HUN=hu IRL=ie ISR=il IMN=im ISL=is ITA=it JEY=je
JOR=jo LBN=lb LIE=li LTU=lt LUX=lu LVA=lv MCO=mc MDA=md MNE=me MKD=mk MLT=mt NLD=nl NOR=no POL=pl PSE=ps PRT=pt ROU=ro
SRB=rs RUS=ru SWE=se SVN=si SVK=sk SMR=sm TUR=tr UKR=ua VAT=va
"
FIRST_ZONES="
Europe/Amsterdam=nl Europe/Brussels=be Europe/Luxembourg=lu Europe/Berlin=de Europe/Busingen=de Europe/Vienna=at
Europe/Zurich=ch Europe/Vaduz=li Europe/Paris=fr Europe/Monaco=mc Europe/London=gb Europe/Dublin=ie
Europe/Isle_of_Man=im Europe/Jersey=je Europe/Guernsey=gg Europe/Madrid=es Atlantic/Canary=es Africa/Ceuta=es
Europe/Andorra=ad Europe/Gibraltar=gi Europe/Lisbon=pt Atlantic/Madeira=pt Atlantic/Azores=pt Europe/Rome=it
Europe/San_Marino=sm Europe/Vatican=va Europe/Malta=mt Europe/Copenhagen=dk Atlantic/Faroe=fo Europe/Stockholm=se
Europe/Oslo=no Europe/Helsinki=fi Europe/Mariehamn=ax Atlantic/Reykjavik=is Europe/Warsaw=pl Europe/Prague=cz
Europe/Bratislava=sk Europe/Budapest=hu Europe/Ljubljana=si Europe/Zagreb=hr Europe/Sarajevo=ba Europe/Belgrade=rs
Europe/Podgorica=me Europe/Skopje=mk Europe/Tirane=al Europe/Athens=gr Europe/Sofia=bg Europe/Bucharest=ro
Europe/Chisinau=md Europe/Kiev=ua Europe/Kyiv=ua Europe/Minsk=by Europe/Moscow=ru Europe/Vilnius=lt Europe/Riga=lv
Europe/Tallinn=ee Europe/Nicosia=cy Asia/Nicosia=cy Europe/Istanbul=tr Asia/Istanbul=tr
"
first_index() {
	echo "$FIRST_ZONES" | tr ' ' '\n' | awk -F= 'BEGIN { printf "\"zones\": {" } NF == 2 { printf "%s\"%s\": \"%s\"", (n++ ? ", " : ""), $1, $2 } END { print "}" }'
	echo "$FIRST_COUNTRIES" | tr ' ' '\n' | awk -F= 'NF == 2 { for (i = 1; i <= 2; i++)
		printf "{\"kind\": \"%s\", \"code\": \"%s\", \"group\": \"country\", \"alpha3\": \"%s\"}\n", (i == 1 ? "cables" : "terrestrial"), $2, $1 }'
}

if [ "$CMD" = proposal ]; then
	IDX=""
	DL="$TMPFS/channel-lists-update.proposal.$$"
	trap 'rm -f "$DL".*' EXIT
	if index_has_lines "$INDEX_CACHE"; then
		IDX=$INDEX_CACHE
	elif [ -f "$INDEX_CACHE" ]; then
		index_lines "$INDEX_CACHE" > "$DL.index"
		[ ! -s "$DL.index" ] || IDX="$DL.index"
	fi
	first=""
	if [ -z "$IDX" ]; then
		first=1
		IDX="$DL.index"
		first_index > "$IDX"
	fi
	for k in satellites cables terrestrial; do
		set_kind "$k"
		tun=""
		if tuners_known; then
			if has_tuner "$k"; then tun=yes; else tun=no; fi
		fi
		if [ "$k" = satellites ]; then
			printf 'satellites\t%s\t%s\t\t\t%s\n' "$(choice_of satellites)" "$(tuner_positions | tr '\n' ',' | sed 's/,$//')" "$tun"
			continue
		fi
		near=""; have=""
		tuner_countries "$k" "$DL.names" > "$DL.need"
		c=$(tr '\n' ',' < "$DL.need" | sed 's/,$//')
		[ -n "$c" ] || c=$(zone_country "$(box_timezone)")
		if [ -z "$first" ]; then  # what the project has lists of is only known after an update
			for x in $(echo "$c" | tr ',' ' '); do near="$near $(index_list "$IDX" "$x")"; done
			have=$(index_rows "$k" "$IDX" | awk -F '\t' '$2 == "country" { print $1 }' | tr '\n' ' ')
			near=$(echo "$near" | tr ' ' '\n' | awk -v c=",$c," -v h=" $have" 'NF && !index(c, "," $0 ",") && index(h, " " $0 " ") && !seen[$0]++' | tr '\n' ',' | sed 's/,$//')
			have=$(awk -v k="\"kind\": \"$k\"" 'index($0, k) == 2 && index($0, "\"group\": \"country\"") {
				p = index($0, "\"code\": \""); s = substr($0, p + 9); code = substr(s, 1, index(s, "\"") - 1)
				p = index($0, "\"name\": \""); s = substr($0, p + 9); name = substr(s, 1, index(s, "\"") - 1)
				printf "%s%s=%s", (n++ ? ";" : ""), code, name }' "$IDX")
		fi
		printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$k" "$(choice_of "$k")" "$c" "$near" "$have" "$tun"
	done
	printf 'search\t%s\t\t\t\t\n' "$([ "$SEARCH_LISTS" = extended ] && echo extended || echo short)"
	has_tuner atsc && printf 'atsc\tall\t\t\t\tyes\n'  # nothing to choose: always the full list
	exit 0
fi

# --- suggest, countries

if [ "$CMD" = suggest ] || [ "$CMD" = countries ]; then
	[ -z "$SOURCE" ] && check_downloader
	load_index "$TMPFS/channel-lists-update.index.$$"
	[ -n "$IDX" ] || { echo "the results have no lists per country and position (index.json) yet: the full lists"; exit 1; }
	trap 'rm -f "$IDX"' EXIT
	if [ "$CMD" = countries ]; then
		[ -n "$ARG" ] || ARG=both
		case $ARG in cables|terrestrial|both) ;; *) usage_error "countries cables or countries terrestrial" ;; esac
		for k in cables terrestrial; do
			[ "$ARG" = both ] || [ "$ARG" = "$k" ] || continue
			echo "$k:"
			list_countries "$k"
		done
		exit 0
	fi
	echo "box: $(box_strength); time zone: $(box_timezone)"
	DL="$TMPFS/channel-lists-update.suggest.$$"
	trap 'rm -f "$IDX" "$DL".*' EXIT
	for k in satellites cables terrestrial; do
		set_kind "$k"
		choice=$(choice_of "$k")
		if [ "$k" = satellites ]; then
			# as the plugins show them: 130 -> 13.0E, -300 -> 30.0W (rotor stays)
			tun=$(tuner_positions | awk '/^-?[0-9]+$/ { p = $1 + 0; d = p < 0 ? "W" : "E"; if (p < 0) p = -p
				printf "%s%d.%d%s", sep, int(p / 10), p % 10, d; sep = " "; next } { printf "%s%s", sep, $0; sep = " " }')
			echo "$NAME: choice $choice; set in the tuners: ${tun:-unknown}"
		else
			tuner_countries "$k" "$DL.names" > "$DL.need"
			c=$(tr '\n' ',' < "$DL.need" | sed 's/,$//')
			why="set in the tuners"
			[ -n "$c" ] || { c=$(zone_country "$(box_timezone)"); why="the time zone"; }
			near=""
			for x in $(echo "$c" | tr ',' ' '); do near="$near $(index_list "$IDX" "$x")"; done
			near=$(echo "$near" | tr ' ' '\n' | awk -v c=",$c," 'NF && !index(c, "," $0 ",") && !seen[$0]++' | tr '\n' ',' | sed 's/,$//')
			echo "$NAME: choice $choice; proposal ${c:-none}${c:+ ($why)}${near:+; border area: $near (add them with -c $c,$near)}"
		fi
	done
	exit 0
fi

# --- restore --------------------------------------------------------------------------------------------------------

# Exit codes of one list (run in a subshell): 0 nothing changed, 3 changed (installed or restored), 1 failed.
CHANGED=3

restore_file() {
	if [ "$DRY" != 1 ] && [ -f "$TARGET" ] && { [ -f "$ORIG" ] || [ -f "$MARK" ]; }; then
		keep_own  # a file of the user that was put there since
	fi
	back=$(own_file)
	if [ -n "$back" ]; then
		# A half copy is never put back.
		grep -q "</$ROOT_TAG>" "$back" || fail "$back is incomplete (no </$ROOT_TAG>): not put back, $TARGET stays"
		[ "$DRY" = 1 ] && { log "would put back $back"; exit 0; }
		names_back "$back"
		if [ -f "$LATER" ]; then
			# both stay, so that another restore gives the other one; "none": what is there now is not a list of this script
			copy_whole "$back" "$TARGET" || fail "could not put back $back (flash full?)"
			echo none > "$SUM"
		else
			mv -f "$back" "$TARGET" || fail "could not put back $back"
			rm -f "$SUM"
		fi
		rm -f "$BAK" "$MARK" "$SELECTION" "$BAK_SELECTION" "$WHOLE"
		# .orig is the file of before the first update: the image's on VTi, DreamOS and other images, but on OE-A images
		# the user's own file that was in /etc/enigma2 (keep_original; the image's stays in /etc/tuxbox).
		if [ "$back" = "$LATER" ]; then
			log "restored your last own $NAME from $LATER; restore once more puts back the first one, $ORIG"
		else
			log "restored the $NAME of before the first update from $ORIG"
		fi
	elif [ -f "$MARK" ]; then
		[ "$DRY" = 1 ] && { log "would remove $TARGET"; exit 0; }
		names_back "$SYSTEM_FILE"
		rm -f "$TARGET" "$BAK" "$MARK" "$SUM" "$SELECTION" "$BAK_SELECTION" "$WHOLE"
		if [ "$TARGET" != "$SYSTEM_FILE" ] && [ -f "$SYSTEM_FILE" ]; then
			log "removed $TARGET: the image's $SYSTEM_FILE is used again"
		else
			log "removed $TARGET (the image has no $NAME of its own)"
		fi
	else
		log "nothing to restore for $NAME: $TARGET was not written by this script"
		exit 0
	fi
	exit $CHANGED
}

# previous: the backup of the last update goes back in place (whole or not at all) and is removed, and with it the
# choice of the lists it stands for (so the deviation check of the next update compares the right choice); the mark or
# .orig next to the list stays, so the list is still one of this script (restore, the deviation check). Once: a second
# previous finds no backup.
previous_file() {
	if [ ! -f "$BAK" ]; then
		log "nothing to put back for $NAME: no previous version ($BAK)"
		exit 0
	fi
	grep -q "</$ROOT_TAG>" "$BAK" || fail "$BAK is incomplete (no </$ROOT_TAG>): not put back, $TARGET stays"
	[ "$DRY" = 1 ] && { log "would put back $BAK"; exit 0; }
	[ ! -f "$TARGET" ] || keep_own
	names_back "$BAK"
	copy_whole "$BAK" "$TARGET" || fail "could not put back $BAK (flash full?)"
	remember_sum
	if [ -f "$BAK_SELECTION" ]; then
		mv -f "$BAK_SELECTION" "$SELECTION" || rm -f "$SELECTION" "$BAK_SELECTION"
	else
		rm -f "$SELECTION"
	fi
	rm -f "$BAK"
	log "put back the previous $NAME from $BAK"
	exit $CHANGED
}

# --- update ---------------------------------------------------------------------------------------------------------

# A SHA256SUMS that can not be used ($1: why). The default source always publishes it, so there it stops the update
# (as in the plugin); for a source of its own (or a local folder) it is noted and the content checks decide.
no_sums() {
	[ "$URL" = "$DEFAULT_URL" ] && [ -z "$SOURCE" ] && fail "$1: the default source always publishes it, $NAME not installed"
	log "$1: only the content was checked"
}

# Check $DL against the SHA256SUMS in $SUMS (for the file $NAME). A missing or unreadable SHA256SUMS (or no line for
# the file, or no sha256 tool) goes to no_sums; a different checksum returns 1 (MISMATCH says so).
verify_sums() {
	if [ ! -s "$SUMS" ]; then
		no_sums "no SHA256SUMS next to $NAME"
		return 0
	fi
	want=$(sums_line "$SUMS" "$NAME")
	if [ -z "$want" ]; then
		no_sums "SHA256SUMS has no line for $NAME"
		return 0
	fi
	have=$(sha256_of "$DL")
	if [ -z "$have" ]; then
		no_sums "no sha256sum or openssl on this image, SHA256SUMS not checked"
		return 0
	fi
	[ "$have" = "$want" ] || { MISMATCH="$NAME does not match SHA256SUMS"; return 1; }
	log "checksum of $NAME matches SHA256SUMS"
}

# The names of the providers (cables.xml) or regions (terrestrial.xml) of file $1, one per line.
network_names() {
	sed -n "s/.*<$ELEM [^>]*name=\"\([^\"]*\)\".*/\1/p" "$1"
}

# What the entries of file $1 are compared by: the positions of satellites.xml (a name may change), else the names.
entry_keys() {
	if [ "$K" = satellites ]; then
		sed -n 's/.*<sat [^>]*position="\([^"]*\)".*/\1/p' "$1" | awk '!seen[$0]++'
	else
		network_names "$1"
	fi
}

# The checks of the content: what enigma2 needs to read the file as written.
check_content() {
	size=$(wc -c < "$DL" | tr -d ' ')
	[ "$size" -le "$MAX_BYTES" ] || fail "the download is $size bytes, more than $MAX_BYTES"
	head_bytes 5 "$DL" | grep -q '^<?xml' || fail "the download is not an XML file"
	[ "$(tr -d '\000' < "$DL" | wc -c | tr -d ' ')" = "$size" ] || fail "the download has NUL bytes, so it is not UTF-8 text"
	# Only UTF-8 (the check above already refuses UTF-16 and UTF-32, which do not start with "<?xml" in ASCII): grep
	# can not see a DOCTYPE in another encoding, and enigma2 reads the file as declared.
	if head -n 1 "$DL" | grep -qi 'encoding'; then
		head -n 1 "$DL" | grep -qiE "encoding[[:space:]]*=[[:space:]]*[\"']utf-8[\"']" ||
			fail "the download declares an encoding other than UTF-8"
	fi
	grep -qi -e '<!doctype' -e '<!entity' "$DL" && fail "the download contains a DOCTYPE or entities"
	grep -q "<$ROOT_TAG" "$DL" || fail "the download has no <$ROOT_TAG> element"
	grep -q "</$ROOT_TAG>" "$DL" || fail "the download is incomplete (no </$ROOT_TAG>)"
	nets=$(grep -c "<$ELEM " "$DL")
	[ "$nets" -ge "$MIN" ] || fail "the download has $nets $WHAT, at least $MIN expected"
	tps=$(grep -c '<transponder' "$DL")
	if [ "$K" = satellites ]; then
		# The values and the structure, as the plugin checks them with a parser (validate_satellites): every <sat> with
		# a name and a position within -1802..1802 and closed again, every transponder inside a <sat>, its frequency in
		# kHz in the S/C, Ku or Ka band, symbol rate 50000..100000000, polarization 0..3. Plain awk (BusyBox): the
		# project's files have one element per line.
		bad=$(awk '
			function attr(k,   p, v) { p = index($0, " " k "=\""); if (!p) return ""; v = substr($0, p + length(k) + 3); return substr(v, 1, index(v, "\"") - 1) }
			function num(v) { return v ~ /^-?[0-9]+$/ && length(v) <= 10 }
			function no(why) { if (!msg) msg = why " (line " NR ")" }
			/<sat[ \t>]/ {
				if (open) no("a <sat> before the </sat> of the one above: missing </sat>")
				open = 1; name = attr("name"); pos = attr("position")
				if (name == "" || !num(pos) || pos + 0 < -1802 || pos + 0 > 1802) no("a <sat> without a valid name or position (" substr(name, 1, 40) ")")
				if ($0 ~ /\/>/ || $0 ~ /<\/sat>/) open = 0
				next
			}
			/<transponder/ {
				if (!open) no("a transponder outside a <sat>")
				f = attr("frequency"); s = attr("symbol_rate"); p = attr("polarization")
				fn = f + 0; sn = s + 0; pn = p + 0  # numbers: a field cut out of the line compares as text
				if (!num(f)) no("transponders without a frequency")
				else if (!((fn >= 2500000 && fn <= 4900000) || (fn >= 10000000 && fn <= 14500000) || (fn >= 17300000 && fn <= 31000000)))
					no("a transponder of " substr(name, 1, 40) " has frequency " f " kHz, outside the C, Ku and Ka bands")
				if (!num(s)) no("transponders without a symbol rate")
				else if (sn < 50000 || sn > 100000000) no("a transponder of " substr(name, 1, 40) " has symbol rate " s ", outside 50000..100000000")
				if (!num(p)) no("transponders without a polarization")
				else if (pn < 0 || pn > 3) no("a transponder of " substr(name, 1, 40) " has polarization " p ", outside 0..3")
				next
			}
			/<\/sat>/ { if (!open) no("a </sat> without its <sat>"); open = 0 }
			/<\/satellites>/ { if (open) no("a <sat> without its </sat>: missing </sat>") }
			END { print msg }' "$DL")
		[ -z "$bad" ] || fail "$bad"
		return 0
	fi
	# cables.xml / terrestrial.xml / atsc.xml: enigma2 skips a transponder without its frequency (and symbol rate) and a provider
	# or region without a name, and keeps only one list of a name that is used twice.
	[ "$tps" -gt 0 ] || fail "the download has no transponders"
	if [ "$K" = cables ]; then
		bad=$(grep '<transponder' "$DL" | grep -v -e '[[:space:]]frequency="[1-9]' | grep -c .)
		[ "$bad" = 0 ] || fail "$bad transponders without a frequency"
		bad=$(grep '<transponder' "$DL" | grep -v -e 'symbol_rate="[1-9]' | grep -c .)
		[ "$bad" = 0 ] || fail "$bad transponders without a symbol rate"
	elif [ "$K" = atsc ]; then
		bad=$(grep '<transponder' "$DL" | grep -v -e '[[:space:]]frequency="[1-9]' | grep -c .)
		[ "$bad" = 0 ] || fail "$bad transponders without a frequency"
	else
		bad=$(grep '<transponder' "$DL" | grep -v -e 'centre_frequency="[1-9]' | grep -c .)
		[ "$bad" = 0 ] || fail "$bad transponders without a centre frequency"
	fi
	named=$(network_names "$DL" | grep -c .)
	[ "$named" = "$nets" ] || fail "$((nets - named)) of the $nets <$ELEM> elements have no name"
	twice=$(network_names "$DL" | awk 'seen[$0]++ == 1' | head -n 3 | tr '\n' ',' | sed 's/,$//; s/,/, /g')
	[ -z "$twice" ] || fail "a name used twice ($twice): enigma2 would keep only one list"
}

# Refuse a download that differs a lot from the file enigma2 reads now ($CURRENT), unless -f; only when that file is a
# list that this script or the plugin installed. The rules catch a broken list of the project, not the difference
# between the image's own list (VTi 16: a satellites.xml of 2016 with 4590 transponders; OpenATV 6.4: a cables.xml
# with older provider names) and ours: against that only the checks of the download apply.
# A list of chosen countries or positions is so small that one less is soon more than 10%. There (by_whole) the numbers of the
# whole list count, those of the index now against those of the last update; without the latter nothing is compared.
check_deviation() {
	[ -f "$CURRENT" ] && [ "$FORCE" != 1 ] || return 0
	if [ "$CURRENT" != "$TARGET" ] || ! installed_by_us; then
		kept=""
		if [ "$CURRENT" = "$TARGET" ]; then
			kept="; it is kept as $ORIG"
			[ -f "$ORIG" ] && ! cmp -s "$TARGET" "$ORIG" && kept="; it is kept as $LATER"
		fi
		log "note: $CURRENT is not a list of this project (the image's own, or another): not compared with the download$kept"
		return 0
	fi
	if by_whole; then
		reason=$(whole_deviation)
		[ -z "$reason" ] || fail "refused: $reason; use -f to install anyway"
		return 0
	fi
	old=$(grep -c '<transponder' "$CURRENT")
	# More than 10% of the satellites (by position), providers or regions (by name) on the box missing in the download.
	entry_keys "$CURRENT" > "$DL.old"
	entry_keys "$DL" > "$DL.new"
	# an entry with another name than before has the old one in "oldnames": it is not missing
	sed -n "s/.*<$ELEM [^>]*oldnames=\"\([^\"]*\)\".*/\1/p" "$DL" | tr '|' '\n' >> "$DL.new"
	total=$(grep -c . "$DL.old")
	lost=$(awk 'NR == FNR { have[$0] = 1; next } !($0 in have)' "$DL.new" "$DL.old" | grep -c .)
	rm -f "$DL.old" "$DL.new"
	if [ "$total" -gt 0 ] && [ $((lost * 10)) -gt "$total" ]; then
		fail "refused: $lost of the $total $WHAT of the current $NAME are missing in the download (more than 10%); use -f to install anyway"
	fi
	[ "$old" -gt 0 ] || return 0
	if [ $((tps * 4)) -lt $((old * 3)) ]; then
		fail "refused: $tps transponders, the current file has $old (more than 25% fewer); use -f to install anyway"
	fi
	if [ "$tps" -gt $((old * 2)) ]; then
		fail "refused: $tps transponders, more than twice the $old of the current file; use -f to install anyway"
	fi
}

# by_whole: the numbers of the whole list decide: the new list is one of chosen countries or positions, or the one before was. The
# choice itself may differ: a country or position that a failed run lost is gone from the choice as well.
by_whole() {
	[ -n "$(whole_now)" ] || return 1
	[ -n "$(list_whole)" ] || { [ "$SEL_KEY" != all ] && [ "$(list_choice)" = "$SEL_KEY" ]; }
}

# whole_deviation: why the whole list differs too much from that of the last update; nothing when it does not.
whole_deviation() {
	echo "$(list_whole) $(whole_now)" | awk -v what="$WHAT" 'NF == 4 {
		if (($1 - $3) * 10 > $1) print "the whole list has " $3 " " what ", " $1 " at the last update (more than 10% fewer)"
		else if ($4 * 4 < $2 * 3) print "the whole list has " $4 " transponders, " $2 " at the last update (more than 25% fewer)"
		else if ($4 > $2 * 2) print "the whole list has " $4 " transponders, more than twice the " $2 " at the last update" }'
}

# keep_own: before the list at TARGET is replaced, it is kept for restore when it is not ours: the list of before the first
# update, or one that was put there later. Of a list of the plugin the own lists that the plugin kept; when there was none, the
# mark says so, and restore gives the image's list again.
keep_own() {
	if installed_by_plugin; then
		for own in "$PLUGIN_OWN" "$PLUGIN_OWN-later"; do
			[ ! -f "$own" ] || keep_file "$own"
		done
		[ -f "$ORIG" ] || [ -f "$MARK" ] || make_mark
	elif ! installed_by_script; then
		keep_file "$TARGET"
	fi
}

# keep_file FILE: as $ORIG when there is none yet, else as $LATER; nothing when one of them is the same.
keep_file() {
	cmp -s "$1" "$ORIG" && return 0
	cmp -s "$1" "$LATER" && return 0
	keep=$ORIG
	[ ! -f "$ORIG" ] || keep=$LATER
	copy_whole "$1" "$keep" || fail "could not keep the original as $keep (flash full?)"
}

# make_mark: no list of the user was there before the first one of this project. unmark: this run did not get that far.
MARK_MADE=0
make_mark() {
	true > "$MARK" || fail "could not write $MARK (flash full?)"
	MARK_MADE=1
}

unmark() {
	[ "$MARK_MADE" != 1 ] || rm -f "$MARK"
	[ -f "$TARGET" ] || rm -f "$SUM"
}

# get_list: the list of the choice as $DL, checked against its checksums. Returns 1 when one does not match (MISMATCH).
get_list() {
	ALL_SEARCH=0
	plan_lists
	if [ "$PLAN" = parts ]; then
		fetch_parts || return 1
		if [ "$K" = cables ] && search_list_missing; then
			log "$NAME: with every search list: one of them is set in a tuner"
			ALL_SEARCH=1
			plan_lists
			fetch_parts || return 1
		fi
		return 0
	fi
	if [ -n "$SOURCE" ]; then
		src="$SOURCE/$NAME"
		[ -r "$src" ] || fail "cannot read $src"
		head_bytes $((MAX_BYTES + 1)) "$src" > "$DL" || fail "cannot read $src"
		log "using $src"
		head_bytes "$SUMS_BYTES" "$SOURCE/SHA256SUMS" > "$SUMS" || rm -f "$SUMS"
	else
		log "downloading $FILE_URL"
		fetch "$FILE_URL" "$DL" "$MAX_BYTES"
		fetch_quiet "$URL/SHA256SUMS" "$SUMS" "$SUMS_BYTES" || rm -f "$SUMS"
	fi
	verify_sums
}

update_file() {
	if [ "$LISTS" != auto ] && ! has_tuner "$K"; then
		tuners_known && log "note: this box has no $(tuner_word "$K") tuner; $NAME is installed because -l asks for it"
	fi
	[ -d "$LISTS_DIR" ] || fail "$LISTS_DIR does not exist"
	hold_signals
	DL=$(unbroken mktemp "$TMPFS/channel-lists-update.XXXXXX" 2>/dev/null) || DL="$TMPFS/channel-lists-update.$K.$$"
	SUMS="$DL.sums"
	trap 'rm -f "$DL" "$DL.code" "$DL.old" "$DL.new" "$DL.cmp-a" "$DL.cmp-b" "$SUMS" "$LISTS_DIR/.$NAME.$$" "$DL.index" "$DL.index.sums" "$DL.index.lines" "$DL.plan" "$DL.names" "$DL.rows" "$DL.sel" "$DL.need" "$DL.tun" "$DL.part" \
		"$DL.table" "$DL.tsums" "$DL.alias" "$DL.set" "$DL.with" "$DL.keep"' EXIT
	release_signals

	if ! get_list; then
		[ -z "$SOURCE" ] || fail "$MISMATCH"
		# the results may have been published between two downloads: everything once more, with a new index
		log "$MISMATCH: once more"
		[ -z "$IDX" ] || load_index "$DL.index"
		get_list || fail "$MISMATCH (it may have been updated just now: try again in a few minutes)"
	fi
	if [ "$PLAN" = parts ]; then
		MAX_BYTES=$MERGED_BYTES
		MIN=$EXP_NETS
	fi
	check_content
	if [ "$PLAN" = parts ]; then
		# the exact counts of the index instead of the fixed minimum
		if [ "$nets" != "$EXP_NETS" ] || [ "$tps" != "$EXP_TPS" ]; then
			fail "$NAME put together has $nets $WHAT and $tps transponders, the index says $EXP_NETS and $EXP_TPS"
		fi
	fi
	# every name set in a tuner in the list, also one that is another name now
	if has_regions; then
		find_names
		add_names
	fi

	# The file enigma2 reads now: the target, or on OE-A images the image's file when there is no own file yet.
	CURRENT=$TARGET
	[ -f "$CURRENT" ] || CURRENT=$SYSTEM_FILE
	if [ "$K" = atsc ] && [ -f "$CURRENT" ]; then
		# enigma2 keeps the list of a tuner by name and would silently take the first one when it is gone
		tuner_names atsc > "$DL.names"
		while IFS= read -r name; do
			in_list "$name" "$CURRENT" || continue
			in_list "$name" "$DL" || fail "$NAME: '$name' is set in a tuner but not in the new list"
		done < "$DL.names"
	fi
	# A list that differs only in its line "File created on" is the same list (same_list): nothing to install, the
	# backup keeps the list of before the last real change.
	if same_list "$DL" "$TARGET"; then
		log "unchanged: $TARGET is already the newest version ($nets $WHAT, $tps transponders)"
		if [ "$DRY" != 1 ]; then
			# not the numbers of a run that failed: the next list is compared with those of before
			[ -n "$(whole_deviation)" ] || remember_whole
			remember_selection
		fi
		[ "$DRY" = 1 ] || ! has_regions || keep_names
		if [ "$DRY" != 1 ]; then
			# the plugin installed this very list: restore has to know the list of before it as well
			! installed_by_plugin || keep_own
			# ours, also after a run that was cut off before it could keep the sha1
			{ [ ! -f "$MARK" ] && [ ! -f "$ORIG" ]; } || remember_sum
		fi
		exit 0
	fi
	# the deviation rules compare only lists of the same choice (a new choice changes the list on purpose)
	before=$(list_choice)
	if [ "$before" = "$SEL_KEY" ] || by_whole; then
		check_deviation
	elif [ -f "$CURRENT" ]; then
		log "note: another choice of the lists than before ($before): not compared with the current $NAME"
	fi

	if [ "$DRY" = 1 ]; then
		log "would install $nets $WHAT, $tps transponders to $TARGET"
		exit 0
	fi
	# The copies go through a temporary file next to them (copy_whole): on a full flash or after a power cut there is
	# the whole copy or none, never half a backup that a later run keeps and restore puts back, nor an empty list.
	if [ -f "$TARGET" ]; then
		keep_own
		copy_whole "$TARGET" "$BAK" || { unmark; fail "could not make the backup $BAK (flash full?)"; }
		if [ "$before" = all ] || ! echo "$before" > "$BAK_SELECTION"; then
			rm -f "$BAK_SELECTION"
		fi
	elif [ ! -f "$MARK" ]; then
		make_mark
	fi
	coming_sum
	copy_whole "$DL" "$TARGET" || { unmark; fail "could not write $TARGET (flash full?)"; }
	remember_sum
	remember_selection
	remember_whole
	! has_regions || keep_names
	log "installed $nets $WHAT, $tps transponders to $TARGET"
	exit $CHANGED
}

# The choice the list at TARGET stands for (none: all).
remember_selection() {
	if [ "$SEL_KEY" = all ]; then
		rm -f "$SELECTION"
	elif [ "$(cat "$SELECTION" 2>/dev/null)" != "$SEL_KEY" ]; then
		echo "$SEL_KEY" > "$SELECTION"
	fi
}

remember_whole() {
	whole=""
	[ "$SEL_KEY" = all ] || whole=$(whole_now)
	if [ -z "$whole" ]; then
		rm -f "$WHOLE"
	elif [ "$(cat "$WHOLE" 2>/dev/null)" != "$whole" ]; then
		echo "$whole" > "$WHOLE"
	fi
}

# --- main: update or restore, each list in its own subshell -----------------------------------------------------------

# restore and previous: every list this script may have written (or those of -l), whatever the tuners are now.
{ [ "$CMD" = restore ] || [ "$CMD" = previous ]; } && [ "$LISTS" = auto ] &&
	CHOSEN=" satellites cables terrestrial$(atsc_here && echo " atsc")"

[ "$CMD" = update ] && trim_log
[ -n "$AUTO_NOTE" ] && [ "$CMD" = update ] && log "$AUTO_NOTE"
[ -d "$TMPFS" ] || TMPFS=/tmp

# A download that can not work stops once, not once per list.
if [ "$CMD" = update ] && [ -z "$SOURCE" ] && [ -n "$CHOSEN" ]; then
	check_downloader
fi
# The index of the parts (lists per country and position), once for every list of the run; kept for the commands
# proposal and suggest and the lite plugin (written only when it changed).
IDX=""
if [ "$CMD" = update ] && [ -n "$CHOSEN" ]; then
	load_index "$TMPFS/channel-lists-update.index.$$"
	if [ -n "$IDX" ] && [ "$DRY" != 1 ] && [ -d "$(dirname "$INDEX_CACHE")" ] && ! cmp -s "$IDX" "$INDEX_CACHE"; then
		copy_whole "$IDX" "$INDEX_CACHE" || log "note: could not keep the index in $INDEX_CACHE"
	fi
fi

# dead_lock: the lock folder is of a run that was killed (kill -9, too little memory): the process in its file pid is gone.
# It is moved away first, so only one of two runs takes it over; without the file the owner is unknown, so it stays.
dead_lock() {
	owner=$(cat "$LOCK_DIR/pid" 2>/dev/null)
	case $owner in ''|*[!0-9]*) return 1 ;; esac
	[ -d "/proc/$$" ] && [ ! -d "/proc/$owner" ] || return 1
	mv "$LOCK_DIR" "$LOCK_DIR.$$" 2>/dev/null || return 1
	if [ "$(cat "$LOCK_DIR.$$/pid" 2>/dev/null)" != "$owner" ]; then
		mv "$LOCK_DIR.$$" "$LOCK_DIR"  # another run took it over in between: it is that one's
		return 1
	fi
	rm -f "$LOCK_DIR.$$/pid"
	rmdir "$LOCK_DIR.$$" 2>/dev/null
	return 0
}

take_lock() {
	(unbroken mkdir "$LOCK_DIR") 2>/dev/null || return 1
	LOCK=$LOCK_DIR
	echo $$ > "$LOCK/pid"
}

# One run at a time (a cron job and a run by hand): a lock folder in /tmp (RAM), so a power cut leaves none behind.
# BusyBox ash runs the EXIT trap only when the shell exits itself: every signal that can end a run (a pipe that closes
# early, an ssh session that drops) exits through it, or the lock stays until the box restarts. LOCK is set only once
# the lock is ours (never the lock of another run); a signal waits until then.
LOCK=""
LOCK_DIR="$TMPFS/channel-lists-update.lock"
trap '[ -z "$LOCK" ] || { rm -f "$LOCK/pid"; rmdir "$LOCK" 2>/dev/null; }; [ -z "$IDX" ] || rm -f "$IDX"' EXIT
hold_signals
take_lock || { dead_lock && take_lock; }
release_signals
[ -n "$LOCK" ] || fail "another run is busy (or $LOCK_DIR was left behind: remove it)"

# The plugin writes the same files: its lock (a flock on this file) is held during the run, where the image has flock. Without
# flock only the plugin waits: it looks at the lock folder above.
PLUGIN_LOCK="$ROOT/etc/enigma2/channellistsupdate/lock"
if have flock && [ -d "$(dirname "$PLUGIN_LOCK")" ] && (umask 077 && : >> "$PLUGIN_LOCK") 2>/dev/null; then
	exec 9>> "$PLUGIN_LOCK"
	flock -n 9 || fail "another run is busy: the plugin Channel Lists Update; try again later"
fi

rc=0
changed=0
for k in $CHOSEN; do
	(
		set_kind "$k"
		case $CMD in
			restore) restore_file ;;
			previous) previous_file ;;
			*) update_file ;;
		esac
	)
	case $? in
		0) ;;
		"$CHANGED") changed=1 ;;
		*) rc=1 ;;
	esac
done
[ "$changed" = 1 ] && log "restart the GUI to read the lists again: $RESTART"
[ "$rc" = 0 ] || log "not every list was handled: see the errors above (log: $LOG)"
exit $rc
