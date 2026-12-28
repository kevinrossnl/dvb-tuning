#!/bin/sh
# Combine all sources and write the results to $2 (default: out/).
#   $1 (default: open/): the open sources, from open_sources_cached.py (the channel lists and dtv-scan-tables)
#   inputs/feeds/*.json: feeds contributed by the maintainers (dvbgen/feed.py), weight from the table below
#   inputs/receivers/<account>/<receiver>.lamedb5: receiver scans contributed by pull request, weight 3 together
#   (they vote as one group, per account first, see docs/how-it-works/receiver-scans.md "Receiver scans"); scans in
#   inputs/denylist.json, and scans whose "scanned" date is more than 90 days old, are left out. The accounts in
#   curated/trusted-receivers.json keep the weight 3 on their own; other accounts weigh by the number that agree, and
#   one of them alone only makes proposals (report section "Proposals from receivers").
#   $1/previous-satellites-changes.json, previous-cables-changes.json, previous-terrestrial-changes.json and
#   previous-CHANGES.md (optional, results branch): the changes of before, kept when this run changes nothing.
#   $1/previous.xml (optional): the previous output (results branch); satellite names and positions are taken from it
#   first, so the generator keeps its own names and no single source can move positions.
# Position check (dvbgen/positions.py) and position gate (dvbgen/gate.py): $1/positions/ from satellites/positions_sources_cached.py
# (itu.xlsx, celestrak-geo.json, index.json; or the derived itu-filings.json, geo-objects.json), curated/satellites/operators.json and curated/satellites/positions-allowlist.json. The gate holds back
# new positions without an active object or ITU filing ("Positions to review" in the report) and aligns new positions to
# the nearest active object; without the CelesTrak data it is off and nothing is held back (the report says so).
# Channel lists (settings): $1/settings/<maker>.lamedb (satellites/fetch_settings.py), each one source "settings-<maker>" with the
# weight SETTINGS_WEIGHT_<MAKER> (0 = left out). They are no receivers: they do not vote in the receiver group.
#   SETTINGS_WEIGHT_OPENPLI_COMMUNITY (default 1.5): HansSettings, licence CC BY-NC 4.0
#   another maker (only with a licence or the maker's permission): default 0, SETTINGS_WEIGHT_<MAKER in capitals>
# Services (dvbgen/services.py, docs/data/services.md): written to $2/services/<satellites|cables|terrestrial>/<group>/ (services.json, lamedb5,
# channels.dvbv5) when a source reports services; without services no folder is written and the results stay as they
# were. RESULTS_SERVICES=off (or 0, false, no) switches them off. $1/previous-services/ (optional): the services/ folder
# of the previous run (first_seen; a missing service stays until it has been missing on REMOVE_AFTER_DAYS days).
# Also written: $2/sources/satellites/<source>.xml, one satellites.xml per open source and feed (dvbgen/per_source.py; not per
# receiver), listed with origin and licence in the report.
# Cable and terrestrial (dvbgen/networks.py, docs/how-it-works/cables-terrestrial.md "Cable and terrestrial"): $2/cables.xml and
# $2/terrestrial.xml from $1/dtv-scan-tables/dvb-c, dvb-t and the receiver scans whose description has the opt-in for that delivery system
# (weight 3 together, as for satellite; their services go to $2/services/cables|terrestrial/<network>/), with $2/sources/cables|terrestrial/<source>.xml and a section per delivery system in
# the report; nothing when there is no source.  A line that leaves stays for REMOVE_AFTER_DAYS days (previous
# files $1/previous-cables.xml, $1/previous-terrestrial.xml; state $1/retention-<cables|terrestrial>.json, the new one
# in $2). The feeds of official sources in $1/network-feeds/ (cables-terrestrial/sources.py unpack) are reported per
# delivery system and vote only with CABLES_TERRESTRIAL_FEEDS_VOTE=on (default off; dvbgen/official/vote.py).
# Then, when $1/official/ is there (cables-terrestrial/check_official.py fetch), terrestrial.xml is compared with the
# official transmitter lists (report section "Official terrestrial frequencies", $2/terrestrial-official.json; one line
# counts the differences that are new since $1/previous-terrestrial-official.json; information only).
#   RESULTS_CABLE_TERRESTRIAL=off (or 0, false, no) switches cable and terrestrial off; the satellite output is the same
#   either way. dtv-scan-tables weighs 1.
# When the content of every list last changed at its source: sources-cache/list-dates.json (without it "not known") and the feeds (dvbgen/list_ages.py).
# $2/left-out.json: the lines of the feeds with a status, which no list uses (dvbgen/status.py, dvbgen/left_out.py).
# Run from the root of the repository.
set -eu
S=${1:-open}
O=${2:-out}
mkdir -p "$O"
# The time, commit and run of this run (dvbgen/run_info.py), in $2/run.json: one time for every file of the run.
python3 -m dvbgen run-info start "$O" >&2
DVBGEN_RUN_INFO="$O/run.json"
export DVBGEN_RUN_INFO
GENERATED=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["generated"])' "$DVBGEN_RUN_INFO")
# The rows of the report pages per country and position, from every command below (dvbgen/report_pages.py).
DVBGEN_REPORT_PAGES=$(mktemp -d)
export DVBGEN_REPORT_PAGES
# The kinds of lists with networks (cable, terrestrial) and their names, one per line (dvbgen/deliveries.py).
KINDS=$(python3 -m dvbgen.deliveries table)
# kind_field FOLDER N: field N of the kind with that folder (cables, terrestrial); an unknown kind stops the run.
kind_field() {
	printf '%s\n' "$KINDS" | awk -F '\t' -v f="$1" -v n="$2" '$2 == f { print $n; found = 1 } END { exit !found }' \
		|| { echo "unknown kind of list: $1" >&2; exit 2; }
}

# Weight of a feed by its file name; the weights are decided here, not by the feed.
# sat-si: the operators' own lists from the signal (NIT of SES, FastScan of M7). It only confirms (--confirm-only below).
feed_weight() {
	case $1 in
		lyngsat) echo 1.5 ;;
		kingofsat) echo 1 ;;
		sat-si) echo 1.5 ;;
		*) echo 1 ;;
	esac
}

set --
for f in inputs/feeds/*.json; do
	[ -f "$f" ] || continue
	n=$(basename "$f" .json)
	set -- "$@" --source observations:"$n"="$f":"$(feed_weight "$n")"
	case $n in sat-si) set -- "$@" --confirm-only "$n" ;; esac
done
# Weight of a channel list; 0 leaves it out.
settings_weight() {
	case $1 in
		openpli-community) echo "${SETTINGS_WEIGHT_OPENPLI_COMMUNITY:-1.5}" ;;
		*) v=SETTINGS_WEIGHT_$(printf %s "$1" | tr 'a-z-' 'A-Z_'); eval "echo \${$v:-0}" ;;
	esac
}
SETTINGS_USED=""
for f in "$S"/settings/*.lamedb; do
	[ -f "$f" ] || continue
	m=$(basename "$f" .lamedb)
	w=$(settings_weight "$m")
	case $w in 0|0.0|0.00) continue ;; esac
	set -- "$@" --source lamedb:settings-"$m"="$f":"$w"
	SETTINGS_USED="$SETTINGS_USED $m"
done
# Receiver scans that are not blocked; the list (one path per line) is read back for the Run section. Paths are
# always quoted, so a space in a name can not split them.
ALLOWED=$(mktemp)
trap 'rm -rf "$ALLOWED" "$DVBGEN_REPORT_PAGES"' EXIT
EXCLUDED=0
for f in inputs/receivers/*/*.lamedb5; do
	[ -f "$f" ] || continue
	if [ -z "$(python3 scripts/checks/denylist.py filter "$f")" ]; then
		EXCLUDED=$((EXCLUDED + 1))
		continue
	fi
	printf '%s\n' "$f" >> "$ALLOWED"
	set -- "$@" --source lamedb:"$(basename "$(dirname "$f")")/$(basename "$f" .lamedb5)"="$f":3
done
set -- "$@" --align-to file:"$S/previous.xml"  # first: the previous output keeps its positions
rm -rf "$O/services"
case ${RESULTS_SERVICES:-auto} in
	0|off|false|no) ;;
	*) set -- "$@" --services "$O/services" --previous-services "$S/previous-services" --remove-after-days "${REMOVE_AFTER_DAYS:-3}" ;;
esac
# The maintainers' names, order and flags per position (dvbgen/names.py); positions it does not list are named in the
# report and get the name of the previous output, else the heaviest source's.
[ ! -f curated/satellites/names.json ] || set -- "$@" --names-file curated/satellites/names.json
# The maintainers' corrections (dvbgen/corrections.py): "add" outweighs all other sources, "remove" leaves lines out.
[ ! -f curated/satellites/corrections.json ] || set -- "$@" --corrections curated/satellites/corrections.json
# The downloaded files of the position check, else the derived lists of the cache branch's reference (written by
# satellites/positions_sources_cached.py when the GitHub Actions cache lost the downloaded file).
ITU="$S/positions/itu.xlsx"
[ -f "$ITU" ] || ITU="$S/positions/itu-filings.json"
CELESTRAK="$S/positions/celestrak-geo.json"
[ -f "$CELESTRAK" ] || CELESTRAK="$S/positions/geo-objects.json"
TRUSTED=curated/trusted-receivers.json
# What the providers broadcast about their transponders, read by receivers: one vote with sat-si, and it only confirms.
set -- "$@" --receiver-si 1.5 --joint signal-text=sat-si,receiver-si
# LyngSat is enough alone for a transponder.
set -- "$@" --enough-alone lyngsat
python3 -m dvbgen combine "$@" --trusted "$TRUSTED" \
	--min-sources 99 --single-source-weight 2 --names-from file:"$S/previous.xml" \
	--previous "$S/previous.xml" --celestrak "$CELESTRAK" --itu "$ITU" \
	--approved curated/satellites/positions-allowlist.json \
	--out "$O/satellites.xml" --report "$O/README.md" --provenance "$O/satellites-provenance.json" --per-source "$O/sources/satellites" \
	--reception "$O/satellites-reception.json"
# A transponder of the previous output that is missing now stays until it has been missing on REMOVE_AFTER_DAYS
# (default 3) different days in a row (dvbgen/retention.py; state: $1/satellites-retention.json from the results branch,
# the new one in $2).
python3 scripts/satellites/keep_missing.py apply "$O" --previous "$S/previous.xml" --state "$S/satellites-retention.json" \
	--names curated/satellites/names.json
# What changed for users since the previous output (first run: "First version").
python3 -m dvbgen changes --old "$S/previous.xml" --new "$O/satellites.xml" --provenance "$O/satellites-provenance.json" \
	--out "$O/CHANGES.md" --json "$O/satellites-changes.json" --generated "$GENERATED"
python3 scripts/satellites/keep_missing.py annotate "$O"
# Are the positions real? The report (satellites-positions.md) changes nothing and never stops the run; the gate in combine above
# uses the same data.
python3 -m dvbgen positions --satellites "$O/satellites.xml" --itu "$ITU" \
	--celestrak "$CELESTRAK" --operators curated/satellites/operators.json --fetched "$S/positions/index.json" \
	--out "$O/satellites-positions.md" --json "$O/satellites-positions.json" || echo "position check failed (information only)" >&2
# CHANGES.md has a section per file: satellites.xml first, then cables.xml and terrestrial.xml (when written).
{ printf '## Satellites (satellites.xml)\n\n'; cat "$O/CHANGES.md"; } > "$O/CHANGES.md.tmp" && mv "$O/CHANGES.md.tmp" "$O/CHANGES.md"
# Cable and terrestrial: one cables.xml and one terrestrial.xml (see the top of this script).
CT_DONE=""
case ${RESULTS_CABLE_TERRESTRIAL:-auto} in
	0|off|false|no) ;;
	*)
	while IFS='	' read -r d f _ _ _ dtv folder _; do
		set --
		[ ! -d "$S/dtv-scan-tables/$folder" ] || set -- "$@" --source "$dtv:dtv-scan-tables=$S/dtv-scan-tables:1"
		# The TV channels per country (dvbgen/sources/atsc.py), heavier than the open lists: it has the current band.
		[ ! -f "curated/$f/plan.json" ] || set -- "$@" --source "channel-plan:channel-plan=curated/$f/plan.json:2"
		# Receiver scans (not blocked) whose description opts in to this delivery system, weight 3 together.
		while IFS= read -r r; do
			[ -n "$r" ] || continue
			python3 -c 'import sys; from dvbgen.sources import lamedb as l; sys.exit(0 if sys.argv[2] in l.receiver_networks(l.description(sys.argv[1])) else 1)' "$r" "$d" || continue
			set -- "$@" --source lamedb:"$(basename "$(dirname "$r")")/$(basename "$r" .lamedb5)"="$r":3
		done < "$ALLOWED"
		# The lists to search every channel, by calculation (dvbgen/sources/scan_lists.py). Only next to another source:
		# when every download is missing there is no list, not one with only these.
		if [ -f "curated/$f/scan-lists.json" ] && { [ $# -gt 0 ] || [ -d "$S/network-feeds" ]; }; then
			set -- "$@" --source "scan-$d:scan-lists=curated/$f/scan-lists.json:1"
		fi
		[ $# -gt 0 ] || continue
		[ ! -f "sources-cache/list-dates.json" ] || set -- "$@" --list-dates "sources-cache/list-dates.json"
		[ ! -f "curated/$f/names.json" ] || set -- "$@" --names-file "curated/$f/names.json"
		[ ! -f "curated/$f/corrections.json" ] || set -- "$@" --corrections "curated/$f/corrections.json"
		# Terrestrial lines above the broadcasting band of their country (dvbgen/bandlimits.py)
		[ ! -f "curated/$f/band-limits.json" ] || set -- "$@" --band-limits "curated/$f/band-limits.json"
		# Networks that went into another one (dvbgen/joined_networks.py)
		[ ! -f "curated/$f/joined-networks.json" ] || set -- "$@" --joined "curated/$f/joined-networks.json"
		# Country list, area lists and main stations for the countries with an official feed (dvbgen/regions.py)
		[ ! -f "curated/$f/regions.json" ] || set -- "$@" --regions "curated/$f/regions.json"
		case ${RESULTS_SERVICES:-auto} in
			0|off|false|no) ;;
			*) set -- "$@" --services "$O/services" --previous-services "$S/previous-services" ;;
		esac
		# Feeds of official sources (cables-terrestrial/sources.py unpack): in the report; they vote only with
		# CABLES_TERRESTRIAL_FEEDS_VOTE=on (dvbgen/official/vote.py).
		[ ! -d "$S/network-feeds" ] || set -- "$@" --feeds "$S/network-feeds"
		python3 -m dvbgen networks --delivery "$d" "$@" --trusted "$TRUSTED" --out "$O/$f.xml" --report "$O/README.md" --per-source "$O/sources/$f" \
			--previous "$S/previous-$f.xml" --state "$S/$f-retention.json" --state-out "$O/$f-retention.json" \
			--remove-after-days "${REMOVE_AFTER_DAYS:-3}" --provenance "$O/$f-provenance.json" \
			--changes-json "$O/$f-changes.json" --changes-md "$O/CHANGES.md" --generated "$GENERATED" \
			--region-ids "curated/$f/region-ids.json" --regions-out "$O/$f-regions.json" --previous-regions "$S/previous-$f-regions.json"
		CT_DONE="$CT_DONE $f"
		# The old names (the lists of the images, the former names of this project) -> the regions or providers by stable
		# ID (dvbgen/region_map.py). The names of the lists of the images are a
		# fixed table, which goes from run to run; without a run before it is the one of curated/$f/. Not for atsc.xml: its
		# lists have no such table.
		case $f in cables|terrestrial)
			OLD_NAMES="$S/previous-$f-region-map.json"
			[ -f "$OLD_NAMES" ] || OLD_NAMES="curated/$f/region-map.json"
			python3 scripts/results/region_ids.py map "$O/$f.xml" "$O/$f-regions.json" "$O/$f-region-map.json" \
				--ids "curated/$f/region-ids.json" --previous-regions "$S/previous-$f-regions.json" --previous-map "$OLD_NAMES" \
				|| echo "::warning::the table of the region names of $f could not be made" >&2
			python3 scripts/results/region_ids.py annotate "$O/$f.xml" "$O/$f-regions.json" "$O/$f-region-map.json"
			# The providers or countries curated/$f/operators.json does not have, in the report
			[ ! -f "curated/$f/operators.json" ] ||
			python3 scripts/cables-terrestrial/operators.py --coverage "$d" "$O/$f-regions.json" >> "$O/README.md" \
				|| echo "operators of $f failed (information only)" >&2 ;;
		esac
	done <<KINDS
$KINDS
KINDS
	if [ -f "$O/terrestrial.xml" ] && [ -d "$S/official" ]; then
		# --previous: the check of the previous run (results branch), for one line with the differences that are new
		python3 scripts/cables-terrestrial/check_official.py check "$O/terrestrial.xml" "$S/official" --report "$O/README.md" \
			--json "$O/terrestrial-official.json" --previous "$S/previous-terrestrial-official.json" --feeds "$S/network-feeds" \
			|| echo "official terrestrial check failed (information only)" >&2
	fi
	;;
esac
# The changes files and CHANGES.md keep the last run that changed something; a run without changes keeps those of
# the previous run ($1/previous-<file>, from the results branch) and only sets "checked" (dvbgen/changes.py keep_last_run).
python3 -m dvbgen keep-changes "$O" --previous "$S" >&2
{
	echo
	echo "## Run"
	echo
	echo "- Date: $GENERATED"
	what=$(python3 -c 'import json,sys;from dvbgen import changes;print(changes.run_summary(json.load(open(sys.argv[1]))))' "$O/satellites-changes.json")
	if [ -n "$CT_DONE" ]; then
		what="satellites.xml: $what"
		for f in $CT_DONE; do what="$what; $f.xml: $(python3 -c 'import json,sys;from dvbgen import changes;print(changes.run_summary(json.load(open(sys.argv[1]))))' "$O/$f-changes.json")"; done
	fi
	echo "- What changed since the previous run: [CHANGES.md](CHANGES.md) ($what)"
	# What the feeds hold and the lists do not (dvbgen/left_out.py): information, it never stops the run.
	if LEFT=$(python3 -m dvbgen left-out --feeds inputs/feeds --network-feeds "$S/network-feeds" --out "$O/left-out.json"); then
		echo "- $LEFT"
	else
		rm -f "$O/left-out.json"
	fi
	if [ -f "$O/satellites-positions.json" ]; then
		echo "- Position check: [satellites-positions.md](satellites-positions.md) ($(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["summary"] or "nothing checked")' "$O/satellites-positions.json"))"
	fi
	for f in inputs/feeds/*.json; do
		[ -f "$f" ] || continue
		n=$(basename "$f" .json)
		# The day the feed was written, and when its source was read (source_fetched: a feed written today can
		# hold pages of weeks ago).
		python3 - "$f" "$n" "$(feed_weight "$n")" <<'PY'
import sys
from dvbgen import feed
with open(sys.argv[1], encoding="utf-8") as file:
	head = feed.meta(file.read())
print(f"- feed {sys.argv[2]}: generated {head['generated']} (weight {sys.argv[3]}); {feed.age_note(head)}")
PY
	done
	for j in "$S"/settings/*.json; do
		[ -f "$j" ] || continue
		m=$(basename "$j" .json)
		python3 - "$j" "$(settings_weight "$m")" "$SETTINGS_USED" <<'PY'
import json, sys
meta, weight, used = json.load(open(sys.argv[1])), sys.argv[2], sys.argv[3].split()
name = "settings-" + meta.get("maker", "?")
if meta.get("error"):
	print(f"- channel list {name}: not fetched ({meta['error']})")
elif meta.get("maker") in used:
	when = (meta.get("date") or "")[:10] or "unknown date"
	print(f"- channel list {name}: {when}" + (f", commit {meta['commit']}" if meta.get("commit") else "") + f" (weight {weight})")
else:
	print(f"- channel list {name}: not used (weight 0)")
PY
	done
	# Only their number: which receiver a scan is from is not for the pages of a run.
	echo "- Receiver scans: $(wc -l < "$ALLOWED" | tr -d ' ')$( [ "$EXCLUDED" -eq 0 ] || echo ", and $EXCLUDED excluded")"
	if [ -d "$O/services" ]; then echo "- Services: $(find "$O/services" -name services.json | wc -l | tr -d ' ') groups in [services/](services/)"; fi
	for f in $CT_DONE; do
		echo "- $f.xml: $(grep -c '<transponder ' "$O/$f.xml" | tr -d ' ') transponders in $(grep -c "^	<$(kind_field "$f" 3) " "$O/$f.xml" | tr -d ' ') $(kind_field "$f" 8) ([about this list](reports/$f.md))"
	done
	if [ -f curated/satellites/names.json ]; then own="curated/satellites/names.json (also order and flags), then "; else own=""; fi
	if [ -f "$S/previous.xml" ]; then echo "- Satellite names: from ${own}the previous output, new positions from the heaviest source"; else echo "- Satellite names: from ${own}the heaviest source"; fi
	echo "- Positions: the previous output first; a new position goes to the nearest active object (ITU filing as fallback) (position gate: [about satellites.xml](reports/satellites.md))"
	echo "- Weights: receiver scans 3 together (one group vote: per field one value per account, then the value of a trusted account weighs 3, of other accounts 1, 2 or 3 by the number of accounts that agree; one other account alone only makes proposals; a scan counts for 90 days), lyngsat feed 1.5 (and enough alone for a transponder), channel lists 1.5 each when used, kingofsat feed 1, sat-si feed 1.5 (the operators' own lists from the signal; it only confirms: it adds no transponder and a value only it gives does not win), other feeds 1. maintainers' corrections 10 (curated/satellites/corrections.json; more than all others together). In the output: a transponder whose sources weigh 2 or more together (for example receivers plus any other source, or the KingOfSat feed plus a channel list), or that LyngSat lists. A transponder that only receivers report needs receivers of at least 2 accounts."
} >> "$O/README.md"
# The same transponders in every other format of the format register (dvbgen/formats/registry.py; dvbv5, Neutrino,
# VDR): $2/<format>/ per format, from satellites.xml and from cables.xml and terrestrial.xml (when written), published
# as formats/<format>/ with its archive (dvbgen/layout.py). Transponders only HansSettings knows are left out
# (licence, in every format); every file is checked as the programs of its format read it, a problem stops the run (not
# that of an experimental format: it is left out, and the report says why).
set --
for f in $CT_DONE; do
	[ -f "$O/$f.xml" ] || continue
	set -- "$@" "--$f" "$O/$f.xml"
done
# the stable IDs of the terrestrial regions (dvbgen/region_ids.py): the file names of the regions in the other formats
[ ! -f "$O/terrestrial-regions.json" ] || set -- "$@" --terrestrial-regions "$O/terrestrial-regions.json"
# the services: a format with room for only a few transponders prefers those with channels (dvbgen/formats/evidence.py)
[ ! -d "$O/services" ] || set -- "$@" --services "$O/services"
for fmt in $(python3 scripts/results/export_format.py --list); do
	TEXT=$(python3 scripts/results/export_format.py "$fmt" "$O/satellites.xml" "$O/$fmt" --provenance "$O/satellites-provenance.json" "$@")
	TITLE=$(python3 scripts/results/export_format.py --title "$fmt")
	# (the paths as published: formats/<format>/, dvbgen/layout.py)
	echo "- $TITLE export: $TEXT" | sed "s#$O/$fmt#formats/$fmt#g; s#$O/##g" >> "$O/README.md"
done
# Output check (dvbgen/checks.py): satellites without transponders, two names on one position. Listed in the report
# here; the results workflow runs it again and publishes nothing when there is an error.
python3 scripts/satellites/check_output.py "$O/satellites.xml" --report "$O/README.md" >/dev/null || true
# cables.xml and terrestrial.xml: a line outside the broadcasting bands; the same, the workflow stops on an error.
for f in $CT_DONE; do
	[ -f "$O/$f.xml" ] || continue
	python3 scripts/cables-terrestrial/check_output.py "$O/$f.xml" --report "$O/README.md" >/dev/null || true
done
# The lines of the feeds that are not for the lists, on the pages under "Not in the list" (dvbgen/left_out.py), after every other
# row: a line that has one there gets no second. Information, it never stops the run.
[ ! -f "$O/left-out.json" ] || python3 -m dvbgen.left_out "$O" >&2 || echo "::warning::the lines of the feeds that are not for the lists are not on the report pages" >&2
# The report pages: every row is there now. (|| true above: a problem in a list is reported, not fatal here; a check that
# did not run at all is.)
python3 -c 'import sys; from dvbgen import report; sys.exit(0 if report.numbers() else "satellites: no rows per position")'
python3 -m dvbgen report-pages "$O" >&2
# A README.md in every folder of sources/ and services/ (dvbgen/readmes.py; the cable and terrestrial services folders
# exist also without groups, with a README that says how they fill).
python3 -m dvbgen readmes "$O" >/dev/null
# The licence of the output (GPL-2.0-or-later: the GPL-2.0 text with an "or any later version"
# header, as LICENSE) and the sources with the date each was last read (dvbgen/attribution.py; docs/sources/attribution.md is the
# same list without dates).
LICENCE_GPL=
[ ! -f LICENSE ] || LICENCE_GPL=LICENSE
python3 -m dvbgen attribution results "$O" --open "$S" --feeds inputs/feeds ${LICENCE_GPL:+--licence "$LICENCE_GPL"} >/dev/null
# How complete the lists are (dvbgen/completeness.py), before the front page, which links it. Information, it never stops the run.
python3 scripts/results/completeness.py "$O" --open "$S" --feeds inputs/feeds >&2 || echo "::warning::no page about how complete the lists are in this run" >&2
# The front page and the pages about the whole run (dvbgen/front_page.py), last: until here $2/README.md is the text report
# every command above added a section to; it is divided over reports/<kind>.md, reports/sources.md and reports/run.md.
python3 -m dvbgen.front_page "$O" --open "$S" --feeds inputs/feeds >&2
