# Metroid Dread (010093801237C000): the rewriter's patches of this game's own builds. dm/tools/patch_nso.py loads every profile's patches.py;
# FRAME_STEP as described there ("Registered patches").
#
# [local experiment, not from upstream nxnative] Render size by the host's render scale (DM_RENDER_SCALE, state +0x10, written by the loader).
# The game keeps its screen size in two words of its own data, 1600x900 (main+0x1a1be18 / +0x1a1be1c), which nothing writes. It reads them through four small getters
# (main+0x132970 / +0x132980 and their twins main+0x1329b0 / +0x1329c0; every other reader goes through these). Their callers size the swap chain's textures
# (main+0x1590a0), the window crop (main+0x1c7e7c, +0x1cc484; the game's own dynamic resolution float at main+0x1a1e75c multiplies them) and the render targets. The game
# already handles a screen above 1600x900: its HUD code compares the width with 1601 and the height with 901 and scales by width / 1600 and height / 900 (main+0x11fa1cc).
# Each getter keeps reading the game's word and then scales it: the getter's ret becomes a branch to a stub that multiplies w0 by the host's scale.
# Each side is rounded to a multiple of 4. A scale of 1.0 or less, or none written, keeps the game's own sizes (the stubs then return exactly what the game's getters did).
# Up to 3.0 (4800x2700); 2.4 = 3840x2160, 1.6 = 2560x1440.
from nso_asm import ADRP, B

BUILD = '646761f643afebb379edd5e6a5151af2'   # 2.1.0 (v327680) main

# The four getters: adrp x8, ...; ldr x8, [x8, #GOT]; ldr w0, [x8]; ret
GETTERS = [(0x132970, 'b000dc88f946dd08b9400100d65f03c0', 'width'), (0x132980, 'b000dc88f946e108b9400100d65f03c0', 'height'),
           (0x1329b0, 'b000dc88f946dd08b9400100d65f03c0', 'width'), (0x1329c0, 'b000dc88f946e108b9400100d65f03c0', 'height')]


def _le(hexwords): return ''.join(bytes.fromhex(hexwords[i:i + 8])[::-1].hex() for i in range(0, len(hexwords), 8))


def render_size(ctx):
    here, emit = ctx.here, ctx.emit

    s = here()   # w0 = round(w0 * scale / 4) * 4 when the host's scale is above 1.0; writes x17, s16, s17
    emit(ADRP(17, s, ctx.state))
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
    for at, words, which in GETTERS:
        ctx.site(at, _le(words))
        ctx.put(at + 12, [B(at + 12, s)], f'[local render scale] screen {which} getter returns the game\'s {which} x the host\'s render scale')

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

    ctx.render_scale = 3   # the largest scale the stubs take (4800x2700)


FRAME_STEP = {BUILD: render_size}

# How general each patch is and could be (dm/tools/docs_patches.py "Binding"): see the comment at the top
BINDING = [
    {'what': 'render size by the host render scale', 'now': 'build', 'goal': 'build', 'purpose': 'local experiment',
     'why': 'the four screen-size getters of this build; a local experiment, kept to the build it was checked on'},
]
