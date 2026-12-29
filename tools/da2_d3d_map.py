"""Dragon Age II's Direct3D map for Renut: where DA2's (XDK 2.0.11775, title update 0.0.3.2) Direct3D functions and state
tables are, each pinned by instructions read in DA2's own code. From DAO-NX's map (Dragon Age: Origins, XDK 8276).

  python3 tools/da2_d3d_map.py                  # checks every entry against the generated listings and the image
  python3 tools/da2_d3d_map.py --states         # also prints the render / sampler state tables
  python3 tools/da2_d3d_map.py --write-header   # then writes app/src/renut_engine/gpu/d3d/da2_hook_map.h (HOOKED)

Needs out/default_image.bin (the patched image tools/mac/codegen.sh dumps) and app/generated/.

How DA2's Direct3D was found (2026-12-29): DAO's functions were matched against DA2's by their instruction sequence
(521 of DAO's 821 Direct3D functions have one clear counterpart), and every device offset in the matched pairs was
counted. The device has DAO's fields in DAO's order, with a few new ones in between, so each offset moves by the step of
its range (the votes agree but for single ones):
  DAO's offset   up to 11344  11808..13192  13232..  13256..  13368  13376..  13436..  13516..  16560..  23348..
  DA2 adds                 0          +168      +176      +180   +200      +204      +208      +212      +216      +220
  The device is 24320 bytes (DAO's 24064). VdGlobalDevice's import slot is 0x8200088C, 0x82000888 for process type 2.
What differs from DAO's Direct3D for the hooks:
  - No BeginTiling / EndTiling: DA2 does not link predicated tiling.
  - The public D3DDevice_Resolve is a wrapper (19 instructions) with DAO's eleven arguments; the body behind it takes two
    more (it passes 0, 0 for them), which moves the texture, the point, the level, the slice and the colour.
  - InitializeHardwareDevice allocates the fence words itself and has one more step, CounterMarkers (two blocks at
    +24232 / +24240, 64 markers), between HardwarePM4Snippets and DeferredWorkQueue.
  - The draws, Swap and Resolve flush those markers when the flag byte +10944 asks for it.

Every pattern is a regular expression matched against whole instructions of the listing (tools/da2_listing_index.py);
"{Name}" stands for the address of an entry already in the map ("bl {KickOff}"), "!pattern" must match no instruction,
and "#max N" limits the function to N instructions. An entry is accepted when its patterns match exactly one function
in the Direct3D block, and it is the address given.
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
D3D_BLOCK = (0x82616000, 0x8263C000)
RENDER_STATE_TABLE, RENDER_STATES = 0x82D14180, 101
SAMPLER_STATE_TABLE, SAMPLER_STATES = 0x82D14640, 20

# (address, name, patterns). Order matters: a pattern may name an entry above it.
MAP = [
    (0x82617D20, 'Direct3D_CreateDevice', [r'li r3,24320', r'stb r11,10940\(r31\)', r'stw r30,24200\(r31\)']),
    (0x82630548, 'CreateDevice_InitFields', [r'stw r3,10888\(r31\)', r'li r3,4800', r'stw r3,16944\(r31\)']),
    (0x8262ED20, 'KickOff', [r'lwz r11,13408\(r31\)', r'lwz r3,48\(r31\)']),
    (0x8262EB98, 'KickOffSegment', [r'lwz r30,15140\(r3\)']),
    (0x8262DF78, 'NewSegment', [r'lwz r\d+,13728\(r\d+\)', r'lwz r\d+,24200\(r\d+\)', r'lwz r\d+,15152\(r\d+\)']),
    (0x8262EF58, 'BeginRingBig', [r'rlwinm r30,r4,2,0,29', r'bl {KickOff}', r'bl {NewSegment}']),
    (0x8262D858, 'RingBufferDeviceAllocate', [r'lwz r11,0\(r5\)', r'stw r11,0\(r29\)']),
    (0x8262F048, 'SetRingBufferParameters', [r'lwz r11,15116\(r31\)', r'bl 0x82cf93f4']),  # VdInitializeRingBuffer
    (0x82629E58, 'D3DDevice_Swap', [r'stw r\d+,16776\(r\d+\)', r'stw r\d+,10928\(r\d+\)']),
    (0x8262DB70, 'BlockOnFence', [r'lwz r11,10896\(r3\)', r'lwz r10,10908\(r3\)', r'lwz r11,13408\(r3\)']),
    (0x82617488, 'CBlocker_Check', [r'lwz r11,10896\(r29\)', r'cmplwi cr6,r11,5000']),
    (0x82629A28, 'SynchronizeToPresentationInterval', [r'ori r11,r11,16', r'stb r11,10941\(r31\)',
                                                        r'lwz r11,13808\(r31\)']),
    (0x8262E928, 'RingCallback', [r',21504$']),
    (0x8262A4E0, 'D3DDevice_BeginVertices', [r'mullw r9,r5,r6', r'stb r10,12704\(r3\)']),
    (0x8262A9E8, 'D3DDevice_BeginIndexedVertices', [r'mullw r11,r6,r9', r'stb r10,12704\(r31\)',
                                                     r'stw r11,13652\(r31\)']),
    (0x82617DF8, 'WindowScissor', [r'mr r25,r4', r'mr r22,r7', r'lwz r11,12616\(r31\)']),
    (0x82620F98, 'XGRegisterVertexShader', [r'li r5,872', r'stw r30,32\(r31\)', r'lwz r11,872\(r31\)']),
    (0x8261F380, 'XGRegisterPixelShader', [r'li r10,7', r'stw r4,24\(r3\)']),
    (0x8261F7F0, 'VertexDeclaration_Init', [r'cmplwi cr6,r11,255', r'mulli r11,r30,12']),
    (0x82617BA8, 'HardwarePM4Snippets', [r'stw r3,24208\(r31\)', r'stw r3,24216\(r31\)']),
    (0x826175B0, 'CounterMarkers', [r'stw r3,24232\(r31\)', r'stw r3,24240\(r31\)']),
    (0x82632E68, 'DeferredWorkQueue', [r'stw r3,11976\(r30\)']),
    (0x82631918, 'XenonGpu_Initialize', [r'std r9,12000\(r3\)', r'stw r8,10428\(r31\)']),
    (0x8262DA88, 'AllocateInlineData', [r'lwz r\d+,13728\(r\d+\)', r'bl {RingBufferDeviceAllocate}',
                                        r'!lwz r\d+,15152\(r\d+\)']),
    # D3DDevice_IsFencePending(fence): the device from the VdGlobalDevice import slot, 0x8200088C (0x82000888 when
    # KeGetCurrentProcessType is 2).
    (0x8262EE60, 'IsFencePending', [r'lwz r11,2184\(r11\)', r'lwz r11,2188\(r11\)', r'lwz r11,10908\(r31\)',
                                    r'bl {KickOff}', r'#max 40']),
    (0x8262AFC8, 'D3DDevice_DrawVertices', [r'addi r6,r3,1920', r'bl {KickOff}', r'!lwz r\d+,12612\(r\d+\)']),
    (0x8262B3E0, 'D3DDevice_DrawIndexedVertices', [r'addi r6,r3,1920', r'lwz r\d+,12612\(r31\)', r'bl {KickOff}']),
    (0x82629458, 'D3DDevice_ClearF', [r'lwz r\d+,12616\(r3\)', r'lwz r\d+,12632\(r3\)', r'bl 0x82628dd8']),
    (0x8262C288, 'Resolve_Body', [r',8984$']),
    # void D3DDevice_Resolve(device, flags, rect, texture, point, level, slice, colour, Z, stencil, parameters).
    (0x8262D3D8, 'D3DDevice_Resolve', [r'bl {Resolve_Body}', r'li r7,0', r'li r6,0', r'#max 20']),
    (0x82627C98, 'D3DResource_Destroy', [r'clrlwi r10,r11,28', r'bl {BlockOnFence}']),
    (0x8262FE48, 'InitializeApiState', [r'lis r\d+,-32047', r'stw r\d+,12884\(r\d+\)']),
    (0x82620CC8, 'ShaderGprBuffers', [r'stw r\d+,13992\(r\d+\)', r'#max 100']),
    (0x826300B0, 'InitializePresentationParameters', [r'stw r\d+,15036\(r\d+\)', r'stw r\d+,15044\(r\d+\)',
                                                      r'bl 0x82cf9484']),  # VdQueryVideoMode
    (0x8261A9C0, 'DefaultViewport', [r'bl {WindowScissor}', r'bl {KickOff}', r'#max 80']),
    # D3D__InitializeHardwareDevice: Direct3D_CreateDevice's second half; the CreateDevice hook does its steps.
    (0x826305B8, 'InitializeHardwareDevice', [r'bl {SetRingBufferParameters}', r'bl {HardwarePM4Snippets}',
                                              r'bl {CounterMarkers}', r'bl {DeferredWorkQueue}',
                                              r'bl {ShaderGprBuffers}', r'bl {XenonGpu_Initialize}',
                                              r'bl {InitializePresentationParameters}', r'bl {InitializeApiState}',
                                              r'bl {DefaultViewport}']),
    (0x8262EFD0, 'BlockUntilIdle', [r'li r10,1480', r'bl {BlockOnFence}', r'lwz r11,11012\(r31\)']),
    # (pShader, pDecl, pStrides, pPixelShader), pDecl+28 the declaration's highest stream; its one caller is the shader
    # flush sub_82622D28.
    (0x82622348, 'D3DVertexShader_Bind', [r'lwz r9,28\(r4\)', r'addi r31,r4,20', r'stwu r1,-944\(r1\)']),
    # Direct3D_CreateDevice's device block: (size, alignment) -> the aligned device, the raw block at device - 4
    # (sub_82617B00, attributes 0x24800000), zeroed.
    (0x82617B58, 'DeviceAlloc', [r'bl 0x82617b00', r'bl 0x82ad8ac0', r'#max 20']),
    # IDirect3DQuery9: type +4 (9 occlusion, 10 screen extent); GetData sums the GPU's ZPASS counts once the fence (+24)
    # has passed and answers S_FALSE while they still hold D3D's 0xFFFFFEED (-275).
    (0x82625268, 'D3DQuery_GetData', [r'cmpwi cr6,r11,9', r'cmpwi cr6,r11,10', r'cmpwi cr6,r10,-275',
                                      r'lbz r\d+,10941\(r3\)', r'bl {KickOff}']),
    (0x82624FB8, 'D3DQuery_Issue', [r'stw r11,148\(r29\)', r'lwz r11,12924\(r31\)', r'bl {KickOff}']),
]

# The functions the Renut hooks replace or call: (map entry, guard name). The guard is an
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
    ('XGRegisterVertexShader', 'XGRegisterVertexShader'), ('XGRegisterPixelShader', 'XGRegisterPixelShader'),
    ('VertexDeclaration_Init', 'VertexDeclaration_Init'), ('D3DVertexShader_Bind', 'D3DVertexShader_Bind'),
    ('D3DResource_Destroy', 'D3DResource_Destroy'), ('D3DQuery_GetData', 'D3DQuery_GetData'),
    ('D3DQuery_Issue', 'D3DQuery_Issue'),
    # Called by the CreateDevice hook (the hardware path's steps that only build device state).
    ('DeviceAlloc', 'DeviceAlloc'), ('CreateDevice_InitFields', 'CreateDevice_InitFields'),
    ('HardwarePM4Snippets', 'HardwarePM4Snippets'), ('CounterMarkers', 'CounterMarkers'),
    ('DeferredWorkQueue', 'DeferredWorkQueue'),
    ('ShaderGprBuffers', 'ShaderGprBuffers'), ('XenonGpu_Initialize', 'XenonGpu_Initialize'),
    ('InitializePresentationParameters', 'InitializePresentationParameters'),
    ('InitializeApiState', 'InitializeApiState'), ('DefaultViewport', 'DefaultViewport'),
]
# Outside the Direct3D block: the game's physical free (raw block, attributes), which Direct3D_CreateDevice and
# D3DResource_Destroy call, and the game's occlusion result read (this, id, pData, wait), GetData's one caller.
EXTRA_GUARDS = [(0x824A8EA8, 'GameXMemFree'), (0x8242C1A8, 'OcclusionResultRead')]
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
    lines = ['// Generated by tools/da2_d3d_map.py --write-header from Dragon Age II\'s loaded image (default.xex with its title',
             '// update, v0.0.3.2, XDK 2.0.11775): an FNV-1a hash of the first bytes (at most 64) of each function',
             '// the Renut hooks replace or call, checked once by the Direct3D_CreateDevice hook (hooks/device.cpp).',
             '#pragma once', '#include <cstdint>', 'namespace renut::gpu::da2 {',
             'struct GuestCodeGuard { uint32_t address, bytes, fnv32; const char* name; };',
             'inline constexpr GuestCodeGuard kGuestCodeGuards[] = {']
    for addr, guard in rows:
        ins = funcs.get(addr)
        if not ins:
            sys.exit(f'{guard} {addr:08X}: not a function in the listings')
        size = min(64, (max(pc for pc, _ in ins) - addr + 4))
        lines.append(f'  {{0x{addr:08X}u, {size}u, 0x{fnv32(image[addr - BASE:addr - BASE + size]):08X}u, "{guard}"}},')
    lines += ['};', '}  // namespace renut::gpu::da2', '']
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
