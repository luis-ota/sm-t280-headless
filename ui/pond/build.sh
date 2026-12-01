#!/bin/sh
# Cross-compile pond for ARMv7 musl (postmarketOS v24.12 / Alpine 3.21) inside Docker.
#
# Needs the target's Alpine signing keys in .keys/ (copy /etc/apk/keys from the device:
#   ssh tablet 'tar -C /etc/apk/keys -cf - .' | tar -xf - -C .keys) and Pillow via uv for the font atlas.
set -eu
cd "$(dirname "$0")"
mkdir -p .build
[ -f .build/font.h ] || uv run --with pillow python -I tools/gen_font.py .build/font.h
docker run --rm -u "$(id -u):$(id -g)" -v "$PWD":/work -w /work/.build alpine:3.21 sh -c '
  set -e
  ls musl-dev-*.apk >/dev/null 2>&1 || {
    cp /work/.keys/* /etc/apk/keys/ 2>/dev/null || true
    apk fetch --arch armv7 --no-cache --repository https://dl-cdn.alpinelinux.org/alpine/v3.21/main musl musl-dev
  }' 2>/dev/null || true
docker run --rm -u "$(id -u):$(id -g)" -v "$PWD":/work alpine:3.21 sh -c '
  set -e
  apk add --no-cache gcc-armv7 binutils-armv7 >/dev/null 2>&1 || true
  command -v armv7-alpine-linux-musleabihf-gcc >/dev/null || { echo "need an armv7-alpine-linux-musleabihf-gcc cross compiler" >&2; exit 1; }
  mkdir -p /tmp/sysroot
  for p in /work/.build/musl-*.apk; do tar -xzf "$p" -C /tmp/sysroot 2>/dev/null; done
  armv7-alpine-linux-musleabihf-gcc --sysroot=/tmp/sysroot -O2 -march=armv7-a -mfpu=neon-vfpv4 -mfloat-abi=hard \
    -I/work/.build -w -o /work/.build/pond /work/pond.c -lm'
echo "built .build/pond"
