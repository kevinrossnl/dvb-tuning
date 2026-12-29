#!/bin/sh
# channel-lists-update-neutrino.sh - keep the scan lists of a Neutrino receiver up to date (gui-neutrino, neutrino-ddt,
# neutrino-tangos).
#
# Downloads satellites.xml, cables.xml and the terrestrial.xml of a chosen country from formats/neutrino of the
# results branch of the dvb-tuning project, checks them, keeps backups, replaces the files in /var/tuxbox/config one
# step each and asks zapit to read them again. It does not scan or upload.
#
# Usage: channel-lists-update-neutrino.sh [options] [command]
# Commands:
#   update           download, check and install the lists (the default)
#   countries [CC]   the countries of terrestrial.xml; with a country: the regions in each of its parts
#   status           the settings, the installed lists with their backups and the cron job
#   previous         put the previous version of every list back (again: undo)
#   original         put the lists of the image back (or remove the lists this script added)
#   cron | uncron    install | remove a weekly cron job (a day and time of its own, 01:00-06:00)
# Options:
#   -c CC[-N]  country (and part) of terrestrial.xml: nl, gb-2, generic, ...; several for a border area: nl,de (put
#              together in one terrestrial.xml, at most 239 regions); auto: a proposal, from the region or provider set
#              in Neutrino (scan.conf), else the time zone. The country is saved in the settings file (auto: the one
#              found)
#   -C CC      countries of cables.xml: nl or nl,de (generic: the search lists), all (the default: the whole list);
#              saved in the settings file
#   -P POS     satellites of satellites.xml: 19.2E,13.0E, a range 30W-45E, auto (those set up in Neutrino), all (the
#              default); a satellite set up in Neutrino always stays in the list; saved in the settings file
#   -p N       part of cables.xml when it is published in parts (cables-N.xml), 0: none; saved in the settings file
#   -o LISTS   which lists: auto (the default) = those for the tuners of the box (/proc/bus/nim_sockets): Neutrino
#              reads cables.xml only with a cable tuner and terrestrial.xml only with a terrestrial one (unknown tuners:
#              all three, but only satellites.xml when nothing but satellites is set up in Neutrino). Or satellites,
#              cables, terrestrial, all, separated by commas: installed also without a tuner
#   -n  dry run: download and check, change nothing        -f  install even when a list differs a lot from the last
#   -q  quiet: only the log file, no output (for cron)      -k  allow BusyBox wget, which can not check certificates
#   -u URL     the folder with the lists (default: formats/neutrino of the results branch)
#   -s DIR     a local copy of that folder (or the unpacked neutrino.tar.gz) instead of a download
#   -d DIR     Neutrino's configuration folder (default /var/tuxbox/config, else /etc/neutrino/config)
#   -R MODE    after a change: zapit (pzapit -c, the default), zapit-bg (the same, without waiting), restart (restart
#              Neutrino through its web interface), none
# Settings file channel-lists-update-neutrino.conf in that folder (without -d): URL=, SOURCE=, COUNTRY=, CABLE_COUNTRIES=,
# CABLE_PART=, POSITIONS=, LISTS=, RELOAD=, WEBIF= lines; only these are read, nothing is executed.
# Every list is checked against the SHA256SUMS of the folder. For the default source a missing SHA256SUMS, or one
# without the file, is an error: nothing is installed. A source of its own (-u, -s) may come without it: then only the
# content checks apply (the log says so). Nothing is installed unless every chosen list passes, and the lists are replaced
# together: every one, or on an error none. Only when the flash has no room to put them all ready first they are replaced
# one at a time; a list that does not fit then stays as it was, and the last lines name it.
# Exit code 0: installed, unchanged, skipped or dry run; 1: refused or failed (every list, or those the last lines name);
# 2: wrong usage.

DEFAULT_URL="https://raw.githubusercontent.com/kevinrossnl/dvb-tuning/results/formats/neutrino"
TAG="channel-lists-update"
CRON_TAG="channel-lists-update-neutrino"
CRON_MARK="channel-lists-update-neutrino.sh"  # the weekly job ends in "# channel-lists-update-neutrino.sh"
ROOT=${SATUPD_ROOT:-}
NIM=${SATUPD_NIM:-$ROOT/proc/bus/nim_sockets}
# Neutrino's configuration folder: /var/tuxbox/config (NI, DDT, Tango's), or /etc/neutrino/config on the images of
# tuxbox-neutrino (gui-neutrino on Yocto), which have no /var/tuxbox/config. The settings file lies in it.
CONFIGDIR="$ROOT/var/tuxbox/config"
[ -d "$CONFIGDIR" ] || [ ! -d "$ROOT/etc/neutrino/config" ] || CONFIGDIR="$ROOT/etc/neutrino/config"
CONF=${SATUPD_CONF:-$CONFIGDIR/channel-lists-update-neutrino.conf}
LOG=${SATUPD_LOG:-/tmp/channel-lists-update-neutrino.log}
LOG_LINES=500  # the log keeps the last 500 lines
TMPFS=${SATUPD_TMP:-${TMPDIR:-/tmp}}  # the downloads land here (RAM) first, never straight on the flash
DOWNLOADER=${SATUPD_DOWNLOADER:-}  # curl or wget; empty: curl when installed
PYFETCH=""  # lists-common.sh: only the lite plugin for enigma2 has fetch.py
CRONTAB=${SATUPD_CRONTAB:-crontab}
MAX_BYTES=4194304  # per list; cables.xml is about 1 MB
SUMS_BYTES=65536
MIN_SATS=50
MAX_CABLES=255  # Neutrino tells cable entries apart by a made-up position: 0xF01 ... 0xFFF
MAX_TERRESTRIAL=239  # and terrestrial entries by 0xE11 ... 0xEFF (docs/data/formats/neutrino.md)
MAX_DDT=256  # neutrino-ddt: one counter from 0xF00 for both

URL=$DEFAULT_URL
SOURCE=""
COUNTRY=""
CABLE_COUNTRIES=all
CABLE_PART=""
POSITIONS=all
LISTS=auto
RELOAD=zapit
WEBIF="http://127.0.0.1"
DRY=0
FORCE=0
QUIET=0
INSECURE=0
NEW_COUNTRY=""
NEW_CABLE=""
NEW_POSITIONS=""
NEW_PART=""
WORK=""
LOCK=""
STAGED=""  # the lists that are put ready next to the installed ones (place_lists)

script_dir=$(cd "$(dirname "$0")" && pwd)
for LIB in "${SATUPD_LIB:-}" "$script_dir/lists-common.sh" "$script_dir/../shell/lists-common.sh"; do
	[ -n "$LIB" ] && [ -f "$LIB" ] && break
	LIB=""
done
[ -n "$LIB" ] || { echo "ERROR: lists-common.sh not found next to $0 (it comes with this script)"; exit 1; }
# shellcheck source-path=SCRIPTDIR source=../shell/lists-common.sh
. "$LIB"

fail() {
	log "ERROR: $*"
	exit 1
}

usage() {
	sed -n '2,/^# Exit code/{s/^# \{0,1\}//;p;}' "$0"
	exit 2
}

cleanup() {
	[ -n "$STAGED" ] && undo_lists
	[ -n "$WORK" ] && rm -rf "$WORK"
	free_lock
}

conf_get() {
	sed -n "s/^$1=//p" "$CONF" 2>/dev/null | tail -n 1 | tr -d '\r'
}

# Settings file: only these keys are read, nothing is executed.
if [ -f "$CONF" ]; then
	for key in URL SOURCE COUNTRY CABLE_COUNTRIES CABLE_PART POSITIONS LISTS RELOAD WEBIF; do
		v=$(conf_get "$key")
		[ -n "$v" ] && eval "$key=\$v"  # the key is one of the names above, the value is only assigned
	done
fi

# Options may come before and after the command (countries gb -s DIR).
parse_opts() {
	OPTIND=1
	while getopts "c:C:P:p:o:nfqku:s:d:R:h" opt; do
		case $opt in
			c) NEW_COUNTRY=$OPTARG ;;
			C) NEW_CABLE=$OPTARG ;;
			P) NEW_POSITIONS=$OPTARG ;;
			p) NEW_PART=$OPTARG ;;
			o) LISTS=$OPTARG ;;
			n) DRY=1 ;;
			f) FORCE=1 ;;
			q) QUIET=1 ;;
			k) INSECURE=1 ;;
			u) URL=$OPTARG; SOURCE="" ;;
			s) SOURCE=$OPTARG ;;
			d) CONFIGDIR=$OPTARG ;;
			R) RELOAD=$OPTARG ;;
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
case ${1:-} in -*|'') ;; *) ARG=$1; shift ;; esac
parse_opts "$@"
shift "$SHIFT"
[ $# -eq 0 ] || usage
URL=${URL%/}

valid_country() {
	case $1 in
		generic|generic-[0-9]|generic-[0-9][0-9]) return 0 ;;
		[a-z][a-z]|[a-z][a-z]-[0-9]|[a-z][a-z]-[0-9][0-9]) return 0 ;;
	esac
	return 1
}

# valid_countries LIST: codes separated by commas (nl,de).
valid_countries() {
	case $1 in ''|,*|*,|*,,*|*[!a-z0-9,-]*) return 1 ;; esac
	for vc in $(echo "$1" | tr ',' ' '); do
		valid_country "$vc" || return 1
	done
}

# valid_positions LIST: positions (19.2E,30W) or one range (30W-45E).
valid_positions() {
	echo "$1" | awk -F, 'function pos(t) { return t ~ /^[0-9]+(\.[0-9])?[EWew]$/ }
		{ if (NF == 1 && split($1, r, "-") == 2) exit !(pos(r[1]) && pos(r[2]))
		  for (i = 1; i <= NF; i++) if (!pos($i)) exit 1; exit !NF }'
}

# The codes of a list, each once, in their order.
once() {
	echo "$1" | tr ',' '\n' | awk 'NF && !seen[$0]++ { printf "%s%s", (n++ ? "," : ""), $0 } END { print "" }'
}

if [ -n "$NEW_COUNTRY" ]; then
	[ "$NEW_COUNTRY" = auto ] || valid_countries "$NEW_COUNTRY" ||
		{ echo "-c expects a country code in lower case, optionally with a part, or several: nl, gb-2, generic, nl,de; or auto"; exit 2; }
	NEW_COUNTRY=$(once "$NEW_COUNTRY")
	COUNTRY=$NEW_COUNTRY
fi
if [ -n "$NEW_CABLE" ]; then
	[ "$NEW_CABLE" = all ] || valid_countries "$NEW_CABLE" || { echo "-C expects country codes in lower case (nl or nl,de) or all"; exit 2; }
	NEW_CABLE=$(once "$NEW_CABLE")
	CABLE_COUNTRIES=$NEW_CABLE
fi
if [ -n "$NEW_POSITIONS" ]; then
	case $NEW_POSITIONS in all|auto) ;; *) valid_positions "$NEW_POSITIONS" || { echo "-P expects positions (19.2E,13.0E), a range (30W-45E), auto or all"; exit 2; } ;; esac
	POSITIONS=$NEW_POSITIONS
fi
if [ -n "$NEW_PART" ]; then
	case $NEW_PART in [0-9]|[0-9][0-9]) ;; *) echo "-p expects the number of a part (0: none)"; exit 2 ;; esac
	CABLE_PART=$NEW_PART
fi
[ "$CABLE_PART" = 0 ] && CABLE_PART=""
case $COUNTRY in ''|auto) ;; *) valid_countries "$COUNTRY" || { echo "COUNTRY=$COUNTRY in $CONF is not a country code"; exit 2; } ;; esac
[ "$CABLE_COUNTRIES" = all ] || valid_countries "$CABLE_COUNTRIES" || { echo "CABLE_COUNTRIES=$CABLE_COUNTRIES in $CONF is not a country code"; exit 2; }
case $POSITIONS in all|auto) ;; *) valid_positions "$POSITIONS" || { echo "POSITIONS=$POSITIONS in $CONF is not a list of positions"; exit 2; } ;; esac
case $CABLE_PART in ''|[0-9]|[0-9][0-9]) ;; *) echo "CABLE_PART=$CABLE_PART in $CONF is not a number"; exit 2 ;; esac
case $RELOAD in zapit|zapit-bg|restart|none) ;; *) echo "-R expects zapit, zapit-bg, restart or none"; exit 2 ;; esac
for l in $(echo "$LISTS" | tr ',' ' '); do
	case $l in satellites|cables|terrestrial|all|auto) ;; *) echo "-o expects auto, all, or satellites, cables and/or terrestrial"; exit 2 ;; esac
done
case ",$LISTS," in *,auto,*) [ "$LISTS" = auto ] || { echo "-o auto can not be combined with other lists"; exit 2; } ;; esac
# The lists to handle, in this order; auto: all three, of which update skips those without a tuner (wanted) and
# previous and original handle every one, whatever the tuners are now.
CHOSEN=""
for l in satellites cables terrestrial; do
	case ",$LISTS," in *",$l,"*|*",all,"*|*",auto,"*) CHOSEN="$CHOSEN $l" ;; esac
done
[ -n "$CHOSEN" ] || { echo "-o expects auto, all, or satellites, cables and/or terrestrial"; exit 2; }
AUTO=0
[ "$LISTS" = auto ] && AUTO=1
LISTS=$CHOSEN

# --- helpers --------------------------------------------------------------------------------------------------------

set_conf() {
	mkdir -p "$(dirname "$CONF")" 2>/dev/null
	if ! { { [ -f "$CONF" ] && grep -v "^$1=" "$CONF"; echo "$1=$2"; } > "$CONF.$$" && mv -f "$CONF.$$" "$CONF"; }; then
		rm -f "$CONF.$$"
		fail "could not write $CONF"
	fi
}

root_of() {
	case $1 in satellites) echo satellites ;; cables) echo cables ;; terrestrial) echo locations ;; esac
}

entry_of() {
	case $1 in satellites) echo sat ;; cables) echo cable ;; terrestrial) echo terrestrial ;; esac
}

# The opening lines of the entries (name, flags, position): when they change, zapit's reload is not enough to show
# the entries as they are (pzapit -c keeps the names of positions it already knows).
entries_of() {
	grep -e '<sat ' -e '<cable ' -e '<terrestrial ' "$1" 2>/dev/null
}

start_work() {
	[ -d "$TMPFS" ] || TMPFS=/tmp
	# BusyBox ash runs the EXIT trap only when the shell exits itself: every signal that can end a run (a pipe that
	# closes early, an ssh session that drops) exits through it, or the lock stays until the box restarts. LOCK and WORK
	# are set once they exist (never the lock of another run); a signal waits until then.
	trap cleanup EXIT
	hold_signals
	LOCK_DIR="$TMPFS/$CRON_TAG.lock"
	if take_lock || { dead_lock && take_lock; }; then
		WORK=$(unbroken mktemp -d "$TMPFS/$CRON_TAG.XXXXXX" 2>/dev/null) || { (unbroken mkdir "$TMPFS/$CRON_TAG.$$") && WORK="$TMPFS/$CRON_TAG.$$"; }
	fi
	release_signals
	[ -n "$LOCK" ] || fail "another run is busy (or remove $LOCK_DIR)"
	[ -n "$WORK" ] || fail "cannot create a work folder in $TMPFS"
	SUMS="$WORK/SHA256SUMS"
	INDEX="$WORK/index"
	[ "$DRY" = 1 ] || tidy_lists
}

# The files the source has: from its SHA256SUMS, or the listing of a local folder.
load_index() {
	: > "$INDEX"
	rm -f "$SUMS"
	if [ -n "$SOURCE" ]; then
		[ -d "$SOURCE" ] || fail "$SOURCE is not a folder"
		(cd "$SOURCE" && ls ./*.xml ./cables/*.xml ./terrestrial/*.xml 2>/dev/null) | sed 's#^\./##' > "$INDEX"
		[ -f "$SOURCE/SHA256SUMS" ] && head_bytes "$SUMS_BYTES" "$SOURCE/SHA256SUMS" > "$SUMS"
	else
		fetch_quiet "$URL/SHA256SUMS" "$SUMS" "$SUMS_BYTES" &&
			awk '$1 ~ /^[0-9a-f]+$/ && length($1) == 64 { n = $2; sub(/^\*/, "", n); print n }' "$SUMS" > "$INDEX"
	fi
	[ -s "$INDEX" ]
}

in_index() {
	grep -qx "$1" "$INDEX"
}

have_index() {
	[ -s "$INDEX" ]
}

# A SHA256SUMS that can not be used ($1: why). The default source always publishes it, so there it stops the update
# (as in the enigma2 plugin); for a source of its own it is noted and the content checks decide.
no_sums() {
	[ -z "$SOURCE" ] && [ "$URL" = "$DEFAULT_URL" ] && fail "$1: the default source always publishes it, nothing installed"
	log "$1: only the content was checked"
}

check_sum() {
	if [ ! -s "$SUMS" ]; then
		no_sums "no SHA256SUMS next to the lists"
		return 0
	fi
	want=$(sums_line "$SUMS" "$2")
	[ -n "$want" ] || { no_sums "SHA256SUMS has no line for $2"; return 0; }
	have=$(sha256_of "$1")
	[ -n "$have" ] || { no_sums "no sha256sum, openssl or lua on this image, SHA256SUMS not checked"; return 0; }
	[ "$have" = "$want" ] || fail "$2 does not match SHA256SUMS (it may have been updated just now: try again in a few minutes)"
	log "$2: checksum matches SHA256SUMS"
}

# get_file NAME DEST: the file NAME of the source into DEST (tmpfs).
get_file() {
	if [ -n "$SOURCE" ]; then
		[ -r "$SOURCE/$1" ] || fail "cannot read $SOURCE/$1"
		head_bytes $((MAX_BYTES + 1)) "$SOURCE/$1" > "$2" || fail "cannot read $SOURCE/$1"
	else
		fetch "$URL/$1" "$2" "$MAX_BYTES"
	fi
	size=$(wc -c < "$2" | tr -d ' ')
	[ "$size" -le "$MAX_BYTES" ] || fail "$1 is more than $MAX_BYTES bytes"
}

# --- the choice: countries and positions ----------------------------------------------------------------------------

xml_decode() {
	sed 's/&quot;/"/g; s/&apos;/'"'"'/g; s/&lt;/</g; s/&gt;/>/g; s/&amp;/\&/g'
}

# names_of FILE LIST: the names of the entries of a list, one per line.
names_of() {
	sed -n "s/.*<$(entry_of "$2") [^>]*name=\"\([^\"]*\)\".*/\1/p" "$1" 2>/dev/null | xml_decode
}

# scan_name LIST: the region or provider set in Neutrino's scan settings (scan.conf in its configuration folder:
# terrestrialName, cableName; "none" when never set).
scan_name() {
	case $1 in cables) sn_key=cableName ;; terrestrial) sn_key=terrestrialName ;; *) return 0 ;; esac
	sed -n "s/^$sn_key=//p" "$CONFIGDIR/scan.conf" 2>/dev/null | tail -n 1 | tr -d '\r' | grep -vx none
}

# image_country NAME: the country of a region or provider of the lists the Neutrino images bring (the same in NI,
# neutrino-ddt, neutrino-tangos and gui-neutrino). Not here: names for any country ("DVB-T/T2-Auto", "All (SR6900)")
# and "KMS Frankfurt", the first of cables.xml: Neutrino fills that one in by itself.
image_country() {
	case $1 in
		"Berlin/Brandenburg (DVB-T2)"|"Braunschweig (Broitzem+Kraftwerk) (DVB-T2)"|"Bremen-Walle/Bremerhaven (DVB-T2)"|\
		"Duesseldorf/Ruhrgebiet (DVB-T2)"|"Essen (DVB-T2)"|"Gera (Roschuetz) (DVB-T2)"|"Halle (Stadt) (DVB-T2)"|\
		"Hamburg/Luebeck (DVB-T2)"|"Hanau (DVB-T2)"|"Hannover/Braunschweig (DVB-T2)"|\
		"Heidelberg/BadenBaden/Donnersberg/Pforzheim (DVB-T2)"|"Kiel (DVB-T2)"|"Koeln/Bonn (DVB-T2)"|\
		"Landshut, Passau, Pfarrkirchen (DVB-T2)"|"Leipzig (DVB-T2)"|"Muenchen/Suedbayern (DVB-T2)"|\
		"Muenster/NRW (DVB-T2)"|"Nuernberg (Fernmeldeturm) (DVB-T2)"|"Rhein-Main (DVB-T2)"|\
		"Stuttgart-Frauenkopf (DVB-T2)"|"Untersberg bei Salzburg (DVB-T2)") echo de ;;
		"Kabel Deutschland"*|Unitymedia*|"NetCologne MultiKabel"|PYUR|"TeleColumbus Berlin"|"CST Berlin"|M-net|\
		wilhelm.tel|"OstTelCom GmbH"|"Antennengemeinschaft Penig") echo de ;;
		"Ziggo "*|"Upc "*) echo nl ;;
		"Liwest (Austria)") echo at ;;
		"DVB-C Ireland"|"DVB-T Ireland"|"Chorus Ireland") echo ie ;;
		CableUK) echo gb ;;
		"Comhem (Sweden)") echo se ;;
	esac
}

# installed_country LIST NAME: the country of NAME in a list this script installed from the file of one country. Its
# first entry says nothing: Neutrino fills in the first one when the name it had is not in a new list.
installed_country() {
	paths_of "$1"
	[ -f "$src" ] && [ -f "$target" ] || return 0
	ic=$(sed -n "s#^$1/\([a-z][a-z]\)\(-[0-9]*\)\{0,1\}\.xml\$#\1#p" "$src")
	[ -n "$ic" ] && names_of "$target" "$1" | sed 1d | grep -qxF -e "$2" && echo "$ic"
	return 0
}

# zone_country ZONE: its country, from the zone.tab of the image. A zone that Neutrino's own menu (timezone.xml) gives
# for several cities ("Dublin, Lisbon, London": Europe/Dublin) says no country, nor does CET (NI, neutrino-tangos).
zone_country() {
	[ -n "$1" ] || return 0
	grep -F "zone=\"$1\"" "$ROOT/etc/timezone.xml" 2>/dev/null | grep -q 'name="[^"]*,' && return 0
	country_of_zone "$1"
}

# propose_country: PROPOSED (a country code, or empty) and PROPOSED_BY (what it comes from).
propose_country() {
	PROPOSED=""
	for pc_list in terrestrial cables; do
		pc_name=$(scan_name "$pc_list")
		[ -n "$pc_name" ] || continue
		PROPOSED=$(installed_country "$pc_list" "$pc_name")
		[ -n "$PROPOSED" ] || PROPOSED=$(image_country "$pc_name")
		if [ -n "$PROPOSED" ]; then
			PROPOSED_BY="\"$pc_name\", set in Neutrino's $(tuner_word "$pc_list") scan"
			return 0
		fi
	done
	pc_zone=$(box_zone)
	PROPOSED=$(zone_country "$pc_zone")
	PROPOSED_BY="the time zone $pc_zone"
}

# configured_positions: the satellites set up in a tuner of Neutrino, in tenths of a degree (west negative), one per
# line: feN_position_P=P,... (or feA_N_position_P) in zapit's frontend.conf, 12 values of which the last is
# "configured". Positions from 0xE00 on are cable and terrestrial entries.
configured_positions() {
	tr -d '\r' < "$CONFIGDIR/zapit/frontend.conf" 2>/dev/null | awk -F= '
		$1 ~ /^fe[0-9]+(_[0-9]+)?_position_-?[0-9]+$/ { n = split($2, v, ",")
			if (n >= 12 && v[12] + 0 && v[1] + 0 >= -1800 && v[1] + 0 <= 1802 && !seen[v[1] + 0]++) print v[1] + 0 }'
}

# not_in_use LIST: on a box whose tuners are unknown (Coolstream has no nim_sockets): nothing in Neutrino points to a
# tuner for LIST (cables or terrestrial). Neutrino keeps under each tuner of frontend.conf only what that tuner can
# receive: every tuner has a satellite set up and none a cable or terrestrial entry; no region or provider is chosen in
# the scan menu, and the channel list has none. In doubt (a tuner without a satellite, no frontend.conf) it is not so.
not_in_use() {
	[ "$1" != satellites ] || return 1
	[ -z "$(scan_name "$1")" ] || return 1
	! grep -q "<$(entry_of "$1") " "$CONFIGDIR/zapit/services.xml" 2>/dev/null || return 1
	tr -d '\r' < "$CONFIGDIR/zapit/frontend.conf" 2>/dev/null | awk -F= '
		match($1, /^fe[0-9]+(_[0-9]+)?_/) {
			fe = substr($1, 1, RLENGTH)
			tuners[fe] = 1
			if (substr($1, RLENGTH + 1) !~ /^position_-?[0-9]+$/) next
			n = split($2, v, ",")
			if (n < 12 || !(v[12] + 0)) next
			if (v[1] + 0 >= -1800 && v[1] + 0 <= 1802) sat[fe] = 1
			else other = 1
		}
		END { for (fe in tuners) { n_tuners++; if (!(fe in sat)) other = 1 }
			exit !(n_tuners && !other) }'
}

# filter_satellites FILE: only the chosen satellites and those set up in Neutrino stay in FILE. Sets RLABEL.
filter_satellites() {
	RLABEL=satellites.xml
	[ "$POSITIONS" = all ] && return 0
	configured_positions > "$WORK/positions"
	want=$POSITIONS
	if [ "$want" = auto ]; then
		if [ ! -s "$WORK/positions" ]; then
			log "satellites.xml: no satellite is set up in Neutrino ($CONFIGDIR/zapit/frontend.conf): all satellites"
			return 0
		fi
		want=""
	fi
	awk -v want="$want" -v conf="$WORK/positions" '
		function tenths(t) { return int(t * 10 + 0.5) * (t ~ /[Ww]$/ ? -1 : 1) }
		BEGIN {
			while ((getline l < conf) > 0) need[l + 0] = 1
			if (split(want, r, "-") == 2) { range = 1; lo = tenths(r[1]); hi = tenths(r[2]); if (lo > hi) { l = lo; lo = hi; hi = l } }
			else { n = split(want, w, ","); for (i = 1; i <= n; i++) need[tenths(w[i])] = 1 }
		}
		/<sat / { p = $0; sub(/.* position="/, "", p); p += 0; skip = !((p in need) || (range && p >= lo && p <= hi)) }
		!skip
		/<\/sat>/ { skip = 0 }' "$1" > "$1.sel" || fail "could not make the list of the chosen satellites (no room in $TMPFS?)"
	n=$(grep -c '<sat ' "$1.sel")
	if [ "$n" = 0 ]; then
		rm -f "$1.sel"
		fail "satellites.xml has none of the positions $POSITIONS"
	fi
	mv -f "$1.sel" "$1"
	RLABEL="satellites.xml ($POSITIONS)"
	COUNT=$n
	TPS=$(grep -c '<transponder' "$1")
	log "satellites.xml: $n satellites chosen ($POSITIONS$([ "$POSITIONS" = auto ] || [ ! -s "$WORK/positions" ] || echo ", and those set up in Neutrino"))"
}

# merge_lists LIST OUT FILE...: one list of the entries of the files, in their order, with the head of the first one.
# A name that is there already gets " (2)", " (3)", ...: Neutrino finds an entry by its name.
merge_lists() {
	ml_root=$(root_of "$1")
	ml_entry=$(entry_of "$1")
	ml_out=$2
	shift 2
	awk -v root="$ml_root" -v entry="$ml_entry" '
		FNR == 1 { file++; body = 0 }
		$0 ~ "^[ \t]*</" root ">" { body = 0; end = $0; next }
		$0 ~ "^[ \t]*<" root ">" { body = 1; if (file == 1) print; next }
		!body { if (file == 1) print; next }
		index($0, "<" entry " ") {
			p = index($0, " name=\"") + 7
			name = substr($0, p)
			q = index(name, "\"")
			rest = substr(name, q)
			name = substr(name, 1, q - 1)
			new = name
			for (i = 2; new in taken; i++) new = name " (" i ")"
			taken[new] = 1
			print substr($0, 1, p - 1) new rest
			next
		}
		{ print }
		END { print end }' "$@" > "$ml_out"
}

# The names of the chosen list in the source (RNAMES: one, or a file per country). Returns 1 with WHY for a choice that
# can not be met, 2 with WHY for a list that is left alone (no country chosen, cables in parts without a part).
remote_name() {
	WHY=""
	case $1 in
		satellites) RNAMES=satellites.xml ;;
		cables)
			RNAMES=cables.xml
			if [ "$CABLE_COUNTRIES" != all ]; then
				if have_index && ! grep -q '^cables/' "$INDEX"; then
					log "cables.xml is not published per country in this source: the whole file is used"
				else
					country_files cables "$CABLE_COUNTRIES"
					return
				fi
			fi
			[ -n "$CABLE_PART" ] && RNAMES="cables-$CABLE_PART.xml"
			if have_index && ! in_index "$RNAMES"; then
				if [ -n "$CABLE_PART" ] && in_index cables.xml; then
					log "cables.xml is not published in parts: the whole file is used"
					RNAMES=cables.xml
				elif in_index cables-1.xml; then
					WHY="cables.xml is published in parts (cables-1.xml, ...): choose one with -p N or countries with -C; cables.xml left as it is"
					return 2
				else
					WHY="the source has no $RNAMES"
					return 1
				fi
			fi
			;;
		terrestrial)
			if [ "$COUNTRY" = auto ]; then
				propose_country
				if [ -z "$PROPOSED" ]; then
					WHY="auto: no country found in Neutrino's scan settings or time zone: choose one with -c (the list: countries); terrestrial.xml left as it is"
					return 2
				fi
				if have_index && ! in_index "terrestrial/$PROPOSED.xml"; then
					WHY="auto: $PROPOSED ($PROPOSED_BY) has no single terrestrial list: choose one with -c (the list: countries); terrestrial.xml left as it is"
					return 2
				fi
				log "auto: country $PROPOSED, from $PROPOSED_BY (another one: -c CC)"
				COUNTRY=$PROPOSED
				NEW_COUNTRY=$PROPOSED
			fi
			if [ -z "$COUNTRY" ]; then
				WHY="no country chosen for terrestrial.xml: choose one with -c (the list: countries); terrestrial.xml left as it is"
				return 2
			fi
			country_files terrestrial "$COUNTRY"
			return
			;;
	esac
	return 0
}

# country_files LIST COUNTRIES: RNAMES = the file of each country; returns 1 with WHY when there is none.
country_files() {
	RNAMES=""
	for cc in $(echo "$2" | tr ',' ' '); do
		if have_index && ! in_index "$1/$cc.xml"; then
			if in_index "$1/$cc-1.xml"; then
				WHY="$cc is published in parts: choose one, such as -c $cc-1 (the regions of each part: countries $cc)"
			elif [ "$1" = cables ]; then
				WHY="there is no cable list for $cc (there are: $(sed -n 's#^cables/\(.*\)\.xml$#\1#p' "$INDEX" | sort | tr '\n' ' ' | sed 's/ $//'))"
			else
				WHY="there is no terrestrial list for $cc (the list: countries)"
			fi
			return 1
		fi
		RNAMES="$RNAMES $1/$cc.xml"
	done
	RNAMES=${RNAMES# }
	return 0
}

# get_list LIST: the chosen files of RNAMES, each checked, as $WORK/LIST.xml; COUNT, TPS and RLABEL (what is installed).
get_list() {
	gl_n=0
	gl_count=0
	gl_files=""
	for rname in $RNAMES; do
		gl_n=$((gl_n + 1))
		get_file "$rname" "$WORK/$1.$gl_n"
		check_sum "$WORK/$1.$gl_n" "$rname"
		check_content "$WORK/$1.$gl_n" "$1" "$rname"
		gl_count=$((gl_count + COUNT))
		gl_files="$gl_files $WORK/$1.$gl_n"
	done
	RLABEL=$RNAMES
	if [ "$gl_n" = 1 ]; then
		mv -f "$WORK/$1.1" "$WORK/$1.xml"
	else
		case $1 in cables) max=$MAX_CABLES ;; *) max=$MAX_TERRESTRIAL ;; esac
		[ "$gl_count" -le "$max" ] || fail "$RNAMES have $gl_count entries together; Neutrino can tell at most $max apart: choose fewer countries"
		# shellcheck disable=SC2086  # paths of mktemp, without spaces
		merge_lists "$1" "$WORK/$1.xml" $gl_files || fail "could not put $RNAMES together (no room in $TMPFS?)"
		# shellcheck disable=SC2086
		rm -f $gl_files
		check_content "$WORK/$1.xml" "$1" "$1.xml of $RNAMES"
		[ "$COUNT" = "$gl_count" ] || fail "$1.xml put together from $RNAMES has $COUNT entries, not $gl_count"
		log "$1.xml: put together from $RNAMES"
	fi
	[ "$1" = satellites ] && filter_satellites "$WORK/$1.xml"
	return 0
}

# note_limits: what the new lists do to Neutrino's made-up positions and to the region or provider set in it.
note_limits() {
	for l in $install; do
		[ "$l" = satellites ] && continue
		names_of "$WORK/$l.xml" "$l" > "$WORK/names"
		name=$(scan_name "$l")
		if [ -n "$name" ] && ! grep -qxF -e "$name" "$WORK/names"; then
			log "note: \"$name\", set in Neutrino's $(tuner_word "$l") scan, is not in the new $l.xml: choose it again in the scan menu"
		fi
		# Entries of the channel list (services.xml) with a name the list does not have are numbered after it.
		case $l in cables) max=$MAX_CABLES ;; *) max=$MAX_TERRESTRIAL ;; esac
		count=$(grep -c . "$WORK/names")
		more=$(names_of "$CONFIGDIR/zapit/services.xml" "$l" | grep -cvxF -f "$WORK/names")
		[ $((count + more)) -le "$max" ] ||
			log "note: $l.xml has $count entries and Neutrino's channel list $more others, together more than the $max it can tell apart: choose fewer countries"
	done
	tuners_known && { has_tuner cables && has_tuner terrestrial || return 0; }
	total=0
	for l in cables terrestrial; do
		paths_of "$l"
		[ -f "$WORK/$l.xml" ] && target="$WORK/$l.xml"
		[ -f "$target" ] && total=$((total + $(grep -c "<$(entry_of "$l") " "$target")))
	done
	[ "$total" -le "$MAX_DDT" ] ||
		log "note: cables.xml and terrestrial.xml have $total entries together; neutrino-ddt tells only $MAX_DDT apart: there choose the countries of cables.xml too (-C)"
}

# check_content FILE LIST NAME: the checks of a list as Neutrino reads it; sets COUNT (entries) and TPS (transponders).
check_content() {
	f=$1
	what=$3
	head_bytes 5 "$f" | grep -q '^<?xml' || fail "$what is not an XML file"
	# Only UTF-8 (UTF-16 and UTF-32 do not start with "<?xml" in ASCII): grep can not see a DOCTYPE in another encoding.
	if head -n 1 "$f" | grep -qi 'encoding'; then
		head -n 1 "$f" | grep -qiE "encoding[[:space:]]*=[[:space:]]*[\"']utf-8[\"']" ||
			fail "$what declares an encoding other than UTF-8"
	fi
	grep -qi -e '<!doctype' -e '<!entity' "$f" && fail "$what contains a DOCTYPE or entities"
	root=$(root_of "$2")
	entry=$(entry_of "$2")
	grep -q "<$root>" "$f" || fail "$what has no <$root> element"
	grep -q "</$root>" "$f" || fail "$what is incomplete (no </$root>)"
	COUNT=$(grep -c "<$entry " "$f")
	closed=$(grep -c "</$entry>" "$f")
	[ "$COUNT" = "$closed" ] || fail "$what is damaged: $COUNT <$entry> but $closed </$entry>"
	case $2 in
		satellites) min=$MIN_SATS; max=0 ;;
		cables) min=1; max=$MAX_CABLES ;;
		terrestrial) min=1; max=$MAX_TERRESTRIAL ;;
	esac
	[ "$COUNT" -ge "$min" ] || fail "$what has $COUNT entries, at least $min expected"
	[ "$max" = 0 ] || [ "$COUNT" -le "$max" ] || fail "$what has $COUNT entries; Neutrino can tell at most $max apart"
	bad=$(grep "<$entry " "$f" | grep -v 'name="[^"]' | grep -c .)
	[ "$bad" = 0 ] || fail "$what: $bad entries without a name"
	if [ "$2" = satellites ]; then
		bad=$(grep '<sat ' "$f" | grep -v 'position="-\{0,1\}[0-9]' | grep -c .)
		[ "$bad" = 0 ] || fail "$what: $bad satellites without a position"
	fi
	TPS=$(grep -c '<transponder' "$f")
	[ "$TPS" -gt 0 ] || fail "$what has no transponders"
	bad=$(grep '<transponder' "$f" | grep -v '/>' | grep -c .)
	[ "$bad" = 0 ] || fail "$what: $bad transponders not closed"
	attrs="frequency"
	[ "$2" = terrestrial ] || attrs="$attrs symbol_rate"
	[ "$2" = satellites ] && attrs="$attrs polarization"
	for a in $attrs; do
		bad=$(grep '<transponder' "$f" | grep -v " $a=\"[0-9]" | grep -c .)
		[ "$bad" = 0 ] || fail "$what: $bad transponders without $a"
	done
	if have xmllint; then
		xmllint --noout --nonet "$f" >/dev/null 2>&1 || fail "$what is not well-formed XML (xmllint)"
	fi
	return 0
}

paths_of() {
	target="$CONFIGDIR/$1.xml"
	bak="$target.$TAG.bak"
	orig="$target.orig"
	mark="$target.$TAG"  # exists when the file was written by this script and the image had none
	src="$target.$TAG.source"  # the name of the installed file in the source (terrestrial/gb-2.xml)
	new="$target.$TAG.new"  # the new list, put ready next to the installed one; $bak.new and $src.new go with it
}

# Swap two files by renames in one folder ($1 may be missing). When it fails both are as they were.
swap() {
	if [ -f "$1" ]; then
		mv -f "$1" "$1.swap.$$" || return 1
		mv -f "$2" "$1" || { mv -f "$1.swap.$$" "$1"; return 1; }
		mv -f "$1.swap.$$" "$2"
	else
		mv -f "$2" "$1"
	fi
}

# --- replacing the lists together -------------------------------------------------------------------------------------
# First everything that needs room on the flash is put ready next to the lists (stage_list), then only renames follow
# (commit_list). What goes wrong on the way is taken back (undo_lists), so every list stays as it was.

# stage_list LIST: put its new file, its backup and the first time the image's list ready, each flushed to the flash. The
# backup is a second name of the installed list (a hard link), which takes no room; a copy where links are not possible.
# Returns 1 with WHY.
stage_list() {
	paths_of "$1"
	STAGED="$STAGED $1"
	if [ -f "$target" ]; then
		: > "$WORK/$1.had"
		if [ ! -f "$orig" ] && [ ! -f "$mark" ]; then
			WHY="could not keep the image's list as $orig (flash full?)"
			copy_whole "$target" "$orig" || return 1
			: > "$WORK/$1.orig"
		fi
		WHY="could not make the backup $bak (flash full?)"
		ln "$target" "$bak.new" 2>/dev/null || copy_whole "$target" "$bak.new" || return 1
	fi
	WHY="could not write $target (flash full?)"
	copy_whole "$WORK/$1.xml" "$new" && copy_whole "$WORK/$1.name" "$src.new"
}

# commit_list LIST: the installed list becomes the backup, the new one takes its place. After a power cut there is the old
# list or the new one, never an empty one. Returns 1 with WHY.
commit_list() {
	paths_of "$1"
	WHY="could not replace $target"
	: > "$WORK/$1.commit"
	[ ! -f "$bak" ] || mv -f "$bak" "$bak.old" || return 1
	if [ -f "$WORK/$1.had" ]; then
		mv -f "$bak.new" "$bak" || return 1
	elif [ ! -f "$mark" ]; then
		: > "$WORK/$1.mark"
		true > "$mark" || return 1  # not ":", whose failing redirection ends dash
	fi
	mv -f "$new" "$target"
}

# finish_list LIST: after every rename: the names of the files in the source move along, the old backup goes.
finish_list() {
	paths_of "$1"
	rm -f "$bak.old" "$bak.source"
	[ ! -f "$bak" ] || [ ! -f "$src" ] || mv -f "$src" "$bak.source"
	mv -f "$src.new" "$src"
}

# undo_lists: the lists of STAGED as they were before stage_list and commit_list.
undo_lists() {
	undo=$STAGED
	STAGED=""
	for ul in $undo; do
		paths_of "$ul"
		if [ -f "$WORK/$ul.commit" ]; then
			if [ -f "$WORK/$ul.had" ] && [ ! -f "$bak.new" ]; then
				if [ -f "$new" ]; then
					rm -f "$bak"
				elif ! mv -f "$bak" "$target"; then
					log "ERROR: could not put back $target: its version of before is $bak"
					continue
				fi
			elif [ ! -f "$WORK/$ul.had" ] && [ ! -f "$new" ]; then
				rm -f "$target"
			fi
			[ ! -f "$bak.old" ] || mv -f "$bak.old" "$bak"
		fi
		rm -f "$new" "$bak.new" "$src.new" "$CONFIGDIR/.$ul.xml"*".$$"
		[ ! -f "$WORK/$ul.orig" ] || rm -f "$orig"
		[ ! -f "$WORK/$ul.mark" ] || rm -f "$mark"
		rm -f "$WORK/$ul.had" "$WORK/$ul.commit" "$WORK/$ul.orig" "$WORK/$ul.mark"
	done
}

# tidy_lists: what a run that was cut off (power cut) left next to the lists. With the new list still ready the old one was
# not replaced yet: its backup goes back. Without it the list was replaced: only finish_list was left to do.
tidy_lists() {
	for l in satellites cables terrestrial; do
		paths_of "$l"
		rm -f "$CONFIGDIR/.$l.xml"*.[0-9]*  # a half copy of copy_whole
		if [ -f "$new" ] || [ ! -f "$src.new" ]; then
			[ ! -f "$bak.old" ] || mv -f "$bak.old" "$bak"
			[ ! -f "$new" ] || [ -f "$target" ] || rm -f "$mark"
			rm -f "$new" "$bak.new" "$src.new"
		else
			finish_list "$l"
		fi
	done
}

# place LIST...: replace these lists together. Returns 1 with WHY when one can not be put ready, 2 when one can not be
# replaced; every list is then as it was. No signal comes between the renames.
place() {
	for l in "$@"; do
		stage_list "$l" || { undo_lists; return 1; }
	done
	trap '' INT TERM HUP PIPE
	for l in "$@"; do
		commit_list "$l" || { undo_lists; trap 'exit 1' INT TERM HUP PIPE; return 2; }
	done
	STAGED=""
	for l in "$@"; do
		finish_list "$l"
	done
	sync
	# From here a list has changed: a terminal that goes away does not keep Neutrino from reading it.
	trap 'exit 1' INT TERM
	PLACED="$PLACED $*"
}

# place_lists: the lists of $install, all of them or none; without room for that one at a time, and what does not fit stays
# as it was. PLACED: the lists that were replaced; NOT_PLACED: the others.
place_lists() {
	PLACED=""
	NOT_PLACED=""
	# shellcheck disable=SC2086  # a list of words
	set -- $install
	place "$@"
	case $? in
		0) return 0 ;;
		2) fail "$WHY: every list stays as it was" ;;
	esac
	[ $# -gt 1 ] || fail "$WHY: every list stays as it was"
	log "no room to put $# new lists ready before the first one is replaced: one at a time"
	for one in "$@"; do
		place "$one" && continue
		log "$one.xml: $WHY, it stays as it was"
		NOT_PLACED="$NOT_PLACED $one"
	done
	[ -n "$PLACED" ] || fail "$WHY: every list stays as it was"
}

# The names of the files of a list of lists: satellites.xml, cables.xml.
file_names() {
	# shellcheck disable=SC2086  # a list of words
	printf '%s.xml\n' $1 | awk '{ printf "%s%s", (NR > 1 ? ", " : ""), $0 }'
}

neutrino_running() {
	have pidof || return 0
	pidof neutrino >/dev/null 2>&1
}

restart_neutrino() {
	pick_downloader
	out="$WORK/restart"
	if [ "$DOWNLOADER" = curl ]; then
		curl -fsS --max-time 15 -o "$out" "$WEBIF/control/restart" 2>/dev/null || return 1
	else
		# shellcheck disable=SC2046  # wget_once: no option or one word
		wget -q $(wget_once) -T 15 -O "$out" "$WEBIF/control/restart" 2>/dev/null || return 1
	fi
	grep -qi '^ok' "$out"
}

# Let Neutrino read the changed lists ($1: 1 when entries were added, removed or renamed).
reload() {
	if [ "$RELOAD" = none ]; then
		log "not reloaded (-R none): restart Neutrino to use the new lists"
		return 0
	fi
	if ! neutrino_running; then
		log "Neutrino is not running: it reads the new lists when it starts"
		return 0
	fi
	if [ "$RELOAD" = restart ]; then
		if restart_neutrino; then
			log "asked Neutrino to restart ($WEBIF/control/restart); it refuses while recording"
			return 0
		fi
		log "Neutrino's web interface did not restart it (switched off, a password, or no /control/restart): reloading with pzapit -c instead"
	fi
	if ! have pzapit; then
		log "no pzapit on this image: restart Neutrino to use the new lists"
		return 0
	fi
	if [ "$RELOAD" = zapit-bg ]; then
		pzapit -c >/dev/null 2>&1 &
		log "asked zapit to read the lists again (pzapit -c)"
	elif pzapit -c >/dev/null 2>&1; then
		log "zapit read the lists again (pzapit -c)"
	else
		log "pzapit -c failed: restart Neutrino to use the new lists"
		return 0
	fi
	[ "$1" = 1 ] && [ "$RELOAD" != restart ] &&
		log "entries were added, removed or renamed: the scan menu shows them as they are after a restart of Neutrino"
	return 0
}

script_path() {
	case $0 in /*) echo "$0" ;; *) echo "$(cd "$(dirname "$0")" && pwd)/$(basename "$0")" ;; esac
}

# --- commands -------------------------------------------------------------------------------------------------------

CRON_MISSING="not available on this image (no crontab command)"

cmd_cron() {
	if ! have "$CRONTAB"; then
		log "cron: $CRON_MISSING; nothing changed. Run $(basename "$0") by hand to update the lists"
		return 0
	fi
	# The job of this script is found by its marker (cron_lines of lists-common.sh); the other lines stay.
	self=$(script_path)
	mine=$(cron_lines mine "$self")
	current=$(cron_lines others "$self")
	if [ "$1" = uncron ]; then
		if [ -z "$mine" ]; then
			log "no weekly job of this script in the crontab: nothing removed"
			return 0
		fi
		printf '%s\n' "$current" | grep -v '^$' | crontab_write || exit 1  # crontab_write runs in the subshell of the pipe: its fail ends only that
		log "weekly job removed: $mine"
		return 0
	fi
	# A fixed random moment per box (once, at install): any day, between 01:00 and 06:00, so that not every box asks
	# GitHub at the same minute.
	moment=$(awk 'BEGIN { srand(); m = int(rand() * 300); printf "%d %d %d", m % 60, 1 + int(m / 60), int(rand() * 7) }' 2>/dev/null)
	# shellcheck disable=SC2086 # three numbers, split on purpose
	set -- $moment
	case "$1:$2:$3" in *[!0-9:]*|::*|*::*|:*) set -- 17 4 0 ;; esac
	job="$1 $2 * * $3 $(cron_command "$self") -q # $CRON_MARK"
	{ printf '%s\n' "$current" | grep -v '^$'; echo "$job"; } | crontab_write || exit 1  # crontab_write runs in the subshell of the pipe: its fail ends only that
	log "weekly job installed: $job (busybox crond must run for it)"
}

cmd_countries() {
	start_work
	[ -n "$SOURCE" ] || check_downloader
	load_index || fail "this source has no SHA256SUMS to list the countries from: choose one with -c yourself"
	if [ -z "$1" ]; then
		sed -n 's#^terrestrial/\([a-z][a-z]*\)\(-[0-9][0-9]*\)\{0,1\}\.xml$#\1#p' "$INDEX" | sort -u | while read -r cc; do
			n=$(grep -c "^terrestrial/$cc-[0-9][0-9]*\.xml$" "$INDEX")
			if [ "$n" -gt 0 ]; then echo "$cc ($n parts: $cc-1 to $cc-$n)"; else echo "$cc"; fi
		done
		return 0
	fi
	cc=${1%%-*}
	valid_country "$cc" || { echo "countries expects a country code in lower case: nl, gb, generic"; exit 2; }
	if in_index "terrestrial/$cc.xml"; then
		parts=$cc
	else
		parts=$(sed -n "s#^terrestrial/\\($cc-[0-9][0-9]*\\)\\.xml\$#\\1#p" "$INDEX" | sort -t - -k 2 -n)
	fi
	[ -n "$parts" ] || fail "there is no terrestrial list for $cc"
	for p in $parts; do
		get_file "terrestrial/$p.xml" "$WORK/part.xml"
		n=$(grep -c '<terrestrial ' "$WORK/part.xml")
		first=$(sed -n '/<terrestrial /{s/.*name="\([^"]*\)".*/\1/p;q;}' "$WORK/part.xml" | xml_decode)
		last=$(grep '<terrestrial ' "$WORK/part.xml" | tail -n 1 | sed 's/.*name="\([^"]*\)".*/\1/' | xml_decode)
		if [ "$n" = 1 ]; then echo "$p  1 region: $first"; else echo "$p  $n regions: $first ... $last"; fi
	done
}

yes_no() { if has_tuner "$1"; then echo yes; else echo no; fi; }

# Whether update handles list $1: with auto (the default) and known tuners only with a tuner for it (Neutrino reads
# cables.xml and terrestrial.xml only with such a tuner); a list named with -o also without, with a note. With unknown
# tuners every list, unless nothing in Neutrino points to a tuner for it.
wanted() {
	if ! tuners_known; then
		[ "$AUTO" = 1 ] && not_in_use "$1" || return 0
		log "$1.xml: left as it is: only satellites are set up in Neutrino and $NIM does not name the tuners (-o $1 installs it anyway)"
		return 1
	fi
	has_tuner "$1" && return 0
	if [ "$AUTO" = 1 ]; then
		log "$1.xml: no $(tuner_word "$1") tuner in $NIM, left as it is (Neutrino reads it only with such a tuner; -o $1 installs it anyway)"
		return 1
	fi
	log "note: this box has no $(tuner_word "$1") tuner; $1.xml is installed because -o asks for it"
	return 0
}

cmd_status() {
	if [ -n "$SOURCE" ]; then echo "source: $SOURCE"; else echo "source: $URL"; fi
	echo "lists in: $CONFIGDIR (settings: $CONF)"
	if [ -n "$COUNTRY" ]; then echo "country of terrestrial.xml: $COUNTRY"; else echo "country of terrestrial.xml: none chosen"; fi
	echo "countries of cables.xml: $CABLE_COUNTRIES"
	echo "satellites: $POSITIONS"
	[ -n "$CABLE_PART" ] && echo "part of cables.xml: $CABLE_PART"
	echo "after a change: $RELOAD"
	if tuners_known; then
		echo "tuners ($NIM): satellite $(yes_no satellites), cable $(yes_no cables), terrestrial $(yes_no terrestrial)"
	elif [ "$AUTO" = 1 ]; then
		used=""
		for l in $LISTS; do not_in_use "$l" || used="$used $l"; done
		if [ "$used" = "$LISTS" ]; then
			echo "tuners: unknown ($NIM can not be read): an update handles all three lists"
		else
			echo "tuners: unknown ($NIM can not be read); only satellites are set up in Neutrino: an update handles $(file_names "$used")"
		fi
	else
		echo "tuners: unknown ($NIM can not be read)"
	fi
	[ "$AUTO" = 1 ] || echo "lists of an update: $(file_names "$LISTS")"
	for l in satellites cables terrestrial; do
		paths_of "$l"
		if [ -f "$target" ]; then
			line="$l.xml: $(grep -c "<$(entry_of "$l") " "$target") entries, $(grep -c '<transponder' "$target") transponders"
			if [ -f "$src" ]; then line="$line, from $(cat "$src")"; else line="$line, the image's list"; fi
		else
			line="$l.xml: none"
		fi
		[ -f "$bak" ] && line="$line; previous version kept"
		[ -f "$orig" ] && line="$line; the image's list kept"
		echo "$line"
	done
	if have "$CRONTAB"; then
		job=$(cron_lines mine "$(script_path)")
		echo "cron: ${job:-no weekly job (install it with: $(basename "$0") cron)}"
	else
		echo "cron: $CRON_MISSING"
	fi
}

# After previous and original: the weekly job installs the newest lists again.
note_weekly() {
	have "$CRONTAB" && [ -n "$(cron_lines mine "$(script_path)")" ] || return 0
	log "note: the weekly job installs the newest lists again; to stop it: $(basename "$0") uncron"
}

cmd_previous() {
	start_work
	changed=0
	names=0
	failed=0
	for l in $LISTS; do
		paths_of "$l"
		[ -f "$bak" ] || { log "$l.xml: no previous version"; continue; }
		if ! grep -q "</$(root_of "$l")>" "$bak"; then
			log "ERROR: $bak is incomplete: not put back, $target stays"
			failed=1
			continue
		fi
		[ "$DRY" = 1 ] && { log "would put back the previous $l.xml"; continue; }
		entries_of "$target" > "$WORK/before"
		if ! swap "$target" "$bak"; then
			log "ERROR: could not put back $bak, $target stays"
			failed=1
			continue
		fi
		if [ -f "$bak.source" ] || [ -f "$src" ]; then
			[ -f "$bak.source" ] || : > "$bak.source"
			swap "$src" "$bak.source"
			[ -s "$src" ] || rm -f "$src"
			[ -s "$bak.source" ] || rm -f "$bak.source"
		fi
		entries_of "$target" | cmp -s - "$WORK/before" || names=1
		changed=1
		log "$l.xml: the previous version is back (again: undo)"
	done
	[ "$changed" = 1 ] && reload "$names"
	[ "$DRY" = 1 ] || note_weekly
	return "$failed"
}

cmd_original() {
	start_work
	changed=0
	names=0
	failed=0
	for l in $LISTS; do
		paths_of "$l"
		entries_of "$target" > "$WORK/before"
		if [ -f "$orig" ]; then
			# A half copy (a full flash or a power cut) is never put back.
			if ! grep -q "</$(root_of "$l")>" "$orig"; then
				log "ERROR: $orig is incomplete: not put back, $target stays"
				failed=1
				continue
			fi
			[ "$DRY" = 1 ] && { log "would put back $orig"; continue; }
			if ! mv -f "$orig" "$target"; then
				log "ERROR: could not put back $orig, $target stays"
				failed=1
				continue
			fi
			rm -f "$bak" "$mark" "$src" "$bak.source"
			log "$l.xml: the image's list is back"
		elif [ -f "$mark" ]; then
			[ "$DRY" = 1 ] && { log "would remove $target"; continue; }
			rm -f "$target" "$bak" "$mark" "$src" "$bak.source"
			log "$l.xml: removed (the image had none)"
		else
			log "$l.xml: nothing to put back, it was not written by this script"
			continue
		fi
		entries_of "$target" | cmp -s - "$WORK/before" || names=1
		changed=1
	done
	[ "$changed" = 1 ] && reload "$names"
	[ "$DRY" = 1 ] || note_weekly
	return "$failed"
}

# other_satellites NAME NEW: NAME is a satellites.xml of chosen satellites (filter_satellites) and NEW has others than the
# installed list $target: the setup of Neutrino changed.
other_satellites() {
	case $1 in "satellites.xml ("*) ;; *) return 1 ;; esac
	for os_file in "$2" "$target"; do
		sed -n 's/.*<sat .*position="\([^"]*\)".*/\1/p' "$os_file" | sort > "$WORK/satellites.$([ "$os_file" = "$target" ] && echo old || echo new)"
	done
	! cmp -s "$WORK/satellites.old" "$WORK/satellites.new"
}

cmd_update() {
	trim_log
	[ -d "$CONFIGDIR" ] || fail "$CONFIGDIR does not exist (is this a Neutrino image? -d chooses another folder)"
	start_work
	if [ -n "$SOURCE" ]; then log "using the lists in $SOURCE"; else log "downloading from $URL"; check_downloader; fi
	if ! load_index && [ -z "$SOURCE" ]; then
		[ "$URL" = "$DEFAULT_URL" ] && fail "could not read SHA256SUMS of the default source (no network, or the lists moved: see -u and -s), nothing installed"
		log "no usable SHA256SUMS in $URL"
	fi
	todo=""
	for l in $LISTS; do
		wanted "$l" || continue
		remote_name "$l"
		case $? in
			1) fail "$WHY" ;;
			2) log "$WHY"; continue ;;
		esac
		get_list "$l"
		echo "$RLABEL" > "$WORK/$l.name"
		echo "$COUNT $TPS" > "$WORK/$l.count"
		todo="$todo $l"
	done
	# Every chosen list passed: the choices of -c and -p are kept, then the lists are compared with the installed ones.
	if [ "$DRY" != 1 ]; then
		if [ -n "$NEW_COUNTRY" ] && [ "$NEW_COUNTRY" != auto ]; then set_conf COUNTRY "$NEW_COUNTRY"; log "country of terrestrial.xml: $NEW_COUNTRY (saved)"; fi
		if [ -n "$NEW_CABLE" ]; then set_conf CABLE_COUNTRIES "$NEW_CABLE"; log "countries of cables.xml: $NEW_CABLE (saved)"; fi
		if [ -n "$NEW_POSITIONS" ]; then set_conf POSITIONS "$NEW_POSITIONS"; log "satellites: $NEW_POSITIONS (saved)"; fi
		if [ -n "$NEW_PART" ]; then set_conf CABLE_PART "$NEW_PART"; log "part of cables.xml: $NEW_PART (saved)"; fi
	fi
	install=""
	for l in $todo; do
		paths_of "$l"
		rname=$(cat "$WORK/$l.name")
		read -r count tps < "$WORK/$l.count"
		if same_list "$WORK/$l.xml" "$target"; then
			log "$l.xml: unchanged ($rname, $count entries, $tps transponders)"
			[ "$DRY" = 1 ] || echo "$rname" > "$src"
			continue
		fi
		# The size checks compare with a list this script installed before (the image's own lists differ a lot from
		# these, and another country or choice of satellites is another list).
		if [ -f "$target" ] && [ "$FORCE" != 1 ] && { [ -f "$orig" ] || [ -f "$mark" ]; } && ! other_satellites "$rname" "$WORK/$l.xml" &&
			{ [ "$(cat "$src" 2>/dev/null)" = "$rname" ] || { [ "$l" != terrestrial ] && [ ! -f "$src" ]; }; }; then
			old=$(grep -c '<transponder' "$target")
			if [ "$old" -gt 0 ] && [ $((tps * 4)) -lt $((old * 3)) ]; then
				fail "refused: $rname has $tps transponders, the installed $l.xml $old (more than 25% fewer); use -f to install anyway"
			fi
			if [ "$old" -gt 0 ] && [ "$tps" -gt $((old * 2)) ]; then
				fail "refused: $rname has $tps transponders, more than twice the $old of the installed $l.xml; use -f to install anyway"
			fi
		fi
		install="$install $l"
	done
	if [ -z "$install" ]; then
		[ -n "$todo" ] && log "nothing to install: the lists are up to date"
		return 0
	fi
	note_limits
	if [ "$DRY" = 1 ]; then
		for l in $install; do
			read -r count tps < "$WORK/$l.count"
			log "would install $(cat "$WORK/$l.name") as $CONFIGDIR/$l.xml ($count entries, $tps transponders)"
		done
		return 0
	fi
	for l in $install; do
		paths_of "$l"
		entries_of "$WORK/$l.xml" > "$WORK/entries.new"
		entries_of "$target" > "$WORK/entries.old"
		cmp -s "$WORK/entries.old" "$WORK/entries.new" || : > "$WORK/$l.names"
	done
	place_lists
	names=0
	for l in $PLACED; do
		paths_of "$l"
		read -r count tps < "$WORK/$l.count"
		[ ! -f "$WORK/$l.names" ] || names=1
		log "installed $(cat "$WORK/$l.name") as $target ($count entries, $tps transponders)"
	done
	reload "$names"
	[ -z "$NOT_PLACED" ] || fail "updated: $(file_names "$PLACED"); not updated: $(file_names "$NOT_PLACED") (flash full?)"
}

case $CMD in
	update) cmd_update ;;
	countries) cmd_countries "$ARG" ;;
	status) cmd_status ;;
	previous) cmd_previous ;;
	original) cmd_original ;;
	cron|uncron) cmd_cron "$CMD" ;;
	*) usage ;;
esac
