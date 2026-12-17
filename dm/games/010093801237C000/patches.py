# Metroid Dread (010093801237C000): the rewriter's patches of this game's own builds. dm/tools/patch_nso.py loads every profile's patches.py;
# FRAME_STEP as described there ("Registered patches").
#
# [local experiment, not from upstream nxnative] Render size by the host's render scale (DM_RENDER_SCALE, state +0x10, written by the loader).
# The game keeps its screen size in two words of its own data, 1600x900 (main+0x1a1be18 / +0x1a1be1c), which nothing writes. It reads them through four small getters
# (main+0x132970 / +0x132980 and their twins main+0x1329b0 / +0x1329c0; every other reader goes through these). Their callers size the swap chain's textures
# (main+0x1590a0), the window crop (main+0x1c7e7c, +0x1cc484; the game's own dynamic resolution float at main+0x1a1e75c multiplies them) and the render targets. The game
# already handles a screen above 1600x900: its HUD code compares the width with 1601 and the height with 901 and scales by width / 1600 and height / 900 (main+0x11fa1cc).
# The game's UI also reads these getters (its canvas size, main+0x11b34c4; pixel to screen conversions, main+0xe8f81c, +0xe968e4, +0x11e1440, +0x11e1e2c;
# the HUD's large-screen scaling, main+0x11fa1cc): with the scaled size every UI element kept its pixel size on a 2.4x larger canvas (tiny UI). So, as in
# Metroid Prime Remastered, only the renderer's calls are scaled: the 90 bl to the getters' thunks below main+0x230000 (the graphics engine: swap chain,
# crop, render targets, passes, and two texel-size helpers) call scaled getters instead; the UI's 14 calls keep the game's 1600x900, and the UI is drawn
# into the larger targets at its own layout.
# Each side is rounded to a multiple of 4. A scale of 1.0 or less, or none written, keeps the game's own sizes (the stubs then return exactly what the game's getters did).
# Up to 3.0 (4800x2700); 2.4 = 3840x2160, 1.6 = 2560x1440.
from nso_asm import ADRP, B, BL, LDRX, ADDR

build = '646761f643afebb379edd5e6a5151af2'   # 2.1.0 (v327680) main

thunk_w, thunk_h = 0x132f80, 0x132f90   # b to the width / height getter (main+0x132970 / +0x132980)
twin_w, twin_h = 0x132fc0, 0x132fd0     # b to their twins (main+0x1329b0 / +0x1329c0), which read the same words
got_w, got_h = 0x1cc3db8, 0x1cc3dc0     # the words that hold the addresses of the width and height
# The renderer's calls (bl to a thunk), all below main+0x230000; the UI's calls are at main+0xe8f81c and above
calls_w = [0x768d0, 0x150cc0, 0x1590a0, 0x1590ec, 0x159190, 0x1592a0, 0x1592c8, 0x1c7e7c, 0x1c9584, 0x1c958c, 0x1c95ac, 0x1c95b4, 0x1c95c0, 0x1c95c8,
           0x1c9608, 0x1ca5c4, 0x1ca5e4, 0x1cc484, 0x1cca50, 0x1d55a4, 0x1d710c, 0x1d8364, 0x1d8618, 0x1d87c4, 0x1d8a24, 0x1d8aa4, 0x1d8af4, 0x1d8ed0,
           0x1d9924, 0x1dbf38, 0x1dc17c, 0x1dcbdc, 0x1dedf8, 0x1e03e0, 0x1e84dc, 0x1e8510, 0x1fc0e4, 0x1fc9f0, 0x1ffcbc, 0x1ffd14, 0x1ffd1c, 0x1ffd2c,
           0x1ffda4, 0x1ffdc0, 0x1ffdc8, 0x21960c, 0x219758]
calls_h = [0x76900, 0x150cc8, 0x1590a8, 0x1590f4, 0x159198, 0x1592b4, 0x1592d0, 0x1c7e90, 0x1c9588, 0x1c959c, 0x1c95dc, 0x1c95e4, 0x1c95f0, 0x1c95f8,
           0x1c9620, 0x1cc49c, 0x1cca58, 0x1d55ac, 0x1d711c, 0x1d836c, 0x1d8630, 0x1d87cc, 0x1d8a2c, 0x1d8ab0, 0x1d8afc, 0x1d8ed8, 0x1d9934, 0x1dbf4c,
           0x1dc184, 0x1dcbe4, 0x1dee08, 0x1e03e8, 0x1e84f0, 0x1e8518, 0x1fc0ec, 0x1fc9f8, 0x1ffccc, 0x1ffd34, 0x1ffd80, 0x1ffd90, 0x1ffde4, 0x219624,
           0x219794]
# The calls above that go through the twins' thunks
twin_calls = {0x768d0, 0x150cc0, 0x1592a0, 0x1c9584, 0x1c95ac, 0x1c95c0, 0x1c9608, 0x1ca5c4, 0x1ca5e4, 0x1cca50, 0x1d710c, 0x1dbf38, 0x1e8510, 0x1ffcbc,
              0x1ffd14, 0x1ffda4, 0x1ffdc0, 0x1ffdc8,
              0x76900, 0x150cc8, 0x1592b4, 0x1c9588, 0x1c95dc, 0x1c95f0, 0x1c9620, 0x1cca58, 0x1d711c, 0x1dbf4c, 0x1ffd80, 0x1ffd90, 0x1ffde4}


def _le(hexwords): return ''.join(bytes.fromhex(hexwords[i:i + 8])[::-1].hex() for i in range(0, len(hexwords), 8))


def render_size(ctx):
    here, emit = ctx.here, ctx.emit

    def getter(got):   # w0 = the game's word x the host's scale, rounded to a multiple of 4 (1.0 or less: the game's); writes x8, x17, s16, s17
        s = here()
        emit(ADRP(8, here(), got)); emit(LDRX(8, 8, (got & 0xfff) // 8)); emit(0xb9400100)   # ldr x8,[x8,#got]; ldr w0,[x8]
        emit(ADRP(17, here(), ctx.state))
        for w in (0xbd401230,   # ldr s16,[x17,#0x10]   the host's render scale
                  0x1e2e1011,   # fmov s17,#1.0
                  0x1e312200,   # fcmp s16,s17
                  0x540000ed,   # b.le +7               1.0 or less, none written or NaN: the game's own
                  0x1e230011,   # ucvtf s17,w0
                  0x1e300a31,   # fmul s17,s17,s16
                  0x1e2a1010,   # fmov s16,#0.25
                  0x1e300a31,   # fmul s17,s17,s16
                  0x1e200220,   # fcvtns w0,s17
                  0x531e7400,   # lsl w0,w0,#2
                  0xd65f03c0):  # ret
            emit(w)
        return s

    fw, fh = getter(got_w), getter(got_h)
    for calls, thunk, twin, f, which in ((calls_w, thunk_w, twin_w, fw, 'width'), (calls_h, thunk_h, twin_h, fh, 'height')):
        for at in calls:
            to = twin if at in twin_calls else thunk
            ctx.site(at, _le(f'{BL(at, to):08x}'))
            ctx.put(at, [BL(at, f)], f'[local render scale] renderer\'s screen {which} -> the game\'s {which} x the host\'s render scale')

    # The render targets' memory pool: the game allocates one fixed pool of 0xd001000 bytes (208 MB, main+0x153530; flags 0xa1) and places its render targets in it
    # itself. Sized for 1600x900, it holds six 3840x2160 targets; the seventh gets no memory (the game's placement returns offset 0: a texture at 0x200, then a black
    # screen or a crash). The pool grows with the square of the scale (2.4: about 1.2 GB), rounded up to 4 KB; the game's heap grows with game.tsv's app_pool.
    at = 0x153530
    ctx.site(at, _le('5282001572a1a015'))   # mov w21,#0x1000; movk w21,#0xd00,lsl #16
    s = here()
    emit(0x52820015); emit(0x72a1a015)      # the game's 0xd001000
    emit(ADRP(17, here(), ctx.state))
    for w in (0xbd401230,   # ldr s16,[x17,#0x10]   the host's render scale
              0x1e2e1011,   # fmov s17,#1.0
              0x1e312200,   # fcmp s16,s17
              0x540000ed,   # b.le +7               1.0 or less, none written or NaN: the game's own
              0x1e2302b1,   # ucvtf s17,w21
              0x1e300a31,   # fmul s17,s17,s16
              0x1e300a31,   # fmul s17,s17,s16      x scale squared
              0x1e390235,   # fcvtzu w21,s17
              0x110006b5 | 1 << 22,   # add w21,w21,#1,lsl #12
              0x12144eb5):  # and w21,w21,#0xfffff000
        emit(w)
    emit(B(here(), at + 8))
    ctx.put(at, [B(at, s)], '[local render scale] render target memory pool (208 MB) x the square of the host\'s render scale')

    # Where the larger pool comes from: the game's own allocator for its GPU pools (an mspace in main's bss, the 300 MB, 1008 MB and 208 MB pools) has about
    # 136 MB left, so a larger pool fails there (a null pool: a crash in the mspace's set-up). At startup the game takes its whole heap as one memory block
    # (main+0x132544: SetMemoryHeapSize(total - used), AllocateMemoryBlock of all of it, the block's address in the word main+0x1cc3d58 points to) and builds its
    # allocators in the first 0x4e700000 bytes only. The Switch's heap was 0x58800000 bytes; game.tsv gives 2 GB more, which nothing of the game's uses. Above a
    # scale of 1.0, the pool's allocation (bl main+0x829f0 at main+0x153544) returns heap block + 0x58800000 instead: the 2 GB past the Switch's heap, up to
    # 3.0 (1.83 GB). At 1.0 or less it calls the game's allocator as before
    call = 0x153544
    ctx.site(call, _le(f'{BL(call, 0x829f0):08x}'))
    s = here()
    emit(ADRP(17, here(), ctx.state))
    for w in (0xbd401230, 0x1e2e1011, 0x1e312200,   # ldr s16,[x17,#0x10]; fmov s17,#1.0; fcmp s16,s17
              0x540000ed):                         # b.le +7: the game's allocator
        emit(w)
    emit(ADRP(0, here(), 0x1cc3d58)); emit(LDRX(0, 0, 0xd58 // 8))   # x0 = the word that holds the heap block's address
    emit(LDRX(0, 0, 0))                                                # x0 = the heap block
    emit(0xd2ab1011)                                                   # mov x17,#0x58800000   the Switch's heap size
    emit(ADDR(0, 0, 17)); emit(0xd65f03c0)                             # add x0,x0,x17; ret
    emit(B(here(), 0x829f0))                                           # the game's allocator (a tail call: lr is the game's)
    ctx.put(call, [BL(call, s)], '[local render scale] render target pool from the heap past the Switch\'s size when scaled')

    # The map (the minimap and the map screen) is drawn into five targets of its own, always 1280x720 (main+0x1e14a4), and then stretched over the screen: at 2.4 each of
    # its pixels covered 3x3. Above a scale of 1.0 they are as large as the screen: x 1.25 x the scale (1600x900 x the scale). Scaled with them: the two places that
    # set their viewport, and the map's scissors, which the game works out in 1280x720 (four calls of main+0x15a090 and one of main+0x14d17c)
    def scaled(d, size=True):   # wD = wD x 1.25 x the scale above 1.0 (a size: rounded to a multiple of 4, as the screen's); writes x17, s16, s17 and the flags
        emit(ADRP(17, here(), ctx.state))
        for w in (0xbd401230,                       # ldr s16,[x17,#0x10]   the host's render scale
                  0x1e2e1011,                       # fmov s17,#1.0
                  0x1e312200,                       # fcmp s16,s17
                  0x540000ed,                       # b.le +7               the game's own
                  0x1e220011 | d << 5,              # scvtf s17,wD          (a scissor's corner can be -2)
                  0x1e300a31,                       # fmul s17,s17,s16
                  0x1e2a9010 if size else 0x1e2e9010,   # fmov s16,#0.3125 (1.25 / 4) | #1.25
                  0x1e300a31,                       # fmul s17,s17,s16
                  0x1e200220 | d,                   # fcvtns wD,s17
                  0x531e7400 | d << 5 | d if size else 0xd503201f):   # lsl wD,wD,#2 | nop
            emit(w)

    mov = lambda d, v: 0x52800000 | v << 5 | d
    at = 0x1e14c8
    ctx.site(at, _le('5280a01452805a15')); s = here()   # mov w20,#1280; mov w21,#720
    emit(mov(20, 1280)); scaled(20); emit(mov(21, 720)); scaled(21); emit(B(here(), at + 8))
    ctx.put(at, [B(at, s)], '[local render scale] the map\'s render targets as large as the scaled screen')
    for at, d, words in ((0x1e15d0, 10, 'd280a00af2c05a0a'), (0x1e1aac, 8, None)):   # xD = 1280 | 720 << 32
        back = at + 8 if words else at + 4          # the second one's movk is two instructions further: it is done here and repeats the same value there
        if words: ctx.site(at, _le(words))
        else: ctx.site(at, _le('d280a008')); ctx.site(at + 12, _le('f2c05a08'))
        s = here()
        emit(mov(d, 1280)); scaled(d); emit(mov(16, 720)); scaled(16)
        emit(0xaa008000 | 16 << 16 | d << 5 | d)    # orr xD,xD,x16,lsl #32
        emit(B(here(), back))
        ctx.put(at, [B(at, s)], '[local render scale] the map\'s viewport')
        if not words: ctx.put(at + 12, [0xd503201f], '[local render scale] the map\'s viewport height: set with its width')
    # The map's lines (the map screen's yellow frame) are one pixel wide, so they get the same factor as a line width: set with each of these scissors, back to 1 at the
    # end of the last of the four (bl main+0x1cdd70 at main+0x1e2690), so nothing else is drawn with it. The game never sets a line width itself
    def line_width():   # nvnCommandBufferSetLineWidth(the game's command buffer, s0)
        emit(BL(here(), 0x153d50))                                         # x0 = the current command buffer (s0 is kept)
        emit(ADRP(8, here(), 0x1cc59b0)); emit(LDRX(8, 8, 0x9b0 // 8))     # x8 = the game's pointer to nvnCommandBufferSetLineWidth
        emit(0xf9400105); emit(0xd63f00a0)                                 # ldr x5,[x8]; blr x5
    s = here()
    for d in range(4): scaled(d, size=False)
    emit(ADRP(17, here(), ctx.state))
    for w in (0xbd401220, 0x1e2e1001, 0x1e212000,         # ldr s0,[x17,#0x10]; fmov s1,#1.0; fcmp s0,s1
              0x5400000d | 14 << 5,                       # b.le +14: no line width
              0x1e2e9001, 0x1e210800,                     # fmov s1,#1.25; fmul s0,s0,s1
              0xa9bd07e0, 0xa9010fe2, 0xf90013fe):        # stp x0,x1,[sp,#-0x30]!; stp x2,x3,[sp,#0x10]; str x30,[sp,#0x20]
        emit(w)
    line_width()
    for w in (0xf94013fe, 0xa9410fe2, 0xa8c307e0): emit(w)   # ldr x30,[sp,#0x20]; ldp x2,x3,[sp,#0x10]; ldp x0,x1,[sp],#0x30
    emit(B(here(), 0x15a090))
    for at in (0x1e1884, 0x1e2280, 0x1e2430, 0x1e2614):
        ctx.site(at, _le(f'{BL(at, 0x15a090):08x}'))
        ctx.put(at, [BL(at, s)], '[local render scale] the map\'s scissor')
    at = 0x1e2690
    ctx.site(at, _le(f'{BL(at, 0x1cdd70):08x}')); s = here()
    emit(0xf81f0ffe); emit(BL(here(), 0x1cdd70))             # str x30,[sp,#-16]!; the game's call
    emit(ADRP(17, here(), ctx.state))
    for w in (0xbd401220, 0x1e2e1000 | 1, 0x1e212000, 0x5400000d | 7 << 5, 0x1e2e1000): emit(w)   # s0 = the scale; b.le +7: none was set; fmov s0,#1.0
    line_width()
    emit(0xf84107fe); emit(0xd65f03c0)                       # ldr x30,[sp],#16; ret
    ctx.put(at, [BL(at, s)], '[local render scale] line width back to 1 after the map')
    at = 0x1e1b24
    ctx.site(at, _le(f'{BL(at, 0x14d17c):08x}')); s = here()
    for i in range(4):
        emit(0xb9400030 | i << 10); scaled(16, size=False); emit(0xb9000030 | i << 10)   # ldr w16,[x1,#4i]; ...; str w16,[x1,#4i]   (the caller's own four words)
    emit(B(here(), 0x14d17c))
    ctx.put(at, [BL(at, s)], '[local render scale] the map\'s scissor (the passes it records itself)')

    ctx.render_scale = 3   # the largest scale the stubs take (4800x2700)


# The game's clock (DM_FPS_TARGET, DM_VARIABLE_STEP). The main loop (main+0xd40) steps the game by its frame clock (main+0x80cb8, once a frame): the time since its previous
# call from the system tick, at most 0.1 s, times the game's time scale (+0x30); a cutscene steps by its audio clock instead (main+0x119a3d0). Every update below takes that
# step (s8, main+0xdf8 on both paths). So the game's speed does not depend on the present rate, and the host only paces presents: up to 120 with measured intervals.
# The step is added to the game-time record (state +0x18, seconds) while the host steps the game (target above 0), for the host's per-frame record (@game_seconds).
clock_join = 0xdf8   # ldr x0,[x23]: both paths' step is in s8 here


def game_clock(ctx):
    here, emit = ctx.here, ctx.emit
    cbz = lambda t, frm, to: 0x34000000 | (((to - frm) >> 2) & 0x7ffff) << 5 | t
    ctx.site(clock_join, _le('f94002e0'))
    s = here(); emit(ADRP(16, s, ctx.state))
    emit(0xb9400211)                                   # ldr w17,[x16]       the target (0: the game's own presents, nothing recorded)
    skip = here() + 4 * 5
    emit(cbz(17, here(), skip))
    for w in (0x1e22c110,                              # fcvt d16,s8         the game's step
              0xfd400e11, 0x1e702a31, 0xfd000e11):     # +0x18 += it
        emit(w)
    assert here() == skip
    emit(0xf94002e0); emit(B(here(), clock_join + 4))  # the game's ldr x0,[x23]
    ctx.put(clock_join, [B(clock_join, s)], '[local] game-time record: the game\'s own frame step added to state +0x18 while the host steps it')
    ctx.capabilities.add('FRAME_STEP_VARIABLE')


# The game's own dynamic resolution (DM_DYNAMIC_RESOLUTION). Its controller (main+0xdde7a0, once a frame, object at main+0x1d47378) lowers the 3D's scale (main+0x1a1e760,
# set through main+0x21a0c4, which holds it to 0.15 .. 1) toward 0.8 of the console mode's (1.0 docked, 0.8 handheld) while the GPU's frame time is over 16.3 ms, and back
# above 13.7 ms, when its enable byte (+0x5a) is set. Off (state +0x40 0, the default): the controller runs as the game runs it disabled, which puts the scale back to the
# mode's full value and holds it there. On: the game's own.
dyn_flag = 0xdde7dc   # ldrb w8,[x19,#0x5a]


def dynamic_resolution(ctx):
    here, emit = ctx.here, ctx.emit
    ctx.site(dyn_flag, _le('39416a68'))
    s = here(); emit(0x39416a68)                       # the game's ldrb w8,[x19,#0x5a]
    emit(ADRP(16, here(), ctx.state))
    emit(0xb9404211)                                   # ldr w17,[x16,#0x40]  1: the game's dynamic resolution runs
    emit(0x35000051)                                   # cbnz w17,+8
    emit(0x2a1f03e8)                                   # mov w8,wzr           held: the controller's disabled path
    emit(B(here(), dyn_flag + 4))
    ctx.put(dyn_flag, [B(dyn_flag, s)], '[local] the game\'s dynamic resolution controller runs only with DM_DYNAMIC_RESOLUTION=1, else as disabled (full scale)')
    ctx.capabilities.add('DYNAMIC_RESOLUTION')


# Two per-frame countdowns (main+0xb2ef8c, main+0xb348c8: a timer at +0x2d8 / +0x284 that fires an event at 0) subtract the clock's nominal frame time (main+0x80e30, 1 / its
# 60 fps target) once a call, not the frame's time: at 120 they would run out twice as fast. With measured intervals (state +0x300 nonzero) they take the frame's own interval from
# the clock (+0x20, microseconds; at most 0.1 s, the clock's own limit); otherwise the game's 1/60 s.
countdowns = (0xb2efac, 0xb348e8)   # bl main+0x80e30 (x0 = the clock)


def frame_time(ctx):
    here, emit = ctx.here, ctx.emit
    for at in countdowns:
        ctx.site(at, _le(f'{BL(at, 0x80e30):08x}'))
        s = here(); emit(ADRP(16, s, ctx.state))
        own = here() + 4 * 13
        emit(0xb9430211)                                   # ldr w17,[x16,#0x300]   measured intervals published
        emit(0x34000000 | ((own - here()) >> 2) << 5 | 17)  # cbz w17,own
        for w in (0xf9401011,                              # ldr x17,[x0,#0x20]     the frame's interval (us)
                  0x9e220220,                              # scvtf s0,x17
                  0x5286f7b1, 0x72a6b0d1, 0x1e270230,      # s16 = 1e-6
                  0x1e300800,                              # fmul s0,s0,s16
                  0x529999b1, 0x72a7b991, 0x1e270230,      # s16 = 0.1
                  0x1e307800):                             # fminnm s0,s0,s16
            emit(w)
        emit(0xd65f03c0)                                   # ret
        assert here() == own
        emit(B(here(), 0x80e30))                           # own: the game's nominal frame time
        ctx.put(at, [BL(at, s)], '[local] per-frame countdown: the frame\'s measured interval with measured intervals, else the game\'s 1/60 s')


def frame_step(ctx):
    render_size(ctx)
    game_clock(ctx)
    dynamic_resolution(ctx)
    frame_time(ctx)


FRAME_STEP = {build: frame_step}

# How general each patch is and could be (dm/tools/docs_patches.py "Binding"): see the comment at the top
BINDING = [
    {'what': 'render size by the host render scale', 'now': 'build', 'goal': 'build', 'purpose': 'rendering',
     'why': "the renderer's 90 screen-size calls, the render-target pool and the map's own targets of this build; a local experiment, kept to the build it was checked on"},
]
BINDING += [
    {'what': 'game-time record and launcher frame rates (DM_FPS_TARGET, DM_VARIABLE_STEP)', 'now': 'build', 'goal': 'build', 'purpose': 'frame rate',
     'why': "the main loop's join of its two frame steps (main+0xdf8) in this build; the game already steps by its own measured frame time"},
    {'what': 'dynamic resolution switch (DM_DYNAMIC_RESOLUTION)', 'now': 'build', 'goal': 'build', 'purpose': 'rendering',
     'why': "the controller's enable byte read at main+0xdde7dc in this build"},
    {'what': 'per-frame countdowns by the measured interval', 'now': 'build', 'goal': 'build', 'purpose': 'frame rate',
     'why': "two calls of the clock's nominal frame time (main+0xb2efac, +0xb348e8) in this build"},
]
