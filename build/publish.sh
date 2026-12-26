#!/bin/sh
# Upload a repository to the release of its format: packages first, indexes last.
# usage: publish.sh [--prune] FORMAT DIR
# With --prune, remove from the release what the folder no longer has.
set -eu
prune=
if [ "$1" = --prune ]; then
    prune=1
    shift
fi
format=$1
folder=$2
# The server sometimes answers that a release is missing while it is there.
again() {
    for pause in 5 20 60; do
        "$@" && return
        sleep "$pause"
    done
    "$@"
}
if [ -n "$prune" ]; then
    names=$(again gh release view "$format" --json assets --jq '.assets[].name')
    for name in $names; do
        [ -e "$folder/$name" ] || again gh release delete-asset "$format" "$name" --yes
    done
    exit 0
fi
gh release view "$format" > /dev/null 2>&1 ||
    gh release create "$format" --title "Repository: $format" --latest=false \
        --notes "Packages and indexes read by the package manager. See the README to install them."
indexes=
packages=
for path in "$folder"/*; do
    case ${path##*/} in
        *.deb | *.rpm | *.pkg.tar.zst | *.pkg.tar.zst.sig | *.eopkg | *.xbps | *.xbps.sig2) packages="$packages $path" ;;
        *) indexes="$indexes $path" ;;
    esac
done
# The names have no spaces.
# shellcheck disable=SC2086
gh release upload "$format" --clobber $packages
# shellcheck disable=SC2086
[ -z "$indexes" ] || gh release upload "$format" --clobber $indexes
