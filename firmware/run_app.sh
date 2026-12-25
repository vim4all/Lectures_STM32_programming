#!/usr/bin/env bash
#
# Build (and flash) a lab or your own program on top of the course library:
#   ./run_app.sh labs/lab1            build -> build/app/lab1/app.elf
#   ./run_app.sh labs/lab1 flash      build and flash over ST-Link (OpenOCD)
# The folder must hold main.c (and any other .c/.h files). It is the same code the notebooks run in the emulator.
set -euo pipefail
cd "$(dirname "$0")"

APP="${1:?usage: run_app.sh labs/labN [flash]}"
[[ -f "$APP/main.c" ]] || { echo "Error: $APP/main.c not found"; exit 1; }
OUT="build/app/$(basename "$APP")"

cmake -S app -B "$OUT" -G Ninja -DCMAKE_TOOLCHAIN_FILE="$PWD/cmake/gcc-arm-none-eabi.cmake" \
    -DCMAKE_BUILD_TYPE="${BUILD_TYPE:-Release}" -DAPP="$PWD/$APP" >/dev/null
cmake --build "$OUT"

if [[ "${2:-}" == flash ]]; then
    tools/usb_access.sh
    openocd -f "${INTERFACE:-interface/stlink.cfg}" -f target/stm32g4x.cfg -c "program $OUT/app.elf verify reset exit"
fi
