#!/bin/sh
# Build the event firmware for the 313 Box from one commit of this repository.
# Usage: firmware/cpfork/release.sh [-n] <git-ref> [work-folder] [out-folder]
#   -n           print the steps and change nothing
#   git-ref      the commit to release (a tag, branch or sha). Its firmware/ folder is exported to a temporary folder,
#                so the frozen lib/box, the patches and build.sh all come from that commit, never from your edits.
#   work-folder  the CircuitPython checkout build.sh uses (default: circuitpython-313 beside this repository)
#   out-folder   where the release goes (default: firmware/cpfork/releases, which Git ignores)
# It writes, for commit <sha> (12 characters) and CircuitPython <ver>:
#   313box-<sha>-cp<ver>-<board>.uf2 and .txt for each board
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

SHA=$(git -C "$REPO" rev-parse --verify --quiet --end-of-options "$REF^{commit}") ||
    fail "Not a commit in this repository: $REF"
SHORT=$(printf '%s' "$SHA" | cut -c1-12)
BUILD=$(git -C "$REPO" show "$SHA:firmware/cpfork/build.sh") ||
    fail "Commit $SHORT has no firmware build."
case "$BUILD" in
    *FROZEN_ARTIFACT_DIR*) ;;
    *) fail "Commit $SHORT predates the event release build. Release a newer commit." ;;
esac
TAG=$(printf '%s\n' "$BUILD" | sed -n 's/^TAG=//p')
REV=$(printf '%s\n' "$BUILD" | sed -n 's/^REV=//p')
[ -n "$TAG" ] && [ -n "$REV" ] || fail "Could not read TAG and REV from build.sh at $SHORT."
NAME="313box-$SHORT-cp$TAG"
case "$BUILD" in
    *'BOARD=${BOARD:-waveshare_rp2350_plus}'*)
        BOARDS="waveshare_rp2350_plus raspberry_pi_pico2_w"
        BOARD_SUFFIX=1
        ;;
    *)
        BOARDS=$(printf '%s\n' "$BUILD" | sed -n 's/^BOARD=//p')
        [ "$BOARDS" = waveshare_rp2350_plus ] || fail "Unrecognized board configuration at $SHORT."
        BOARD_SUFFIX=0
        ;;
esac

image_stem() {
    if [ "$BOARD_SUFFIX" = 1 ]; then
        printf '%s-%s' "$NAME" "$1"
    else
        printf '%s' "$NAME"
    fi
}

REF_TAG=
case "$REF" in
    refs/tags/*) TAG_REF=$REF; REF_TAG=${REF#refs/tags/} ;;
    *) TAG_REF=refs/tags/$REF; REF_TAG=$REF ;;
esac
if [ "$(git -C "$REPO" rev-parse --verify --quiet "$TAG_REF^{commit}" 2>/dev/null || true)" != "$SHA" ]; then
    REF_TAG=
fi
DRIVE_NAME="313box-$SHORT-CIRCUITPY"
DRIVE="$OUT/$DRIVE_NAME"

if [ -n "$DRY" ]; then
    PATCHES=$(git -C "$REPO" ls-tree -r --name-only "$SHA" firmware/cpfork/patches/ | sed 's|.*/||' | tr '\n' ' ')
    cat <<EOF
Release $REF = $SHA
1. Export firmware/ at $SHORT to a temporary folder (git archive, no network).
2. Run that commit's frozen build for each board in $WORK.
   (CircuitPython $TAG at $REV, boards $BOARDS, patches: ${PATCHES% })
3. Verify each build contains box/hw.py and copy each UF2 while the build folder is locked.
4. Stage the verified UF2 and manifest for each board in $OUT.
5. Copy firmware/CIRCUITPY at $SHORT, without lib/box, to $DRIVE/
6. Write one manifest per board (sha256 of the UF2, commit, CircuitPython, patches, drive files).
Dry run: nothing was built or written.
EOF
    exit 0
fi

command -v shasum >/dev/null || fail "shasum is not on the PATH."

mkdir -p "$OUT"
LOCK="$OUT/.$NAME.lock"
mkdir "$LOCK" || fail "A release for $SHORT is already in progress in $OUT."
published=
complete=
cleanup() {
    if [ -z "$complete" ] && [ -n "$published" ]; then
        for board in $BOARDS; do
            stem=$(image_stem "$board")
            rm -f "$OUT/$stem.uf2" "$OUT/$stem.txt"
        done
        rm -rf "$DRIVE"
    fi
    rm -rf "$LOCK"
}
trap cleanup 0
trap 'exit 1' HUP INT TERM

for path in "$DRIVE"; do
    if [ -e "$path" ] || [ -L "$path" ]; then
        fail "$path already exists. Move it away to build this commit again."
    fi
done
for board in $BOARDS; do
    stem=$(image_stem "$board")
    for path in "$OUT/$stem.uf2" "$OUT/$stem.txt"; do
        if [ -e "$path" ] || [ -L "$path" ]; then
            fail "$path already exists. Move it away to build this commit again."
        fi
    done
done

mkdir "$LOCK/src" "$LOCK/$DRIVE_NAME"
git -C "$REPO" archive --format=tar -o "$LOCK/source.tar" "$SHA" firmware
tar -xf "$LOCK/source.tar" -C "$LOCK/src"
for board in $BOARDS; do
    BOARD="$board" WIRELESS=0 FREEZE=1 FROZEN_ARTIFACT_DIR="$LOCK" sh "$LOCK/src/firmware/cpfork/build.sh" "$WORK"
    [ -s "$LOCK/firmware.uf2" ] || fail "The frozen build did not export a firmware.uf2 for $board."
    mv "$LOCK/firmware.uf2" "$LOCK/$board.uf2"
done

tar -c --exclude ./lib/box -f "$LOCK/drive.tar" -C "$LOCK/src/firmware/CIRCUITPY" .
tar -xf "$LOCK/drive.tar" -C "$LOCK/$DRIVE_NAME"
rmdir "$LOCK/$DRIVE_NAME/lib" 2>/dev/null || true

checksum() {
    line=$(shasum -a 256 < "$1") || return
    printf '%s' "${line%% *}"
}

for board in $BOARDS; do
{
    printf 'firmware: %s.uf2\n' "$(image_stem "$board")"
    printf 'board: %s\n' "$board"
    hash=$(checksum "$LOCK/$board.uf2")
    printf 'sha256: %s\n' "$hash"
    printf 'repo commit: %s (%s)\n' "$SHA" "$REF"
    [ -z "$REF_TAG" ] || printf 'tag: %s\n' "$REF_TAG"
    printf 'circuitpython: %s at %s, board %s, built with FREEZE=1\n' "$TAG" "$REV" "$board"
    printf 'frozen: firmware/CIRCUITPY/lib/box at %s\n' "$SHORT"
    printf 'built: %s\n' "$(date -u '+%Y-%m-%d %H:%M UTC')"
    printf 'patches applied:\n'
    for patch in "$LOCK/src/firmware/cpfork/patches/"*.patch; do
        hash=$(checksum "$patch")
        printf '  %s  %s\n' "$hash" "${patch##*/}"
    done
    printf 'drive files (%s/):\n' "${DRIVE##*/}"
    (
        cd "$LOCK/$DRIVE_NAME"
        find . -type f > ../drive-files
        LC_ALL=C sort ../drive-files > ../drive-files-sorted
        while IFS= read -r file; do
            hash=$(checksum "$file")
            printf '  %s  %s\n' "$hash" "${file#./}"
        done < ../drive-files-sorted
    )
    printf 'libraries: not included; install firmware/requirements.txt (see docs/flashing.md)\n'
} > "$LOCK/$board.txt"
done

published=1
mv "$LOCK/$DRIVE_NAME" "$DRIVE"
for board in $BOARDS; do
    stem=$(image_stem "$board")
    mv "$LOCK/$board.uf2" "$OUT/$stem.uf2"
    mv "$LOCK/$board.txt" "$OUT/$stem.txt"
done
complete=1

for board in $BOARDS; do
    stem=$(image_stem "$board")
    printf '\nRelease: %s/%s.uf2\nManifest: %s/%s.txt\n' "$OUT" "$stem" "$OUT" "$stem"
done
printf 'Drive files: %s/\n' "$DRIVE"
