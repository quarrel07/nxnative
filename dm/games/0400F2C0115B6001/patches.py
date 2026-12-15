# The Legend of Zelda: Tears of the Kingdom – Nintendo Switch 2 Edition (0400F2C0115B6001): the rewriter's patches of this game's own builds.
# dm/tools/patch_nso.py loads every profile's patches.py; MATCH_FRAME_STEP as described there ("Registered patches").
#
# [local experiment, not from upstream nxnative] 3D render size by the host's render scale (DM_RENDER_SCALE, state +0x10, written by the loader), as the Switch 1
# profile (0100F2C0115B6000) does for 1.4.x. The view render size function (1.4.3 main+0x868214) sizes each view: screen size x the view's own scale (view +0x3c30/+0x3c34)
# x the dynamic-resolution multiplier (+0x28 of the resolution object, applied at +0x868378), clamped to 8..16384 and floored to the view's alignment.
#   view size: both extents x the render scale, right before the clamp (s6, w8 and the flags are dead there: s6 becomes 8.0, x8 is reloaded).
#   dynamic resolution: any scale but 1.0 replaces the multiplier with 1, so the size is fixed at screen x view scale x render scale.
# 1.0, or none written, is bit-exact the game's own (x 1.0, and the game's dynamic multiplier). The other path (+0x930 flag) calls a function that returns 0 in this build.
from nso_asm import ADRP, B
from nso_match import MatchError
import struct

view, dyn = 0x8682b4, 0x868378   # 1.4.3 (v0)
# [local 4K output experiment] The scene's two screen-sized targets, set in one block of the scene app's init (1.4.3 main+0xd53b10), as in Ocarina of Time's
# profile (scene app init +0x164..+0x174): +0xb68 the output (2560x1440, which the swapchain's 3840x2160 is cropped to) and +0xb70 the 3D canvas (1920x1080).
# Both become 3840x2160.
out = 0xd53b10
out_expect = {0x0: 'd280f00b',    # mov x11,#0x780      canvas width 1920
              0xc: 'd2814009',    # mov x9,#0xa00       output width 2560
              0x1c: 'f2c0870b',   # movk x11,#0x438,lsl #32   canvas height 1080
              0x2c: 'f2c0b409'}   # movk x9,#0x5a0,lsl #32    output height 1440
out_new = {0x0: 0xd281e00b, 0xc: 0xd281e009, 0x1c: 0xf2c10e0b, 0x2c: 0xf2c10e09}   # 3840 / 2160 each
expect = {
    view: ['52a8d008',    # mov w8,#0x46800000 (16384.0)
           '1e240840',    # fmul s0,s2,s4        width x view scale
           '1e241006',    # fmov s6,#8.0
           '1e270104',    # fmov s4,w8
           '1e250861'],   # fmul s1,s3,s5        height x view scale
    dyn: ['bd402906',     # ldr s6,[x8,#0x28]    the dynamic multiplier
          '1e260884',     # fmul s4,s4,s6
          '1e2608a5',     # fmul s5,s5,s6
          '17ffffbf'],    # b 0x868280
}


def _word(img, a): return struct.unpack_from('<I', img, a)[0]


def locate(module):
    img = module.image
    for at, words in expect.items():
        got = [f'{_word(img, at + 4 * i):08x}' for i in range(len(words))]
        if got != words: raise MatchError(f'view render size at {at:#x} reads {" ".join(got)}')
    for off, w in out_expect.items():
        if f'{_word(img, out + off):08x}' != w: raise MatchError(f'scene output size at {out + off:#x} reads {_word(img, out + off):08x}')
    return view, 'v0'


def _le(words): return ''.join(struct.pack('<I', int(w, 16)).hex() for w in words)


def render_size(ctx):
    here, emit, site, put = ctx.here, ctx.emit, ctx.site, ctx.put
    o = ctx.base - view   # the addresses here are 1.4.3's; they move with the anchor locate found
    v, dy, ou = view + o, dyn + o, out + o
    site(v, _le(expect[view])); site(dy, _le(expect[dyn][:1]))

    s = here(); emit(ADRP(8, s, ctx.state))
    for w in (0xbd401106,   # ldr s6,[x8,#0x10]   render scale
              0x1e240840,   # fmul s0,s2,s4       (the game's)
              0x1e250861,   # fmul s1,s3,s5       (the game's)
              0x1e2020c8,   # fcmp s6,#0.0
              0x5400006d,   # b.le +12            none written, or NaN
              0x1e260800,   # fmul s0,s0,s6
              0x1e260821,   # fmul s1,s1,s6
              0x52a8d008,   # mov w8,#0x46800000  (the game's)
              0x1e270104,   # fmov s4,w8          (the game's)
              0x1e241006):  # fmov s6,#8.0        (the game's)
        emit(w)
    emit(B(here(), v + 5 * 4))
    put(v, [B(v, s)], '[local render scale] view render size x the host render scale (1.0 = original)')

    s = here(); emit(0xbd402906); emit(ADRP(8, here(), ctx.state))   # ldr s6,[x8,#0x28] (the game's); x8 is dead until main+0x86829c
    for w in (0xbd401107,   # ldr s7,[x8,#0x10]
              0x1e2e1010,   # fmov s16,#1.0
              0x1e3020e0,   # fcmp s7,s16
              0x54000080,   # b.eq +16            scale 1: the game's dynamic resolution
              0x1e2020e8,   # fcmp s7,#0.0
              0x5400004d,   # b.le +8             none written, or NaN
              0x1e204206):  # fmov s6,s16         a fixed scale: no dynamic multiplier
        emit(w)
    emit(B(here(), dy + 4))
    put(dy, [B(dy, s)], '[local render scale] dynamic resolution only at render scale 1.0')

    for off, w in out_expect.items():
        site(ou + off, _le([w]))
        put(ou + off, [out_new[off]], '[local 4K output experiment] scene output and 3D canvas 3840x2160')

    ctx.render_scale = 3


MATCH_FRAME_STEP = {'main': [
    {'name': 'render size from the host\'s render scale (local experiment)', 'locate': locate, 'stub': render_size, 'reviewed': ['v0']},
]}

# How general each patch is and could be (dm/tools/docs_patches.py "Binding", listed in docs/agents/game-patches.md)
BINDING = [
    {'what': "render size from the host's render scale, 3840x2160 output and 3D canvas (local experiment)", 'now': 'game', 'goal': 'game', 'purpose': 'rendering',
     'why': "the view size function and the scene's target sizes at fixed places of this build, each word checked before it is replaced; no build ID is asked for, but a build whose words differ gets no stub; a local experiment"},
]
