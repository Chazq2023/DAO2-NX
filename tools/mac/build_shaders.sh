#!/bin/bash
# DAO-NX (phase 6): the game's shaders for the Switch, converted on this computer from YOUR game, before it runs.
# The macOS counterpart of Lazarus's docs/building.md "Shaders" 4c-4d and tools/nx/build_switch.sh step_shaders.
#
#   bash tools/mac/build_shaders.sh
#
# Input (never committed, game data):
#   out/shaders/dump/      every shader container of packages/core/data/shaders.erf (python3 tools/da2_extract_shaders.py)
#   out/shaders/capture/   shaders the game compiles while it runs (the boot splash), copied from the console's
#                          /switch/da2-nx/shader_capture/ (the renderer writes there every shader missing from its table)
# Needs: bash tools/mac/build_deko_tools.sh (XenosRecomp, SPIRV-Cross, uam), zstd on PATH.
#
# Steps:
#   1. XenosRecomp (Renut's): containers -> HLSL -> SPIR-V, and the renderer's shader table (shader_cache.cpp)
#   2. tools/deko3d_shaders.py: SPIR-V -> GLSL (SPIRV-Cross + tools/deko3d_glsl.py) -> DKSH (uam, default variant)
#   3. tools/me2_scale34_patch.py: render-scale code 4 = 3/4 (540p) in the shaders that read it (render_scale.h)
#   4. the Switch's shader table without SPIR-V
#   5. tools/mac/package_shaders.sh: the GLSL optimiser (tools/deko3d_glsl_opt.py), the GLSL package, and the DKSH cache
#      of the default variants and of the pipeline lists' variants, with its index
#
# Output: app/out/renut_switch_release/shader_cache_switch.cpp (compiled into the NRO by tools/mac/build_switch.sh,
# which replaces its empty placeholder table), and in app/out/renut_switch_release/sd/ the files that go beside the
# NRO: deko3d_glsl.bin, deko3d_shaders.bin, deko3d_shaders.bin.idx. Work folders under out/shaders/. Log: out/shaders/build.log.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
. "$ROOT/tools/mac/env.sh"
cd "$ROOT"
JOBS=${JOBS:-10}
TOOLS=out/deko3d_tools
XENOS=$TOOLS/xenos-build/XenosRecomp/XenosRecomp
W=out/shaders
REL=app/out/renut_switch_release
LOG=$W/build.log

for t in "$XENOS" "$TOOLS/spirv-cross-build/spirv-cross" "$TOOLS/uam-build/uam"; do
  [ -x "$t" ] || { echo "missing $t: bash tools/mac/build_deko_tools.sh"; exit 1; }
done
command -v zstd > /dev/null || { echo "zstd missing on PATH"; exit 1; }
ls "$W"/dump/*.bin > /dev/null 2>&1 || { echo "no $W/dump/*.bin: python3 tools/da2_extract_shaders.py"; exit 1; }
: > "$LOG"
step() { echo "[$(date +%H:%M:%S)] step $1 of 5: $2" | tee -a "$LOG"; }

step 1 "XenosRecomp: containers -> SPIR-V and the shader table"
rm -rf "$W/containers" "$W/xenos" "$W/deko" "$W/pcsc" "$W/scale34_backup"
mkdir -p "$W/containers" "$W/xenos" "$W/pcsc/renut_gpu"
cp -p "$W"/dump/*.bin "$W/containers/"
if ls "$W"/capture/*.bin > /dev/null 2>&1; then cp -p "$W"/capture/*.bin "$W/containers/"; fi
n=$(ls "$W/containers" | wc -l | tr -d ' ')
echo "  $n containers ($(ls "$W"/capture/*.bin 2>/dev/null | wc -l | tr -d ' ') captured on the console)" | tee -a "$LOG"
BANJO_DEKO3D_SPIRV_DIR="$ROOT/$W/xenos/spirv" "$XENOS" "$W/containers" "$W/xenos/shader_cache.cpp" \
  app/thirdparty/reblue-XenosRecomp/XenosRecomp/shader_common.h "$W/xenos/hlsl" > "$W/xenos/xenos.log" 2>&1 ||
  { grep -v '^Recompiling' "$W/xenos/xenos.log" | tail -30; exit 1; }
grep -v '^Recompiling' "$W/xenos/xenos.log" | sed 's/^/  /' | tee -a "$LOG"
spv=$(ls "$W/xenos/spirv" | grep -c '\.spv$' || true)
[ "$spv" = "$n" ] || { echo "  $spv SPIR-V for $n containers"; exit 1; }

step 2 "SPIR-V -> GLSL -> DKSH"
python3 tools/deko3d_shaders.py --spirv "$W/xenos/spirv" --out "$W/deko" --jobs "$JOBS" > "$W/deko.log" 2>&1 ||
  { tail -30 "$W/deko.log"; exit 1; }
sed 's/^/  /' "$W/deko.log" | tee -a "$LOG"
grep -q "^$n shaders: $n compiled, 0 failed" "$W/deko.log" || { echo "  not every shader compiled: $W/deko/report.txt"; exit 1; }

step 3 "540p: the shaders that read the render-scale code"
grep -l '>> 26u) & 7u' "$W"/deko/glsl/*.glsl > "$W/scale34_list.txt" || true
if [ -s "$W/scale34_list.txt" ]; then
  python3 tools/me2_scale34_patch.py "$W/scale34_list.txt" "$W/deko" | sed 's/^/  /' | tee -a "$LOG"
fi
if grep -l '== 4u) ? 3\.0 :' "$W"/deko/glsl/*.glsl 2>/dev/null | grep -q .; then
  echo "  GLSL still has the scale code 4 = 3.0"; exit 1
fi

step 4 "the Switch's shader table"
cp "$W/xenos/shader_cache.cpp" "$W/pcsc/renut_gpu/shader_cache.cpp"
python3 tools/renut_switch_shader_cache.py --pc "$W/pcsc" | sed 's/^/  /' | tee -a "$LOG"

# DAO-NX (2026-12-29): the GLSL optimiser, the package and the DKSH cache with the pipeline lists' variants.
step 5 "the files beside the NRO (tools/mac/package_shaders.sh)"
bash tools/mac/package_shaders.sh
