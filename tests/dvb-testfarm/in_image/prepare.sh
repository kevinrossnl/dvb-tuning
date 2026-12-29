#!/bin/sh
# prepare.sh RESULTS OUT: make what inside.sh needs, out of this checkout and RESULTS, a checkout of the results branch:
#   art/            the update script as one file, the packages of the plugin and of the lite plugin, the Neutrino client
#   feed/           the published lists, and two feeds for opkg: the plugin with its language packs, now and a newer version
#   feed-created/   the same lists, only with another "File created on"
#   feed-older/     one transponder less, for `previous`
#   ref/            chosen countries and positions, put together on this computer: what the image must make too
#   fixtures/, in_image/
set -eu
[ $# = 2 ] || { echo "usage: prepare.sh RESULTS OUT" >&2; exit 2; }
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../../.." && pwd)
results=$(cd "$1" && pwd)
mkdir -p "$2"
o=$(cd "$2" && pwd)
python=${PYTHON:-python3}
plugin=$repo/clients/enigma2
tmp=$(mktemp -d "${TMPDIR:-/tmp}/in-image.XXXXXX")
trap 'rm -rf "$tmp"' EXIT

new_sum() { # new_sum FILE: its line in the SHA256SUMS of the folder
	h=$(sha256sum "$1" | cut -d' ' -f1)
	sed -i "s#^[0-9a-f]*  $(basename "$1")\$#$h  $(basename "$1")#" "$(dirname "$1")/SHA256SUMS"
}
less() { # less FOLDER: one transponder less in its satellites.xml
	awk '!done && /<transponder / { done = 1; next } { print }' "$1/satellites.xml" > "$tmp/less"
	cat "$tmp/less" > "$1/satellites.xml"
	new_sum "$1/satellites.xml"
}
build() { "$python" "$plugin/build_ipk.py" "$@" > /dev/null; }

mkdir -p "$o/art/neutrino" "$o/feed/opkg" "$o/feed/opkg-packs" "$o/feed-created/formats" "$o/feed-older/formats"
sh "$repo/clients/shell/bundle.sh" > "$o/art/channel-lists-update.sh"
build "$o/art"
"$python" "$repo/clients/enigma2-lite/build_ipk.py" "$o/art" > /dev/null
cp "$repo/clients/neutrino/channel-lists-update-neutrino.sh" "$repo/clients/shell/lists-common.sh" "$o/art/neutrino/"
# what a release publishes: a newer version, and the version of art/ with its language packs
build "$o/feed/opkg" --version "$("$python" "$plugin/build_ipk.py" --print-version).1" --language-packs
build "$o/feed/opkg-packs" --language-packs
for f in opkg opkg-packs; do
	"$python" "$repo/scripts/release/opkg_index.py" "$o/feed/$f" "$o/feed/$f/"*.ipk > /dev/null
done

mkdir -p "$o/feed/formats"
cp -R "$results/formats/enigma2" "$results/formats/neutrino" "$o/feed/formats/"
cp -R "$results/metadata" "$results/SHA256SUMS" "$o/feed/"
cp -R "$o/feed/formats/enigma2" "$o/feed-created/formats/"
for f in satellites.xml cables.xml; do
	sed -i '1,6s/File created on [^[]*/File created on Sunday, 20th of December 2026 23:59:59 /' "$o/feed-created/formats/enigma2/$f"
	new_sum "$o/feed-created/formats/enigma2/$f"
done
cp -R "$o/feed/formats/enigma2" "$o/feed/formats/neutrino" "$o/feed-older/formats/"
less "$o/feed-older/formats/enigma2"
less "$o/feed-older/formats/neutrino"

cp -R "$here/fixtures" "$o/fixtures"
cp "$repo/tests/data/receivers/openpli92-vusolo4k/nim_sockets" "$o/fixtures/nim-satellite"
cp "$repo/tests/data/lamedb5-services-sample" "$o/fixtures/lamedb5"
mkdir -p "$o/in_image"
cp "$here/inside.sh" "$here/lite_checks.py" "$here/cli_checks.py" "$o/in_image/"

# The references, with the awk, sed and sha256sum of this computer. inside.sh compares byte for byte.
quiet() { # quiet NAME COMMAND...: its output only when it fails
	n=$1; shift
	"$@" > "$tmp/out" 2>&1 || { cat "$tmp/out" >&2; echo "reference $n failed" >&2; exit 1; }
}
enigma2() { # enigma2 NAME OPTIONS...: the script in an empty root, its lists to ref/NAME/
	n=$1; shift
	mkdir -p "$tmp/root-$n" "$o/ref/$n" "$tmp/work-$n"
	quiet "$n" env SATUPD_ROOT="$tmp/root-$n" SATUPD_TMP="$tmp/work-$n" SATUPD_LOG="$tmp/log" SATUPD_NIM="$o/fixtures/nim-satellite" \
		SATUPD_SETTINGS="${settings:-/nonexistent}" SATUPD_TUNERS=/nonexistent SATUPD_MEMINFO=/nonexistent \
		sh "$o/art/channel-lists-update.sh" -s "$o/feed/formats/enigma2" -d "$o/ref/$n" "$@"
	rm -f "$o/ref/$n"/*.channel-lists-update*
}
neutrino() { # the same with the Neutrino client
	n=$1; shift
	config=$tmp/root-$n/var/tuxbox/config
	mkdir -p "$config/zapit" "$o/ref/$n" "$tmp/work-$n"
	cp "$o/fixtures/neutrino-frontend.conf" "$config/zapit/frontend.conf"
	quiet "$n" env SATUPD_ROOT="$tmp/root-$n" SATUPD_TMP="$tmp/work-$n" SATUPD_LOG="$tmp/log" \
		sh "$o/art/neutrino/channel-lists-update-neutrino.sh" -s "$o/feed/formats/neutrino" -R none "$@"
	cp "$config"/*.xml "$o/ref/$n/"
}
enigma2 a -l all -c nl -p 19.2E,13.0E
enigma2 b -l cables -C de -e
enigma2 c -l terrestrial -T de,nl
settings=$o/fixtures/settings enigma2 d -l satellites -p auto
neutrino n-lists -o all -c nl,de -C nl,de -P auto
neutrino n-range -o satellites -P 5W-20E
