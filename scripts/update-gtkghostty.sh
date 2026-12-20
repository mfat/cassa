#!/bin/sh
# Replace the vendored gtkghostty terminal widget with a release tag's source.
#
#   scripts/update-gtkghostty.sh vX.Y.Z
#   scripts/update-gtkghostty.sh --commit <full-sha>
#
# Vendored rather than fetched at build time because offline builders
# (Flathub) cannot download. Only what the build needs is kept: the library
# sources and the licences. Adapted from sshtune's script.
set -eu

URL=https://github.com/mfat/gtkghostty
ROOT=$(cd "$(dirname "$0")/.." && pwd)
DEST=$ROOT/subprojects/gtkghostty

usage() { echo "usage: $0 vX.Y.Z | --commit <full-sha>" >&2; exit 2; }

TAG=
if [ "${1:-}" = --commit ]; then
    REF=${2:-}; [ -n "$REF" ] || usage
else
    TAG=${1:-}
    case $TAG in v[0-9]*.[0-9]*.[0-9]*) ;; *) usage ;; esac
    REF=refs/tags/$TAG
fi

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

git -C "$TMP" init -q src
git -C "$TMP/src" fetch -q --depth 1 "$URL" "$REF"
COMMIT=$(git -C "$TMP/src" rev-parse 'FETCH_HEAD^{commit}')
git -C "$TMP/src" archive --prefix=gtkghostty/ FETCH_HEAD \
    COPYING NOTICE README.md meson.build meson_options.txt src \
    | tar -x -C "$TMP"

rm -rf "$DEST"
mkdir -p "$ROOT/subprojects"
mv "$TMP/gtkghostty" "$DEST"
printf '%s\n%s\n%s\n' "$URL" "$COMMIT" "$TAG" > "$DEST/VENDORED"
echo "subprojects/gtkghostty now at ${TAG:-$COMMIT} ($COMMIT)"
