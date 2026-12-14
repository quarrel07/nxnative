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
# The docked 3D size, which the game keeps below the output by its dynamic-resolution level, becomes the scaled output size (see "The 3D size").
# Each side is rounded to a multiple of 4. A scale of 1.0 or less, or none written, keeps the game's own sizes.
# Up to 3.0 (5760x3240); 2.0 = 3840x2160, 1.5 = 2880x1620.
from nso_asm import ADRP, B
import struct

W0, H0 = 1920, 1080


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
        emit(mov(d, W0)); scale(d)
        if floats: [emit(w) for w in tofloat(d)]
        emit(mov(16, H0)); scale(16)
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
         lambda: (emit(mov(1, W0)), scale(1), emit(mov(2, H0)), scale(2)))
    # four full-screen textures: w0 = w2 = 1920, w1 = x3 = 1080, then the game's bl
    for at in (0x913a10, 0x913a68, 0x913ab0, 0x913af8):
        stub(at, [0x52808701, 0x32190fe0, 0x32190fe2, 0xaa0103e3], at + 16, 'full-screen texture size x the host\'s render scale',
             lambda: (emit(mov(0, W0)), scale(0), emit(mov(1, H0)), scale(1), emit(0x2a0003e2), emit(0xaa0103e3)))   # mov w2,w0; mov x3,x1

    # The 3D size. The game draws its 3D below the size it outputs, by a dynamic-resolution level: main+0x1023ce0 (graphics system, level, its 3D targets)
    # works out height = 1080 - 36 x level and width = height x 16/9, stores them as the docked 3D size (+0x6e40/+0x6e44, level at +0x6e4c) when the
    # mode at +0x56a8 is docked (else the handheld one, +0x6e38/+0x6e3c), then resizes every 3D target to it (each clamps to the size it was made at,
    # main+0x1026ee0). Docked it runs with level 8: 1408x792, the size every 3D target was traced being created at (DM_NVN_SIZECALL, 2.0 run).
    # Above a scale of 1.0 the docked 3D size is the scaled output size, 1920x1080 x the host's render scale (2.0: 3840x2160), so the 3D is drawn at
    # the full output resolution; handheld and a scale of 1.0 or less keep the game's sizes. mov w11,#0x6e4c at main+0x1023d5c (docked branch,
    # w10 = width, w8 = height) branches to the stub, which runs it and comes back to main+0x1023d60.
    def above_one(n, body):   # runs body (n words) only when the host's scale is above 1.0 (writes x17, s16, s17 and the flags)
        emit(ADRP(17, here(), ctx.state))
        for w in (0xbd401230, 0x1e2e1011, 0x1e312200):   # ldr s16,[x17,#0x10]; fmov s17,#1.0; fcmp s16,s17
            emit(w)
        ble = here(); emit(0x5400000d | (n + 1) << 5)    # b.le past the body
        body()
        assert here() - ble == (n + 1) * 4, 'docked 3D size stub: b.le must land right after the body'

    stub(0x1023d5c, [0x528dc98b], 0x1023d60, 'docked 3D size (dynamic-resolution level) -> the scaled output size',
         lambda: (above_one(24, lambda: (emit(mov(10, W0)), scale(10), emit(mov(8, H0)), scale(8))), emit(0x528dc98b)))
    # The setup step main+0xab00 writes the first docked 3D size (1408x792, +0x6e40) before any level is set: the same size, so it matches.
    # mov x8,#1408 at main+0xab44 branches to the stub, which comes back to the game's adrp at main+0xab48; its movk x8,#792,lsl #32 at main+0xab50
    # becomes a nop (the stub makes all of x8)
    site(0xab50, _le([0xf2c06308]))
    stub(0xab44, [0xd280b008], 0xab48, 'first docked 3D size (1408x792) -> the scaled output size',
         lambda: (emit(0xd280b008), emit(0xf2c06308), above_one(25, lambda: packed(8))))   # mov x8,#1408; movk x8,#792,lsl #32
    put(0xab50, [0xd503201f], '[local render scale] the stub makes the first docked 3D size: nop')

    ctx.render_scale = 3   # the largest scale the stubs take (5760x3240)


FRAME_STEP = {'909e904af78ac1b8deefe97ab2ccdb51': render_size}
BINDING.append({'what': 'render size by the host render scale', 'now': 'build', 'goal': 'build', 'purpose': 'local experiment',
                'why': 'six 1920x1080 constants of this build; a local experiment, kept to the build it was checked on'})
