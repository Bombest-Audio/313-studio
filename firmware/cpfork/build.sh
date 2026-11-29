#!/bin/sh
# Build the research firmware in a dedicated CircuitPython checkout.
# Usage: firmware/cpfork/build.sh [work-folder]
#        FREEZE=1 firmware/cpfork/build.sh [work-folder]   (also freeze lib/box into the firmware)
set -eu

TAG=10.3.2
REV=b443389ed800401ba01a96bfbe0eb623b28f5bfd
BOARD=${BOARD:-waveshare_rp2350_plus}
WIRELESS=${WIRELESS:-0}
HERE=$(cd "$(dirname "$0")" && pwd -P)
WORK=${1:-"$HERE/../../../circuitpython-313"}
UPSTREAM=https://github.com/adafruit/circuitpython.git
ARTIFACT_DIR=${FROZEN_ARTIFACT_DIR:-}

fail() {
    printf '%s\n' "$*" >&2
    exit 1
}

[ "$#" -le 1 ] || fail "Usage: $0 [work-folder]"
case "$BOARD" in
    waveshare_rp2350_plus) [ "$WIRELESS" = 0 ] || fail "WIRELESS is only supported on raspberry_pi_pico2_w." ;;
    raspberry_pi_pico2_w) case "$WIRELESS" in 0|1) ;; *) fail "WIRELESS must be 0 or 1." ;; esac ;;
    *) fail "Unsupported BOARD: $BOARD" ;;
esac
if [ -n "$ARTIFACT_DIR" ]; then
    [ "${FREEZE:-}" = 1 ] || fail "FROZEN_ARTIFACT_DIR requires FREEZE=1."
    ARTIFACT_DIR=$(cd "$ARTIFACT_DIR" && pwd -P) || fail "The artifact directory must exist."
fi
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
stage=
cleanup() {
    if [ -n "$stage" ]; then
        rm -rf "$stage"
    fi
    rm -f "$lock/index" "$lock/previous.patch"
    rmdir "$lock"
}
trap cleanup 0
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
    # Reverse only the recorded patch changes. Git refuses to overwrite a colliding untracked file.
    git diff --cached --binary "$REV" > "$lock/previous.patch"
    git apply --reverse --index "$lock/previous.patch"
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
set --
if [ "$BOARD" = raspberry_pi_pico2_w ]; then
    # Keep CYW43 for the onboard LED and VBUS sense. Bluetooth is already disabled in the RP port.
    # WIRELESS=1 exists for a measured comparison; release builds use the smaller default.
    if [ "$WIRELESS" = 0 ]; then
        OUT="$OUT-no-wifi"
        set -- "CIRCUITPY_WIFI=0" "CIRCUITPY_WEB_WORKFLOW=0" "CIRCUITPY_MDNS=0" \
            "CIRCUITPY_SOCKETPOOL=0" "CIRCUITPY_SSL=0" "CIRCUITPY_HASHLIB=0"
    else
        # GCC 15 diagnoses warnings in upstream mbedTLS and TLSF as errors.
        set -- "DISABLE_WARNINGS=-Wno-error"
    fi
fi
if [ "${FREEZE:-}" = 1 ]; then
    OUT="$OUT-frozen"
    stage=$(mktemp -d "$lock/frozen.XXXXXX")
    python "$HERE/stage_frozen.py" "$HERE/../CIRCUITPY/lib/box" "$stage"
    set -- "$@" "FROZEN_MANIFEST=../../.cpfork-build.lock/${stage##*/}/manifest.py"
fi

# A board configuration patch can change the builtin module list without invalidating the generated C files.
# Start clean when reusing an output directory from a different patch set.
build_dir="ports/raspberrypi/$OUT"
fingerprint="$build_dir/.cpfork-patch-tree"
if [ -d "$build_dir" ] && { [ ! -f "$fingerprint" ] || [ "$(cat "$fingerprint")" != "$expected" ]; }; then
    make -C ports/raspberrypi BOARD="$BOARD" BUILD="$OUT" "$@" clean
fi
mkdir -p "$build_dir"
printf '%s\n' "$expected" > "$fingerprint"

if [ "${FREEZE:-}" = 1 ]; then
    # The manifest tool uses source timestamps and can otherwise keep deleted modules in frozen_content.c.
    rm -f "$build_dir/frozen_content.c"
fi

# Retry submodule setup even in an existing checkout if a previous fetch was interrupted.
make -C ports/raspberrypi fetch-port-submodules
make -C mpy-cross -j8
make -C ports/raspberrypi BOARD="$BOARD" BUILD="$OUT" "$@" -j8
if [ -n "$ARTIFACT_DIR" ]; then
    grep -Fq '"box/hw.py"' "ports/raspberrypi/$OUT/frozen_content.c" ||
        fail "The build does not contain the frozen box/hw.py module."
    cp "ports/raspberrypi/$OUT/firmware.uf2" "$ARTIFACT_DIR/firmware.uf2"
fi
printf '\nBuilt: %s/ports/raspberrypi/%s/firmware.uf2\n' "$WORK" "$OUT"
