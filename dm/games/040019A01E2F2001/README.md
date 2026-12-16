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
- **Not yet tested:** final Mac `.app` and iOS `.ipa` builds (skipped per request), full 267,906-shader build, audio listening (silent sink in headless run), 120 Hz performance mode, Joy-Con 2 mouse (`Jcms`) aiming, Morph Ball, Scan Visor, bosses, later areas (Sol Valley / Vi-O-La / Volt Forge), and iPhone/iPad.

## Render size (local)

- **[local, not from upstream nxnative] Docked at 4K, the scene is drawn at 3840×2160.** The game keeps a table of {output size, render size} per display mode (filled at `main+0xd6a1e0`, held at `main+0x1843078`): 1920×1080/1920×1080, **3840×2160/2560×1440**, 1280×720/1280×720, 1920×1080/1920×1080. At a 4K output it drew the scene at 2560×1440 and upscaled it, so normal play was a fixed 1440p (no dynamic resolution was seen: every scene pass stayed 2560×1440 standing and walking). The cut in `patches.py` (two words at `0xd6a210` / `0xd6a220`, build `b4d29f87…`) makes the 4K mode's render size 3840×2160.
- **Measured 2026-12-15, Apple M4 Max, Fury Green gameplay at TV 4K:** every scene pass 3840×2160 and none at 2560×1440; **60.0 fps**, frame time p50 16.67 ms; GPU p50 **9.3–9.5 ms** (stock 9.8 ms); edge detail of the same view +11%. The other modes are unchanged.
- **Anti-aliasing at 4K (checked 2026-12-15, frame 5000 of the Fury Green route):** SMAA still runs. Stock draws the scene at 2560×1440, runs SMAA there (edges `32501137d39c8aa0`, weights `b65c7ccbac7593d4`, blend `471955f8bbe5102f`), then upscales with NDSR (compute `ae8dbb865b77d11f`). At 3840×2160 the game takes its native-size path: no NDSR, SMAA edges `2a1dbaf2ecf70c6b` and weights `137322a2225474d1` / `f162fdcf04371c9f`, then the same blend. Its edge and weight targets hold content (5.7% and 3.5% of pixels, stock 8.6% and 4.6% at 1440p). The harder stair-steps are the missing upscaler blur, not missing anti-aliasing.
- **One pass stays at 2560×1440 at 4K:** an `RG11B10Float` target with 7 draws, mostly empty (an arm-cannon shape). Its size comes from `main+0x1aaa40`–`0x1aaa60`, which clamps the display size to 2560×1440. Raising the clamp draws it at 3840×2160 too, but the cyan arm-cannon gauge looked the same in 4x crops of both, so the clamp is unchanged.
- **Cutscenes:** the opening (after the text crawl) is a 1920×1080, 60 fps movie (`nn::movie`), so it shows the video's own resolution whatever the render size. Real-time cutscenes were not reached.
- **First save load after a rebuild:** one frame of 16–19 s at the save load while about 755 pipeline bases of the new shader chain compile; later starts load without it once they are in the device's pipeline archive.

## Found on this game

- [SNVN and NVN2 program records in Retro Studios' RFRM forms](../../../docs/reference/shaders.md#snvn-program-records-in-retro-studios-rfrm-forms): structural RFRM chunk walking eliminates false `SNVN` matches inside compressed shader data (which threw `OverflowError` on `Patch/A_198_OuncePatch.pak.patch`), and `snvn_records`/`snvn_shaders` now decode Switch 2 `NVN2` chunks when targeting an Ounce SDK.
- [roulibr networks without the NDVE wrapper](../../../docs/reference/shaders.md#roulibr-networks-without-the-ndve-wrapper): `roul_shaders` in `shader_split.py` parses `ROUL` files (`RouleauForCinematics-Nvn2-*.dat`: `'ROUL'`, u32 version, u32 NDSR pack length, NDSR pack at `+0x0c`, followed by roulibr compute networks).
- [The NDVE movie network by the host](../../../docs/reference/shaders.md#the-ndve-movie-network-by-the-host): `RouleauForCinematics-vid_seq_2` runs on the host's NDVE compute kernels.
- [Sibling program RomFS shaders in two-program Switch 2 Editions](../../../docs/reference/packing.md#sibling-program-romfs-shaders-in-two-program-switch-2-editions): `split_shaders` passes native sibling `romfs_programs/*.img` images to `shader_split.py` via `--sibling-roms`, which scans them for NVN2 shaders only (recovering program 0's `MaterialArchive.arc` `NVN2` chunk while skipping Switch 1's unused NVN1 shaders).
