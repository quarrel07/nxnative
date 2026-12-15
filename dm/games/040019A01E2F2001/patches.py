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
