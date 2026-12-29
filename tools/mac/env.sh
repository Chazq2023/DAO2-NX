# DAO-NX: the macOS (Intel) host toolchain. Source it: `. tools/mac/env.sh`
#
# Why these choices (docs/plan.md, "macOS toolchain"):
#  - cmake and ninja come from Python wheels: Homebrew has no Intel bottles on this macOS ("Tier 3").
#  - LLVM 19.1.7 (the last official macOS-X64 release) compiles: Apple clang 16's libc++ lacks std::atomic_ref.
#  - lld links: Apple's ld loads LLVM's libLTO, which pulls in LLVM's libc++ and aborts.
#  - The SYSTEM libc++ (/usr/lib/libc++.1.dylib) is linked: LLVM 19's own libc++ crashes in its iostream initialiser
#    on this machine, even for a one-line hello world, both statically and as a dylib.

#
# The toolchain folder (README, "Building"): DA2_TOOLCHAIN, by default a folder called toolchain next to the repository
# (<parent>/DAO-NX and <parent>/toolchain), holding venv/ (cmake, ninja, xxhash) and LLVM-19.1.7-macOS-X64/.
# The macOS SDK: DA2_MACOS_SDK, by default 15.2 when the Command Line Tools have it (the tested one), else the
# current one (xcrun --show-sdk-path).
_da2_root=$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/../.." && pwd)
DA2_TOOLCHAIN=${DA2_TOOLCHAIN:-$(cd "$_da2_root/.." && pwd)/toolchain}
export DA2_LLVM=${DA2_LLVM:-$DA2_TOOLCHAIN/LLVM-19.1.7-macOS-X64}
if [ -z "${DA2_MACOS_SDK:-}" ]; then
  if [ -d /Library/Developer/CommandLineTools/SDKs/MacOSX15.2.sdk ]; then
    DA2_MACOS_SDK=/Library/Developer/CommandLineTools/SDKs/MacOSX15.2.sdk
  else
    DA2_MACOS_SDK=$(xcrun --show-sdk-path 2>/dev/null || true)
  fi
fi
export DA2_MACOS_SDK
unset _da2_root
export PATH="$DA2_TOOLCHAIN/venv/bin:$PATH"
export DEVKITPRO=${DEVKITPRO:-/opt/devkitpro}

for tool in "$DA2_LLVM/bin/clang++" "$DA2_TOOLCHAIN/venv/bin/cmake" "$DA2_TOOLCHAIN/venv/bin/ninja"; do
  [ -x "$tool" ] || echo "dao env: missing $tool (see docs/plan.md, macOS toolchain)" >&2
done
