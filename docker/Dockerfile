# CLIP-3D with its four simulators built from the pinned sources.
#
#   docker build -f docker/Dockerfile -t clip3d .          # from the repository root; about an hour (gem5)
#   docker run --rm -it -v "$PWD/work:/clip3d/work" clip3d python3 scripts/run_cell.py fft arch_001_L2128kB_L1D16kB
#
# The image clones gem5, CACTI, HotSpot and SPLASH-2 itself at the commits of
# versions.lock, so it builds from a plain checkout of this repository even
# when the submodule directories are empty.  Pass
# --build-arg JOBS=<n> to bound the gem5 build parallelism.
FROM ubuntu:22.04

ARG DEBIAN_FRONTEND=noninteractive
ARG JOBS=16
ARG GEM5_COMMIT=461af5157552d916baec732dfc7d8e97a2e781d8
ARG CACTI_COMMIT=1ffd8dfb10303d306ecd8d215320aea07651e878
ARG HOTSPOT_COMMIT=f18831e48cef5d62580585cca0d7fab6c71bc3cc
ARG SPLASH2_COMMIT=8c61fb7b8963825abf2c2c9d93f65ee0e814765c

# gem5 v23 build dependencies, 32-bit toolchain for McPAT, m4 for SPLASH-2
RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates git build-essential scons m4 patch rsync zlib1g zlib1g-dev \
        libprotobuf-dev protobuf-compiler libprotoc-dev libgoogle-perftools-dev \
        python3 python3-dev python3-pip libboost-all-dev pkg-config \
        libhdf5-serial-dev libpng-dev gcc-multilib g++-multilib \
    && rm -rf /var/lib/apt/lists/*

ENV CLIP3D_ROOT=/clip3d \
    COOL3D_ROOT=/clip3d/third_party/cool3d \
    GEM5_ROOT=/clip3d/third_party/gem5 \
    MCPAT_ROOT=/clip3d/third_party/mcpat \
    CACTI_ROOT=/clip3d/third_party/cacti \
    HOTSPOT_ROOT=/clip3d/third_party/HotSpot \
    SPLASH2_ROOT=/clip3d/third_party/splash2_benchmark \
    CLIP3D_WORK=/clip3d/work
WORKDIR /clip3d

# 1. pinned upstream sources and our patches
COPY third_party/patches third_party/patches
RUN git clone https://github.com/HewlettPackard/cacti.git third_party/cacti \
    && git -C third_party/cacti checkout -q ${CACTI_COMMIT} \
    && git clone https://github.com/uvahotspot/HotSpot.git third_party/HotSpot \
    && git -C third_party/HotSpot checkout -q ${HOTSPOT_COMMIT} \
    && git clone https://github.com/liuyix/splash2_benchmark.git third_party/splash2_benchmark \
    && git -C third_party/splash2_benchmark checkout -q ${SPLASH2_COMMIT} \
    && cd third_party/splash2_benchmark && patch -p1 -i ../patches/splash2/clip3d.patch
RUN git clone https://github.com/gem5/gem5.git third_party/gem5 \
    && git -C third_party/gem5 checkout -q ${GEM5_COMMIT} \
    && cd third_party/gem5 && patch -p1 -i ../patches/gem5/dram-timing.patch

# 2. vendored McPAT and Cool-3D plumbing (patches already applied)
COPY third_party/mcpat third_party/mcpat
COPY third_party/cool3d third_party/cool3d

# 3. build: McPAT, CACTI, HotSpot (minutes), gem5 X86 (the long step)
RUN make -C third_party/mcpat -j${JOBS} && make -C third_party/cacti -j${JOBS} \
    && make -C third_party/HotSpot -j${JOBS}
RUN cd third_party/gem5 && scons build/X86/gem5.opt -j${JOBS} --ignore-style \
    && rm -rf build/X86/*.o build/X86/arch/*/*.o

# 4. workloads
COPY workloads workloads
RUN make -B -C workloads/custom \
    && cd third_party/splash2_benchmark/codes \
    && make -C kernels/fft && make -C kernels/lu/contiguous_blocks && make -C kernels/cholesky \
    && mkdir -p ../inputs_decompressed \
    && gzip -dc kernels/cholesky/inputs/tk14.O.Z > ../inputs_decompressed/tk14.O

# 5. the package, configs and data
COPY pyproject.toml README.md LICENSE PROVENANCE.md versions.lock setenv.sh setup.sh ./
COPY clip3d clip3d
COPY scripts scripts
COPY configs configs
COPY data data
COPY docs docs
COPY tests tests
RUN pip3 install --no-cache-dir --upgrade "pip>=23" "setuptools>=64" wheel \
    && pip3 install --no-cache-dir numpy==2.2.6 scipy==1.15.3 pyyaml==6.0.3 pytest==9.1.1 \
    && pip3 install --no-cache-dir -e .

CMD ["python3", "scripts/check_setup.py"]
