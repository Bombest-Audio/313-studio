#!/bin/sh
# Build the 313 Box research firmware: stock CircuitPython plus the patches in patches/, for the first board.
#
#   firmware/cpfork/build.sh [work-folder]        # default work folder: ../circuitpython-313 next to the repo
#
# Needs the Arm toolchain (brew install --cask gcc-arm-embedded), git and python3. The first run clones and fetches
# about 1 GB and takes a few minutes; later runs rebuild in under a minute. The result is printed at the end.
# Flashing it: docs/research-phase1.md.
set -eu

TAG=10.3.2
BOARD=waveshare_rp2350_plus
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=${1:-"$HERE/../../../circuitpython-313"}

if [ ! -d "$WORK/.git" ]; then
    git clone --branch "$TAG" --depth 1 https://github.com/adafruit/circuitpython.git "$WORK"
    (cd "$WORK" && make -C ports/raspberrypi fetch-port-submodules)
fi
cd "$WORK"
if [ ! -x .venv/bin/python ]; then
    python3 -m venv .venv
    .venv/bin/pip install -q -r requirements-dev.txt
fi
PATH="$WORK/.venv/bin:$PATH"
export PATH

# Start from the clean tag every time, then apply our patches in order, so the build always matches this repo.
git checkout -q -- .
for p in "$HERE"/patches/*.patch; do
    git apply "$p"
    echo "applied $(basename "$p")"
done

make -C mpy-cross -j8 >/dev/null
make -C ports/raspberrypi BOARD="$BOARD" -j8
echo
echo "Built: $WORK/ports/raspberrypi/build-$BOARD/firmware.uf2"
