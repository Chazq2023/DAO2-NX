"""Dragon Age: Origins' Direct3D map for Renut: where DAO's (XDK 2.0.8276) Direct3D functions and state tables are, each
pinned by instructions read in DAO's own code. Counterpart of tools/me2_renut_hooks.py (Mass Effect 2, XDK 8955).

  python3 tools/da2_d3d_map.py                  # checks every entry against the generated listings and the image
  python3 tools/da2_d3d_map.py --states         # also prints the render / sampler state tables
  python3 tools/da2_d3d_map.py --write-header   # then writes app/src/renut_engine/gpu/d3d/da2_hook_map.h (HOOKED)

Needs out/default_image.bin (the patched image tools/mac/codegen.sh dumps: default.xex with TU7 applied).

How DAO's Direct3D was found (2026-12-28, phase 5):
  - It is one statically linked block, 0x82D88000-0x82DB0000 (ME2: 0x82A7E000-0x82AB3000): the only callers of the
    kernel's Vd* imports (VdSwap from sub_82D9E780, VdInitializeRingBuffer from sub_82DA28A8, ...).
  - The device layout is ME2's where checked so far: allocation 24064 bytes, creation thread 10888, title process 10892,
    flags 10940/10941, fence fields 10896/10908, InKickOff 13232, command buffer 13516, present fence 14940, side buffer
    16728 (4800 bytes), behavior flags 23980. ME2's identifying instructions (tools/me2_renut_hooks.py) find 22 of its
    35 functions in DAO unchanged.
  - The state tables {getter, setter, default} are in .data: 101 render states at 0x83224390, 20 sampler states at
    0x83224850 (Renut's InitializeStateTables reads N&B's at 0x82E60360 / 0x82E60840). The defaults are the 360's
    (ZEnable 1, ZFunc 3 LESSEQUAL, CullMode 6 CCW, SrcBlend 1, BlendFactor FFFFFFFF, LineWidth 1.0f). Entries 0-9 share
    a stub getter / setter. Every getter and setter but those is a function in the Direct3D block.

Every pattern is a regular expression matched against whole instructions of the listing (tools/da2_listing_index.py);
"{Name}" stands for the address of an entry already in the map ("bl {KickOff}"), "!pattern" must match no instruction,
and "#max N" limits the function to N instructions. An entry is accepted when its patterns match exactly one function
in the Direct3D block, and it is the address given. Entries marked "candidate" in their name still need a run to
confirm what they are.
"""
import argparse
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import da2_listing_index  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = 0x82000000
D3D_BLOCK = (0x82D88000, 0x82DB0000)
RENDER_STATE_TABLE, RENDER_STATES = 0x83224390, 101
SAMPLER_STATE_TABLE, SAMPLER_STATES = 0x83224850, 20

# (address, name, patterns). Order matters: a pattern may name an entry above it.
MAP = [
    (0x82D8E8E0, 'Direct3D_CreateDevice', [r'li r3,24064', r'stb r11,10940\(r31\)', r'stw r30,23980\(r31\)']),
    (0x82DA4790, 'CreateDevice_InitFields', [r'stw r3,10888\(r31\)', r'li r3,4800', r'stw r3,16728\(r31\)']),
    (0x82DA2530, 'KickOff', [r'lwz r11,13232\(r31\)', r'lwz r3,48\(r31\)']),
    (0x82DA23A8, 'KickOffSegment', [r'lwz r30,14928\(r3\)']),
    (0x82DA1A68, 'NewSegment', [r'lwz r\d+,13516\(r\d+\)', r'lwz r\d+,23980\(r\d+\)', r'lwz r\d+,14940\(r\d+\)']),
    (0x82DA2760, 'BeginRingBig', [r'rlwinm r30,r4,2,0,29', r'bl {KickOff}', r'bl {NewSegment}']),
    (0x82DA13D8, 'RingBufferDeviceAllocate', [r'lwz r11,0\(r5\)', r'stw r11,0\(r29\)']),
    (0x82DA28A8, 'SetRingBufferParameters', [r'lwz r11,14904\(r31\)', r'bl 0x831f4[0-9a-f]{3}']),
    (0x82D9E780, 'D3DDevice_Swap', [r'stw r\d+,16560\(r\d+\)', r'stw r\d+,10928\(r\d+\)']),
    (0x82DA16F0, 'BlockOnFence', [r'lwz r11,10896\(r3\)', r'lwz r10,10908\(r3\)', r'lwz r11,13232\(r3\)']),
    (0x82D8E218, 'CBlocker_Check', [r'lwz r11,10896\(r29\)', r'cmplwi cr6,r11,5000']),
    (0x82D9E350, 'SynchronizeToPresentationInterval', [r'ori r11,r11,16', r'stb r11,10941\(r31\)',
                                                        r'lwz r11,13596\(r31\)']),
    (0x82DA2168, 'RingCallback', [r',21504$']),
    (0x82D9CC98, 'D3DDevice_BeginVertices', [r'mullw r9,r5,r6', r'stb r10,12536\(r3\)']),
    (0x82D9D178, 'D3DDevice_BeginIndexedVertices', [r'mullw r11,r6,r9', r'stb r10,12536\(r31\)',
                                                     r'stw r11,13444\(r31\)']),
    (0x82D8AAE8, 'WindowScissor', [r'mr r25,r4', r'mr r22,r7', r'lwz r11,12448\(r31\)']),
    (0x82DA0718, 'D3DDevice_BeginTiling', [r'stw r5,12756\(r3\)', r'stw r6,13188\(r31\)']),
    (0x82D961A0, 'XGRegisterVertexShader', [r'li r5,872', r'stw r30,32\(r31\)', r'lwz r11,872\(r31\)']),
    (0x82D94558, 'XGRegisterPixelShader', [r'li r10,7', r'stw r4,24\(r3\)']),
    (0x82D949C8, 'VertexDeclaration_Init', [r'cmplwi cr6,r11,255', r'mulli r11,r30,12']),
    (0x82D8E768, 'HardwarePM4Snippets', [r'stw r3,23988\(r31\)', r'stw r3,23996\(r31\)']),
    (0x82DA6978, 'DeferredWorkQueue', [r'stw r3,11808\(r30\)']),
    (0x82DA5108, 'XenonGpu_Initialize', [r'std r9,11832\(r3\)', r'stw r8,10428\(r31\)']),
    # The second pass (2026-12-28): call anchors and DAO's own registers.
    (0x82DA1608, 'AllocateInlineData', [r'lwz r\d+,13516\(r\d+\)', r'bl {RingBufferDeviceAllocate}',
                                        r'!lwz r\d+,14940\(r\d+\)']),
    # D3DDevice_IsFencePending(fence): the device from the VdGlobalDevice import slot, 0x82000938 (0x8200093C when
    # KeGetCurrentProcessType is 2); ME2's slot was 0x82000800.
    (0x82DA2668, 'IsFencePending', [r'lwz r11,2364\(r11\)', r'lwz r11,2360\(r11\)', r'lwz r11,10908\(r31\)',
                                    r'bl {KickOff}']),
    (0x82D9D730, 'D3DDevice_DrawVertices', [r'addi r6,r3,1920', r'bl {KickOff}', r'!lwz r\d+,12444\(r\d+\)']),
    (0x82D9DB20, 'D3DDevice_DrawIndexedVertices', [r'addi r6,r3,1920', r'lwz r\d+,12444\(r31\)', r'bl {KickOff}']),
    (0x82D9A800, 'D3DDevice_ClearF', [r'lwz r\d+,12448\(r3\)', r'lwz r\d+,12464\(r3\)', r'bl 0x82d9a150']),
    (0x82D9F580, 'D3DDevice_Resolve', [r',8984$']),
    (0x82D8F860, 'D3DResource_Destroy', [r'clrlwi r10,r11,28', r'bl {BlockOnFence}']),
    (0x82DA4090, 'InitializeApiState', [r'lis r\d+,-31966', r'stw r\d+,12716\(r\d+\)']),
    (0x82D95ED0, 'ShaderGprBuffers', [r'stw r\d+,13780\(r\d+\)', r'#max 100']),
    # 0x82DA4548 also stores the auto surfaces (14824/14832): it releases them (3 x 0x82D8FDC8) after BlockUntilIdle.
    (0x82DA42F8, 'InitializePresentationParameters', [r'stw r\d+,14824\(r\d+\)', r'stw r\d+,14832\(r\d+\)',
                                                      r'bl 0x831f46dc']),  # VdQueryVideoMode
    (0x82D8D648, 'DefaultViewport', [r'bl {WindowScissor}', r'bl {KickOff}', r'#max 80']),
    # D3D__InitializeHardwareDevice: Direct3D_CreateDevice's second half; calls, in ME2's order, SetRingBufferParameters,
    # HardwarePM4Snippets, DeferredWorkQueue, ShaderGprBuffers, XenonGpu_Initialize, InitializePresentationParameters,
    # InitializeApiState, KickOff and DefaultViewport.
    (0x82DA4800, 'InitializeHardwareDevice', [r'bl {SetRingBufferParameters}', r'bl {HardwarePM4Snippets}',
                                              r'bl {ShaderGprBuffers}', r'bl {InitializeApiState}',
                                              r'bl {DefaultViewport}']),
    # The public D3DDevice_EndTiling: resolves, then queues the tiles' replay (0x82DA6798 calls RingCallback). ME2's
    # hooked end of tiling was the inner part; Renut's hook only wraps it (flush before, tiles reset after).
    (0x82DA0A88, 'D3DDevice_EndTiling', [r'bl {D3DDevice_Resolve}', r',12756\(', r'bl {KickOff}']),
    (0x82DA27D8, 'BlockUntilIdle candidate', [r'li r10,1480', r'bl {BlockOnFence}', r'lwz r11,11012\(r31\)']),
    # Reads pDecl+28 (the declaration's highest stream) from r4: ME2's (pShader, pDecl, pStrides, pPixelShader) form,
    # not N&B's. Its only caller is 0x82D97F80 in Direct3D itself; whether DAO's renderer needs Renut's hook (UE3 bound
    # each shader to its declaration once) is for a run to tell.
    (0x82D97568, 'D3DVertexShader_Bind candidate', [r'lwz r\d+,28\(r4\)']),
    # Direct3D_CreateDevice's device block: (size, alignment) -> the aligned device, the raw block at device - 4
    # (sub_82D8E6C0, attributes 0x24800000), zeroed.
    (0x82D8E718, 'DeviceAlloc', [r'bl 0x82d8e6c0', r'bl 0x82a94630', r'#max 20']),
    # IDirect3DQuery9::GetData(query, pData, size, flags) (2026-12-28, phase 6): type +4 (9 occlusion, 10 screen
    # extent), fence +24; an occlusion query sums the GPU's ZPASS counts once its fence has passed and answers S_FALSE
    # while they still hold D3D's 0xFFFFFEED (-275). ME2's was sub_82A906E0.
    (0x82D90D28, 'D3DQuery_GetData', [r'cmpwi cr6,r11,9', r'cmpwi cr6,r11,10', r'cmpwi cr6,r10,-275',
                                      r'lbz r\d+,10941\(r3\)', r'bl {KickOff}']),
]

# The functions DAO's Renut hooks replace or call, in me2_hook_map.h's order: (map entry, guard name). The guard is an
# FNV-1a hash of the function's first bytes (at most 64) in the loaded image, checked once by the CreateDevice hook.
HOOKED = [
    ('Direct3D_CreateDevice', 'Direct3D_CreateDevice'), ('KickOff', 'KickOff'), ('KickOffSegment', 'KickOffSegment'),
    ('NewSegment', 'NewSegment'), ('BeginRingBig', 'BeginRingBig'),
    ('RingBufferDeviceAllocate', 'RingBufferDeviceAllocate'), ('AllocateInlineData', 'AllocateInlineData'),
    ('SetRingBufferParameters', 'SetRingBufferParameters'), ('D3DDevice_Swap', 'D3DDevice_Swap'),
    ('BlockOnFence', 'BlockOnFence'), ('CBlocker_Check', 'CBlocker_Check'), ('IsFencePending', 'IsFencePending'),
    ('SynchronizeToPresentationInterval', 'SynchronizeToPresentationInterval'), ('RingCallback', 'RingCallback'),
    ('D3DDevice_DrawVertices', 'D3DDevice_DrawVertices'),
    ('D3DDevice_DrawIndexedVertices', 'D3DDevice_DrawIndexedVertices'),
    ('D3DDevice_BeginVertices', 'D3DDevice_BeginVertices'),
    ('D3DDevice_BeginIndexedVertices', 'D3DDevice_BeginIndexedVertices'), ('WindowScissor', 'WindowScissor'),
    ('D3DDevice_ClearF', 'D3DDevice_ClearF'), ('D3DDevice_Resolve', 'D3DDevice_Resolve'),
    ('D3DDevice_BeginTiling', 'D3DDevice_BeginTiling'), ('D3DDevice_EndTiling', 'D3DDevice_EndTiling'),
    ('XGRegisterVertexShader', 'XGRegisterVertexShader'), ('XGRegisterPixelShader', 'XGRegisterPixelShader'),
    ('VertexDeclaration_Init', 'VertexDeclaration_Init'), ('D3DVertexShader_Bind candidate', 'D3DVertexShader_Bind'),
    ('D3DResource_Destroy', 'D3DResource_Destroy'), ('D3DQuery_GetData', 'D3DQuery_GetData'),
    # Called by the CreateDevice hook (the hardware path's steps that only build device state).
    ('DeviceAlloc', 'DeviceAlloc'), ('CreateDevice_InitFields', 'CreateDevice_InitFields'),
    ('HardwarePM4Snippets', 'HardwarePM4Snippets'), ('DeferredWorkQueue', 'DeferredWorkQueue'),
    ('ShaderGprBuffers', 'ShaderGprBuffers'), ('XenonGpu_Initialize', 'XenonGpu_Initialize'),
    ('InitializePresentationParameters', 'InitializePresentationParameters'),
    ('InitializeApiState', 'InitializeApiState'), ('DefaultViewport', 'DefaultViewport'),
]
# Outside the Direct3D block, called by the CreateDevice hook too: the game's physical free (raw block, attributes),
# which Direct3D_CreateDevice calls when the device's fields fail.
EXTRA_GUARDS = [(0x826D0100, 'GameXMemFree')]
HEADER = os.path.join(ROOT, 'app', 'src', 'renut_engine', 'gpu', 'd3d', 'da2_hook_map.h')


def resolve(patterns, names):
    """[(regex, must_match)] and the instruction limit."""
    out, limit = [], None
    for p in patterns:
        if p.startswith('#max '):
            limit = int(p[5:])
            continue
        want = not p.startswith('!')
        p = p.lstrip('!')
        for name, addr in names.items():
            p = p.replace('{' + name + '}', f'0x{addr:08x}')
        if re.search(r'\{[A-Za-z_]', p):
            raise KeyError(f'pattern {p!r} names an entry not yet in the map')
        out.append((re.compile('^' + p + '$' if not p.startswith(',') else p), want))
    return out, limit


def matches(ins, rx, limit):
    if limit is not None and len(ins) > limit:
        return False
    return all(any(r.search(t) for t in ins) == want for r, want in rx)


def check(funcs):
    lo, hi = D3D_BLOCK
    block = {a: [t for _, t in ins] for a, ins in funcs.items() if lo <= a < hi}
    names, bad = {}, 0
    for addr, name, patterns in MAP:
        rx, limit = resolve(patterns, names)
        hits = [a for a, ins in block.items() if matches(ins, rx, limit)]
        ok = hits == [addr]
        bad += not ok
        print(f'{"ok " if ok else "BAD"} {addr:08X} {name:36} {len(patterns)} patterns'
              + ('' if ok else f' -> {[hex(h) for h in hits]}'))
        names[name] = addr
    return bad


def state_tables(funcs, show):
    image = open(os.path.join(ROOT, 'out', 'default_image.bin'), 'rb').read()
    word = lambda a: struct.unpack_from('>I', image, a - BASE)[0]
    lo, hi = D3D_BLOCK
    bad = 0
    for table, count, kind in ((RENDER_STATE_TABLE, RENDER_STATES, 'render'),
                               (SAMPLER_STATE_TABLE, SAMPLER_STATES, 'sampler')):
        rows = [(word(table + 12 * i), word(table + 12 * i + 4), word(table + 12 * i + 8)) for i in range(count)]
        first = 10 if kind == 'render' else 0
        for i, (getter, setter, default) in enumerate(rows):
            if i < first:
                continue
            for fn in (getter, setter):
                if not (lo <= fn < hi and fn in funcs):
                    bad += 1
                    print(f'BAD {kind} state {i}: {fn:08X} is not a function of the Direct3D block')
            if show:
                print(f'  {kind}[{i:3}] get {getter:08X} set {setter:08X} default {default:08X}')
        print(f'{"ok " if not bad else "BAD"} {table:08X} {kind} state table, {count} entries')
    return bad


def fnv32(data):
    value = 2166136261
    for byte in data:
        value = ((value ^ byte) * 16777619) & 0xFFFFFFFF
    return value


def write_header(funcs):
    """da2_hook_map.h: the guard of every function in HOOKED and EXTRA_GUARDS."""
    image = open(os.path.join(ROOT, 'out', 'default_image.bin'), 'rb').read()
    where = {name: addr for addr, name, _ in MAP}
    rows = [(where[entry], guard) for entry, guard in HOOKED] + EXTRA_GUARDS
    lines = ['// Generated by tools/da2_d3d_map.py --write-header from Dragon Age: Origins\' loaded image (default.xex with',
             '// Title Update 7, v0.0.7.1, XDK 2.0.8276): an FNV-1a hash of the first bytes (at most 64) of each function',
             '// the Renut hooks replace or call, checked once by the Direct3D_CreateDevice hook (hooks/device.cpp).',
             '#pragma once', '#include <cstdint>', 'namespace renut::gpu::dao {',
             'struct GuestCodeGuard { uint32_t address, bytes, fnv32; const char* name; };',
             'inline constexpr GuestCodeGuard kGuestCodeGuards[] = {']
    for addr, guard in rows:
        ins = funcs.get(addr)
        if not ins:
            sys.exit(f'{guard} {addr:08X}: not a function in the listings')
        size = min(64, (max(pc for pc, _ in ins) - addr + 4))
        lines.append(f'  {{0x{addr:08X}u, {size}u, 0x{fnv32(image[addr - BASE:addr - BASE + size]):08X}u, "{guard}"}},')
    lines += ['};', '}  // namespace renut::gpu::dao', '']
    with open(HEADER, 'w', newline='\n') as f:
        f.write('\n'.join(lines))
    print(f'wrote {os.path.relpath(HEADER, ROOT)}: {len(rows)} guards')


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--states', action='store_true', help='print the state tables')
    ap.add_argument('--write-header', action='store_true', help='write app/src/renut_engine/gpu/d3d/da2_hook_map.h')
    args = ap.parse_args()
    funcs = da2_listing_index.load()
    bad = check(funcs) + state_tables(funcs, args.states)
    print(f'{len(MAP)} functions, {2 * (RENDER_STATES - 10 + SAMPLER_STATES)} state accessors; '
          f'{"all checks pass" if not bad else f"{bad} problems"}')
    if args.write_header and not bad:
        write_header(funcs)
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
