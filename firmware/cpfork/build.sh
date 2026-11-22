#!/bin/sh
# Build the research firmware in a dedicated CircuitPython checkout.
# Usage: firmware/cpfork/build.sh [work-folder]
#        FREEZE=1 firmware/cpfork/build.sh [work-folder]   (also freeze lib/box into the firmware)
set -eu

TAG=10.3.2
REV=b443389ed800401ba01a96bfbe0eb623b28f5bfd
BOARD=waveshare_rp2350_plus
HERE=$(cd "$(dirname "$0")" && pwd -P)
WORK=${1:-"$HERE/../../../circuitpython-313"}
UPSTREAM=https://github.com/adafruit/circuitpython.git

fail() {
    printf '%s\n' "$*" >&2
    exit 1
}

[ "$#" -le 1 ] || fail "Usage: $0 [work-folder]"
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE
if [ ! -e "$WORK/.git" ]; then
    git clone --branch "$TAG" --depth 1 "$UPSTREAM" "$WORK"
fi
cd "$WORK"
WORK=$(pwd -P)
[ "$(git rev-parse --show-toplevel)" = "$WORK" ] || fail "Use the root of a dedicated CircuitPython checkout."
[ "$(git rev-parse HEAD)" = "$REV" ] || fail "Expected CircuitPython $TAG at $REV. Use a fresh build folder."
if git symbolic-ref -q HEAD >/dev/null; then
    fail "Use a dedicated checkout with detached HEAD at CircuitPython $TAG."
fi

lock="$WORK/.cpfork-build.lock"
mkdir "$lock" || fail "The build folder is locked. If no other build is running, remove $lock and try again."
trap 'rm -f "$lock/index"; rmdir "$lock"' 0
trap 'exit 1' HUP INT TERM

git diff --quiet --ignore-submodules=untracked -- ||
    fail "The build checkout has unstaged changes. Use a fresh build folder to preserve them."

# Compare Git trees in a private index. A rerun can reuse exactly these patches without undoing any edits.
set -- "$HERE"/patches/*.patch
GIT_INDEX_FILE="$lock/index" git read-tree "$REV"
GIT_INDEX_FILE="$lock/index" git apply --cached --whitespace=error "$@"
expected=$(GIT_INDEX_FILE="$lock/index" git write-tree)
staged=$(git write-tree)
applied="$(git rev-parse --git-dir)/cpfork-applied"
if [ "$staged" = "$(git rev-parse 'HEAD^{tree}')" ]; then
    git apply --index --whitespace=error "$@"
elif [ "$staged" = "$expected" ]; then
    :
elif [ -f "$applied" ] && [ "$staged" = "$(cat "$applied")" ]; then
    # The index holds exactly what an earlier run of this script staged, and nothing is unstaged (checked above).
    # So nothing of the user's is here: go back to the pinned revision and stage the patches as they are now.
    git reset -q --hard "$REV"
    git apply --index --whitespace=error "$@"
else
    fail "The build checkout has unexpected staged changes. Use a fresh build folder to preserve them."
fi
printf '%s\n' "$expected" > "$applied"

command -v arm-none-eabi-gcc >/dev/null || fail "arm-none-eabi-gcc is not on the PATH. Install the Arm GNU toolchain."
if [ ! -x .venv/bin/python ]; then
    python3 -m venv .venv
fi
requirements=$(git hash-object requirements-dev.txt)
if [ ! -f .venv/cpfork-requirements ] || [ "$(cat .venv/cpfork-requirements)" != "$requirements" ]; then
    .venv/bin/python -m pip install -r requirements-dev.txt
    printf '%s\n' "$requirements" > .venv/cpfork-requirements
fi
PATH="$WORK/.venv/bin:$PATH"
export PATH

# FREEZE=1 puts a copy of firmware/CIRCUITPY/lib/box into flash, where the garbage collector does not trace it.
# It builds in its own folder: make does not rebuild objects when CFLAGS change, so reusing the plain build
# folder would leave main.c without frozen-module support and the box would keep loading /lib/box.
OUT="build-$BOARD"
EXTRA=
if [ "${FREEZE:-}" = 1 ]; then
    OUT="build-$BOARD-frozen"
    stage="$WORK/.cpfork-frozen"
    rm -rf "$stage"
    mkdir -p "$stage"
    cp -R "$HERE/../CIRCUITPY/lib/box" "$stage/box"
    find "$stage" \( -name __pycache__ -o -name '*.pyc' \) -exec rm -rf {} +
    printf 'freeze("%s")\n' "$stage" > "$stage.manifest.py"
    EXTRA="FROZEN_MANIFEST=$stage.manifest.py"
fi

# Retry submodule setup even in an existing checkout if a previous fetch was interrupted.
make -C ports/raspberrypi fetch-port-submodules
make -C mpy-cross -j8
# shellcheck disable=SC2086
make -C ports/raspberrypi BOARD="$BOARD" BUILD="$OUT" $EXTRA -j8
printf '\nBuilt: %s/ports/raspberrypi/%s/firmware.uf2\n' "$WORK" "$OUT"
