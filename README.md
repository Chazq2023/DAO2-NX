# DAO2-NX

*Dragon Age II* (Xbox 360), statically recompiled for the Nintendo Switch.

> [!IMPORTANT]
> **The game is not supplied, and there is no download of it here.** This repository holds only the port's own code.
> **Everything that comes from the game (its data, the code translated from its program, its converted shaders and the
> finished `da2.nro`) is made on your own computer from your own legally obtained copy**, and none of it may ever be
> added to this repository or attached to a release.

## Status

**Not playable yet.** The program is translated and the renderer's hooks are written; the first build for the console is
in progress. The plan and what is known about the game are in [docs/plan.md](docs/plan.md).

The targets are those of the parent port, DAO-NX (*Dragon Age: Origins*): a locked 30 fps, handheld at 540p upscaled to
720p and docked at 720p upscaled to 1080p (FSR 1).

## How it works

- The game's PowerPC program (`default.xex` with its title update) becomes C++ through the
  [ReXGlue](https://github.com/rexglue/rexglue-sdk) code generator and is compiled for the Switch's CPU. The Xbox 360's
  kernel, file system, audio and input come from the SDK's runtime.
- The renderer (Renut) takes over the game's own Direct3D calls and draws them with deko3d. The game's shaders are
  converted on your computer, before the game runs.

## Supported edition

Only the disc with media ID `14F3A730` (title `4541090B`) and its title update (version 0.0.3.2).

## Credits and licence

GPL-3.0 ([LICENSE](LICENSE)). The port descends from DAO-NX, Lazarus and the ports before them; their notices are in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and [UPSTREAM_SA2_NOTICES.md](UPSTREAM_SA2_NOTICES.md).

*Dragon Age* is a trademark of its owner. This project is not affiliated with or endorsed by Electronic Arts, BioWare,
Microsoft or Nintendo.
