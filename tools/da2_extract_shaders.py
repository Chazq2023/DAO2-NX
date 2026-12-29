"""Extracts Dragon Age II's shaders from the game's archives into the dump layout the shader build reads
(tools/mac/build_shaders.sh): one file per shader, named as the runtime names a dump, {vs|ps}_{XXH3-64 of the container,
16 hex digits}.bin, plus index.tsv.

Where they are (2026-12-29, title update 0.0.3.2): 737 different shaders in three ERF V3.0 archives, found by their
entries' type hash (0x2F8F43D6) in a scan of every archive of the game:
  packages/core/data/shaders.erf              442 entries, 409 different: the engine's own
  packages/core/data/materialdefinitions.erf  396: the materials' (beside their definitions). The first run on a console
                                              drew nothing because these were missing: DAO keeps all of its in shaders.erf
  packages/core/patch/patch.erf               1: the title update's replacement of one
An ERF V3.0 archive (DAO's were V2.1 of zlib files): "ERF V3.0" in UTF-16LE, the string table's size at 0x10 (0: no
names), the file count at 0x14, flags at 0x18 (compression in the top 3 bits, 3 = LZX: tools/xbox_lzx.py), entries of 28
bytes from 0x30: name offset (-1), name hash (u64), type hash, offset, stored size, real size, little-endian. Each entry
unpacks to the standard Xbox 360 shader container, the very blob CreateVertexShader / CreatePixelShader receive:
big-endian, 0x102A1100 (pixel) or 0x102A1101 (vertex), the virtual (header) size at +4 and the microcode size at +8. So
the game's shaders can be converted on the computer from the disc, with no capture run. (Two more, the boot splash's,
are HLSL source in the XEX that D3DX compiles at run time, as in DAO.) An entry's name is its hash.

  python3 tools/da2_extract_shaders.py [--game assets/game_root] [--out out/shaders/dump]

Needs the xxhash package (pip install xxhash; the toolchain venv of tools/mac/env.sh has it).
Never commit the output: it is the game's code.
"""
import argparse
import mmap
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xbox_lzx import decompress  # noqa: E402

try:
    import xxhash
except ImportError:
    sys.exit('needs the xxhash package: pip install xxhash (or source tools/mac/env.sh for the toolchain venv)')

ERF_MAGIC = 'ERF V3.0'.encode('utf-16-le')
COMPRESSION_NONE, COMPRESSION_LZX = 0, 3
SHADER_TYPE = 0x2F8F43D6  # the type hash of every shader entry


def is_erf_v30(path):
    with open(path, 'rb') as f:
        return f.read(len(ERF_MAGIC)) == ERF_MAGIC


def read_erf_v30(path, only_type=None):
    """[(name hash as text, data)] of an ERF V3.0 archive, each entry (of only_type, if given) unpacked."""
    with open(path, 'rb') as f:
        data = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    if data[:len(ERF_MAGIC)] != ERF_MAGIC:
        raise ValueError(f'{path}: not an ERF V3.0 archive ({data[:16]!r})')
    strings, count, flags = struct.unpack_from('<III', data, 0x10)
    compression = flags >> 29
    table = [struct.unpack_from('<iQIIII', data, 0x30 + strings + i * 28) for i in range(count)]
    if only_type is not None:
        table = [e for e in table if e[2] == only_type]
        if not table:
            return []
    if compression not in (COMPRESSION_NONE, COMPRESSION_LZX):
        raise ValueError(f'{path}: compression {compression} is not handled')
    out = []
    for _name, name_hash, _type, offset, stored, size in table:
        blob = data[offset:offset + stored]
        if compression == COMPRESSION_LZX:
            blob = decompress(blob, size)
        if len(blob) != size:
            raise ValueError(f'{path}: {name_hash:016X} unpacks to {len(blob)} bytes, the table says {size}')
        out.append((f'{name_hash:016X}', blob))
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

    if not os.path.isdir(os.path.join(args.game, 'packages')):
        sys.exit(f'{args.game}: no packages/ folder there: pass --game with the extracted disc')
    archives = []
    for folder, folders, files in os.walk(args.game):
        folders[:] = sorted(d for d in folders if d != '$SystemUpdate')
        for name in sorted(files):
            path = os.path.join(folder, name)
            if not name.startswith('._') and os.path.getsize(path) > 0x30 and is_erf_v30(path):
                archives.append(path)
    os.makedirs(args.out, exist_ok=True)
    rows, kinds, problems, seen = [], {'vs': 0, 'ps': 0}, 0, set()
    for path in archives:
        blobs = read_erf_v30(path, SHADER_TYPE)
        if not blobs:
            continue
        source, new = os.path.relpath(path, args.game), 0
        for name, blob in blobs:
            signature = be32(blob, 0)
            if signature & 0xFFFFFF00 != 0x102A1100:
                print(f'skipped {source} {name}: not a shader container ({signature:08X})', file=sys.stderr)
                continue
            kind = 'vs' if signature & 1 else 'ps'
            container = blob[:be32(blob, 4) + be32(blob, 8)]  # what the runtime hashes and dumps
            digest = xxhash.xxh3_64_hexdigest(container)
            problem = layout_problem(container)
            rows.append((digest, kind, name, be32(blob, 8), problem or 'ok', source))
            if digest in seen:
                continue
            seen.add(digest)
            new += 1
            with open(os.path.join(args.out, f'{kind}_{digest}.bin'), 'wb') as f:
                f.write(container)
            problems += problem is not None
            kinds[kind] += 1
        print(f'{source}: {len(blobs)} shaders, {new} new')
    with open(os.path.join(args.out, 'index.tsv'), 'w') as f:
        f.write('xxh3\tkind\tname\tmicrocode_bytes\tlayout\tarchive\n')
        for row in sorted(rows, key=lambda r: r[2]):
            f.write('\t'.join(str(x) for x in row) + '\n')
    print(f'{len(seen)} different shaders of {len(archives)} archives ({kinds["vs"]} vertex, {kinds["ps"]} pixel) to {args.out}; '
          f'{problems} fail a layout check (see index.tsv)')


if __name__ == '__main__':
    main()
