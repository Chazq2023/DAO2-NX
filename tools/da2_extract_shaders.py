"""Extracts Dragon Age: Origins' shaders from packages/core/data/shaders.erf into the dump layout the shader library
tools read (tools/build_shader_library.sh): one file per shader, named as the runtime names a dump,
{vs|ps}_{XXH3-64 of the container, 16 hex digits}.bin, plus index.tsv.

What is in shaders.erf (2026-12-28 survey, TU7 disc): an ERF V2.1 archive (ASCII magic "ERF V2.1", the file count at
0x10, entries of 44 bytes from 0x20: name[32], offset, stored size, real size, all little-endian) of 499 zlib-compressed
.fxo files, 367 "*.psh.fxo" and 132 "*.vsh.fxo". Each one unpacks to the standard Xbox 360 shader container, the very
blob D3DDevice_CreateVertexShader / CreatePixelShader receive: big-endian, 0x102A1100 (pixel) or 0x102A1101 (vertex),
the virtual (header) size at +4 and the microcode size at +8, the microcode after the virtual part. So the game's
shaders can be converted on the computer from the disc, with no capture run. (The other 2: the boot splash's vertex
and pixel shaders, HLSL source in the XEX at 0x821AE2A8 / 0x821AE430 that D3DX compiles at run time.)

  python3 tools/da2_extract_shaders.py [--game assets/game_root] [--out out/shaders/dump]

Needs the xxhash package (pip install xxhash; the toolchain venv of tools/mac/env.sh has it).
Never commit the output: it is the game's code.
"""
import argparse
import os
import struct
import sys
import zlib

try:
    import xxhash
except ImportError:
    sys.exit('needs the xxhash package: pip install xxhash (or source tools/mac/env.sh for the toolchain venv)')

ERF_MAGIC = b'ERF V2.1'


def read_erf_v21(path):
    """[(name, data)] of an ERF V2.1 archive, each entry unpacked (zlib) when its stored size differs."""
    data = open(path, 'rb').read()
    if not data.startswith(ERF_MAGIC):
        raise ValueError(f'{path}: not an ERF V2.1 archive ({data[:8]!r})')
    count = struct.unpack_from('<I', data, 0x10)[0]
    out = []
    for i in range(count):
        entry = 0x20 + i * 0x2C
        name = data[entry:entry + 32].split(b'\0')[0].decode('latin1')
        offset, stored, size = struct.unpack_from('<III', data, entry + 32)
        blob = data[offset:offset + stored]
        if stored != size:
            blob = zlib.decompress(blob)
        if len(blob) != size:
            raise ValueError(f'{path}: {name} unpacks to {len(blob)} bytes, the table says {size}')
        out.append((name, blob))
    return out


def be32(blob, offset):
    return struct.unpack_from('>I', blob, offset)[0]


def layout_problem(blob):
    """The runtime's checks on a 0x102A11xx container (tools/deko/container_check.h); None if it passes."""
    if len(blob) < 28:
        return 'container too short'
    signature = be32(blob, 0)
    if signature & 0xFFFFFF00 != 0x102A1100:
        return 'not a 2008 (0x102A11xx) container'
    vertex = signature & 1
    virtual_size, header = be32(blob, 4), be32(blob, 24)
    if header + 8 > len(blob):
        return 'shader header outside the container'
    start, size = virtual_size + be32(blob, header), be32(blob, header + 4)
    if size == 0 or size % 4 or start + size > len(blob):
        return 'microcode outside the container'
    if header >= virtual_size or header + (40 if vertex else 32) > virtual_size:
        return 'shader header outside the virtual part'
    return None


def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--game', default=os.path.join(root, 'assets', 'game_root'),
                    help='the extracted disc (the folder with default.xex and packages/)')
    ap.add_argument('--out', default=os.path.join(root, 'out', 'shaders', 'dump'))
    args = ap.parse_args()

    archive = os.path.join(args.game, 'packages', 'core', 'data', 'shaders.erf')
    if not os.path.exists(archive):
        sys.exit(f'{archive} not found: pass --game with the extracted disc')
    os.makedirs(args.out, exist_ok=True)
    rows, kinds, problems = [], {'vs': 0, 'ps': 0}, 0
    for name, blob in read_erf_v21(archive):
        signature = be32(blob, 0)
        if signature & 0xFFFFFF00 != 0x102A1100:
            print(f'skipped {name}: not a shader container ({signature:08X})', file=sys.stderr)
            continue
        kind = 'vs' if signature & 1 else 'ps'
        container = blob[:be32(blob, 4) + be32(blob, 8)]  # what the runtime hashes and dumps
        digest = xxhash.xxh3_64_hexdigest(container)
        with open(os.path.join(args.out, f'{kind}_{digest}.bin'), 'wb') as f:
            f.write(container)
        problem = layout_problem(container)
        problems += problem is not None
        kinds[kind] += 1
        rows.append((digest, kind, name, be32(blob, 8), problem or 'ok'))
    with open(os.path.join(args.out, 'index.tsv'), 'w') as f:
        f.write('xxh3\tkind\tname\tmicrocode_bytes\tlayout\n')
        for row in sorted(rows, key=lambda r: r[2]):
            f.write('\t'.join(str(x) for x in row) + '\n')
    print(f'{len(rows)} shaders ({kinds["vs"]} vertex, {kinds["ps"]} pixel) to {args.out}; '
          f'{problems} fail a layout check (see index.tsv)')


if __name__ == '__main__':
    main()
