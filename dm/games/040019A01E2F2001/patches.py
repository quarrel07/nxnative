# Metroid Prime 4: Beyond - Nintendo Switch 2 Edition (040019A01E2F2001): the rewriter's patches of this game's own builds (dm/tools/patch_nso.py, "Registered patches").
#
# [local, not from upstream nxnative] Draw the 3D at the output size when docked at 4K.
# A static initializer (main+0xd6a1e0) fills a table of {output size, render size} pairs per display mode at main+0x1843078: 1920x1080/1920x1080, 3840x2160/2560x1440,
# 1280x720/1280x720, 1920x1080/1920x1080. At a 4K output the game draws its scene at 2560x1440 and upscales it (NDSR, then SMAA). The cut makes the 4K mode's render size
# 3840x2160, so the scene is drawn at the size it is shown at. Measured in Fury Green at TV 4K: every scene pass 3840x2160 (none at 2560x1440), 60.0 fps, GPU p50 9.3 ms
# (stock 9.8 ms). The other modes are unchanged.
render_4k = 'the 4K mode draws its scene at 3840x2160 instead of 2560x1440'

CUTS = {'b4d29f87732cae04b9613d4f863975ae': [
    (0xd6a210, '0a4081d2', '0ae081d2', render_4k),   # mov x10,#2560 -> #3840
    (0xd6a220, '0ab4c0f2', '0a0ec1f2', render_4k),   # movk x10,#1440,lsl #32 -> #2160
]}

BINDING = [
    {'what': 'scene drawn at 3840x2160 instead of 2560x1440 when docked at 4K (local)', 'now': 'build', 'goal': 'game', 'purpose': 'rendering',
     'why': "the render size is a constant in a static initializer's table of this build, each word checked before it is replaced; other builds keep 2560x1440"},
]

# [local, not from upstream nxnative] Variable frame rate (DM_FPS_TARGET=120 with DM_VARIABLE_STEP=1): the game steps by the time each frame took, so it runs at any rate up to 120 at game speed.
# The game's frame state at main+0x18304bc is {u32 interval, u32 fps}, set every frame by main+0x1041f0 from the display's refresh rate and the Graphics Mode
# Preference: 1/60 at a 60 Hz display, 2/120 in Quality and 1/120 in Performance at a 120 Hz display. The game's step is interval / fps: the main update
# (main+0x103e58, passed to main+0x1045c0) and the four other places that work it out (main+0x2dd750, the getters main+0x2e7578 and main+0x87dee8, and main+0xb60a98's
# call of main+0x1045c0). Performance at 1/120 ran at game speed (animation k 0.98-1.00, the same turn), so the game's systems follow that step.
# With the host's measured intervals (state +0x300 nonzero) the main update's step is the time since the previous update from the host's running total (+0x310,
# 30 Hz units; its mark at +0x318), held to 1/240 s .. 250 ms (a longer gap, a load or a pause, is one 1/60 s step); with the host's whole-vsync step (+0x20 in the unit
# at +0x38, 1/60 s when 0) it is that step. The step is kept at +0x308 for the four other places and added to the game-time record (+0x18, seconds).
# While the host sets the frame rate the game runs in its Performance mode (the preference reads and the 120 Hz flag below), so the rules that pair the preference with the rate
# pick the 120 Hz per-update amounts at 120 Hz. Target 0 (the default) runs the game's own instructions everywhere.
from nso_asm import ADRP, B
import struct as _struct


def _le(words): return ''.join(_struct.pack('<I', w).hex() for w in words)


def variable_step(ctx):
    here, emit, site, put = ctx.here, ctx.emit, ctx.site, ctx.put
    site(0x103e58, _le([0x2d400500, 0x7e21d821, 0x7e21d800, 0x1e211800]))   # ldp s0,s1,[x8]; ucvtf s1,s1; ucvtf s0,s0; fdiv s0,s0,s1
    s = here(); emit(ADRP(16, here(), ctx.state))
    own = s + 4 * 36
    def cbz(r, to): emit(0x34000000 | ((to - here()) // 4 & 0x7ffff) << 5 | r)
    emit(0xb9400211); cbz(17, own)                             # ldr w17,[x16]: target 0, the game's own
    emit(0xb9430211); cbz(17, s + 4 * 22)                      # ldr w17,[x16,#0x300]: no measured intervals, the whole-vsync step
    for w in (0xfd418a05, 0xfd418e06, 0x1e6638a7,              # d5 = total; d6 = mark; d7 = total - mark
              0x1e681003, 0x1e6348e4, 0x1e63d003, 0x1e635884,  # d4 = clamp(d7, 0.125, 7.5)
              0x1e6c1002, 0x1e6320e0, 0x1e64cc44,              # over 7.5: d4 = 0.5
              0x1e6428c2, 0x1e62cca7, 0xfd018e07,              # mark = over 7.5 ? total : mark + step
              0x1e67d003, 0x1e631884, 0x1e624080):             # d4 = step / 30 (seconds); s0 = d4
        emit(w)
    emit(B(here(), s + 4 * 31))
    assert here() == s + 4 * 22
    emit(0xb9402211); cbz(17, own)                             # ldr w17,[x16,#0x20]: the host's whole-vsync step, 0 = none
    for w in (0x1e230220, 0xb9403a11, 0x35000051, 0x52800791,  # s0 = step; w17 = its unit (+0x38), 60 when 0
              0x1e230221, 0x1e211800, 0x1e22c004):             # s0 = step / unit; d4 = s0
        emit(w)
    assert here() == s + 4 * 31
    for w in (0xfd400e03, 0x1e642863, 0xfd000e03,              # game seconds += d4
              0xbd030a00):                                     # +0x308 = s0, the step the other places read
        emit(w)
    emit(B(here(), 0x103e68))
    assert here() == own
    for w in (0xb9030a1f, 0x2d400500, 0x7e21d821, 0x7e21d800, 0x1e211800):   # own: +0x308 = 0; the game's interval / fps
        emit(w)
    emit(B(here(), 0x103e68))
    put(0x103e58, [B(0x103e58, s)], '[local] main update: the step is the measured frame interval from the host (DM_VARIABLE_STEP) or its whole-vsync step, else the game\'s interval / fps')
    for at, orig in ((0x2dd750, 0x1e291900), (0x2e758c, 0x1e211800), (0x87defc, 0x1e211800), (0xb60ab4, 0x1e211800)):
        site(at, _le([orig])); s = here()
        emit(orig); emit(ADRP(16, here(), ctx.state))
        emit(0xb9400211); emit(0x34000091)                     # ldr w17,[x16]; cbz w17,+4 (target 0: the game's own)
        emit(0xb9430a11); emit(0x34000051); emit(0x1e270220)   # ldr w17,[x16,#0x308]; cbz w17,+2; fmov s0,w17
        emit(B(here(), at + 4))
        put(at, [B(at, s)], '[local] frame step read: the main update\'s step (state +0x308) when the host steps the game, else the game\'s interval / fps')
    # The Graphics Mode Preference. The display-settings object (pointer at main+0x1885488) keeps it at +0: 1 Performance, else Quality (stored by the
    # options handler, main+0x844b44). The game's rules pair it with the frame rate: the update-rate index at main+0x1831eb0 (main+0x99ab04: 2 at 120 fps
    # in Performance, else 1) picks the per-update amounts of the game's tables (61 readers, the camera turn among them), and the same pair picks the
    # render-size table's half (main+0x99ab3c) and is tested at main+0x79cfc4, main+0x79d104 (against the getter's answer in w0) and main+0x84ffa4;
    # main+0x99aca0 passes it on. In Quality at 120 updates a second the camera turned twice as far. While the host sets the frame rate (target nonzero)
    # each of these reads takes Performance (1); nothing is stored, so the setting and save.bin keep the player's choice.
    for at, orig, also_w0 in ((0x99ab14, 0xb9400109, 0), (0x99ab3c, 0xb940010b, 0), (0x79cfc4, 0xb9400129, 0), (0x84ffa4, 0xb9400108, 0),
                              (0x99aca0, 0xb9400100, 0), (0x79d104, 0xb9400108, 1)):
        site(at, _le([orig])); s = here()
        emit(orig); emit(ADRP(16, here(), ctx.state))          # ldr wN,[...]: the preference
        emit(0xb9400211); emit(0x34000011 | (2 + also_w0) << 5)  # ldr w17,[x16]; cbz w17 past the moves (target 0: the player's choice)
        emit(0x52800020 | (orig & 31))                          # mov wN,#1
        if also_w0: emit(0x52800020)                            # mov w0,#1: the getter's answer it is compared with
        emit(B(here(), at + 4))
        put(at, [B(at, s)], '[local] Graphics Mode Preference read as Performance while the host sets the frame rate (DM_FPS_TARGET), else the player\'s choice')
    # The frame state. Each frame main+0x1041f0 asks vi::QueryDisplayCurrentRefreshRate (stored at main+0x18304b8) and sets the state from it and the
    # preference flag at main+0x18304c5 (a second copy, from display-settings message 24): 1/60 at 60 Hz, 2/120 (Quality) or 1/120 (Performance) at 120 Hz.
    # While the host sets the frame rate the routine's 120 Hz branch reads the flag as Performance (ldrb w8,[x8,#0x4c5] at main+0x1042d8): 1/120 at 120 Hz,
    # and 1/60 while the host's rate is 60 (a movie, whose player takes a picture per game update: forcing 1/120 there played the save's loading movie at
    # half speed and the load never finished).
    site(0x1042d8, _le([0x39531508])); s = here()
    emit(0x39531508); emit(ADRP(16, here(), ctx.state))      # ldrb w8,[x8,#0x4c5]
    emit(0xb9400211); emit(0x34000051); emit(0x52800028)       # ldr w17,[x16]; cbz w17,+2 (target 0: the flag); mov w8,#1
    emit(B(here(), 0x1042dc))
    put(0x1042d8, [B(0x1042d8, s)], '[local] frame state at 120 Hz: Performance\'s 1/120 while the host sets the frame rate (DM_FPS_TARGET), else from the preference flag')
    # The render-size table (main+0x1843078, filled by main+0xd6a1e0; see the 4K cut above), whose half main+0x99ab04 picks with the update-rate rule: its 120 fps half (entries 2 and 3: 1280x720 and 1920x1080 for the
    # 1080p and 4K TV sizes) becomes a copy of its 60 fps half (entries 0 and 1: 1920x1080 and 3840x2160 with the cut) while the host sets the frame rate.
    # stp x9,x9,[x8,#0x20] at main+0xd6a240, the table's last store, branches to a stub that copies them after it.
    site(0xd6a240, _le([0xa9022509])); s = here()
    emit(0xa9022509); emit(ADRP(16, here(), ctx.state))
    emit(0xb9400211); emit(0x340000b1)                         # ldr w17,[x16]; cbz w17,+5 (target 0: the game's own sizes)
    for w in (0xa9404510, 0xa9024510, 0xa9414510, 0xa9034510):  # ldp x16,x17,[x8]; stp x16,x17,[x8,#0x20]; ldp x16,x17,[x8,#0x10]; stp x16,x17,[x8,#0x30]
        emit(w)
    emit(B(here(), 0xd6a244))
    put(0xd6a240, [B(0xd6a240, s)], '[local] render-size table: the 120 fps half takes the 60 fps half\'s sizes while the host sets the frame rate (DM_FPS_TARGET)')
    ctx.capabilities.add('FRAME_STEP_VARIABLE')


FRAME_STEP = {'b4d29f87732cae04b9613d4f863975ae': variable_step}
BINDING.append({'what': 'game step from measured frame intervals (DM_VARIABLE_STEP) or the host\'s whole-vsync step (local)', 'now': 'build', 'goal': 'build', 'purpose': 'frame rate',
                'why': "the main update's step and the four other places that divide the frame state's interval by its rate, at fixed places of this build"})
