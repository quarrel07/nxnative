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
# [local] Frame step, as the Switch 1 profile's (0100F2C0115B6000) for 1.4.x: the game's frame-rate function (1.4.3 main+0x2c1e114, called only from the frame function main+0x2c1dc98,
# the one caller of nn::oe::TryPopNotificationMessage) picks a present interval between [timing +0] and [timing +4] from the frame work and GPU times and stores 60 / interval at
# timing +0x50, which the game's two readers (main+0x2c1dcd8, main+0x35842c) turn into its step. Switch 2's timing object sits at +0x250 of the frame object (Switch 1: +0x200).
# With a host target (DM_FPS_TARGET 30 or 60, state +0) and a step decided (state +0x20, whole vsyncs) the function stores 60 / step and returns; target 0, or no step decided yet,
# runs the game's own logic. Whole steps only: the integer readers need no change.
step, step_site, step_epilogue = 0x2c1e114, 0x2c1e130, 0x2c1e220
step_expect = {step_site: '39416009',          # ldrb w9,[x0,#0x58]
               step_epilogue: 'a9454ff4',      # ldp x20,x19,[sp,#0x50]
               step_epilogue + 0x10: '910183ff',   # add sp,sp,#0x60
               step_epilogue + 0x14: 'd65f0fff',   # retab
               0x2c1dcd4: '94000110',          # bl step (the frame function's only call of it)
               0x2c1dcd8: 'bd42a260',          # ldr s0,[x19,#0x2a0]  integer fps (timing +0x50)
               0x2c1e1ec: 'b9005282'}          # str w2,[x20,#0x50]   60 / interval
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
    for at, w in step_expect.items():
        if f'{_word(img, at):08x}' != w: raise MatchError(f'frame step at {at:#x} reads {_word(img, at):08x}')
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

    # frame step: replaces ldrb w9,[x0,#0x58], the first instruction after the prologue (x16, x4, x5, w2 and s0 are not live there: the function takes x0 and x1)
    st, sp_, ep = step + o, step_site + o, step_epilogue + o
    site(sp_, _le([step_expect[step_site]]))
    s = here(); emit(ADRP(16, s, ctx.state))
    body = [0xbd400200,    # ldr s0,[x16]           target fps
            0x1e202008,    # fcmp s0,#0.0
            None,          # b.eq off               target 0: the game's own logic
            0xb9402202,    # ldr w2,[x16,#0x20]     step in vsyncs
            None,          # cbz w2,off             not decided yet: the game's own logic
            0x52800785,    # mov w5,#60
            0x1ac208a5,    # udiv w5,w5,w2
            0xb9005005,    # str w5,[x0,#0x50]      integer fps = 60 / step
            0xf9401a04,    # ldr x4,[x16,#0x30]
            0x8b224084,    # add x4,x4,w2,uxtw
            0xf9001a04]    # str x4,[x16,#0x30]     vsyncs stepped
    off_i = len(body) + 1   # after the body and the branch to the epilogue
    body[2] = 0x54000000 | ((off_i - 2) << 5)          # b.eq off
    body[4] = 0x34000002 | ((off_i - 4) << 5)          # cbz w2,off
    for w in body: emit(w)
    emit(B(here(), ep))                                # the game's epilogue
    emit(0x39416009); emit(B(here(), sp_ + 4))         # off: ldrb w9,[x0,#0x58]; back
    put(sp_, [B(sp_, s)], '[local] frame step from the host in whole vsyncs (state page target fps; 0 = the game\'s own interval logic)')

    for off, w in out_expect.items():
        site(ou + off, _le([w]))
        put(ou + off, [out_new[off]], '[local 4K output experiment] scene output and 3D canvas 3840x2160')

    ctx.render_scale = 3


MATCH_FRAME_STEP = {'main': [
    {'name': 'render size and frame step (local)', 'locate': locate, 'stub': render_size, 'reviewed': ['v0']},
]}

# How general each patch is and could be (dm/tools/docs_patches.py "Binding", listed in docs/agents/game-patches.md)
BINDING = [
    {'what': "render size from the host's render scale, 3840x2160 output and 3D canvas (local experiment)", 'now': 'game', 'goal': 'game', 'purpose': 'rendering',
     'why': "the view size function and the scene's target sizes at fixed places of this build, each word checked before it is replaced; no build ID is asked for, but a build whose words differ gets no stub; a local experiment"},
]
