# The Legend of Zelda: Link's Awakening (01006BB00C6F0000): the rewriter's patches of this game's own builds.
# PhysX Substep Completion Task (`NpSceneCompletion`): the physics step (main thread) rebuilds each world's completion task in place
# (a PxLightCpuTask at world+0xc8) and passes it to simulate. A worker runs it (fetchResults, world+0x1d8 done = 1, notify, unlock)
# and then calls its release, which calls the task's own destructor (vtable back to PxLightCpuTask base, mTm = 0). At 30 fps the game
# steps twice per frame; when the worker is descheduled between unlock and release, the main thread's next step rebuilds the task before
# the late destructor runs and wipes mTm = 0, causing NpSceneCompletion::release on the next step to crash. The release becomes a plain ret:
# the destructor only resets the vtable and mTm (no resources), the step rebuilds every field, and this release serves this one vtable only.
import struct
from nso_match import MatchError, adrp_add_target


def _locate_physx_completion_release(module):
    img, text_end = module.image, module.text_end
    sig = b'Substep Completion Task\0'
    str_at = img.find(sig)
    if str_at < 0 or img.find(sig, str_at + 1) >= 0:
        raise MatchError('unique "Substep Completion Task" string not found')

    get_names = [
        s for s, e in module.functions.items()
        if e - s == 0xc and s + 0xc <= text_end
        and adrp_add_target(img, s) == str_at
        and struct.unpack_from('<I', img, s + 8)[0] == 0xd65f03c0
    ]
    if len(get_names) != 1:
        raise MatchError(f'expected 1 Substep Completion Task getName FDE, found {len(get_names)}')
    get_name = get_names[0]

    release_sig = bytes.fromhex('080040f9010140f920001fd6')  # ldr x8, [x0]; ldr x1, [x8]; br x1
    releases = [
        s for s in range(max(0, get_name - 0x40), min(text_end - 0xc, get_name + 0x40), 4)
        if module.functions.get(s) == s + 0xc and bytes(img[s:s + 0xc]) == release_sig
    ]
    if len(releases) != 1:
        raise MatchError(f'expected 1 PhysX completion release beside getName at {get_name:#x}, found {len(releases)}')
    return releases[0], [(
        0, '080040f9', 'c0035fd6',
        'physics completion task release (calls its own destructor): ldr x8,[x0] → ret (no longer destroyed; the step function rebuilds it in place every step)',
    )]


MATCH_CUTS = {'main': [
    {'name': 'PhysX completion task release', 'locate': _locate_physx_completion_release},
]}

BINDING = [
    {'what': 'PhysX completion task release', 'now': 'game', 'goal': 'game', 'purpose': 'race',
     'why': "a lifetime race in the game's own completion task (its release slot serves this one vtable)",
     'checked': '1.0.0 (main+0x10ccfa0) and 1.1.0 (main+0x10cd070) structural match and rewrite parity offline; completion task race and release vtable in 1.1.0'},
]

# [local experiment, not from upstream nxnative] Render size by the host's render scale (DM_RENDER_SCALE, state +0x10, written by the loader).
# Docked, the game draws everything at 1920x1080, written as constants in six places: the graphics system's docked size and current docked render size
# (main+0x1015a04: +0x6e30 and +0x6e40; every render target sized from the docked size reads +0x6e30), the window textures (main+0x101dbe0), the crop set when
# the mode turns docked (main+0x10237d8, through main+0x10238c0), the docked viewport (1920.0x1080.0, main+0x1019808) and scissor (main+0x1019820), and four
# full-screen textures (main+0x913a10, +0x913a68, +0x913ab0, +0x913af8, through main+0x1022be0). Each becomes the scaled size; handheld (1280x720) is not scaled.
# The docked 3D size, which the game keeps below the output by its dynamic-resolution level, becomes the scaled output size unless DM_DYNAMIC_RESOLUTION is on
# (see "The 3D size"). Each side is rounded to a multiple of 4. Otherwise a scale of 1.0 or less, or none written, keeps the game's own sizes.
# Up to 3.1 (5952x3348); 2.0 = 3840x2160, 1.5 = 2880x1620.
from nso_asm import ADRP, B, BL
import struct

w0, h0 = 1920, 1080


def _le(words): return ''.join(struct.pack('<I', w).hex() for w in words)


def render_size(ctx):
    here, emit, site, put = ctx.here, ctx.emit, ctx.site, ctx.put

    def scale(d):   # wD = round(wD * scale / 4) * 4 when the host's scale is above 1.0; writes x17, s16, s17 and the flags
        emit(ADRP(17, here(), ctx.state))
        for w in (0xbd401230,                 # ldr s16,[x17,#0x10]   the host's render scale
                  0x1e2e1011,                 # fmov s17,#1.0
                  0x1e312200,                 # fcmp s16,s17
                  0x540000ed,                 # b.le +7               1.0 or less, none written or NaN: the game's own
                  0x1e230011 | d << 5,        # ucvtf s17,wD
                  0x1e300a31,                 # fmul s17,s17,s16
                  0x1e2a1010,                 # fmov s16,#0.25
                  0x1e300a31,                 # fmul s17,s17,s16
                  0x1e200220 | d,             # fcvtns wD,s17
                  0x531e7400 | d << 5 | d):   # lsl wD,wD,#2
            emit(w)

    mov = lambda d, v: 0x52800000 | v << 5 | d                  # mov wD,#v
    orr32 = lambda d, m: 0xaa008000 | m << 16 | d << 5 | d      # orr xD,xD,xM,lsl #32
    tofloat = lambda d: (0x1e230011 | d << 5, 0x1e260220 | d)   # ucvtf s17,wD; fmov wD,s17

    def packed(d, floats=False):   # xD = scaled 1920 | scaled 1080 << 32 (as two floats with floats); writes x16 too
        emit(mov(d, w0)); scale(d)
        if floats: [emit(w) for w in tofloat(d)]
        emit(mov(16, h0)); scale(16)
        if floats: [emit(w) for w in tofloat(16)]
        emit(orr32(d, 16))

    def stub(at, orig, back, why, body):
        site(at, _le(orig)); s = here(); body(); emit(B(here(), back)); put(at, [B(at, s)], '[local render scale] ' + why)

    # docked size and current docked render size: x8 = 1920 | 1080 << 32 (the game's mov/movk x9 = 1280x720 between them run in the stub)
    stub(0x1015a04, [0xd280f008, 0xd280a009, 0xf2c05a09, 0xf2c08708], 0x1015a14, 'docked render size x the host\'s render scale',
         lambda: (packed(8), emit(0xd280a009), emit(0xf2c05a09)))
    stub(0x1019808, [0xd2a89e08, 0xf2e890e8], 0x1019810, 'docked viewport (1920.0x1080.0) x the host\'s render scale', lambda: packed(8, floats=True))
    stub(0x1019820, [0xd280f008, 0xf2c08708], 0x1019828, 'docked scissor x the host\'s render scale', lambda: packed(8))
    stub(0x101dbe0, [0xd280f008, 0xf2c08708], 0x101dbe8, 'window texture size x the host\'s render scale', lambda: packed(8))
    # mode turns docked: w1, w2 = 1920, 1080, then the shared tail (b main+0x102376c)
    stub(0x10237d8, [0x32190fe1, 0x52808702, 0x17ffffe3], 0x102376c, 'docked crop x the host\'s render scale',
         lambda: (emit(mov(1, w0)), scale(1), emit(mov(2, h0)), scale(2)))
    # four full-screen textures: w0 = w2 = 1920, w1 = x3 = 1080, then the game's bl
    for at in (0x913a10, 0x913a68, 0x913ab0, 0x913af8):
        stub(at, [0x52808701, 0x32190fe0, 0x32190fe2, 0xaa0103e3], at + 16, 'full-screen texture size x the host\'s render scale',
             lambda: (emit(mov(0, w0)), scale(0), emit(mov(1, h0)), scale(1), emit(0x2a0003e2), emit(0xaa0103e3)))   # mov w2,w0; mov x3,x1

    # The 3D size. The game draws its 3D below the size it outputs, by a dynamic-resolution level: main+0x1023ce0 (graphics system, level, its 3D targets)
    # works out height = 1080 - 36 x level and width = height x 16/9, stores them as the docked 3D size (+0x6e40/+0x6e44, level at +0x6e4c) when the
    # mode at +0x56a8 is docked (else the handheld one, +0x6e38/+0x6e3c), then resizes every 3D target to it (each clamps to the size it was made at,
    # main+0x1026ee0). Docked it runs with level 8: 1408x792, the size every 3D target was traced being created at (DM_NVN_SIZECALL, 2.0 run).
    # With DM_DYNAMIC_RESOLUTION off (the default, state +0x40 0) the docked 3D size is the scaled output size, 1920x1080 x the host's render scale above 1.0
    # (2.0: 3840x2160) and 1920x1080 at 1.0 or less, so the 3D is drawn at the full output resolution whatever the level. With it on, the level's size
    # x the scale above 1.0 (the game's own size at 1.0 or less): the game lowers it under load. Handheld keeps the game's sizes. mov w11,#0x6e4c at main+0x1023d5c (docked branch,
    # w10 = width, w8 = height) branches to the stub, which runs it and comes back to main+0x1023d60.
    def above_one(n, body):   # runs body (n words) only when the host's scale is above 1.0 (writes x17, s16, s17 and the flags)
        emit(ADRP(17, here(), ctx.state))
        for w in (0xbd401230, 0x1e2e1011, 0x1e312200):   # ldr s16,[x17,#0x10]; fmov s17,#1.0; fcmp s16,s17
            emit(w)
        ble = here(); emit(0x5400000d | (n + 1) << 5)    # b.le past the body
        body()
        assert here() - ble == (n + 1) * 4, 'docked 3D size stub: b.le must land right after the body'

    def size_3d():   # DM_DYNAMIC_RESOLUTION off (state +0x40 0): the scaled output size (1920x1080 at 1.0 or less); on: the game's level size x the scale
        emit(ADRP(17, here(), ctx.state)); emit(0xb9404230)   # ldr w16,[x17,#0x40]
        cbnz = here(); emit(0x35000010 | 26 << 5)                         # cbnz w16,on (past the 24 words and the b below)
        emit(mov(10, w0)); scale(10); emit(mov(8, h0)); scale(8)
        emit(B(here(), here() + 23 * 4))                                  # b past the 22 words of on
        assert here() - cbnz == 26 * 4, 'docked 3D size stub: cbnz must land on the on path'
        scale(10); scale(8)
        assert here() - cbnz == 48 * 4, 'docked 3D size stub: b must land after the on path'
    stub(0x1023d5c, [0x528dc98b], 0x1023d60, 'docked 3D size (dynamic-resolution level) -> the scaled output size, or with DM_DYNAMIC_RESOLUTION the level size x the scale',
         lambda: (size_3d(), emit(0x528dc98b)))
    # The setup step main+0xab00 writes the first docked 3D size (1408x792, +0x6e40) before any level is set, and the 3D targets are made at it: it is the
    # scaled output size at every scale (1920x1080 at 1.0 or less), the largest the level can set, so the level is not held below it.
    # mov x8,#1408 at main+0xab44 branches to the stub, which comes back to the game's adrp at main+0xab48; its movk x8,#792,lsl #32 at main+0xab50
    # becomes a nop (the stub makes all of x8)
    site(0xab50, _le([0xf2c06308]))
    stub(0xab44, [0xd280b008], 0xab48, 'first docked 3D size (1408x792) -> the scaled output size (1920x1080 at 1.0 or less)',
         lambda: packed(8))
    put(0xab50, [0xd503201f], '[local render scale] the stub makes the first docked 3D size: nop')

    # The light tiles. The game culls its lights in 64-pixel screen tiles (the compute pass at main+0x1005dc4 dispatches one group a tile) and sizes
    # the per-tile lists once, for the most tiles: main+0xfdabbc works out ceil(1920.0 / tile) x ceil(1080.0 / tile) (the floats at main+0x16afc20 and
    # main+0x16afa98; 64-pixel tiles: 30 x 17 = 510, buffers of 2040 and 32640 bytes). A 3D size above 1920x1080 needs more tiles than that: the pass
    # writes past the lists into the constant buffers beside them (the camera's turned to small integers) and the 3D comes out black. Above a scale
    # of 1.0 both floats are multiplied by the host's render scale as the game loads them (2.0: 60 x 34 = 2040 tiles, 8160 and 130560 bytes).
    # ldr s1 at main+0xfdabc0 and main+0xfdabd4 branch to the stubs, which run it, scale s1 and come back.
    for at in (0xfdabc0, 0xfdabd4):
        word = {0xfdabc0: 0xbd4c2101, 0xfdabd4: 0xbd4a9921}[at]   # ldr s1,[x8,#0xc20]; ldr s1,[x9,#0xa98]
        site(at, _le([word])); s = here(); emit(word); above_one(1, lambda: emit(0x1e300821)); emit(B(here(), at + 4))   # fmul s1,s1,s16
        put(at, [B(at, s)], '[local render scale] light tiles: the most (1920.0 or 1080.0) x the host\'s render scale')

    # The shadow map. main+0x100a980 makes the sun's shadow map, one 2048x2048 depth target (format 0x1307, by main+0x1023070, its only caller;
    # traced with DM_NVN_SIZECALL=2048x2048: the game's only texture of that size), the same at every scale: at 2.0 each shadow texel covers twice the
    # screen pixels it does at 1.0, and shadow edges keep 1.0's steps while the rest sharpens. The two shaders that sample it (bezel_pbr, a comparison
    # sampler) hold no 2048 or 1/2048 of their own. Above a scale of 1.0 it is made 2048 x the host's render scale on a side (2.0: 4096, 3.1: 6348); it is
    # placed in the render-target pool, which grows with the square of the scale. orr w0,wzr,#0x800; orr w1,wzr,#0x800 at main+0x100a9a8 branch to the stub,
    # which comes back to the game's bl at main+0x100a9b0 (w2, the format, is set before).
    stub(0x100a9a8, [0x321503e0, 0x321503e1], 0x100a9b0, 'shadow map (2048x2048) x the host\'s render scale',
         lambda: (emit(mov(0, 0x800)), scale(0), emit(0x2a0003e1)))   # mov w1,w0
    # The same function records the pass that draws it once (main+0x1146cc0, done flag +0x898) with a 2048.0 x 2048.0 viewport (sp+0x28) and a
    # 2048 x 2048 scissor (sp+0x58): drawn at that size, a larger map is filled only in its corner. mov x8,#0x45000000 at main+0x100aafc
    # branches to the stub, which writes both at the map's size (x9 free: the game's bl just before clobbers it) and comes back to the game's
    # str x8,[sp,#0x58] at main+0x100ab0c
    stub(0x100aafc, [0xd2a8a008, 0xf2e8a008, 0xf90017e8, 0xb21503e8], 0x100ab0c, 'shadow pass viewport and scissor (2048) x the host\'s render scale',
         lambda: (emit(mov(9, 0x800)), scale(9),
                  emit(0x1e230131), emit(0x1e260228), emit(orr32(8, 8)),   # ucvtf s17,w9; fmov w8,s17; orr x8,x8,x8,lsl #32: the viewport's two floats
                  emit(0xf90017e8),                                        # str x8,[sp,#0x28]
                  emit(0x2a0903e8), emit(0xaa098108)))                     # mov w8,w9; orr x8,x8,x9,lsl #32: the scissor

    # Layout capture targets. The menus draw their layouts (nn::ui2d) in a 1280x720 coordinate space straight into the output, but panes that
    # capture (the map's place names 330x64 and masks 394x128, the item screen's masks 156x156 and 236x108, labels 172x44, the menu backdrop
    # 92x92: DM_NVN_SIZECALL and pass dumps, 2.0 run) are first drawn offscreen at their size in those units and then stretched onto the
    # output (x3 at a scale of 2.0), so the place names were soft. ui2d's render-target setup main+0x1173ae0 takes one size (TextureInfo x19
    # +0x14/+0x18): the game's callback main+0x10dc1c0 makes the texture from a copy of it (sp+0x24/+0x28), the setup makes the viewport
    # (floats sp+0x48/+0x4c) and the scissor (sp+0x8/+0xc) from it and keeps it at +0x10/+0x12, which the copy of each color capture into
    # the pane's own texture (main+0x11568b4, every frame) reads as its size. Above a scale of 1.0 all four are x 1.5 (1920/1280) x the host's
    # render scale, rounded to a multiple of 4 (2.0: 330x64 -> 992x192), so a capture has the output's pixels and its pane maps the same layout
    # size onto it. A capture above 0x90000 pixels (only the map's 1280x720 explored-area mask, whose edge is soft by design and which goes
    # through the game's pooled path at main+0x10dc2f4) keeps the game's size.
    def ui_scale(d):   # as scale(d), x 1.5 (fmov s16,#0.375 in place of #0.25)
        emit(ADRP(17, here(), ctx.state))
        for w in (0xbd401230, 0x1e2e1011, 0x1e312200, 0x540000ed, 0x1e230011 | d << 5, 0x1e300a31,
                  0x1e2b1010,                 # fmov s16,#0.375
                  0x1e300a31, 0x1e200220 | d, 0x531e7400 | d << 5 | d):
            emit(w)

    def capture(load, stores):   # unless above 0x90000 pixels: w9, w10 = the requested size, scaled and stored; w11, x16, x17, s16, s17, flags
        emit(load); emit(0x1b0a7d2b); emit(0x7142417f)              # mul w11,w9,w10; cmp w11,#0x90,lsl #12
        emit(0x54000008 | (1 + 22 + len(stores)) << 5)              # b.hi past the stores
        ui_scale(9); ui_scale(10); [emit(w) for w in stores]
    stub(0x10dc22c, [0xf94006c1, 0x910023e0], 0x10dc234, 'layout capture texture size x 1.5 x the host\'s render scale',
         lambda: (capture(0x2944abe9, [0x2904abe9]), emit(0xf94006c1), emit(0x910023e0)))   # ldp/stp w9,w10,[sp,#0x24]; then ldr x1,[x22,#8]; add x0,sp,#8
    stub(0x1173bf8, [0xbd004fe0], 0x1173bfc, 'layout capture viewport x 1.5 x the host\'s render scale',
         lambda: (emit(0xbd004fe0), capture(0x2942aa69, [0x1e230120, 0xbd004be0, 0x1e230140, 0xbd004fe0])))   # ucvtf s0,w9/w10; str s0,[sp,#0x48/#0x4c]
    stub(0x1173c20, [0xb9000fe9], 0x1173c24, 'layout capture scissor x 1.5 x the host\'s render scale',
         lambda: (emit(0xb9000fe9), capture(0x2942aa69, [0x29012be9])))   # stp w9,w10,[sp,#8]
    # the size the target keeps (+0x10/+0x12), which its copy into the pane's texture (main+0x11568b4) and other users read as its size
    stub(0x1173c30, [0x2942a668], 0x1173c34, 'layout capture kept size x 1.5 x the host\'s render scale',
         lambda: (capture(0x2942aa69, [0x2a0903e8, 0x2a0a03e9, 0x14000002]), emit(0x2942a668)))   # mov w8,w9; mov w9,w10; skip the game's ldp w8,w9

    # The render targets' memory pool. The game makes one pool of 0x1a800000 bytes (424 MB, flags 0xa1; main+0xaa9c in the graphics setup at
    # main+0xaa40) and places its render targets in it itself. Sized for 1920x1080: with the docked size scaled, the targets overlap (on the title the
    # bloom passes sample their own targets: the "Press L+R" logo comes out see-through and the copyright line is lost). The pool grows with the square
    # of the scale, rounded up to 4 KB; the graphics heap it is carved from (0x2ed80000, 750 MB, set at main+0xaa6c and again where the heap is built,
    # main+0xfedb20) grows by the same amount (2.0: a 1.66 GB pool in a 1.97 GB heap; 3.1: 3.98 GB in 4.30 GB). At 1.0 or less both keep the game's sizes.
    # The game keeps the pool's size in 32 bits where it makes the pool (main+0xfe0dbc), unsigned, so it must stay below 4 GB: up to a scale of 3.108. It reads it
    # from its settings as a signed 32-bit number (ldrsw at main+0x101d8cc), negative from 2 GB on: read whole instead (it is stored as 64 bits). The heap's size
    # is taken as 64 bits where the heap is allocated and built; its 32-bit copy (graphics system +0xb0) only answers the heap's size getter (main+0xff1a70).
    def pool(d):   # wD = 0x1a800000, x scale squared rounded up to 4 KB above 1.0 (writes x17, s16, s17 and the flags)
        emit(0x52a35000 | d)                              # mov wD,#0x1a800000
        emit(ADRP(17, here(), ctx.state))
        for w in (0xbd401230, 0x1e2e1011, 0x1e312200,     # ldr s16,[x17,#0x10]; fmov s17,#1.0; fcmp s16,s17
                  0x5400010d,                             # b.le past the 7 words below
                  0x1e230011 | d << 5,                    # ucvtf s17,wD
                  0x1e300a31, 0x1e300a31,                 # fmul s17,s17,s16 (twice)
                  0x1e210220 | d,                         # fcvtnu wD,s17
                  0x113ffc00 | d << 5 | d,                # add wD,wD,#0xfff
                  0x530c7c00 | d << 5 | d,                # lsr wD,wD,#12
                  0x53144c00 | d << 5 | d):               # lsl wD,wD,#12
            emit(w)
    for at, d in ((0xaa6c, 1), (0xfedb20, 2)):   # mov wD,#0x2ed80000 -> the pool's size + 0x14580000 (the rest of the game's heap)
        site(at, _le([0x52a5db00 | d])); s = here(); pool(d); emit(0x52a28b10); emit(0x8b100000 | d << 5 | d); emit(B(here(), at + 4))   # mov w16,#0x14580000; add xD,xD,x16
        put(at, [B(at, s)], '[local render scale] graphics heap (750 MB) grown by the render-target pool\'s growth')
    site(0xaa9c, _le([0x52a3500a])); s = here(); pool(10); emit(B(here(), 0xaaa0))
    put(0xaa9c, [B(0xaa9c, s)], '[local render scale] render-target pool (424 MB) x the square of the host\'s render scale')

    site(0x101d8cc, _le([0xb9801a81]))   # ldrsw x1,[x20,#0x18]
    put(0x101d8cc, [0xf9400e81], '[local render scale] render-target pool size read whole (ldr x1), not as a signed 32-bit number')

    # Room for that growth in the application pool. nninitStartup (main+0x1bb10) sizes the game's heap as the whole free pool (QueryMemoryInfo's
    # total - used, rounded down to 2 MB), so nothing is left for the graphics heap's growth, which the SDK maps into the alias region
    # (MapPhysicalMemory). Since the host enforces Horizon's pool limit for every game, scales above 1.0 stopped at startup with ResultLimitReached.
    # game.tsv's app_pool is the Switch's 0xCD500000 + 0x114600000, the whole graphics heap at the largest scale (a 4 GB render-target pool and the
    # heap's other 0x14580000, 4.30 GB at 3.1; room for only the growth, 0xE5800000, still refused the 3.98 GB pool at 3.1). The heap is made
    # 0x114600000 smaller than the free pool, so it keeps the Switch's size (3.14 GB) at every scale and the graphics heap fits beside it.
    stub(0x1bb34, [0x926ba900], 0x1bb38, 'heap keeps the Switch\'s size: the pool\'s room for the graphics heap (0x114600000) is left out of it',
         lambda: (emit(0xd2a28c10), emit(0xf2c00030), emit(0xcb100108), emit(0x926ba900)))   # mov x16,#0x114600000; sub x8,x8,x16; and x0,x8,#~0x1fffff

    # The frame pacer. Every frame main+0xca44 sets the game's frame step (+0x4e0/+0x4e1 of its frame object) to the vsyncs the last frame took,
    # minus one only once that frame's CPU time is under 13.33 ms and its GPU time under 14.17 ms (main+0xcecc, main+0xcefc), clamped between the
    # scene's floor (+0x4e2, main+0x858250) and a ceiling (+0x4e3, 1 in play, main+0x85820c). The game advances by that step, so it keeps real time
    # when frames are late, and main+0x17830 also makes it the present interval (step + 1): one long frame (a 33 ms hitch) holds every frame for
    # two vsyncs, 30 fps, until both times are back under budget (20 switches in 105 s of play at 2.0). Behavior here: the game keeps its
    # step (game speed as before: a 0.5 s walk under a load of 27 fps covers the same ground), and frames are presented as soon as they are ready
    # (present interval 1): no 30 fps hold. add w9,w9,#1 at main+0x17834 becomes mov w9,#1.
    site(0x17834, _le([0x11000529]))
    put(0x17834, [0x52800029], '[local frame pacing] no 30 fps hold after a long frame: present interval 1 (the game keeps its frame step)')

    # Measured frame intervals (DM_VARIABLE_STEP=1 with DM_FPS_TARGET 60 or 120). The game's clock (main+0x17e30, once per update) has two modes: the flag at
    # main+0x1cc6e78, set at start (main+0xfd3964) and never cleared, makes each update's step the constant 1/60 s at +0x1cc6e80; without it the step is the time since the
    # previous update. The step goes to +0x1cc6e88 (read by about 600 places, the physics step among them) after the game's clamp to [0, 1/15 s] at main+0x17e58.
    # About 150 places read the fixed step +0x1cc6e80 itself and about 80 its rate +0x1cc6e7c (60.0), as the step of the update they run in (a timer adding it each update at
    # main+0x3b2f2c, a speed times it at main+0x1e4354): in the game's fixed mode the three always agree, so under measured intervals they are kept equal to the step.
    # With the host's measured intervals (state +0x300 nonzero) each update takes the time since its previous one from the host's running total (+0x310, 30 Hz units;
    # its mark at +0x318), held to 1/240 s .. 250 ms (a longer gap, a pause or a load, is one 1/60 s step), and adds it to the game-time record (+0x18, seconds).
    # Integer steps or target 0 (+0x300 0) keep the game's own 1/60 s. ldrb w8,[x8,#0xe78] at main+0x17e48 branches to the stub.
    site(0x17e48, _le([0x3979e108]))
    s = here(); emit(0x3979e108); emit(ADRP(16, here(), ctx.state)); emit(ADRP(15, here(), 0x1cc6000))
    for w in (0xb9400211, 0x340003d1,                          # ldr w17,[x16]; cbz w17,own        target 0: the game's own
              0xb9430211, 0x34000391,                          # ldr w17,[x16,#0x300]; cbz w17,own  no measured intervals
              0xfd418a05, 0xfd418e06, 0x1e6638a7,              # d5 = total; d6 = mark; d7 = total - mark
              0x1e681003, 0x1e6348e4, 0x1e63d003, 0x1e635884,  # d4 = clamp(d7, 0.125, 7.5)
              0x1e6c1002, 0x1e6320e0, 0x1e64cc44,              # over 7.5: d4 = 0.5
              0x1e6428c2, 0x1e62cca7, 0xfd018e07,              # mark = over 7.5 ? total : mark + step
              0x1e67d003, 0x1e631884,                          # d4 = step / 30 s
              0x1e624080, 0xbd4e85e1, 0x1e215800, 0x1e22c004,  # s0 = min(step, the game's largest, 1/15 s); d4 = s0
              0xfd400e03, 0x1e642863, 0xfd000e03,              # game seconds += s0
              0xbd0e81e0, 0x1e2e1001, 0x1e201821, 0xbd0e7de1): # the fixed step +0xe80 = s0 and the rate +0xe7c = 1 / s0, as the game keeps them (equal to the step)
        emit(w)
    emit(B(here(), 0x17e58))                                   # the game's clamp and store
    assert here() - s == 34 * 4, 'game clock stub: the cbz must land on own'
    for w in (0x52911130, 0x72a79110, 0xb90e81f0,              # own: +0xe80 = 1/60 s (0x3c888889) and +0xe7c = 60.0, the values the game sets at start and never changes
              0x52a84e10, 0xb90e7df0,
              0x37000048):                                     # tbnz w8,#0 (the game's fixed mode)
        emit(w)
    emit(B(here(), 0x17f0c)); emit(B(here(), 0x17e50))         # the measured time since the last update; else the fixed step
    put(0x17e48, [B(0x17e48, s)], '[local] game clock: the step is the measured frame interval from the host (DM_VARIABLE_STEP), else the game\'s own 1/60 s')
    # With measured intervals every update is drawn and presented: the frame pacer's step (main+0xca44, +0x4e0: updates whose drawing is skipped to catch up after a
    # late frame, +0x4e1: the present interval) is 0, since the step already covers the time that passed. strb w9,[x23,#0x4e1] at main+0xcb24 branches to the stub
    site(0xcb24, _le([0x391386e9]))
    s = here(); emit(ADRP(16, here(), ctx.state))
    for w in (0xb9430211, 0x34000051, 0x2a1f03e9, 0x391386e9):   # ldr w17,[x16,#0x300]; cbz w17,+2; mov w9,wzr; strb w9,[x23,#0x4e1]
        emit(w)
    emit(B(here(), 0xcb28))
    put(0xcb24, [B(0xcb24, s)], '[local] frame pacer: no skipped drawing under measured frame intervals (DM_VARIABLE_STEP)')
    # Animation frames. Skeletal and material animations (nn::g3d's AnimFrameCtrl: frame +0, start +4, end +8, step +0xc, play policy +0x10, its user pointer +0x18)
    # advance once per update by their step, frame = policy(frame + step, start, end), with the step in frames of the game's 1/60 s update (the game's anim components
    # set it to a speed through SetStep, vtable slot +0x70, never from the clock). At 120 updates a second they ran twice as fast (the waves, the shoreline foam, the sea
    # urchin, Link's idle). The step added is the animation's step x the update's step x 60 (the update's step in 1/60 s units, main+0x1cc6e88; 1.0 exactly at the game's
    # own 1/60 s, so its own mode adds the same). The fadd s0,s3,s0 of each place that does it (two out-of-line copies of UpdateFrame and four inlined, among them the
    # animation wrappers' vtable slot +0x18, main+0xfe6000 and the list one main+0xfe65e0) branches to a stub that scales s0 and comes back to the policy call.
    for at in (0xfdd5e8, 0xfe601c, 0xfe660c, 0x102aa98, 0x1032ba8, 0x10589b8):
        site(at, _le([0x1e202860])); s = here(); emit(ADRP(16, here(), 0x1cc6000))
        for w in (0xbd4e8a10, 0x52a84e11, 0x1e270231,   # ldr s16,[x16,#0xe88] (the update's step); mov w17,#60.0; fmov s17,w17
                  0x1e310a10, 0x1e300800, 0x1e202860):  # fmul s16,s16,s17; fmul s0,s0,s16 (the step x the update in 1/60 s); fadd s0,s3,s0 (the game's)
            emit(w)
        emit(B(here(), at + 4))
        put(at, [B(at, s)], '[local] animation frame: the step x the update\'s step in 1/60 s (main+0x1cc6e88 x 60)')
    # Effects. The effect manager's update (main+0x1081fb0) runs each of its effect groups through nn::vfx::System::Calculate (main+0x11a61e0: group, frame rate, buffer
    # swap mode 2) with a frame rate of 1.0, one 1/60 s frame per update: the particles (the waves breaking on the beach, the shoreline foam) ran twice as fast at 120.
    # The frame rate becomes the update's step in 1/60 s (main+0x1cc6e88 x 60; 1.0 exactly at the game's own 1/60 s). The six fmov s0,#1.0 before the calls branch to a
    # stub that sets s0 and comes back to the game's mov w2,#2; the fmov s8,#1.0 at main+0x1082198 (the loop that passes s8) to one that sets s8.
    for at, d in ((0x1082044, 0), (0x108206c, 0), (0x1082094, 0), (0x10820bc, 0), (0x1082158, 0), (0x1082180, 0), (0x1082198, 8)):
        site(at, _le([0x1e2e1000 | d])); s = here(); emit(ADRP(16, here(), 0x1cc6000))
        for w in (0xbd4e8a00 | d,                          # ldr sD,[x16,#0xe88] (the update's step)
                  0x52a84e11, 0x1e270230,                   # mov w17,#60.0; fmov s16,w17
                  0x1e300800 | d << 5 | d):                 # fmul sD,sD,s16
            emit(w)
        emit(B(here(), at + 4))
        put(at, [B(at, s)], '[local] effects: nn::vfx frame rate = the update\'s step in 1/60 s (main+0x1cc6e88 x 60), was 1.0')
    # Fixed per-update amounts. A few timers add a constant from read-only data once an update, the 1/60 s step written out (1/60 at main+0x16aff8c, -1/60 at
    # +0x16af758, 1/30 at +0x16afa58, -1/30 at +0x16afb00), so at 120 they ran twice as fast: an actor's color fade (alpha at +0x156c of its +0x1560 color, out at
    # -1/60 and +1/60 an update toward 0, main+0x70f970, in at 1/30 an update toward 1, main+0x70f3e0), a render pass's fade timer (+0xc8 against its length +0xc4,
    # main+0x1071ae0) and the Zol's split jump (state ZolToBlob, 0..1 at +0x1938 over 0.5 s, main+0x21ba70). Each load of the constant (ldr sD,[x8,#lit], after the game's adrp x8) branches to a stub
    # that loads the update's step (main+0x1cc6e88) times the same multiple of 1/60 (x2 and the sign are exact, so at the game's own 1/60 s the value is the constant).
    for at, word, k in ((0x70f9a0, 0xbd475902, -1), (0x70f9c0, 0xbd4f8d02, 1), (0x70f410, 0xbd4b0105, -2), (0x70f42c, 0xbd4a5905, 2),
                        (0x1071afc, 0xbd4f8d02, 1), (0x21ba98, 0xbd4a5901, 2)):
        d = word & 31
        site(at, _le([word])); s = here(); emit(ADRP(8, here(), 0x1cc6000)); emit(0xbd4e8900 | d)   # ldr sD,[x8,#0xe88] (the update's step)
        if abs(k) == 2: emit(0x1e202800 | d << 16 | d << 5 | d)                                       # fadd sD,sD,sD
        if k < 0: emit(0x1e214000 | d << 5 | d)                                                        # fneg sD,sD
        emit(B(here(), at + 4))
        put(at, [B(at, s)], f'[local] per-update timer: {k:+d}/60 -> {k:+d} x the update\'s step (main+0x1cc6e88)')
    # Root motion. After each update's frame advance a skeletal animation component (main+0x1033440, on its +0x60) evaluates the root bone one update ahead,
    # at frame + step x the factor at +0x88 (main+0x10334f8), for the motion the actor moves by. That look-ahead is one 1/60 s frame; it becomes one update, as
    # the frame advance above (the step x the update's step x 60, 1.0 at 1/60 s). fmul s0,s0,s1 branches to a stub that also scales s0 (x16, x17, s16, s17 are free
    # before the play policy call).
    site(0x10334f8, _le([0x1e210800])); s = here(); emit(0x1e210800); emit(ADRP(16, here(), 0x1cc6000))
    for w in (0xbd4e8a10, 0x52a84e11, 0x1e270231, 0x1e310a10, 0x1e300800):   # ldr s16,[x16,#0xe88]; mov w17,#60.0; fmov s17,w17; fmul s16,s16,s17; fmul s0,s0,s16
        emit(w)
    emit(B(here(), 0x10334fc))
    put(0x10334f8, [B(0x10334f8, s)], '[local] root-motion look-ahead: one update ahead (the step x the update\'s step x 60), not one 1/60 s frame')
    # Camera approach (main+0xc2120, the camera's follow component, called with the update's step): each update the camera's remaining
    # distance (+0x248) and its offset from the target shrink by (1 - f), f = min(speed +0x240 x n + base +0x244, 1), and the base grows by
    # speed x 0.025 x n once the distance is under 0.3. n is the rate x the step (main+0x1cc6e7c x the step), 1.0 at 60 and also 1.0 in
    # variable mode, where the rate follows the step; so at 120 the item-get move in ran in the same number of updates, half the time.
    # n is now 60 x the step (the rate's literal 60.0), and f is the fraction for one update of the step: 1 - (1 - f60)^n (powf, main+0x1431990)
    # with f60 the game's fraction at 1/60 s. At n = 1.0 the game's own f is kept as is.
    site(0xc2160, _le([0x9000e028, 0xbd4e7d00])); put(0xc2160, [0x52a84e08, 0x1e270100], '[local] camera approach: n = 60.0 x the step (was the rate, which follows the step)')
    site(0xc2174, _le([0x1e200823])); s = here()
    for w in (0xbd424662, 0x1e222823, 0x1e2e1004, 0x1e24586a, 0x1e242000):   # ldr s2,[x19,#0x244]; fadd s3,s1,s2; fmov s4,#1.0; fmin s10,s3,s4; fcmp s0,s4
        emit(w)
    emit(0x540001e0)                                                                                   # b.eq +15: n = 1.0, keep f60
    for w in (0xa9bc7bfd, 0x910003fd, 0xa90123e0, 0x2d0407e0, 0xbd002be2, 0x1e204001, 0x1e2a3880):   # save x29,x30,x0,x8,s0-s2; s1 = n; s0 = 1 - f60
        emit(w)
    emit(BL(here(), 0x1431990))                                                                        # powf (PLT)
    for w in (0x1e2e1004, 0x1e20388a, 0xbd402be2, 0x2d4407e0, 0xa94123e0, 0xa8c47bfd):   # s10 = 1 - (1 - f60)^n; restore
        emit(w)
    emit(B(here(), 0xc2188))
    put(0xc2174, [B(0xc2174, s)], '[local] camera approach: the per-update fraction is 1 - (1 - f60)^n, n = 60 x the step')
    # Camera parameters (main+0xc3190, called four times from the follow component with the update's step): each parameter moves toward its
    # target by min(speed +0x240 x the rate x the step, 1) of the gap per update, the same rate x step = 1.0 in both modes. Now 1 - (1 - f60)^n
    # with f60 = the speed (the game's fraction at 1/60 s, kept as is at n = 1.0) and n = 60 x the step; x0 (the target camera) is kept.
    site(0xc31c4, _le([0xf000e008, 0xbd4e7d01, 0xbd424280, 0x1e290822, 0x1e220801, 0x1e2e1002])); s = here()
    for w in (0xbd424280, 0x1e2e1002, 0x52a84e08, 0x1e270103, 0x1e290863, 0x1e204001, 0x1e222060):   # s0 = speed; s2 = 1; s3 = n; s1 = speed; fcmp n, 1
        emit(w)
    emit(0x540001a0)                                                                                     # b.eq +13: n = 1.0, the game's own values
    for w in (0x1e225801, 0xa9be7bfd, 0x910003fd, 0xf9000be0, 0x1e213840, 0x1e204061):   # s1 = min(speed, 1); save x29, x30, x0; s0 = 1 - f60; s1 = n
        emit(w)
    emit(BL(here(), 0x1431990))                                                                          # powf (PLT)
    for w in (0x1e2e1002, 0x1e203841, 0xf9400be0, 0xa8c27bfd, 0xbd424280):   # s1 = 1 - (1 - f60)^n; s2 = 1; restore; s0 = speed
        emit(w)
    emit(B(here(), 0xc31dc))
    put(0xc31c4, [B(0xc31c4, s)], '[local] camera parameters: the per-update fraction is 1 - (1 - f60)^n, n = 60 x the step')
    # Other per-update fractions. Some actors' update states (std::function callbacks run each update while the state is active) move a value
    # by a fixed part of its distance to a target per update, so at 120 they settled twice as fast. One shared routine turns the fraction f60 for a
    # 1/60 s update into the fraction for this update, 1 - (1 - f60)^n, n = 60 x the step (powf, main+0x1431990); at n = 1.0 it returns f60 as it is.
    # It takes and returns the fraction in the 4 bytes at its caller's sp and keeps every other register and the flags. Each site calls it on the
    # fraction register: before the fmul (the register is put back after it), or after the fraction's load where two fmuls share it. The sites:
    # Angler (boss) +0x1640 toward 0 by 0.02 (main+0x18e578); +0x1984 toward -1.5 by 0.05 (main+0x2dbd40); Jacky +0x1430 toward 0 by 0.2
    # (main+0x434b30); GanonSpear height toward its target by 0.1 (main+0x6874e4); a value read and set through its owner's +0x50/+0x48 by 0.1
    # (main+0x74c97c, main+0x74c9e0); a follower's x toward the middle of its targets by 0.2 (main+0x9ecb20); FishingLure +0x8a0 by 0.05
    # (main+0xb77f94); PanelFallMaster +0x16dc toward 0.1 by 0.04 (main+0xcf8e88); the map screen's 2D +0x2d18 by 0.3 (main+0xe86b1c,
    # main+0xe86b28); an actor offset +0x1eb0 toward +0x1ec0 by 0.1 in x and z (main+0xd37780, in main+0xd355c0); ObjOshin by 0.1 with a cap of
    # 0.011667 per update (main+0xc280a8), the cap times n (main+0xc280ac).
    fr = here()
    for w in (0xd10bc3ff, 0xa9007bfd, 0xa90107e0, 0xa9020fe2, 0xa90317e4, 0xa9041fe6, 0xa90527e8, 0xa9062fea, 0xa90737ec, 0xa9083fee, 0xa90947f0,
              0xf90053f2, 0xd53b4209, 0xf90057e9, 0xad0587e0, 0xad068fe2, 0xad0797e4, 0xad089fe6, 0xad09a7e8, 0xad0aafea, 0xad0bb7ec, 0xad0cbfee,
              0xad0dc7f0, 0xad0ecff2, 0xad0fd7f4, 0xad10dff6, 0xad11e7f8, 0xad12effa, 0xad13f7fc, 0xad14fffe, 0x910003fd, 0xbd42f3e1):
        emit(w)   # sub sp,sp,#0x2f0; save x0-x18, x29, x30, the flags (mrs nzcv), q0-q31; mov x29,sp; ldr s1,[sp,#0x2f0] (f60)
    emit(ADRP(8, here(), 0x1cc6000))
    for w in (0xbd4e8900, 0x52a84e09, 0x1e270122, 0x1e220800, 0x1e2e1002, 0x1e222000, 0x54000100, 0x1e204004, 0x1e213840, 0x1e204081):
        emit(w)   # ldr s0,[x8,#0xe88]; s0 = n = 60 x the step; fcmp s0,#1.0; b.eq (keep f60); s4 = n; s0 = 1 - f60; s1 = n
    emit(BL(here(), 0x1431990))
    for w in (0x1e2e1002, 0x1e203840, 0xbd02f3e0, 0xad54fffe, 0xad53f7fc, 0xad52effa, 0xad51e7f8, 0xad50dff6, 0xad4fd7f4, 0xad4ecff2, 0xad4dc7f0,
              0xad4cbfee, 0xad4bb7ec, 0xad4aafea, 0xad49a7e8, 0xad489fe6, 0xad4797e4, 0xad468fe2, 0xad4587e0, 0xf94057e9, 0xd51b4209, 0xf94053f2,
              0xa94947f0, 0xa9483fee, 0xa94737ec, 0xa9462fea, 0xa94527e8, 0xa9441fe6, 0xa94317e4, 0xa9420fe2, 0xa94107e0, 0xa9407bfd, 0x910bc3ff,
              0xd65f03c0):
        emit(w)   # s0 = 1 - powf(1 - f60, n); str s0,[sp,#0x2f0]; restore all; add sp,sp,#0x2f0; ret

    def frac(at, orig, f, keep, what):   # orig: the site's instruction; f: the fraction register; keep: the fraction stays changed (it loads f)
        site(at, _le([orig])); s = here()
        if keep:
            emit(orig)
        emit(0xd10083ff); emit(0xf9000bfe); emit(0xbd0003e0 | f); emit(0xbd000be0 | f)   # sub sp,sp,#0x20; str x30,[sp,#0x10]; str sF,[sp]; str sF,[sp,#8]
        emit(BL(here(), fr)); emit(0xbd4003e0 | f); emit(0xf9400bfe)                       # sF = the fraction for this update; ldr x30,[sp,#0x10]
        if not keep:
            emit(orig)
            if (orig & 31) != f:
                emit(0xbd400be0 | f)                                                        # sF back as it was
        emit(0x910083ff); emit(B(here(), at + 4))                                           # add sp,sp,#0x20
        put(at, [B(at, s)], f'[local] {what}: the per-update fraction is 1 - (1 - f60)^n, n = 60 x the step')
    for at, orig, f, keep, what in ((0x18e578, 0x1e220821, 2, False, 'Angler +0x1640'), (0x2dbd40, 0x1e220821, 2, False, 'actor +0x1984'),
                                    (0x434b30, 0x1e220821, 2, False, 'Jacky +0x1430'), (0x6874e4, 0x1e230800, 3, False, 'GanonSpear height'),
                                    (0x74c97c, 0x1e220821, 2, False, 'owner value (+0x50/+0x48)'), (0x74c9e0, 0x1e220821, 2, False, 'owner value (+0x50/+0x48)'),
                                    (0x9ecb20, 0x1e290801, 9, False, 'follower x'), (0xb77f94, 0x1e220821, 2, False, 'FishingLure +0x8a0'),
                                    (0xcf8e88, 0x1e230842, 3, False, 'PanelFallMaster +0x16dc'), (0xe86b1c, 0x1e230800, 3, False, 'map screen +0x2d18 x'),
                                    (0xe86b28, 0x1e230821, 3, False, 'map screen +0x2d18 y'), (0xd37780, 0xbd49b522, 2, True, 'actor offset +0x1eb0 (x and z)'),
                                    (0xc280a8, 0x1e220821, 2, False, 'ObjOshin approach')):
        frac(at, orig, f, keep, what)
    site(0xc280ac, _le([0xbd476502])); s = here(); emit(0xbd476502)   # ldr s2,[x8,#0x764] (the cap, 0.011667 per update)
    for w in (0xd10103ff, 0xa90047f0, 0xad00c7f0):   # sub sp,sp,#0x40; stp x16,x17,[sp]; stp q16,q17,[sp,#0x10]
        emit(w)
    emit(ADRP(16, here(), 0x1cc6000))
    for w in (0xbd4e8a10, 0x52a84e11, 0x1e270231, 0x1e310a10, 0x1e300842, 0xad40c7f0, 0xa94047f0, 0x910103ff):
        emit(w)   # ldr s16,[x16,#0xe88]; s17 = 60.0; s16 = n; s2 = cap x n; restore; add sp,sp,#0x40
    emit(B(here(), 0xc280b0))
    put(0xc280ac, [B(0xc280ac, s)], '[local] ObjOshin approach: the cap per update times n = 60 x the step')
    ctx.capabilities.add('FRAME_STEP_VARIABLE')
    ctx.capabilities.add('DYNAMIC_RESOLUTION')
    ctx.capabilities.add('RENDER_SCALE_ABOVE_ONE')   # the launcher: scales of 1.0 or less keep the game's sizes (scale() above), so the render scale starts at 1.0
    ctx.capabilities.add('RESOLUTION_DOCKED')        # the launcher: render scale and dynamic resolution change the docked sizes only (handheld keeps the game's)
    ctx.render_scale = 3.1   # the largest scale the stubs take (5952x3348): from 3.11 on the render-target pool's size no longer fits the game's 32 bits


FRAME_STEP = {'909e904af78ac1b8deefe97ab2ccdb51': render_size}
BINDING.append({'what': 'render size by the host render scale', 'now': 'build', 'goal': 'build', 'purpose': 'rendering',
                'why': 'six 1920x1080 constants of this build; a local experiment, kept to the build it was checked on'})
BINDING.append({'what': 'game clock from measured frame intervals and no skipped drawing (DM_VARIABLE_STEP)', 'now': 'build', 'goal': 'build', 'purpose': 'frame rate',
                'why': "the game clock's mode test and the frame pacer's step store at fixed places of this build"})
BINDING.append({'what': 'animation frames and effect frame rate follow the update\'s step', 'now': 'build', 'goal': 'build', 'purpose': 'frame rate',
                'why': "nn::g3d's frame advance (six copies, inlined and out of line) and the effect manager's seven nn::vfx Calculate calls at fixed places of this build"})
BINDING.append({'what': 'per-update timers and the root-motion look-ahead follow the update\'s step', 'now': 'build', 'goal': 'build', 'purpose': 'frame rate',
                'why': 'loads of the 1/60 and 1/30 constants at six fixed places of this build and the root-motion look-ahead multiply at main+0x10334f8'})
BINDING.append({'what': 'the camera\'s approach and parameter fractions follow the update\'s step', 'now': 'build', 'goal': 'build', 'purpose': 'frame rate',
                'why': 'the follow component main+0xc2120 and its parameter step main+0xc3190 of this build, and the powf import at main+0x1431990'})
BINDING.append({'what': 'actor states\' per-update approach fractions follow the update\'s step', 'now': 'build', 'goal': 'build', 'purpose': 'frame rate',
                'why': 'thirteen fraction sites and one per-update cap (main+0x18e578 to main+0xe86b28) of this build and the powf import at main+0x1431990'})
