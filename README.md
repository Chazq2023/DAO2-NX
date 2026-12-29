<div align="center">

# DAO2-NX

### BioWare's *Dragon Age II* (Xbox 360, title update 0.0.3.2), statically recompiled for the Nintendo Switch

**[What it is](#what-it-is)** · **[Status](#status)** · **[Editions](#supported-editions)** ·
**[What you need](#what-you-need)** · **[Build](#building-step-by-step)** · **[Install](#installing-on-the-switch)** ·
**[Controls](#controls-and-options)** · **[FAQ](#faq)** · **[Troubleshooting](#troubleshooting)** ·
**[Credits](#credits)** · **[Legal](#legal)**

</div>

---

> [!IMPORTANT]
> **We do not supply the game, and there is no download of it here.** This repository holds only the port's own
> code. Every file that comes from the game (its data, the code translated from its program, its converted shaders
> and the finished `da2.nro`) is made **on your own computer from your own legally obtained Xbox 360 copy** of
> *Dragon Age II* and its title update. You extract your own game files; nobody can send them to you, and none may
> ever be added to this repository or attached to a release.

## What it is

- **Static recompilation.** The game's PowerPC program (`default.xex` + the title update's `default.xexp`) is translated
  to C++ by the [ReXGlue](https://github.com/rexglue/rexglue-sdk) code generator and compiled for the Switch's ARM CPU.
  No emulator runs while you play: the Xbox 360 kernel, file system, audio and input come from the SDK's runtime.
- **A Direct3D-level renderer on deko3d.** *Renut* hooks the game's own Direct3D calls and draws them with deko3d, the
  Switch's native graphics API. The game's 737 shaders are converted ahead of time on your computer (Xenos microcode
  → SPIR-V → GLSL → DKSH) and precompiled in the variants the game is expected to draw with.
- **Switch-specific work:** FSR 1 upscaling with sharpening, FXAA, dynamic resolution, an in-game options menu, Switch
  user saves and the 4th CPU core through a HOME-menu forwarder, and the four DLC packs.
- **The sister port of [DAO-NX](https://github.com/Chazq2023/DAO-NX)** (*Dragon Age: Origins*), whose renderer, runtime
  and build chain it uses.

## Status

> [!WARNING]
> **Early work in progress.** The game starts, plays and draws correctly on a real Switch as far as it has been tested:
> the main menu, character creation, the opening fight and the first dialogues. Things to know:
> - **Only the beginning has been played.** Nobody has finished the game on it yet; the rest of the campaign, docked
>   play and long sessions are untested.
> - **It is not a locked 30 fps yet.** The last measured build ran at 28 to 30 fps in the opening at CPU 1326 MHz /
>   GPU 537 MHz (handheld, 540p upscaled to 720p); the GPU is the limit. The goal is a locked 30 fps at handheld
>   **CPU 1224 / GPU 460 / RAM 1600 MHz** and docked **CPU 1785 / GPU 768 / RAM 1600 MHz** (all from the console's own
>   clock table): the [sys-clk profile](#clock-profile) sets them for you.
> - **It is built on a Mac.** The build has only been run on one Intel Mac with macOS 15. Apple Silicon, Linux and
>   Windows are untested.
> - **The DLC** (Legacy, Mark of the Assassin, The Black Emporium, The Exiled Prince, from your own downloaded packages)
>   is found and opened by the game like on the console; its quests have not been played yet.
> - **The on-screen button prompts are still the Xbox ones**, and there is no online play or marketplace.
> - **The first area visit can stutter a little** while new shader variants are prepared; it is gone the second time.

## Supported editions

<div align="center">

| Disc (media ID) | Base `default.xex` | With the title update | Status |
| :--- | :---: | :---: | :--- |
| `14F3A730` (title `4541090B`) | 0.0.0.2 | 0.0.3.2 | ✅ built and started on a real Switch |
| Other media IDs (`01433671`, …) | | | ❔ untested: other program builds, likely not working |
| Without the title update | | | ❌ not supported |
| PC, PS3 | | | ❌ different program and data |

</div>

The title update comes as one package per media ID. For `14F3A730` it is the file `tu00000002_00000000` (often found in
a folder called "Title Update 3 - Media ID 14F3A730"). `python3 tools/extract_iso.py assets/game_root/default.xex --info`
tells you your disc's media ID after step 2.

## What you need

**Your game files** (you provide all of them, from your own copies):

- *Dragon Age II* for Xbox 360 as a disc image (`.iso`), media ID `14F3A730`.
- Its **title update** package for that media ID (from your console's hard drive or your own backup).
- Optional, for the **DLC**: the packages you downloaded on your Xbox 360
  (`Content/0000000000000000/4541090B/00000002/` on its drive).

**A computer** (the tested setup):

- An **Intel Mac**, macOS 15, 16 GB of RAM, about **30 GB free**.
- Xcode Command Line Tools, Python 3.10 or newer, git, [Homebrew](https://brew.sh) (for `zstd`).

**A Switch** that runs homebrew with **Atmosphère**, and an SD card with about 7 GB free (9 GB with the DLC).
Recommended: [sys-clk](https://github.com/retronx-team/sys-clk) (or a fork of it) for the clock profile, and an
installer for homebrew NSPs (with sigpatches) for the forwarder.

### What the releases contain

[Releases](../../releases) hold the **source code**, the **HOME-menu forwarder** (`DAO2-NX-forwarder.nsp`) and the
**sys-clk clock profile** (`sys-clk-config.ini`). None of them contains anything from the game: the forwarder is only a
small loader that starts `sdmc:/switch/da2-nx/da2.nro`. **There is no `da2.nro` and there are no shader files to
download**: you build those from your own game as described below.

## Building, step by step

Everything below runs in Terminal, from the repository folder unless it says otherwise. The commands assume this
layout, with the toolchain in a folder next to the repository (the same one DAO-NX uses, if you built that):

```text
some-folder/
  ├── DAO2-NX/      ← this repository
  └── toolchain/    ← created in step 0 (or set DA2_TOOLCHAIN to put it elsewhere)
```

### 0. The toolchain (once)

In `some-folder/`:

```sh
# Apple's command line tools, zstd and git
xcode-select --install
brew install zstd git

# cmake, ninja and xxhash in a Python environment next to where the repository will be
mkdir -p toolchain
python3 -m venv toolchain/venv
toolchain/venv/bin/pip install cmake ninja xxhash
```

- **LLVM 19.1.7:** download `LLVM-19.1.7-macOS-X64.tar.xz` from the
  [LLVM 19.1.7 release](https://github.com/llvm/llvm-project/releases/tag/llvmorg-19.1.7) and unpack it into
  `toolchain/`, so that `toolchain/LLVM-19.1.7-macOS-X64/bin/clang++` exists. Apple's own clang cannot build the SDK.
- **devkitPro** (the Switch compiler): install the macOS pacman package from
  [devkitPro's installer releases](https://github.com/devkitPro/pacman/releases), then:

  ```sh
  sudo dkp-pacman -Syu
  sudo dkp-pacman -S switch-dev switch-portlibs
  ```

Then get the source, still in `some-folder/`, and check the setup (`env.sh` prints nothing when every tool is in place,
and names what is missing otherwise):

```sh
git clone https://github.com/Chazq2023/DAO2-NX.git
cd DAO2-NX
. tools/mac/env.sh
```

### The quick way: one command

```sh
bash tools/mac/build_all.sh --disc "/path/to/Dragon Age II.iso" \
                            --tu "/path/to/title update folder" \
                            --dlc "/path/to/folder/with/DLC packages"   # --dlc is optional
```

It does steps 1 to 6 below for you and leaves **`out/release_sd/`**, laid out like the SD card's root (`switch/da2-nx/`
with `da2.nro`, the shader files, `game_root/` and, with `--dlc`, the DLC). The first run takes about **1 to 1.5 hours**
on a 6-core laptop.

- `--tu` takes the title update package itself, or a `.zip` or folder holding the packages of several discs: the one
  for your disc's media ID is picked. The script stops if your disc is not the tested one.
- `--dlc` takes a folder with the DLC packages you downloaded on your Xbox 360, in any subfolders.
- It can be stopped and run again: finished steps are skipped. After a `git pull`, run it again to update your build.
  `--dry-run` shows what it would do; `--jobs 4` uses less RAM; `--help` lists everything.

Then copy it onto the card: see [Installing on the Switch](#installing-on-the-switch).

### Or step by step

#### 1. The libraries

```sh
python3 tools/fetch_thirdparty.py        # the SDK's libraries (ReXGlue v0.10.0 and its submodules)
python3 tools/fetch_app_thirdparty.py    # the renderer's libraries (Vulkan headers, DXC, zstd, ...)
```

#### 2. Your game

Extract your disc into `assets/game_root` (this folder is ignored by git), then unpack the title update on top of it:

```sh
python3 tools/extract_iso.py "/path/to/Dragon Age II.iso"
python3 tools/stfs_extract.py "/path/to/tu00000002_00000000" assets/game_root
python3 tools/extract_iso.py assets/game_root/default.xex --info
```

The last command should say *"media ID 14F3A730: the disc this port is tested with. Good."*. `assets/game_root` now
holds the whole disc, with `default.xexp` next to `default.xex`.

#### 3. The code generator, and the game's code as C++

```sh
bash tools/mac/build_rexglue.sh          # builds the ReXGlue code generator
bash tools/mac/codegen.sh                # ~15 minutes: default.xex + default.xexp -> app/generated/
```

#### 4. The game's shaders

```sh
. tools/mac/env.sh                       # puts the toolchain's Python (with xxhash) first
python3 tools/da2_extract_shaders.py     # the game's 737 shaders -> out/shaders/dump/
bash tools/mac/build_deko_tools.sh       # XenosRecomp, SPIRV-Cross and uam for this Mac
bash tools/mac/build_shaders.sh          # ~15 minutes: convert, optimise and precompile them
```

The output is in `app/out/renut_switch_release/`: the shader table compiled into the NRO, and in `sd/` the three files
that go next to it (`deko3d_glsl.bin`, `deko3d_shaders.bin`, `deko3d_shaders.bin.idx`).

#### 5. The NRO

```sh
DEV=0 bash tools/mac/build_switch.sh     # the release build (link-time optimised)
```

The first build takes **20 to 30 minutes** on a 6-core laptop; later builds take less. Each compiler job needs 1–2 GB of
RAM: lower it with `JOBS=4` on a smaller machine. The result is the folder **`out/sd/switch/da2-nx/`**: `da2.nro` and the
three shader files.

#### 6. The DLC (optional)

```sh
python3 tools/da2_dlc_store.py "/path/to/folder/with/DLC packages"
```

It unpacks every DLC package, writes the small header file the game reads for each, and packs each one into a single
file: **`out/dlc_sd/switch/da2-nx/da2/`**, 12 files and 1.8 GB for Legacy, Mark of the Assassin, The Black Emporium and
The Exiled Prince.

#### 7. The boot splash's two shaders (optional)

The game compiles two small shaders for its boot splash while it runs, so they cannot be extracted from the disc: on
the first start the splash stays black and the port saves the two shaders to `sdmc:/switch/da2-nx/shader_capture/`.
To have the splash drawn, copy those files into `out/shaders/capture/` and run steps 4 (`build_shaders.sh` only) and
5 again.

### Faster builds (optional): profile-guided optimisation

`PGO=generate bash tools/mac/build_switch.sh` makes an instrumented NRO that records which code runs while you play
(files in `sdmc:/switch/da2-nx/pgo/`; press HOME and wait ~5 s before closing). Copy them back,
`bash tools/mac/pgo_merge.sh <folder>`, then `PGO=use DEV=0 bash tools/mac/build_switch.sh`. The performance figures
above are from a build without it. A profile only fits the code it was recorded with: after a new codegen, record again.

## Installing on the Switch

```text
sdmc:/switch/da2-nx/
  ├── da2.nro                     ← out/sd/switch/da2-nx/ (step 5)
  ├── deko3d_glsl.bin             ← out/sd/switch/da2-nx/ (step 5)
  ├── deko3d_shaders.bin (+ .idx) ← out/sd/switch/da2-nx/ (step 5)
  ├── game_root/                  ← assets/game_root, WITHOUT its $SystemUpdate folder (step 2)
  ├── da2/                        ← (optional) the DLC store (step 6); saves and user data also go here
  └── da2.toml                    ← (optional) settings: the in-game options menu writes it
```

With the SD card in your Mac (replace `<SD>` with its name in `/Volumes`).

**If you used the one-command build**, everything is in `out/release_sd/`:

```sh
rsync -rt --modify-window=2 --exclude '._*' out/release_sd/ "/Volumes/<SD>/"
dot_clean -m "/Volumes/<SD>/switch/da2-nx"   # removes the ._ files macOS leaves on FAT cards
```

The first copy takes a while (6 GB, 8 GB with the DLC); after an update, the same command copies only the files that
changed.

**If you built step by step:**

```sh
mkdir -p "/Volumes/<SD>/switch/da2-nx/da2"
cp -RX out/sd/switch/da2-nx/ "/Volumes/<SD>/switch/da2-nx/"
rsync -r --exclude '$SystemUpdate' --exclude '._*' assets/game_root/ "/Volumes/<SD>/switch/da2-nx/game_root/"
cp -RX out/dlc_sd/switch/da2-nx/da2/0000000000000000 "/Volumes/<SD>/switch/da2-nx/da2/"   # with the DLC (step 6)
dot_clean -m "/Volumes/<SD>/switch/da2-nx"   # removes the ._ files macOS leaves on FAT cards
```

`cp` and `rsync` add to folders that are already on the card; do not drag folders in Finder, whose "Replace" deletes
the folder already there (with your saves in `da2/`). The largest game file is 801 MB, so a FAT32 card is fine.

### Starting the game

- **From the homebrew menu:** start `da2.nro` with **full memory**, that is through a game title (hold **R** while
  starting any game, unless your setup does this by default), not from the album. It then has three CPU cores and
  saves to `sdmc:/switch/da2-nx/da2/`.
- **From the HOME menu (recommended):** install the [forwarder](#the-forwarder) from the release. It gives the game the
  4th CPU core, the [clock profile](#clock-profile), and keeps your saves in the Switch user's own save data (your SD
  card saves are copied in at its first start).

The first start takes longer: the port lists the game's 4,300 files once (`cache/`). Logs are written to
`sdmc:/switch/da2-nx/logs/`.

### The forwarder

A forwarder is a small HOME-menu title that starts `sdmc:/switch/da2-nx/da2.nro` with full memory and all four CPU
cores. **Download** `DAO2-NX-forwarder.nsp` from the [releases](../../releases) and install it with your
NSP installer (it needs sigpatches, like any homebrew NSP). It contains no game files and works with the `da2.nro` you
built, as long as that sits at `sdmc:/switch/da2-nx/da2.nro`.

<details>
<summary>Building the forwarder yourself</summary>

It needs **your own console's `prod.keys`** (dumped with Lockpick_RCM), only to encrypt the NSP's headers; never share
them or commit them.

```sh
. tools/mac/env.sh
python3 -m pip install --only-binary=:all: cryptography
git clone https://github.com/Skywalker25/Forwarder-Mod.git forwarder/loader
git -C forwarder/loader checkout 9853bd9
python3 forwarder/build_forwarder.py --nro sdmc:/switch/da2-nx/da2.nro --icon forwarder/icon_da2.jpg \
  --title DAO2-NX --author DAO2-NX --version 1.0.0 --tid 014441324E580000 --save-mb 64 --journal-mb 32 \
  --keys /path/to/your/prod.keys --out out/forwarder --file-name DAO2-NX
```

Keep the title ID `014441324E580000`: the game moves the saves into the console's save data only under it, and the
clock profile is for it.
</details>

### Clock profile

The port is being tuned for these clocks (all from the console's own clock table, no overclocking module needed):

| | CPU | GPU | RAM |
| :--- | ---: | ---: | ---: |
| **Handheld** (540p → 720p with FSR) | 1224 MHz | 460 MHz | 1600 MHz |
| **Docked** (720p → 1080p with FSR) | 1785 MHz | 768 MHz | 1600 MHz |

With [sys-clk](https://github.com/retronx-team/sys-clk) (or a fork of it) installed, add the `[014441324E580000]`
section of [`config/sys-clk/config.ini`](config/sys-clk/config.ini) (`sys-clk-config.ini` in the release) to
`sdmc:/config/sys-clk/config.ini`, keeping the sections already there, or copy the file there if you have none. The
clocks are then set whenever the game is started from the forwarder, follow docking, and go back to normal when it
exits. Started from the homebrew menu, the game runs under another title's ID: set the clocks in sys-clk's overlay.

## Controls and options

**A** and **B** are the buttons the prompts name: the Switch's **A** confirms and **B** goes back. **X** and **Y** work by
position, so the left button is the Xbox **X** and the top one the Xbox **Y** (the prompts on screen are still Xbox
letters). To have A and B by position too, put `input_p1_a = "B"` and `input_p1_b = "A"` in `da2.toml`.

| Switch | Xbox 360 | | Switch | Xbox 360 |
| :--- | :--- | --- | :--- | :--- |
| **A** (right) / **B** (bottom) | A / B | | **L** / **R** | LB / RB |
| **Y** (left) / **X** (top) | X / Y | | **ZL** / **ZR** | LT / RT |
| **+** / **−** | Start / Back | | **L + R + −** | DAO2-NX options |

**L + R + −** opens the port's own options at any time: shadow quality, the render resolution for handheld and TV
(upscaled with FSR), FXAA on or off, dynamic resolution (down to 480p handheld / 540p docked when a scene is heavy),
an **audio boost** (Medium +6 dB or High +10 dB, for the handheld's speakers; a limiter turns the loudest moments down
instead of letting them crackle) and a frame-rate counter. **Save** writes your choices to
`sdmc:/switch/da2-nx/da2.toml`.

## FAQ

<details>
<summary><b>Where is the download? Is there a release with the NRO?</b></summary>

There is none, and there will not be one. The NRO contains code translated from the game's own program, and the
shader files are made from the game's shaders: publishing them would be publishing the game. Releases contain the
source code, the forwarder NSP and the clock profile, none of which holds anything from the game; you build the NRO
and its shader files from your own copy as described above.
</details>

<details>
<summary><b>Can someone send me their game files, NRO or shader files?</b></summary>

No. Every file that comes from the game has to be made from your own legally obtained copy. Please do not share them
or ask for them in issues.
</details>

<details>
<summary><b>Does it run on an unmodified Switch?</b></summary>

No. It is homebrew: you need a console running Atmosphère. The forwarder also needs sigpatches.
</details>

<details>
<summary><b>Can I use the PC or PS3 files?</b></summary>

No. DAO2-NX is the Xbox 360 program, and it needs the Xbox 360 disc and its title update. Other versions have different
program code and data formats.
</details>

<details>
<summary><b>Can I continue my Xbox 360 save?</b></summary>

An Xbox 360 save is an STFS package: `python3 tools/stfs_extract.py <package> <folder>` unpacks it. Saves are found in
`sdmc:/switch/da2-nx/da2/<profile>/4541090B/00000001/` (the game creates that folder at its first save; with the
forwarder they live in the Switch user's save data). This has not been tried with a console save yet, nor has importing
a *Dragon Age: Origins* save.
</details>

<details>
<summary><b>Switch Lite / OLED / docked?</b></summary>

Any Switch that runs Atmosphère should work. Docked mode renders at a higher resolution; it has not been tested yet.
</details>

## Troubleshooting

| Problem | What to do |
| :--- | :--- |
| `da2 env: missing ...` | A toolchain part is not where `tools/mac/env.sh` looks: see step 0, or set `DA2_TOOLCHAIN` / `DA2_LLVM`. |
| C++ headers not found (`<atomic>`, `<cstddef>`) when building on the Mac | Some Command Line Tools installs have a stray `/Library/Developer/CommandLineTools/usr/include/c++/v1` holding only `__cxx_version`: remove that folder (`sudo`), or set `DA2_MACOS_SDK` to an SDK of your Command Line Tools. |
| `sdk/thirdparty incomplete` | Run `python3 tools/fetch_thirdparty.py` (step 1). |
| The game closes at start, or says it needs more memory | Start it with full memory (through a game title or the forwarder), not from the album. |
| Black boot splash at the first start | Expected: see step 7. |
| Black or missing graphics in the game | The three shader files must come from the same build as `da2.nro` (step 5 copies them together). |
| A DLC is missing in the game | Check that `sdmc:/switch/da2-nx/da2/0000000000000000/4541090B/` holds both `00000002/` and `Headers/00000002/`; the log lists what the game found (`list type 00000002`). |
| Anything else | Open an issue with the newest file from `sdmc:/switch/da2-nx/logs/`, and your disc's media ID. |

## Contributing

Nothing made from the game may enter this repository. Turn on the checks that enforce it, once per clone:

```sh
git config core.hooksPath tools/hooks
```

Every commit is then scanned for game files, translated code, converted shaders, binaries, keys and personal details
(`tools/check_commit.py`), and every push is also compared with your own copy of the game
(`tools/check_against_game.py`).

## Credits

DAO2-NX is built on **[DAO-NX](https://github.com/Chazq2023/DAO-NX)** (*Dragon Age: Origins*, Xbox 360 → Switch) and
through it on **[Lazarus](https://github.com/VibePorter/Lazarus)** by VibePorter (*Mass Effect 2*, Xbox 360 → Switch):
their SDK, renderer, tools and build chain, retargeted to Dragon Age II. Lazarus in turn stands on mgr-nx-deko, sa2-nx,
banjo-nx, reNut, masseffect-nx, nfsmw-nx and many more; their licenses and the exact parts each contributed are in
**[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)** and **[UPSTREAM_SA2_NOTICES.md](UPSTREAM_SA2_NOTICES.md)**.

- **[SvR2007-NX](https://github.com/seaman-271/SvR2007-NX)** by seaman-271 and **[Mgrr-nx](https://github.com/Spawnn-7/Mgrr-nx)**
  by Spawnn-7: the designs behind the dynamic resolution governor and several shader optimisations.
- **[ReXGlue SDK](https://github.com/rexglue/rexglue-sdk)** by Tom Clay and contributors: the code generator and
  runtime; **[Xenia](https://xenia.jp)**: the Xbox 360 knowledge in the SDK.
- **[plume](https://github.com/renderbag/plume)**, **[deko3d](https://github.com/devkitPro/deko3d)** and
  **[uam](https://github.com/devkitPro/uam)** by fincs, **[XenosRecomp](https://github.com/hedge-dev/XenosRecomp)**,
  **[SPIRV-Cross](https://github.com/KhronosGroup/SPIRV-Cross)**, **[FSR 1](https://github.com/GPUOpen-Effects/FidelityFX-FSR)**
  (AMD) and **FXAA 3.11** (NVIDIA).
- **[libnx](https://github.com/switchbrew/libnx)**, **[devkitPro](https://devkitpro.org)**,
  **[Atmosphère](https://github.com/Atmosphere-NX/Atmosphere)** and
  **[Forwarder-Mod](https://github.com/Skywalker25/Forwarder-Mod)**.

## Legal

DAO2-NX is an unofficial fan project, not affiliated with or endorsed by BioWare, Electronic Arts, Microsoft or
Nintendo. *Dragon Age* is a trademark of EA International (Studio and Publishing) Ltd. No game files, code translated
from the game, converted shaders or built NROs are distributed here: you need your own legally obtained copy of the
game and build everything from it yourself. The port's own code is GPL-3.0 ([LICENSE](LICENSE)); the SDK is
BSD-3-Clause, and the third-party parts keep their licenses ([THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)).
