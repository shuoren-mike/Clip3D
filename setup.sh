#!/bin/bash
# One-shot setup on a Linux host: fetch the pinned third-party checkouts,
# apply the CLIP-3D patches, build the four simulators and the workloads.
# Prerequisites (Ubuntu 22.04 names): build-essential scons python3-dev
# libboost-all-dev libprotobuf-dev protobuf-compiler libgoogle-perftools-dev
# libpng-dev libhdf5-dev m4 g++-multilib libsuperlu-dev zlib1g-dev; see
# docker/Dockerfile for the exact list.  gem5 X86 takes about an hour on
# 16 cores; everything else takes minutes.
#
#   bash setup.sh            # everything
#   bash setup.sh --no-gem5  # skip gem5 (the shipped first-pass data and
#                            #   --no-second-pass runs do not need it)
set -euo pipefail
JOBS="${JOBS:-$(nproc)}"
WITH_GEM5=1
[ "${1:-}" = "--no-gem5" ] && WITH_GEM5=0
cd "$(dirname "$0")"
source setenv.sh

echo "[1/6] submodules at the pinned commits"
git submodule update --init third_party/cacti third_party/HotSpot third_party/splash2_benchmark
[ "$WITH_GEM5" = 1 ] && git submodule update --init third_party/gem5

echo "[2/6] patches"
if [ "$WITH_GEM5" = 1 ]; then
  (cd third_party/gem5 && patch -p1 --forward -N -i ../patches/gem5/dram-timing.patch || true)
fi
(cd third_party/splash2_benchmark && patch -p1 --forward -N -i ../patches/splash2/clip3d.patch || true)
# third_party/mcpat and third_party/cool3d are vendored with their patches already applied

echo "[3/6] McPAT, CACTI, HotSpot"
make -C third_party/mcpat -j"$JOBS"
make -C third_party/cacti -j"$JOBS"
make -C third_party/HotSpot -j"$JOBS"

if [ "$WITH_GEM5" = 1 ]; then
  echo "[4/6] gem5 X86 (this is the long step)"
  (cd third_party/gem5 && scons build/X86/gem5.opt -j"$JOBS" --ignore-style)
else
  echo "[4/6] gem5 skipped"
fi

echo "[5/6] workloads"
make -B -C workloads/custom
(cd third_party/splash2_benchmark/codes && make -C kernels/fft && make -C kernels/lu/contiguous_blocks && make -C kernels/cholesky)
mkdir -p third_party/splash2_benchmark/inputs_decompressed
for f in third_party/splash2_benchmark/codes/kernels/cholesky/inputs/tk14.O.Z; do
  gzip -dc "$f" > third_party/splash2_benchmark/inputs_decompressed/tk14.O
done

echo "[6/6] python package and self-check"
python3 -m pip install --upgrade "pip>=23" "setuptools>=64" wheel >/dev/null
python3 -m pip install -e . >/dev/null
if [ "$WITH_GEM5" = 1 ]; then python3 scripts/check_setup.py; else python3 scripts/check_setup.py || true; fi
echo "Done.  Remember: source setenv.sh in every new shell."
