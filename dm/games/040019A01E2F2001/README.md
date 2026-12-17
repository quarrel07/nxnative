# Metroid Prime 4: Beyond – Nintendo Switch 2 Edition (`040019A01E2F2001`)

The Switch 2 program of [Metroid Prime 4: Beyond](../010019A01E2F2000/README.md), display version 1.1.0 (`v0` in the supplied two-program NUP), SDK 19.3.15 built for the Switch 2 (`Ounce`), Retro Studios' own engine (little-endian RFRM forms, the engine of [Metroid Prime Remastered](../010012101468C000/README.md)), NVN2. Modules `main`, `subsdk0` (`NintendoSDK_movie`) and `sdk`.

## What it needs

| Setting | Where | Why |
|---|---|---|
| `mem_reserve 0x270000000`, `mem_alias 0x10000000`, `mem_stack 0x10000000`, `app_pool 0x240000000` | [`game.tsv`](game.tsv) | the Switch 2's 9 GB pool; `nninitStartup` sets an 8.94 GB heap in the 9 GB heap region |
| `sys_resource 0x0` | `game.tsv` | the NPDM declares 0 MB of system resource (`IsVirtualAddressMemoryEnabled` is false) |
| `modules main subsdk0 sdk` | `game.tsv` | every module `main` imports from (`subsdk0` is `NintendoSDK_movie`) |
| `romfs_marker Patch/OunceMaterialOverrides.pak.patch` | `game.tsv` | present in program 1's 7-file RomFS (`s2e:`) |
| `pad_layout full` | `game.tsv` | first-person controls use the right stick to aim |
| `shader_groups` (`/Worlds/`, `/Patch/`, `/Preload/`, `/UI/`) | `game.tsv` | groups the shader split packages |

No game-specific executable cuts, no `patches.py`, and no host per-game branches.

## Files and shaders

- Supplied as a two-program NUP (26.67 GiB): program 1 (`040019A01E2F2001`, 1.30 GB, 7 files mounted as `s2e:`) holds `Patch/OunceMaterialOverrides.pak.patch` (1.15 GB, 1,987 `MTRL` resources), `Patch/A_198_OuncePatch.pak.patch` (70 MB, 62 `MTRL` resources), `Patch/OunceOverrideData.pak.patch` (137 MB, `FMV0`/`TXTR`), two `Ounce-Nvn2-lower_left*.ndsr` packs and two `RouleauForCinematics-Nvn2-*.dat` (`ROUL`) cinematic upscaler files. Program 0 (`010019A01E2F2000`, 26.2 GB, 445 files extracted to `romfs_programs/0.img` and mounted as `rom:`) holds the base game assets and `MaterialArchive.arc`, which carries both `SNVN` (Switch 1) and `NVN2` (Switch 2) shader chunks. One licence-only DLC (`010019A01E2F3001`, 0 KB) is present.
- **Shaders:** 267,906 NVN2 shaders in `shader_map.tsv` (133,928 vertex, 133,908 pixel, 19 geometry, 51 compute; 133,908 vertex/pixel variation pairs; sources: `patch` 264,408, `other` 3,498), split in 29 s on an Apple M4 Pro with 0 unreadable files:
  - `Patch/OunceMaterialOverrides.pak.patch` (`NVN2` chunks in 1,987 `MTRL` forms): 252,824 unique shaders;
  - `Patch/A_198_OuncePatch.pak.patch` (`NVN2` chunks in 62 `MTRL` forms): 11,984 unique shaders;
  - `romfs_programs/0.img` `MaterialArchive.arc` (`NVN2` chunk, 1,740 programs): 3,445 unique shaders (all 441 Switch 1 `.pak` files in program 0 hold only `SNVN` chunks and are skipped);
  - `Ounce-Nvn2-lower_left*.ndsr` (36 shaders) and `RouleauForCinematics-Nvn2-*.dat` (`ROUL`, 4 NDSR + 13 roulibr compute shaders each).
- [`pso_manifest.tsv.gz`](pso_manifest.tsv.gz) holds 560 inbox prewarm rows (830 unique shaders, including 100 from program 0's `MaterialArchive.arc`): all 830 matched `shader_map.tsv` (`shader keys not in the shader map 0`; 551 render + 10 compute pipelines prewarmed in 125 ms).
- [`shader_seen.tsv`](shader_seen.tsv) lists the 3,053 shader keys used across boot, title, menus, opening, Tanamaar arrival, movement and firing so `--platform mac --seen-shaders` builds a playable partial Mac library in under a minute instead of compiling all 267,906 shaders. All 3,052 shaders built for the playtests compiled with 0 failures on chain `82125d85f5c1`.

## Frame rate and testing

- **2026-12-14, Apple M4 Pro (`Mac16,7`, 48 GB), macOS 27.2.1, Xcode 27.2, Mac development host (`dmhost`, headless, `--seen-shaders` partial library, chain `82125d85f5c1`).**
- **Tested path:** clean fresh-save boot through opening movie (`RouleauForCinematics-vid_seq_2` running on the host's `NDVE` engine, VideoToolbox 1920×1080 60 fps AVC decode), animated 3D title screen ("Metroid Prime 4: Beyond – Nintendo Switch 2 Edition"), first-launch Brightness prompt, Play / Save Slot / Normal difficulty menus, opening intro text and real-time Federation base cutscene, `save.bin` commit (`save commit #1`, 93,116 bytes, "UTO Research Center"), save reload directly into Tanamaar gameplay at 2560×1440 (`WindowCrop 0,0 2560x1440`), and live movement (`LUp`), camera turning (`RRight`) and firing (`A`) verified by before/after screenshots with full Samus visor HUD, radar, 3D minimap, fire/embers, and volumetric lighting.
- **Frame rate:** locked **60.0 fps** across all steady-state windows:
  - Animated 3D title screen (2560×1440): **60.0 fps**, frame time p50 **16.67 ms**, p95 **16.68–16.69 ms**, GPU p50 **9.20–9.52 ms** (p95 9.64–11.34 ms).
  - Live Tanamaar gameplay (frames 17,100–21,300, 4,200+ consecutive standing frames at 2560×1440): **60.0 fps** in every 300-frame window, frame time p50 **16.67 ms**, p95 **16.68–16.69 ms**, max **16.69–16.71 ms**; NVN submit+present p50 **1.21–1.40 ms**; GPU p50 **5.39–5.90 ms** (p95 **9.17–9.56 ms**).
  - Live Tanamaar movement/turning/firing test (frames 6,000–6,600 after load): **60.0 fps**, frame time p50 **16.67 ms**, p95 **16.69 ms**, max **16.69–16.70 ms**; GPU p50 **7.17–7.33 ms** (p95 **8.89–10.96 ms**).
- **Memory & logs:** flat at **7,204–7,206 MB resident** and **4,281 MB GPU allocated** across 4,200+ consecutive gameplay frames (7,427–7,434 MB resident / 4,369–4,371 MB GPU during the initial fresh-save opening run). **0** game or host `[RED]` lines across 28,500 frames besides the benign `nvnInstallGlobalDebugCallback` lookup (same as Switch 1) and the expected partial-library stamp notices. During the movement/firing pass, one uncompiled geometry shader (`e8e49589d3a17530`, now added to `shader_seen.tsv`) was requested alongside `transform feedback array capture requires a point, line or triangle list (vertex b6689447d9012060_b)`.
- **Not yet tested:** final Mac `.app` and iOS `.ipa` builds (skipped per request), full 267,906-shader build, audio listening (silent sink in headless run), Joy-Con 2 mouse (`Jcms`) aiming, Morph Ball, Scan Visor, bosses, later areas (Sol Valley / Vi-O-La / Volt Forge), and iPhone/iPad.

## Performance mode (120 fps)

- **How the game picks it:** an option in its own Settings, **Graphics Mode Preference**: Quality ("4K Resolution | 60 FPS Speed", the default, also on a fresh save) or Performance ("1080p Resolution | 120 FPS Speed"). It is kept in `save.bin`. The game applies Performance only when the display runs at 120 Hz ("Will automatically switch to Quality Mode when connected to a TV/monitor that does not support 120 Hz"). Each frame `main+0x1041f0` asks `vi::SetLayerExtendedSwapInterval(layer, 1, 120)` (60 in Quality), `vi::SetDisplay120HzRefreshRateCapability(display, preference)` and `vi::QueryDisplayCurrentRefreshRate`; with 120 back and Performance chosen it sets its frame state at `main+0x18304bc` to one frame per 1/120 s (rate 120 at `+4`), and its step is that state's interval over its rate (`main+0x103e58`), 1/120 s. The preference bit comes to it in its display-settings message (type 24, flags byte `+0x1c`, handled at `main+0xd8c794`).
- **What the host answers:** one tick of the 120 Hz clock ([Extended swap interval with a 120 Hz base clock](../../../docs/reference/frame-rate.md#extended-swap-interval-with-a-120-hz-base-clock)) on a screen of at least 120 Hz, so `QueryDisplayCurrentRefreshRate` returns 120 and the game runs Performance at 120 fps; on a 60 Hz screen it returns 60 and the game stays in Quality by its own rule. No launcher setting: the choice is the game's own menu, and Quality stays the default. `SetDisplay120HzRefreshRateCapability` is not hooked (the SDK's own call; nothing failed in any run).
- **Render size:** the size table (`main+0x1843078`, see Render size below) has a second half for 120 fps, picked when the word at `[main+0x1885488]` is 1 and the rate is 120 (`main+0x99ab04`–`0x99ab58`): output and render 1280×720 / 1280×720 and 1920×1080 / 1920×1080. At TV 4K, Performance sets the window to 1920×1080 (`WindowCrop 0,0 1920x1080`) and draws its scene at 1920×1080 (the 226-draw scene pass); the 4K cut in `patches.py` changes only the 60 fps half, so it does not apply at 120.
- **Measured 2026-12-16, Apple M4 Max, macOS 27, TV 4K, Game's HDR, 16x filtering, frame buffering on (the launcher settings in use), headless on a 120 Hz main display, the installed build's game files with a host built from this branch, a copy of the Fury Green save (Performance: the same save with the option set in the game's Settings), standing in Fury Green after the save loads:**

  | | Quality (60) | Performance (120) |
  |---|---|---|
  | Frame rate (60 s with screenshots, then 27–30 s without) | 60.00 / 60.00 fps | 120.00 / 120.00 fps |
  | Frame time p50 / p95 / max | 16.67 / 16.68 / 16.71 ms | 8.33 / 8.36 / 14.91 ms |
  | Frames over 25 ms (of 5,213 and 10,801) | 0 | 0 |
  | GPU time p50 / p95 | 8.2–8.3 / 9.8–10.1 ms | 5.9–6.0 / 7.3–7.4 ms |
  | Scene render size | 3840×2160 | 1920×1080 |
  | Output (window) size | 3840×2160 | 1920×1080 |

- **Game speed:** with the game's step at 1/120 s, 35 s of standing play at 120 against the same at 60 (640×360 screenshots every 1/15 s, game time = frame / rate since every frame was paced; `build/la-vrr/anim.py` with Fury Green regions and curve shapes compared): foliage, light shafts, ground, cannon idle, radar and the whole picture change at the same speed, best k 0.98–1.00 (1 = same speed, 0.5 = twice as fast); the control (the 120 run with its game time halved) gives 0.48–0.50 in the same regions. A low-motion rock region was inconclusive (0.62, control 0.40).
- **Control speed:** the right stick held 1.0 s (scripted, at 100 s) turned Samus to the same view in both modes: 6 to 10 s later the two pictures line up within 16 px of 640 (about 2%, about one 60 fps frame of the hold). A 1.5 s walk after it reached the rock wall in both runs, so it does not compare distance.
- **Boot:** the game asks for 120 for about 100 frames at boot before its settings arrive, then follows the saved preference.

## Variable frame rate

**Not finished: only 120 fps on a 120 Hz screen has been measured; a rate between 60 and 120 has not been checked.**

- **What it is:** the launcher's **Frame rate** 120 fps with **Variable frame rate** on (`DM_FPS_TARGET=120`, `DM_VARIABLE_STEP=1`; `patches.py`, `variable_step`; `fps_max 120` in `game.tsv`). The game's step is the time each frame took, measured by the host, up to the screen's 120 Hz, and the scene is drawn at 3840×2160 at TV 4K. **Game's own** (the default) runs the game's own code everywhere.
- **How it works:** the main update's step (`main+0x103e58`) comes from the host's running total of frame intervals, held to 1/240 s–250 ms, and the four other places that divide the frame state's interval by its rate (`main+0x2dd750`, `+0x2e758c`, `+0x87defc`, `+0xb60ab4`) read the same step. While the host sets the frame rate the game runs in its Performance mode whatever the menu or the save says: the game's six reads of the Graphics Mode Preference (the word at `[main+0x1885488]`; `main+0x99ab14`, `+0x99ab3c`, `+0x79cfc4`, `+0x79d104`, `+0x84ffa4`, `+0x99aca0`) take Performance, nothing is stored, and the frame routine's 120 Hz branch reads its preference flag as Performance (`main+0x1042d8`), so the frame state is 1/120 at 120 Hz and 1/60 while the host runs a movie at 60. The setting itself is not changed, so the menu and `save.bin` keep the player's choice. The render-size table's 120 fps half takes its 60 fps half's sizes (`main+0xd6a240`), so Performance's 1920×1080 does not apply.
- **Why the preference matters:** the game pairs the preference with the frame rate in its own rules. `main+0x99ab04` sets an update-rate index (`main+0x1831eb0`: 2 at 120 fps in Performance, else 1) that 61 places read to pick per-update amounts, the camera turn among them, and the same pair picks the render-size table's half. In Quality at 120 updates a second the camera turned twice as far as the game's own modes.
- **Measured 2026-12-16 (same machine and settings as above, Fury Green, standing 94–104 s after start, right stick held 1.0 s at 105 s):**

  | | Game's own, Quality (60) | Game's own, Performance (120) | Variable, Quality save | Variable, Performance save |
  |---|---|---|---|---|
  | Frame rate | 60.00 fps | 120.01 fps | 119.96 fps | 119.96 fps |
  | Frame time p50 / p95 / max | 16.67 / 16.69 / 16.77 ms | 8.33 / 8.36 / 8.43 ms | 8.34 / 8.35 / 8.38 ms | 8.34 / 8.35 / 8.39 ms |
  | Frames over 25 ms | 0 of 600 | 0 of 1,200 | 0 of 1,200 | 0 of 1,200 |
  | GPU time p50 / p95 | 8.03 / 8.35 ms | 5.59 / 6.75 ms | 7.35 / 8.01 ms | 6.87 / 7.97 ms |
  | Window (WindowCrop) | 3840×2160 | 1920×1080 | 3840×2160 | 3840×2160 |
  | Game time against real time | 1/60 s a frame | 1/120 s a frame | 9.995 s in 9.995 s | 9.995 s in 9.995 s |
  | Right-stick turn, 1.0 s | to the wall | to the wall | to the wall | to the wall |

- **Checked 2026-12-16 on the Quality save with the setting on (one frame's passes at 99 s, a full-size frame, the turn at 105 s, against the game's own Quality 60):** the render targets of a frame are the same set in both, 44 / 45 at 3840×2160, 13 at 2048×2048, 2 at 2560×1440 (the clamped arm-cannon pass, see below) and 1 at 1920×1080; radar and health bar sit and scale the same in 1:1 crops; the turn reaches the same view at the same times; the settings object still holds Quality (0) and `save.bin` is byte-identical to the save the run started from.
- **Top rate:** 120 is the host's highest frame-step cap (`nvn_fstep_cap`, every game), which equals this Mac's screen. A cap that follows a faster screen is a host change for all games.

## Render size (local)

- **[local, not from upstream nxnative] Docked at 4K, the scene is drawn at 3840×2160.** The game keeps a table of {output size, render size} per display mode (filled at `main+0xd6a1e0`, held at `main+0x1843078`): 1920×1080/1920×1080, **3840×2160/2560×1440**, 1280×720/1280×720, 1920×1080/1920×1080. At a 4K output it drew the scene at 2560×1440 and upscaled it, so normal play was a fixed 1440p (no dynamic resolution was seen: every scene pass stayed 2560×1440 standing and walking). The cut in `patches.py` (two words at `0xd6a210` / `0xd6a220`, build `b4d29f87…`) makes the 4K mode's render size 3840×2160.
- **Measured 2026-12-15, Apple M4 Max, Fury Green gameplay at TV 4K:** every scene pass 3840×2160 and none at 2560×1440; **60.0 fps**, frame time p50 16.67 ms; GPU p50 **9.3–9.5 ms** (stock 9.8 ms); edge detail of the same view +11%. The other modes are unchanged.
- **Anti-aliasing at 4K (checked 2026-12-15, frame 5000 of the Fury Green route):** SMAA still runs. Stock draws the scene at 2560×1440, runs SMAA there (edges `32501137d39c8aa0`, weights `b65c7ccbac7593d4`, blend `471955f8bbe5102f`), then upscales with NDSR (compute `ae8dbb865b77d11f`). At 3840×2160 the game takes its native-size path: no NDSR, SMAA edges `2a1dbaf2ecf70c6b` and weights `137322a2225474d1` / `f162fdcf04371c9f`, then the same blend. Its edge and weight targets hold content (5.7% and 3.5% of pixels, stock 8.6% and 4.6% at 1440p). The harder stair-steps are the missing upscaler blur, not missing anti-aliasing.
- **One pass stays at 2560×1440 at 4K:** an `RG11B10Float` target with 7 draws, mostly empty (an arm-cannon shape). Its size comes from `main+0x1aaa40`–`0x1aaa60`, which clamps the display size to 2560×1440. Raising the clamp draws it at 3840×2160 too, but the cyan arm-cannon gauge looked the same in 4x crops of both, so the clamp is unchanged.
- **No load-driven dynamic resolution found, so no Dynamic resolution switch.** The scene's render size is the size table's entry times one scale (`main+0x99ab48`–`0x99ab9c`, then clamped to the display), and that scale is the console's graphics scale: `main+0x99a90c` asks `nn::oe::GetCurrentGraphicsScale` and maps tier 1 to 0.8, tier 2 to 0.667 and anything else to 1.0. The host answers tier 0 (`hle_oe.c`; `DM_GFX_SCALE` sets 1 or 2), so the scale is 1.0 and the 4K cut's 3840x2160 is the size drawn. The text `Dynamic Resolution` at `main+0x15e680` names an object the code registers; nothing was found that changes the size from frame times.
- **Measured 2026-12-16** (M4 Max, the player's settings: TV 4K, Game's HDR, 120 fps with variable frame rate, a copy of the Fury Green save, 170 s, the installed game code with a host that logs each new viewport size): the scale read at `main+0x99ab48` was 1.0 in all 54 samples; the scene's viewport was 3840x2160 throughout, and the only other new sizes were the fixed passes (2048x2048, 1920x1080, 1024x1024, 960x540, the 2560x1440 arm-cannon pass). Gameplay held 119.9–120.0 fps from frame 4,500 to 16,500 with no frame over 25 ms. The GPU kept up at 120 throughout, so a controller that acts only under load would not have shown here.
- **Cutscenes:** the opening (after the text crawl) is a 1920×1080, 60 fps movie (`nn::movie`), so it shows the video's own resolution whatever the render size. Real-time cutscenes were not reached.
- **First save load after a rebuild:** one frame of 16–19 s at the save load while about 755 pipeline bases of the new shader chain compile; later starts load without it once they are in the device's pipeline archive.

## Found on this game

- [SNVN and NVN2 program records in Retro Studios' RFRM forms](../../../docs/reference/shaders.md#snvn-program-records-in-retro-studios-rfrm-forms): structural RFRM chunk walking eliminates false `SNVN` matches inside compressed shader data (which threw `OverflowError` on `Patch/A_198_OuncePatch.pak.patch`), and `snvn_records`/`snvn_shaders` now decode Switch 2 `NVN2` chunks when targeting an Ounce SDK.
- [roulibr networks without the NDVE wrapper](../../../docs/reference/shaders.md#roulibr-networks-without-the-ndve-wrapper): `roul_shaders` in `shader_split.py` parses `ROUL` files (`RouleauForCinematics-Nvn2-*.dat`: `'ROUL'`, u32 version, u32 NDSR pack length, NDSR pack at `+0x0c`, followed by roulibr compute networks).
- [Extended swap interval with a 120 Hz base clock](../../../docs/reference/frame-rate.md#extended-swap-interval-with-a-120-hz-base-clock): Performance mode asks for one tick of 120 Hz; headless runs now answer with the main display's rate.
- [The NDVE movie network by the host](../../../docs/reference/shaders.md#the-ndve-movie-network-by-the-host): `RouleauForCinematics-vid_seq_2` runs on the host's NDVE compute kernels.
- [Sibling program RomFS shaders in two-program Switch 2 Editions](../../../docs/reference/packing.md#sibling-program-romfs-shaders-in-two-program-switch-2-editions): `split_shaders` passes native sibling `romfs_programs/*.img` images to `shader_split.py` via `--sibling-roms`, which scans them for NVN2 shaders only (recovering program 0's `MaterialArchive.arc` `NVN2` chunk while skipping Switch 1's unused NVN1 shaders).
