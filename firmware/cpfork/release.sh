#!/bin/sh
# Build the event firmware for the 313 Box from one commit of this repository.
# Usage: firmware/cpfork/release.sh [-n] <git-ref> [work-folder] [out-folder]
#   -n           print the steps and change nothing
#   git-ref      the commit to release (a tag, branch or sha). Its firmware/ folder is exported to a temporary folder,
#                so the frozen lib/box, the patches and build.sh all come from that commit, never from your edits.
#   work-folder  the CircuitPython checkout build.sh uses (default: circuitpython-313 beside this repository)
#   out-folder   where the release goes (default: firmware/cpfork/releases, which Git ignores)
# It writes, for commit <sha> (12 characters) and CircuitPython <ver>:
#   313box-<sha>-cp<ver>.uf2        the firmware, with lib/box frozen in (FREEZE=1 build.sh)
#   313box-<sha>-cp<ver>.txt        the manifest: sha256 of the UF2, the commit, the patches, the drive files
#   313box-<sha>-CIRCUITPY/         the files to copy onto the drive: everything in firmware/CIRCUITPY but lib/box
# Network: only what build.sh needs (the first CircuitPython clone and its submodules and Python tools).
set -eu

fail() {
    printf '%s\n' "$*" >&2
    exit 1
}

DRY=
if [ "${1:-}" = "-n" ]; then
    DRY=1
    shift
fi
[ "$#" -ge 1 ] && [ "$#" -le 3 ] || fail "Usage: $0 [-n] <git-ref> [work-folder] [out-folder]"

HERE=$(cd "$(dirname "$0")" && pwd -P)
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE
REPO=$(git -C "$HERE" rev-parse --show-toplevel)
REF=$1
WORK=${2:-"$REPO/../circuitpython-313"}
OUT=${3:-"$HERE/releases"}

SHA=$(git -C "$REPO" rev-parse --verify --quiet "$REF^{commit}") || fail "Not a commit in this repository: $REF"
SHORT=$(printf '%s' "$SHA" | cut -c1-12)
git -C "$REPO" cat-file -e "$SHA:firmware/cpfork/stage_frozen.py" 2>/dev/null ||
    fail "Commit $SHORT has no frozen build (firmware/cpfork/stage_frozen.py). Release a newer commit."
TAG=$(git -C "$REPO" show "$SHA:firmware/cpfork/build.sh" | sed -n 's/^TAG=//p')
REV=$(git -C "$REPO" show "$SHA:firmware/cpfork/build.sh" | sed -n 's/^REV=//p')
BOARD=$(git -C "$REPO" show "$SHA:firmware/cpfork/build.sh" | sed -n 's/^BOARD=//p')
[ -n "$TAG" ] && [ -n "$REV" ] && [ -n "$BOARD" ] || fail "Could not read TAG, REV and BOARD from build.sh at $SHORT."
NAME="313box-$SHORT-cp$TAG"
UF2="$OUT/$NAME.uf2"
MANIFEST="$OUT/$NAME.txt"
DRIVE="$OUT/313box-$SHORT-CIRCUITPY"
BUILT="$WORK/ports/raspberrypi/build-$BOARD-frozen"

if [ -n "$DRY" ]; then
    PATCHES=$(git -C "$REPO" ls-tree --name-only "$SHA" firmware/cpfork/patches/ | sed 's|.*/||' | tr '\n' ' ')
    cat <<EOF
Release $REF = $SHA
1. Export firmware/ at $SHORT to a temporary folder (git archive, no network).
2. Run that commit's build: FREEZE=1 sh <temp>/firmware/cpfork/build.sh $WORK
   (CircuitPython $TAG at $REV, board $BOARD, patches: ${PATCHES% })
3. Check $BUILT/frozen_content.c lists box/hw.py.
4. Copy $BUILT/firmware.uf2 to $UF2
5. Copy firmware/CIRCUITPY at $SHORT, without lib/box, to $DRIVE/
6. Write $MANIFEST (sha256 of the UF2, commit, CircuitPython, patches, drive files).
Dry run: nothing was built or written.
EOF
    exit 0
fi

[ ! -e "$UF2" ] || fail "$UF2 already exists. Move it away to build this commit again."
[ ! -e "$DRIVE" ] || fail "$DRIVE already exists. Move it away to build this commit again."
command -v shasum >/dev/null || fail "shasum is not on the PATH."

TMP=$(mktemp -d "${TMPDIR:-/tmp}/313box-release.XXXXXX")
trap 'rm -rf "$TMP"' 0
trap 'exit 1' HUP INT TERM

mkdir "$TMP/src"
git -C "$REPO" archive --format=tar "$SHA" firmware | tar -x -C "$TMP/src"
FREEZE=1 sh "$TMP/src/firmware/cpfork/build.sh" "$WORK"

[ -f "$BUILT/firmware.uf2" ] || fail "No firmware.uf2 in $BUILT."
grep -q 'box/hw\.' "$BUILT/frozen_content.c" ||
    fail "The build does not list box/hw.py among its frozen modules. Do not flash it."

mkdir -p "$OUT"
cp "$BUILT/firmware.uf2" "$UF2"
mkdir "$DRIVE"
(cd "$TMP/src/firmware/CIRCUITPY" && tar -c --exclude ./lib/box .) | tar -x -C "$DRIVE"
rmdir "$DRIVE/lib" 2>/dev/null || true

{
    printf 'firmware: %s.uf2\n' "$NAME"
    printf 'sha256: %s\n' "$(shasum -a 256 "$UF2" | cut -d' ' -f1)"
    printf 'repo commit: %s (%s)\n' "$SHA" "$REF"
    printf 'circuitpython: %s at %s, board %s, built with FREEZE=1\n' "$TAG" "$REV" "$BOARD"
    printf 'frozen: firmware/CIRCUITPY/lib/box at %s\n' "$SHORT"
    printf 'built: %s\n' "$(date -u '+%Y-%m-%d %H:%M UTC')"
    printf 'patches applied:\n'
    for patch in "$TMP/src/firmware/cpfork/patches/"*.patch; do
        printf '  %s  %s\n' "$(shasum -a 256 "$patch" | cut -d' ' -f1)" "${patch##*/}"
    done
    printf 'drive files (%s/):\n' "${DRIVE##*/}"
    (cd "$DRIVE" && find . -type f | sed 's|^\./||' | LC_ALL=C sort | while IFS= read -r file; do
        printf '  %s  %s\n' "$(shasum -a 256 "$file" | cut -d' ' -f1)" "$file"
    done)
    printf 'libraries: not included; install firmware/requirements.txt (see docs/flashing.md)\n'
} > "$MANIFEST"

printf '\nRelease: %s\nManifest: %s\nDrive files: %s/\n' "$UF2" "$MANIFEST" "$DRIVE"
