#!/bin/sh
set -eu

directory=$1
require_existing=$2
phase=$3

entries=$(ls -A -- "$directory")
if [ -z "$entries" ]; then
    [ "$require_existing" = false ] || exit 21
    if [ "$phase" = prepare ]; then
        owner=$(id -u postgres):$(id -g postgres)
        [ "$(stat -c %u -- "$directory")" = 0 ] ||
            [ "$(stat -c %u:%g -- "$directory")" = "$owner" ] || exit 24
        chmod 0700 -- "$directory"
        chown "$owner" -- "$directory"
    fi
    exit 0
fi

version="$directory/PG_VERSION"
control="$directory/global/pg_control"
[ -f "$version" ] && [ ! -L "$version" ] &&
    [ "$(cat -- "$version")" = 16 ] &&
    [ -f "$control" ] && [ ! -L "$control" ] || exit 22
for subdirectory in base global pg_wal pg_xact; do
    [ -d "$directory/$subdirectory" ] || exit 22
done

owner=$(id -u postgres)
[ "$(stat -c %u -- "$directory")" = "$owner" ] || exit 23
mismatch=$(find "$directory" -ignore_readdir_race ! -uid "$owner" -print -quit) || exit 23
[ -z "$mismatch" ] || exit 23

# pg_controldata can report a bad checksum on stderr with a zero exit status.
if [ "$(id -u)" = 0 ]; then
    diagnostic=$(LC_ALL=C gosu postgres pg_controldata "$directory" 2>&1 >/dev/null) || exit 22
else
    diagnostic=$(LC_ALL=C pg_controldata "$directory" 2>&1 >/dev/null) || exit 22
fi
[ -z "$diagnostic" ] || exit 22
