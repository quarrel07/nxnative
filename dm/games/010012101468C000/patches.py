# Metroid Prime Remastered (010012101468C000): the rewriter's patches of this game's own builds. dm/tools/patch_nso.py loads every profile's patches.py;
# MATCH_FRAME_STEP as described there ("Registered patches").
#
# [local experiment, not from upstream nxnative] Render size by the host's render scale (DM_RENDER_SCALE, state +0x10, written by the loader).
# The game draws everything at one fixed size, docked 1600x900: COsContext::GetScreenWidth/GetScreenHeight (main+0x1248 / +0x1250) and the render-target helpers
# NRenderTargets::SAllocDim::FullResolution (1600x900) / QuarterResolution (800x450), plus copies of the size written straight into a few render passes. Every place that
# sizes something the GPU draws into is scaled; the places that use the screen size as the HUD's and gameplay's coordinate space (the GUI's ortho viewport, text panes,
# the HUD, inventory, visor goo, NRenderUtilMPT::GetViewport*, used by the orbit/targeting zones) keep 1600x900, so the HUD keeps its layout and is drawn at the larger size.
#   Scaled: IGraphicsContext::BuildContext (the docked size it hands the graphics context), CGameArchitecture's constructor and Update (the game's docked viewport),
#   FullResolution, QuarterResolution (half of the scaled full size), copy_opaque_depth_buffer_for_context, copy_opaque_color_buffer_for_context, the bloom pass sizes
#   (main+0x3a4990, called by CRenderPass_Bloom::RenderContribution), NRenderThermalVisor::init_frame, CGameRenderJob::ResolveContentFrameBuffer and
#   PrepareTransparentDepthFx, CRenderPass_PostFX::SetupSpareLDRTarget, CGuiMorphSpriteSceneNode's full-screen target. The bloom and thermal visor blocks packed the
#   height into a 10-bit field (the compiler knew it was at most 900); their stubs pack all 32 bits.
# Each side is rounded to a multiple of 4. A scale of 1.0 or less, or none written, keeps the game's own sizes (the stubs then compute exactly what the game's code did).
# Handheld (1024x576) is not scaled.
# The game's own resolution drops are off while the host's scale is above 1.0, unless DM_DYNAMIC_RESOLUTION is on (state +0x40 1: the game's own answer at every scale): CGameRenderJob::RenderGamePass draws the 3D at sqrt(CDynamicResolutionControl::GetResolutionScale)
# of the target's height. 12 room packs ask for a fixed 0.7 to 0.9 of the pixels (performance hints; none asks for the load-driven mode), and so do power bombs, some visor
# effects, being frozen and room transitions: at 2.4, 0.7 is 3216x1808 instead of 3840x2160. Its one call then gets 1.0.
# Up to 3.0 (4800x2700); 2.4 = 3840x2160, 2.16 = 3456x1944, 1.6 = 2560x1440.
from nso_asm import ADRP, B, BL
from nso_match import MatchError
import struct

w0, h0 = 1600, 900

# Every word the stub replaces or relies on, as it reads in 1.0.0 (v0) main. A build whose words differ gets no stub (a red line) and the game's own sizes
expect = {
    'get width': (0x1248, ['5280c800', 'd65f03c0']),                  # COsContext::GetScreenWidth: mov w0,#1600; ret
    'get height': (0x1250, ['52807080', 'd65f03c0']),                 # COsContext::GetScreenHeight: mov w0,#900; ret
    'full': (0x11dfe0, ['d280c800', 'f2c07080', 'd65f03c0']),         # NRenderTargets::SAllocDim::FullResolution: mov x0,#1600; movk x0,#900,lsl #32; ret
    'quarter': (0x11dff0, ['d2806400', 'f2c03840', 'd65f03c0']),      # QuarterResolution: mov x0,#800; movk x0,#450,lsl #32; ret
    'depth copy': (0xf4634, ['d280c808', 'f2c07088']),                # copy_opaque_depth_buffer_for_context: mov x8,#1600; movk x8,#900,lsl #32
    'resolve content': (0xb31628, ['d280c808', 'f2c07088']),          # CGameRenderJob::ResolveContentFrameBuffer
    'transparent depth': (0xb3313c, ['d2806408', 'f2c03848']),        # CGameRenderJob::PrepareTransparentDepthFx (800x450)
    'spare ldr': (0xb4c59c, ['d280c808', 'f2c07088']),                # CRenderPass_PostFX::SetupSpareLDRTarget
    'morph sprite': (0xbe5c94, ['d280c808', 'f2c07088']),             # CGuiMorphSpriteSceneNode's full-screen target
    'color copy w': (0xf4d70, ['5280c800']),                          # copy_opaque_color_buffer_for_context: mov w0,#1600 (then bl)
    'color copy h': (0xf4d7c, ['52807080']),                          # mov w0,#900 (then bl)
    'bloom': (0x3a49cc, ['5280c808', '1ad40908', '52807089', '7119029f', '1a9f9508', '1ad40929', '710e129f', '1a9f9529', 'b20003ea', '910043e1', 'aa1303e0',
                         '2a1603e2', 'b3602528', 'a9012be8']),
    'thermal': (0xfb0e10, ['5280c809', '1ac82529', '7100291f', '5280708a', '1ac8254a', '91030260', '1a9f9529', '7100251f', '1a9f9548', 'b3602509', 'b20003e8']),
}
# bl GetScreenWidth / bl GetScreenHeight in the code that sizes what is drawn (the rest keep the HUD's 1600x900)
calls = [(0x1a5cc0, 'w'), (0x1a5cc8, 'h'),    # IGraphicsContext::BuildContext
         (0x3c6384, 'w'), (0x3c638c, 'h'), (0x3c6508, 'w'), (0x3c6510, 'h'),    # CGameArchitecture::CGameArchitecture
         (0x3c6f80, 'w'), (0x3c6f88, 'h')]    # CGameArchitecture::Update (docked)
dyn_call, dyn_get = 0xb30444, 0x3c08a0   # CGameRenderJob::RenderGamePass: bl CDynamicResolutionControl::GetResolutionScale


anchor = 0x1248   # COsContext::GetScreenWidth: the address locate reports, which the stub's addresses move with


def _bl(frm, to): return BL(frm, to)


def locate(module):
    img = module.image
    word = lambda a: struct.unpack_from('<I', img, a)[0]
    for name, (at, words) in expect.items():
        got = [f'{word(at + 4 * i):08x}' for i in range(len(words))]
        if got != words:   # expect holds each instruction word as a hex number
            raise MatchError(f'{name} at {at:#x} reads {" ".join(got)}')
    for at, which in calls:
        if word(at) != _bl(at, 0x1248 if which == 'w' else 0x1250): raise MatchError(f'no bl GetScreen{"Width" if which == "w" else "Height"} at {at:#x}')
    if word(dyn_call) != _bl(dyn_call, dyn_get): raise MatchError(f'no bl GetResolutionScale at {dyn_call:#x}')
    for name, (at, words) in clock_expect.items():
        got = [f'{word(at + 4 * i):08x}' for i in range(len(words))]
        if got != words: raise MatchError(f'{name} at {at:#x} reads {" ".join(got)}')
    return anchor, 'v0'


def _le(words): return ''.join(struct.pack('<I', int(w, 16)).hex() for w in words)


def render_size(ctx):
    here, emit, site, put = ctx.here, ctx.emit, ctx.site, ctx.put
    o = ctx.base - anchor   # the addresses here are 1.0.0's; they move with the anchor locate found

    def scale(d):   # wD = round(wD * scale / 4) * 4 when the host's scale is above 1.0; writes x17, s16, s17 and the flags
        s = here()
        emit(ADRP(17, s, ctx.state))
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

    mov = lambda d, v: 0x52800000 | v << 5 | d
    orr32 = lambda d, m: 0xaa008000 | m << 16 | d << 5 | d       # orr xD,xD,xM,lsl #32
    lsr1 = lambda d: 0x53017c00 | d << 5 | d

    def packed(d, half=False):   # xD = scaled 1600 | scaled 900 << 32 (each halved for 800x450); writes x16 too
        emit(mov(d, w0)); scale(d)
        emit(mov(16, h0)); scale(16)
        if half: emit(lsr1(d)); emit(lsr1(16))
        emit(orr32(d, 16))

    def at(name): return expect[name][0] + o
    def check(name): site(at(name), _le(expect[name][1]))

    # functions: scaled width / height for the render code's calls
    fw = here(); emit(mov(0, w0)); scale(0); emit(0xd65f03c0)
    fh = here(); emit(mov(0, h0)); scale(0); emit(0xd65f03c0)
    for a, which in calls:
        a += o
        site(a, struct.pack('<I', _bl(a, o + (0x1248 if which == 'w' else 0x1250))).hex())
        put(a, [_bl(a, fw if which == 'w' else fh)], f'[local render scale] bl GetScreen{"Width" if which == "w" else "Height"} -> the scaled size')

    # FullResolution / QuarterResolution (leaves: return straight to the caller)
    for name, half in (('full', False), ('quarter', True)):
        check(name); s = here(); packed(0, half); emit(0xd65f03c0)
        put(at(name), [B(at(name), s)], f'[local render scale] NRenderTargets::SAllocDim::{"Quarter" if half else "Full"}Resolution x the host\'s render scale')

    # inline packed sizes into x8, back past the movk (a bl follows before x16, x17, v16, v17 or the flags are read)
    for name, half in (('depth copy', False), ('resolve content', False), ('transparent depth', True), ('spare ldr', False), ('morph sprite', False)):
        check(name); s = here(); packed(8, half); emit(B(here(), at(name) + 8))
        put(at(name), [B(at(name), s)], f'[local render scale] {name}: render target size x the host\'s render scale')

    # copy_opaque_color_buffer_for_context: each mov w0 is followed by a bl
    for name, v in (('color copy w', w0), ('color copy h', h0)):
        check(name); s = here(); emit(mov(0, v)); scale(0); emit(B(here(), at(name) + 4))
        put(at(name), [B(at(name), s)], f'[local render scale] {name}: x the host\'s render scale')

    # bloom sizes: max(1, size / w20) each, as the game's (cmp w20,#size; csinc ..., ls), packed to 32 bits; the block's other moves repeated
    check('bloom'); s = here(); a = at('bloom')
    emit(mov(8, w0)); scale(8); emit(mov(9, h0)); scale(9)
    for w in (0x6b08029f, 0x1ad40908, 0x1a9f9508,   # cmp w20,w8; udiv w8,w8,w20; csinc w8,w8,wzr,ls
              0x6b09029f, 0x1ad40929, 0x1a9f9529,   # cmp w20,w9; udiv w9,w9,w20; csinc w9,w9,wzr,ls
              0xb20003ea, 0x910043e1, 0xaa1303e0, 0x2a1603e2,   # mov x10,#0x100000001; add x1,sp,#0x10; mov x0,x19; mov w2,w22 (the game's)
              orr32(8, 9)):
        emit(w)
    emit(B(here(), a + 13 * 4))
    put(a, [B(a, s)], '[local render scale] bloom pass sizes x the host\'s render scale (32-bit packed height)')

    # thermal visor: max(1, size >> w8) each (the game's clamps, shift above 31 -> 1), packed to 32 bits; add x0,x19,#0xc0 repeated
    check('thermal'); s = here(); a = at('thermal')
    emit(mov(9, w0)); scale(9); emit(mov(10, h0)); scale(10)
    for w in (0x1ac82529, 0x1ac8254a,   # lsr w9,w9,w8; lsr w10,w10,w8
              0x71007d1f, 0x1a9f9129, 0x1a9f914a,   # cmp w8,#31; csel w9,w9,wzr,ls; csel w10,w10,wzr,ls
              0x7100013f, 0x1a9f1529, 0x7100015f, 0x1a9f154a,   # at least 1 each
              0x91030260,   # add x0,x19,#0xc0 (the game's)
              orr32(9, 10)):
        emit(w)
    emit(B(here(), a + 10 * 4))
    put(a, [B(a, s)], '[local render scale] thermal visor target sizes x the host\'s render scale (32-bit packed height)')

    # the game's resolution drops: with DM_DYNAMIC_RESOLUTION on (state +0x40 1) the game's own answer at every scale; off (the default), 1.0 while the host's scale is above 1.0
    dc, dg = dyn_call + o, dyn_get + o
    site(dc, struct.pack('<I', _bl(dc, dg)).hex()); s = here()
    emit(ADRP(17, s, ctx.state))
    for w in (0xb9404230,     # ldr w16,[x17,#0x40]   DM_DYNAMIC_RESOLUTION
              0x350000b0,     # cbnz w16,+5           on: the game's own
              0xbd401230,     # ldr s16,[x17,#0x10]   the host's render scale
              0x1e2e1011,     # fmov s17,#1.0
              0x1e312200,     # fcmp s16,s17
              0x5400004c):    # b.gt +2               (none written or NaN: the game's own)
        emit(w)
    emit(B(here(), dg)); emit(0x1e2e1000); emit(0xd65f03c0)   # b GetResolutionScale | fmov s0,#1.0; ret
    put(dc, [BL(dc, s)], '[local render scale] the 3D at the full target size while scaled, unless DM_DYNAMIC_RESOLUTION is on (the game\'s own resolution drops)')
    ctx.capabilities.add('DYNAMIC_RESOLUTION')
    ctx.capabilities.add('DYNAMIC_RESOLUTION_ABOVE_ONE')   # the launcher: at 1.0 or less both positions give the game's own answer, so the switch is offered above 1.0 only
    ctx.capabilities.add('RENDER_SCALE_ABOVE_ONE')         # the launcher: scales of 1.0 or less keep the game's sizes, so the render scale starts at 1.0
    ctx.capabilities.add('RESOLUTION_DOCKED')              # the launcher: handheld (1024x576) is not scaled

    ctx.render_scale = 3   # the largest scale the stubs take (4800x2700)


# The game's clock (DM_VARIABLE_STEP). CGameArchitectureSupport::Update (main+0x3c81c8, once a frame) adds the time since its previous call, at most 1/60 s, to an
# accumulator (+0xa0) and then runs simulation ticks of the constant 1/60 s (w27, main+0x3c8304) while the accumulator holds one, at least one a call: BeginSimulationTick,
# CInputGenerator::Update, TimerTick (the step every game object's Think gets), the area loads, EndSimulationTick. So each frame is at least one 1/60 s tick: at 120 frames
# a second the game ran twice as fast, and below 60 in slow motion. GetSimulationTimeStep and GetTotalSimulationTimeStep (main+0x3c819c / +0x3c81ac, about 50 callers:
# velocity estimates, jump launch speeds, camera blends, the time dilation manager) return the same constant.
# With the host's measured intervals (state +0x300 nonzero; DM_VARIABLE_STEP=1 at a target of 60 or 120) each frame runs exactly one tick whose step is the time since the
# previous one, from the host's running total (+0x310, 30 Hz units; the mark at +0x318), held to 1/1920 s .. 250 ms (a longer gap, a pause or a load, is one 1/60 s step):
# w27 = the step and the accumulator 0, so the game's own loop runs once. The step is added to the game-time record (+0x18, seconds) and latched at +0x30c (x 30), and the
# two getters return it. Otherwise (+0x300 0: integer steps, a movie, target 0) w27 is the game's 1/60 s, the latch 0 and the getters the game's constant.
clock_at, clock_back = 0x3c8304, 0x3c8348        # mov w27,#0x8889; movk w27,#0x3c88,lsl #16 (then b 0x3c8348: the loop's first tick)
getters = (0x3c819c, 0x3c81ac)                    # GetSimulationTimeStep, GetTotalSimulationTimeStep: mov w8,#0x8889; movk; fmov s0,w8; ret
clock_expect = {
    'tick step': (clock_at, ['5291113b', '72a7911b', '1400000f']),
    'accumulator': (0x3c8340, ['bd00a28a']),                           # str s10,[x20,#0xa0] (the loop's remainder)
    'step getter': (getters[0], ['52911128', '72a79108', '1e270100', 'd65f03c0']),
    'total step getter': (getters[1], ['52911128', '72a79108', '1e270100', 'd65f03c0']),
    'timer tick': (0x3c8414, ['4ea91d20']),                            # mov v0.16b,v9.16b (s9 = w27) before CArchMsgParmTimerTick
    'pause timer': (0xfa1470, ['52911128', '72a79108']),               # CGameRenderJobMP1::RenderPauseScreenElements: w8 = 1/60, added to its timer +0x1728
    'pause nodes': (0xfa18b8, ['52911134', '72a79114']),               # w20 = 1/60, the step its loop hands each pause screen node (vtable +0x30)
}




def game_clock(ctx):
    here, emit, site, put = ctx.here, ctx.emit, ctx.site, ctx.put
    o = ctx.base - anchor   # 1.0.0's addresses, moved with the anchor locate found
    cbz = lambda t, frm, to: 0x34000000 | (((to - frm) >> 2) & 0x7ffff) << 5 | t
    a = clock_at + o
    site(a, _le(clock_expect['tick step'][1][:2]))
    s = here(); emit(ADRP(16, s, ctx.state))
    own = s + 4 * 30
    emit(0xb9400211); emit(cbz(17, here(), own))                 # ldr w17,[x16]; cbz w17,own          target 0: the game's own
    emit(0xb9430211); emit(cbz(17, here(), own))                 # ldr w17,[x16,#0x300]; cbz w17,own   no measured intervals
    for w in (0xfd418a05, 0xfd418e06, 0x1e6638a7,                # d5 = total; d6 = mark; d7 = total - mark
              0x1e681003, 0x1e630863,                            # d3 = 0.125 x 0.125 (1/1920 s)
              0x1e6348e4, 0x1e63d003, 0x1e635884,                # d4 = clamp(d7, 1/64, 7.5)
              0x1e6c1002, 0x1e6320e0, 0x1e64cc44,                # over 7.5: d4 = 0.5 (one 1/60 s step)
              0x1e6428c2, 0x1e62cca7, 0xfd018e07,                # mark = over 7.5 ? total : mark + step
              0x1e624080, 0xbd030e00,                            # s0 = step (30 Hz units); latch it at +0x30c
              0x1e27d003, 0x1e231800, 0x1e26001b,                # s0 = step / 30 (seconds); w27 = s0
              0x1e22c004, 0xfd400e03, 0x1e642863, 0xfd000e03,    # game seconds (+0x18) += s0
              0xb900a29f):                                       # str wzr,[x20,#0xa0]: the accumulator 0, one tick of w27
        emit(w)
    emit(B(here(), clock_back + o))
    assert here() == own, 'game clock stub: the cbz must land on own'
    for w in (0x5291113b, 0x72a7911b, 0xb9030e1f):               # own: w27 = 1/60 s (the game's); the latch 0
        emit(w)
    emit(B(here(), clock_back + o))
    put(a, [B(a, s), 0xd503201f], '[local] game clock: one tick of the measured frame interval from the host (DM_VARIABLE_STEP), else the game\'s 1/60 s ticks')
    for g in getters:
        g += o
        site(g, _le(['52911128']))
        s = here(); emit(ADRP(16, s, ctx.state))
        for w in (0xbd430e00, 0x1e202008, 0x540000a0,            # ldr s0,[x16,#0x30c] (the latched step x 30); fcmp s0,#0.0; b.eq own
                  0x52a83e11, 0x1e270230, 0x1e301800, 0xd65f03c0,  # s0 = latch / 30; ret
                  0x52911128):                                   # own: the game's mov w8,#0x8889
            emit(w)
        emit(B(here(), g + 4))
        put(g, [B(g, s)], '[local] simulation time step getter: the measured step latched by the game clock, else the game\'s 1/60 s')
    # The pause screen's drawing (CGameRenderJobMP1::RenderPauseScreenElements, once a presented frame while the pause screen shows) adds 1/60 s to its
    # timer (+0x1728) and hands 1/60 s to each of its scene nodes, so at 120 its animation ran twice as fast. Both take the latched step (1/60 s when none).
    for name, d in (('pause timer', 8), ('pause nodes', 20)):
        a = clock_expect[name][0] + o
        site(a, _le(clock_expect[name][1]))
        s = here(); emit(ADRP(16, s, ctx.state))
        for w in (0xb9430e11, 0x340000f1,                        # ldr w17,[x16,#0x30c]; cbz w17,own (no latched step)
                  0x1e270230, 0x52a83e11, 0x1e270231,            # s16 = the latch; s17 = 30.0
                  0x1e311a10, 0x1e260200 | d):                   # s16 = the step in seconds; wD = s16
            emit(w)
        emit(B(here(), a + 8))
        emit(0x52911120 | d); emit(0x72a79100 | d)              # own: wD = 1/60 s, the game's
        emit(B(here(), a + 8))
        put(a, [B(a, s), 0xd503201f], f'[local] pause screen {"timer" if d == 8 else "nodes"}: the latched step, else the game\'s 1/60 s')
    ctx.capabilities.add('FRAME_STEP_VARIABLE')
    # The launcher: whole-vsync steps leave the game's ticks of 1/60 s, at most one a frame's time, so a 30 fps cap runs the game at half speed: no 30 fps choice
    ctx.capabilities.add('FRAME_STEP_NO_30')


def render_step(ctx):   # one frame step rule a module: the render size and the clock
    render_size(ctx)
    game_clock(ctx)


MATCH_FRAME_STEP = {'main': [
    {'name': 'render size from the host\'s render scale (local experiment) and the game clock from measured frame intervals', 'locate': locate, 'stub': render_step,
     'reviewed': ['v0']},
]}

# How general each patch is and could be (dm/tools/docs_patches.py "Binding", listed in docs/agents/game-patches.md)
BINDING = [
    {'what': "render size from the host's render scale (local experiment)", 'now': 'game', 'goal': 'game', 'purpose': 'rendering',
     'why': "the 1600x900 docked size is a constant at fixed places of this build, each word checked before it is replaced; no build ID is asked for, but a build whose words differ gets no stub; a local experiment"},
]
BINDING.append({'what': 'game clock from measured frame intervals (DM_VARIABLE_STEP)', 'now': 'game', 'goal': 'game', 'purpose': 'frame rate',
                'why': "CGameArchitectureSupport::Update's tick step and the two simulation step getters at fixed places of this build, each word checked before it is replaced"})
