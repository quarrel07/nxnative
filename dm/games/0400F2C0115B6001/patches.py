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
# [local] Measured frame intervals (DM_VARIABLE_STEP=1 with DM_FPS_TARGET=60): both readers of the integer fps turn it into the game's step as 60 / fps (x 0.5 in the frame
# function's, x 0.5 or 1 by the frame object's +0x224 bit 0 in the second's). With a host ratio (state +0x300 low word: the frame's interval in 30 Hz units) the frame function latches
# it once a frame (+0x30c) and both readers take 30 / ratio as the fps, so the step is the time that passed; ratio 0 (integer steps, a movie, target 0) keeps the game's own.
# The clock manager (main+0x359660) keeps the step x 0.5 at +0x10; cloth and hair already multiply their 1/30 s clocks by it (main+0x50a468, +0x406a4c, +0x54bdd0), so they follow it.
read1_cvt, read2_cvt = 0x2c1dcf0, 0x358440
# The second reader hands the step to the physics settings (main+0x3585a8, then +0x35885c: seconds per frame at +0x24, its inverse at +0x28). Havok's solver (main+0x12e3540,
# +0x12f27a0) crashes within seconds when that step falls to a few ms or to 0 (frames an unpaced run produces, never a display): it is held to at least a 240 fps step (0.125).
phys_site = 0x3585a8
# Four integer fades add trunc(2.1 x clock +0x10) per frame, made for 30 Hz (the Switch 1 version's four, the same functions): under fractional steps the stub recovers the
# per-30 Hz increment and applies it over the 60 Hz ticks the frame crossed, as the Switch 1 profile does
fades = ((0x2a536c, 8), (0x9f682c, 8), (0x73b7b4, 10), (0x73b840, 10))
read_expect = {read1_cvt: '5e21d800',            # scvtf s0,s0   (s1 = 60.0 and x8, w9 live; s2-s7, x16, x17 free up to the next call)
               read1_cvt + 4: '1e201820',        # fdiv s0,s1,s0
               read2_cvt: '5e21d800',            # scvtf s0,s0   (s1 = 60.0, s2 = 1.0 live; s3-s7, x16, x17 free after the call at +0x358418)
               read2_cvt + 0x1c: '1e201820',     # fdiv s0,s1,s0
               phys_site: 'bd401280',            # ldr s0,[x20,#0x10]   (s1 is loaded again on both paths before it is read)
               **{at: f'{0x1e380000 | rd:08x}' for at, rd in fades}}   # fcvtzs wD,s0 (the functions use neither x16, x17 nor v31)
# [local 4K output experiment] The scene's two screen-sized targets, set in one block of the scene app's init (1.4.3 main+0xd53b10), as in Ocarina of Time's
# profile (scene app init +0x164..+0x174): +0xb68 the output (2560x1440, which the swapchain's 3840x2160 is cropped to) and +0xb70 the 3D canvas (1920x1080).
# Both become 3840x2160.
out = 0xd53b10
out_expect = {0x0: 'd280f00b',    # mov x11,#0x780      canvas width 1920
              0xc: 'd2814009',    # mov x9,#0xa00       output width 2560
              0x1c: 'f2c0870b',   # movk x11,#0x438,lsl #32   canvas height 1080
              0x2c: 'f2c0b409'}   # movk x9,#0x5a0,lsl #32    output height 1440
out_new = {0x0: 0xd281e00b, 0xc: 0xd281e009, 0x1c: 0xf2c10e0b, 0x2c: 0xf2c10e09}   # 3840 / 2160 each
# Dynamic resolution (DM_DYNAMIC_RESOLUTION, state +0x40, written by the loader). The game's update (1.4.3 main+0x6b8580) answers the scale of the level it picked (w0) and
# a status byte; on status 0 (a new level) the caller (main+0x6b71e4) stores scale x [+0xe14] / [+0xe10] at +0xe1c, which becomes every view's own scale (view +0x3c30 / +0x3c34,
# main+0x6b6eb8), and so the size the view size function (main+0x868214) gives the scene's drawn rect. With the switch off (the default, state +0x40 0) that scale is 1.0, the
# top level: the size the player chose holds. On, the game's own level. The fixed 0.5 / 0.625 scales the caller stores on its other path (main+0x6b78e4, bits 0x30 of +0xdf4) are the game's.
drs_site = 0x6b71e4
drs_expect = {drs_site: '1e270000',         # fmov s0,w0   the level's scale
              drs_site + 0x18: 'bd0e1e60'}  # str s0,[x19,#0xe1c]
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
    for at, w in {**step_expect, **read_expect, **drs_expect}.items():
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

    # measured frame intervals: each update of the game takes the time that passed since its previous one from the host's running total (+0x310, 30 Hz units; its own
    # mark at +0x318): the game updates less often than it presents (about 58 times a second at 81 presents), and a per-present sample lost the presents between updates.
    # The step is held to 1/240 s to 250 ms (a longer gap, a pause or a load, steps one 60 fps frame and drops the rest, as the host's own reset). It latches the step for the
    # other clocks (+0x30c) with (60 Hz ticks crossed << 1) | the parity of the tick count it started on for the fades (+0x308, one aligned store of both), and adds its
    # seconds to the game-time counter (+0x18, f64, read by the host's frame record). The host's sample at +0x300 being 0 means integer steps: +0x30c cleared, the game's own step
    r1, r2 = read1_cvt + o, read2_cvt + o
    site(r1, _le([read_expect[read1_cvt]])); site(r2, _le([read_expect[read2_cvt]]))
    s = here(); emit(0x5e21d800); emit(ADRP(16, here(), ctx.state))   # scvtf s0,s0 (the game's)
    for w in (0xb9400211, 0x340004f1,                          # ldr w17,[x16]; cbz w17,back            target 0: the game's own
              0xb9430211, 0x34000491,                          # ldr w17,[x16,#0x300]; cbz w17,off      no measured intervals
              0xfd418a05, 0xfd418e06, 0x1e6638a7,              # d5 = total; d6 = mark; d7 = total - mark
              0x1e681003, 0x1e6348e4, 0x1e63d003, 0x1e635884,  # d4 = clamp(d7, 0.125, 7.5)
              0x1e6c1002, 0x1e6320e0, 0x1e64cc44,              # over 7.5: d4 = 0.5
              0x1e6428c2, 0x1e62cca7, 0xfd018e07,              # d2 = mark + step; mark = over 7.5 ? total : d2
              0x1e622843, 0x1e654063, 0x1e6628c6, 0x1e6540c6,  # floor(2 x d2), floor(2 x old mark)
              0x7ee1b863, 0x7ee1b8c6, 0x7ee68463, 0x5f415463,  # ticks << 1
              0x5f7f54c6, 0x7f4104c6, 0x5ee68463,              # | old tick count & 1
              0x1e624082, 0x6e0c0443, 0xfd018603,              # s2 = step; +0x308 = ticks/parity, +0x30c = step
              0x1e67d003, 0x1e631884, 0xfd400e03, 0x1e642863, 0xfd000e03,   # game seconds += step / 30
              0x1e27d003, 0x1e221860,                          # fps = 30 / step
              0x14000002,                                      # b back
              0xb9030e1f):                                     # off: str wzr,[x16,#0x30c]
        emit(w)
    emit(B(here(), r1 + 4))                                    # back
    put(r1, [B(r1, s)], '[local] frame function: latch the measured frame interval; the step is 30 / ratio fps')
    s = here(); emit(0x5e21d800); emit(ADRP(16, here(), ctx.state))
    body = [0xb9430e11,  # ldr w17,[x16,#0x30c]
            'cbz',
            0x1e270223,  # fmov s3,w17
            0x1e27d004,  # fmov s4,#30.0
            0x1e231880]  # fdiv s0,s4,s3
    back = len(body)
    for k, w in enumerate(body): emit(0x34000011 | ((back - k) << 5) if w == 'cbz' else w)
    emit(B(here(), r2 + 4))
    put(r2, [B(r2, s)], '[local] second step reader: the latched measured interval')
    # the physics settings' step held to at least a 240 fps step (x 0.5 units: 0.125); fixed steps are never below 0.5
    ph = phys_site + o
    site(ph, _le([read_expect[phys_site]]))
    s = here(); emit(0xbd401280); emit(0x1e281001); emit(0x1e214800)   # ldr s0,[x20,#0x10]; fmov s1,#0.125; fmax s0,s0,s1
    emit(B(here(), ph + 4))
    put(ph, [B(ph, s)], '[local] physics step from the clock held to at least 1/240 s')
    # the integer fades: (ticks x n + (starting parity & n & 1)) / 2, n = the per-30 Hz increment recovered from the game's scaled operand (dm/games/0100F2C0115B6000/patches.py)
    for at, rd in fades:
        at += o; convert = 0x1e380000 | rd
        site(at, _le([read_expect[at - o]]))
        s = here(); emit(ADRP(16, here(), ctx.state))
        for w in (0xf9418610, 0xd360fe11, 0x34000151,  # ldr x16,[x16,#0x308]; lsr x17,x16,#32; cbz w17,original
                  0x1e27023f, 0x1e3f181f, 0x1e3803e0 | rd,  # fmov s31,w17; fdiv s31,s0,s31; fcvtzs wD,s31
                  0x53017e11,                     # lsr w17,w16,#1 (ticks from the same guest frame)
                  0x0a000210 | rd << 16, 0x12000210,  # w16 = starting parity & n & 1
                  0x1b114000 | rd << 5 | rd,      # madd wD,wD,w17,w16
                  0x13017c00 | rd << 5 | rd):     # asr wD,wD,#1
            emit(w)
        emit(B(here(), at + 4))
        emit(convert); emit(B(here(), at + 4))
        put(at, [B(at, s)], '[local] integer fade across the 60 Hz ticks the frame crossed')
    ctx.capabilities.add('FRAME_STEP_VARIABLE')

    # dynamic resolution: off (state +0x40 0) the scale is 1.0, the top level; on, the level the game picked (x16 and x17 are not live there)
    dr = drs_site + o
    site(dr, _le([drs_expect[drs_site]]))
    s = here(); emit(0x1e270000); emit(ADRP(16, here(), ctx.state))   # fmov s0,w0 (the game's)
    for w in (0xb9404211,     # ldr w17,[x16,#0x40]   DM_DYNAMIC_RESOLUTION
              0x35000051,     # cbnz w17,+2           on: the game's level
              0x1e2e1000):    # fmov s0,#1.0          off: the top level
        emit(w)
    emit(B(here(), dr + 4))
    put(dr, [B(dr, s)], '[local] dynamic resolution: the top level (1.0) unless DM_DYNAMIC_RESOLUTION is on (the game\'s own level)')
    ctx.capabilities.add('DYNAMIC_RESOLUTION')

    for off, w in out_expect.items():
        site(ou + off, _le([w]))
        put(ou + off, [out_new[off]], '[local 4K output experiment] scene output and 3D canvas 3840x2160')

    ctx.render_scale = 3


MATCH_FRAME_STEP = {'main': [
    {'name': 'render size and frame step (local)', 'locate': locate, 'stub': render_size, 'reviewed': ['v0']},
]}

# How general each patch is and could be (dm/tools/docs_patches.py "Binding", listed in docs/agents/game-patches.md)
BINDING = [
    {'what': 'frame step from the host, measured frame intervals, physics step floor and integer fades (local)', 'now': 'game', 'goal': 'game', 'purpose': 'frame rate',
     'why': "the game's frame-rate function, its two fps readers, the physics hand-off and four fades at fixed places of 1.4.3, each word checked before it is replaced; a build whose words differ gets no stub",
     'checked': '1.4.3 main: DM_FPS_TARGET 30 and 60 held 33.3 and 16.7 ms frames with game time at real time; measured intervals at caps 120 and 60 ran 180 s and 120 s with game time 1.000 and 0.999 of real time and no crash (headless)'},
    {'what': 'dynamic resolution held at its top level unless DM_DYNAMIC_RESOLUTION is on (local)', 'now': 'game', 'goal': 'game', 'purpose': 'rendering',
     'why': "the store of the dynamic-resolution level's scale after the game's update, at a fixed place of 1.4.3, each word checked before it is replaced; a build whose words differ gets no stub"},
    {'what': "render size from the host's render scale, 3840x2160 output and 3D canvas (local experiment)", 'now': 'game', 'goal': 'game', 'purpose': 'rendering',
     'why': "the view size function and the scene's target sizes at fixed places of this build, each word checked before it is replaced; no build ID is asked for, but a build whose words differ gets no stub; a local experiment"},
]
