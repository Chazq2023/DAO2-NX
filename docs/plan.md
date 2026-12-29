# DAO2-NX plan

*Dragon Age II* (Xbox 360), statically recompiled for the Nintendo Switch, following the route DAO-NX took for *Dragon
Age: Origins*: ReXGlue codegen for the CPU, Renut (a Direct3D-level renderer) on deko3d for the GPU, the SDK's Xbox 360
runtime for the rest.

## The game (2026-12-29, read from the disc)

| | |
| :--- | :--- |
| Disc | one XGD2 image, 4,286 files, 6.43 GB (English and French voices) |
| `default.xex` | title `4541090B`, media `14F3A730`, version 0.0.0.2, 14.4 MB, AES + basic compression |
| Title update | the package for this media ID (`tu00000002_00000000`), `default.xexp` 0.0.0.2 -> **0.0.3.2** + 25 data files |
| Image | base `0x82000000`, 15,138,816 bytes with the update (DAO: 20,971,520); `.text` 0x82170000-0x82CFA0F4 |
| XDK | **2.0.11775** (all static libraries, D3D9 not LTCG by name); imports xam / xboxkrnl 2.0.12625 (198 + 269) |
| Engine | BioWare Eclipse, as DAO: ERF / RIM containers, but ERF **V3.0** (hashed names) instead of V2.1 |
| Audio | **Wwise** (DAO: FMOD) |
| Video | **Bink** (67 files): decoded on the CPU by the game's own linked code |
| Physics, culling | PhysX 2.8.4; **Umbra** 2.5 (occlusion culling, with its own two threads) |
| Shaders | `packages/core/data/shaders.erf`: 442 compiled Xenos shaders (110 vertex, 332 pixel), 409 different ones; the boot splash's two are HLSL in the XEX |
| DLC | Legacy, Mark of the Assassin, The Black Emporium, The Exiled Prince: STFS `LIVE`, type 2, licence bits 1 |

## Targets

Locked 30 fps, as DAO-NX: handheld 540p -> 720p with FSR at CPU 1224 / GPU 460 / RAM 1600 MHz; docked 720p -> 1080p with
FSR at CPU 1785 / GPU 768 / RAM 1600 MHz.

## Phases

1. **Base and codegen**: DAO-NX's tree, DA2's manifest, overrides and options; the generator runs clean.
2. **Milestone 1**: an NRO that boots and logs, with Renut's game hooks off (`DA2_RENUT_GAME_HOOKS=OFF`).
3. **Direct3D map** for XDK 11775 (`tools/da2_d3d_map.py`): the functions, the device layout, the signatures.
   `da2_hook_map.h`, the hooks in `app/src/renut_engine/gpu/d3d/hooks/` and `da2_occlusion.cpp` still hold DAO's.
4. **Shaders**: `out/shaders/dump/` through XenosRecomp, SPIRV-Cross and uam into the package beside the NRO.
5. **Playable**: rendering faults, saves, Wwise, movies, the options menu.
6. **Performance** to the targets, then DLC, then the release (source, forwarder and clock profile only).

## Codegen notes

- Five branch targets outside every function, 256 functions reached only through a pointer, and one jump table read past
  its end (`sub_821AA388`): all in `app/da2_overrides.toml`, each with its evidence.
