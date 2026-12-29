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
| Shaders | 839 compiled Xenos shaders, **737 different** (159 vertex, 578 pixel), in three archives: `shaders.erf` (442), `materialdefinitions.erf` (396: the materials) and `patch.erf` (1), all under `packages/core/`. The boot splash's two are HLSL in the XEX, compiled by the game |
| DLC | Legacy, Mark of the Assassin, The Black Emporium, The Exiled Prince: STFS `LIVE`, type 2, licence bits 1. `tools/da2_dlc_store.py` packs them for the card (12 files, 1.8 GB). Run 4: the game lists all four by name and opens them |

## Targets

Locked 30 fps, as DAO-NX: handheld 540p -> 720p with FSR at CPU 1224 / GPU 460 / RAM 1600 MHz; docked 720p -> 1080p with
FSR at CPU 1785 / GPU 768 / RAM 1600 MHz.

## Phases

1. **Base and codegen**: DAO-NX's tree, DA2's manifest, overrides and options; the generator runs clean.
2. **Direct3D map** for XDK 11775 (`tools/da2_d3d_map.py`): the functions, the device layout, the signatures, and the
   hooks on them (below). Runs: all 40 guards match on the console.
3. **Milestone 1**: an NRO that builds, boots and logs. The hooks are on (`DA2_RENUT_GAME_HOOKS`, default ON): the map was
   ready before the first build, so DAO's step with the hooks off is skipped. **Run 1, 2026-12-29** (no LTO, 41 MB):
   boots, sound plays, reaches the main menu at 30 fps, but the screen is black: see phase 4.
4. **Shaders**: `out/shaders/dump/` through XenosRecomp, SPIRV-Cross and uam into the package beside the NRO. Run 1 had
   only `shaders.erf`'s 409, and none of the 221 shaders the game asked for was among them. `tools/da2_extract_shaders.py`
   now reads every archive on the disc; with the splash's two from the console (`out/shaders/capture/`) that is 739, and
   all 221 are covered. 739 converted, 11,952 variants, none failed. The four DLC's 1,852 archives hold no shader.
5. **Playable**: rendering faults, saves, Wwise, movies, the options menu. **Run 2** (2026-12-29): character creation at
   1 fps (each of about 12 occlusion queries a frame was held for 100 ms) and no options menu. **Run 3**: both fixed; 28 to
   30 fps in character creation, the opening fight and the first dialogue (540p, GPU 26 to 30 ms a frame). Two faults in
   its screenshots, below: black shapes in the lower part of the screen, and holes in hair and beards. **Run 4**: both
   fixed (the user confirmed it), and the DLC opens; 28.5 to 30 fps.
6. **Performance** to the targets (below), then the release (source, forwarder and clock profile only).

## Performance

Run 4 (2026-12-29, no LTO, the console at CPU 1326 / GPU 537 MHz, above the handheld target): the GPU needs 25 to 30 ms a
frame at 540p, the game thread 9 to 14 ms. The GPU is the limit; at 460 MHz it would need an estimated 30 to 35 ms.

What DAO-NX has and where DA2 stands:

| DAO-NX | DA2 |
|---|---|
| Codegen flavour and post-codegen steps, FSR EASU + RCAS, 30 fps pacing, single-sample targets, the GLSL passes, prebuilt shader variants, forwarder on 4 cores | in since the first run |
| LTO | from the build after run 4 (`DEV=0`) |
| The game thread alone on core 0 (`switch_main_core_thread`) | after run 4: the thread is `Eclipse::Update` here too |
| The final pass's shader kept through menus and saves (`da2_renut_ui_sticky_starters`) | after run 4: `C9AA64BD05AF30F0` |
| PGO | to do: `PGO=generate`, a session on the console, `tools/mac/pgo_merge.sh`, `PGO=use DEV=0`. After the last codegen change |
| Occlusion culling with the GPU's answers | the code runs, but DA2 asks through Umbra and does not wait: most answers come too late and count as visible |

New here, not in DAO-NX:

- **`banjo_deko3d_alpha_spec` on.** Without it every pixel shader holds the alpha test and a discard, also in opaque draws,
  and the GPU may shade pixels before it knows whether they are hidden. The package has the variants without the test and
  with `>=` for every pixel shader (`tools/deko3d_variant_cache.py`). Expect little: tried in DAO-NX the same day (a line in
  its toml, about 40 s of play), the user saw no difference; DAO draws a depth pass first, so few hidden pixels are left.
- **The pass `powclamp`** (`tools/deko3d_glsl_opt.py`): the Xbox 360's log2, reciprocal and inverse square root never give an
  infinity, and each result was clamped on both sides. The bounds that cannot matter are gone: 6.3% fewer instructions in
  the pixel shaders the game drew with. `tools/ps_same_result_check.py` runs the pixel shaders before and after a pass
  with the same random inputs on the computer and compares the colours; `--self-test` breaks each shader once to see
  that it notices.
- A freed surface still bound while the shadow maps are drawn is no target (`GetHostSurfaceSlow`): it cost a 50 ms frame.

Tried on DA2's shaders without a gain: SvR2007-NX's `selconst`, `selarm`, `dowhile2` and `earlykill`. The eight shadow samples a
pixel lie on an irregular disc: fewer of them would change the picture.

The test builds log a GPU profile per pass and pixel shader every 10 s (`renut_gpu_profile`, `banjo_renut_diag_gpu_shaders`).

## Direct3D

DA2's Direct3D (XDK 11775) is DAO's (XDK 8276) with a few additions. DAO's functions were matched to DA2's by instruction
sequence (521 of 821 have one clear counterpart) and the matched pairs gave every device offset. `tools/da2_d3d_map.py`
holds the result, 41 functions and the two state tables, each pinned by patterns that match one function only; it writes
`da2_hook_map.h`, whose hashes the `Direct3D_CreateDevice` hook checks at start-up.

- Device: 24,320 bytes (DAO 24,064). The fields are DAO's in DAO's order. Up to 11344 nothing moves; after that the
  offsets grow by 168 to 224 (the table is in the tool).
- No predicated tiling: `BeginTiling` / `EndTiling` are not linked, so DAO's hooks for them are gone.
- `D3DDevice_Resolve` is a small wrapper with DAO's eleven arguments. The body behind it has two more, so the hook must
  be on the wrapper.
- Creation has one more step (the counter markers, two blocks) and allocates the fence words in another place.
- `Swap` calls a function pointer at +13724 at its end; nothing in the game sets it.
- Occlusion queries: DA2's reader (`sub_8242C1A8`) has DAO's arguments (this, id, result, wait) and gives up after 100 ms
  with "visible".
- Thread names seen in run 1: `DragonAge::StartupThread`, `Eclipse::Update`, `Eclipse::FileIO`, `Eclipse::Streaming`,
  `Eclipse::Network`, `Eclipse::WorkerThread0` and `1`. The game thread is `Eclipse::Update` (run 4's profile).

## The scene, as DA2 draws it

- **Two strips.** The scene's colour target is 1280x512 with 2x MSAA. Lines 0 to 511 are drawn and resolved, then 512 to
  719 into the same EDRAM (`sub_824236E8` begins a strip, `sub_82423960` ends it). The begin's `Clear` is colour only: the
  depth is cleared by the first strip's last resolve, a colour copy with the flags 0x300. The renderer cleared only the
  copied surface, so the second strip was tested against the first one's depth (run 3's black shapes). A colour resolve
  with 0x200 now clears the bound depth surface too (`ResolveStateLocked`).
- **Hair is drawn twice** (`MultipassHair` in `materialdefinitions.erf`, whose `bmat` entries hold each material's passes and
  states): first depth only, alpha test >= 255, then the blended strands with LESSEQUAL and no depth write. The two vertex
  shaders sum the bone weights in different orders. The Xbox 360's dot product does not care, the Switch's rounds after
  each term: 6% of random skinned vertices came out in two places, and triangles of hair failed against their own depth
  (run 3's holes). The pass `dotorder` of `tools/deko3d_glsl_opt.py` gives every dot one order, and
  `tools/vs_position_check.py` compares all vertex shaders: none is left whose passes disagree.
- **Occlusion queries** are read in a loop by the game itself: a reader that does not wait asks the same query again until
  it has an answer. `da2_occlusion.cpp` answers the second question in a frame at once.

## Codegen notes

- Five branch targets outside every function, 256 functions reached only through a pointer, and one jump table read past
  its end (`sub_821AA388`): all in `app/da2_overrides.toml`, each with its evidence.
- Register audits (`tools/read_before_write.py`, `tools/non_argument_audit.py`): no function is a fragment of another. The
  exception funclets are marked by the generator. Three C runtime functions keep `r12` in the context (the stack probe and
  the two C++ exception dispatchers): `app/da2_codegen_flavor.toml` has the list and the evidence.
- `setjmp` (`sub_82AE1110`) and `longjmp` (`sub_82AE0CE0`) are the host's, declared in the same file. The linked HLSL
  compiler ends every error with a `longjmp`, and the image libraries do too. The ten callers of `setjmp` keep their
  registers in the context, so `longjmp` brings them back.
