#!/bin/sh
# Downloads the Stockfish engine for the browser version's "play against Stockfish" mode.
#
# Stockfish (https://stockfishchess.org) is free software under the GNU GPL v3. This is the
# WebAssembly build "Stockfish.js" by Nathan Rugg (https://github.com/nmrugg/stockfish.js),
# "lite, single-threaded" flavor: small (about 1.8 MB) and it runs on any static host,
# including GitHub Pages. It is downloaded at build time rather than stored in this repo,
# and every file is checked against a pinned SHA-256 checksum.
#
# Usage: sh web/fetch-stockfish.sh <output folder>      (make web does this for you)
set -eu

VERSION=19.0.1
DEST=${1:-build/web}
BASE=https://github.com/nmrugg/stockfish.js/releases/download/v$VERSION
mkdir -p "$DEST"

fetch() {  # fetch <url> <file name> <sha256>
    curl -fsSL --retry 3 -o "$DEST/$2" "$1"
    if command -v sha256sum >/dev/null 2>&1; then
        actual=$(sha256sum "$DEST/$2" | cut -d' ' -f1)
    else
        actual=$(shasum -a 256 "$DEST/$2" | cut -d' ' -f1)
    fi
    if [ "$actual" != "$3" ]; then
        echo "error: $2 does not match its pinned checksum (got $actual)" >&2
        rm -f "$DEST/$2"
        exit 1
    fi
    echo "  $2 ok"
}

echo "Downloading Stockfish.js $VERSION into $DEST"
fetch "$BASE/stockfish-19-lite-single.js" stockfish-19-lite-single.js \
      ccb130d7ff29408531c47d859a49f91d59d4f482d05a53eb1a3231a4f624c91a
fetch "$BASE/stockfish-19-lite-single.wasm" stockfish-19-lite-single.wasm \
      ee4f115bdb2d32cadf96cada104a05b5ec257d7ad6f57582190b49bc71f096de
# The GPL license travels with the engine, as the license requires
fetch "https://raw.githubusercontent.com/nmrugg/stockfish.js/v$VERSION/Copying.txt" stockfish-COPYING.txt \
      0b383d5a63da644f628d99c33976ea6487ed89aaa59f0b3257992deac1171e6b
