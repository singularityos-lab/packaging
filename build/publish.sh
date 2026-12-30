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
# The requests of an hour are limited: with few left, wait for the next hour.
breathe() {
    reset=$(gh api rate_limit --jq '.resources.core | select(.remaining < 60) | .reset' || true)
    [ -n "$reset" ] || return 0
    pause=$((reset - $(date +%s) + 15))
    [ "$pause" -gt 0 ] || return 0
    echo "waiting $pause seconds for more requests"
    sleep "$pause"
}
# The server sometimes answers that a release is missing while it is there.
again() {
    for pause in 5 20 60; do
        breathe
        "$@" && return
        sleep "$pause"
    done
    breathe
    "$@"
}
# A failed request can still have removed its file, so each round reads the list again. What is left after the last
# round goes with the next build.
if [ -n "$prune" ]; then
    for round in 1 2 3; do
        names=$(again gh release view "$format" --json assets --jq '.assets[].name')
        left=0
        for name in $names; do
            [ -e "$folder/$name" ] && continue
            breathe
            gh release delete-asset "$format" "$name" --yes || left=$((left + 1))
        done
        [ "$left" -gt 0 ] || exit 0
        echo "round $round: $left files of earlier builds not removed"
        sleep 30
    done
    exit 0
fi
breathe
gh release view "$format" > /dev/null 2>&1 ||
    gh release create "$format" --title "Repository: $format" --latest=false \
        --notes "Packages and indexes read by the package manager. See the README to install them."
# Upload the files the release does not have yet, forty at a time.
upload() {
    online=$(again gh api "repos/$GITHUB_REPOSITORY/releases/tags/$format" --jq '.assets[] | .name + " " + (.digest // "")')
    batch=
    count=0
    for path in "$@"; do
        digest=$(sha256sum "$path")
        case "
$online
" in *"
${path##*/} sha256:${digest%% *}
"*) continue ;; esac
        batch="$batch $path"
        count=$((count + 1))
        if [ "$count" = 40 ]; then
            # The names have no spaces.
            # shellcheck disable=SC2086
            again gh release upload "$format" --clobber $batch
            batch=
            count=0
        fi
    done
    # shellcheck disable=SC2086
    [ -z "$batch" ] || again gh release upload "$format" --clobber $batch
}
indexes=
packages=
for path in "$folder"/*; do
    case ${path##*/} in
        *.deb | *.rpm | *.pkg.tar.zst | *.pkg.tar.zst.sig | *.eopkg | *.xbps | *.xbps.sig2) packages="$packages $path" ;;
        *) indexes="$indexes $path" ;;
    esac
done
# shellcheck disable=SC2086
upload $packages
# shellcheck disable=SC2086
upload $indexes
