# The Legend of Zelda: Tears of the Kingdom – Nintendo Switch 2 Edition (`0400F2C0115B6001`)

Version 1.4.3, SDK 20.5.22 (an `sdk` built for the Switch 2). Nintendo EPD's engine (sead / agl / gsys, NintendoWare Ui2d / Vfx2, Havok) on NVN2. Modules `main`, `subsdk0` (the movie library) and `sdk`, plus one NRO that `main` loads at boot. The NUP supplies 1.4.3 as its base package and add-on `aoc/1.img`. The add-on's 15,654 files are byte-identical (SHA-256) to the base RomFS copies, and the base RomFS ships both the `Nin_NX_NVN` and `Nin_Ounce_NVN2` archives. The game is the same as the [Switch 1 version](../0100F2C0115B6000/README.md), whose rendering and memory notes apply. This program has its own profile because its modules, memory layout and NVN2 shaders differ.

## What it needs

| Setting | Reason |
|---|---|
| `modules main subsdk0 sdk` | Every module `main` imports from. `subsdk0` is the movie library. |
| The NRO | `AllDll.Nin_Ounce_NVN2.nrr` registers an NRO (7,274,496 bytes, SHA-256 `db9b23be…a49c`) that `main` loads at boot. It is `.nro/libPorterDll.Nin_Ounce_NVN2.nro.zs`, compressed with the `zs.zsdic` dictionary of `Pack/ZsDic.pack.zs`: the NSP script collects it (`nro_collect.py` reads that dictionary) and rewrites it. Before that it captured it with a boot. It is required: with `nro_optional` the game aborts at boot (`ro::LoadModule: no rewritten NRO`, then `nn::diag abort: Result 0x216`). |
| `mem_reserve 0x338000000`, `mem_alias 0x118000000`, `mem_stack 0x10000000` | `nninitStartup` asks for a 7.88 GB heap (`0x1f8a00000`). The guessed 5 GB block's 128 MB heap region could not hold it, so the heap check grew the block around the 4.38 GB alias region. In its first 15 s in `nnMain` the game's address regions reach alias +1.09 GB. |
| `app_pool 0x240000000`, `sys_resource 0x4800000` | The Switch 2's 9 GB application pool, and the NPDM's 72 MB system resource. |
| `tex_flush_upload on`, `tex_dirty_upload on` | As on [Switch 1](../0100F2C0115B6000/README.md#what-it-needs): the game streams textures written by the CPU and fills ASTC terrain arrays without a flush. Copied from that profile and not tested without them here. |
| `pad_layout full` | The iPhone's 3D gamepad layout (right stick for the camera), as on Switch 1. |

## Frame rate

The game picks its own present interval each frame (60 or 30; see [What it decides from](#resolution-local-experiment)). [Local] A frame step as in the Switch 1 version's [frame step](../0100F2C0115B6000/README.md#frame-rate) lets the host decide it instead: `DM_FPS_TARGET=30` holds 30 fps, `DM_FPS_TARGET=60` holds 60 and steps down only when frames run long, and no setting (or 0) leaves the game's own logic. The game's frame-rate function (`main+0x2c1e114`, called only from the frame function `main+0x2c1dc98`, the one caller of `nn::oe::TryPopNotificationMessage`) stores 60 / interval at timing +0x50, which two readers turn into the game's step; with a host step it stores 60 / step and returns. The timing object sits at +0x250 of the frame object (Switch 1: +0x200), so the Switch 1 locator does not match this `main`; the words are checked at fixed places of 1.4.3. Whole steps only: no fractional step, so no variable refresh yet. Measured at render scale 1.5 (M4 Max, the survey route from a copy of the player's save, 150 s each, 2026-12-16): at 30, frame time p50 33.3–33.4 ms and p95 34.0–34.1 ms, game time 60.20 s in 60.25 s; at 60, p50 16.6–16.7 ms until frame 8100, game time 30.23 s in 30.31 s; no `[RED]` lines. Screenshots at the same real time (frame 2000 at 30, frame 4000 at 60) show the same place and light. Measured frame rates are under [Testing](#testing). On an Apple M2 Pro the movie's 15 dispatches, as translated shaders, take about 60 ms of GPU a frame and the cutscene plays at about 16 pictures a second. Its movie network is `nn::ndve`'s second model, which the host runs ([The NDVE movie network by the host](../../../docs/reference/shaders.md#the-ndve-movie-network-by-the-host)): 23.7 ms of GPU a frame, the movie's 30 pictures a second.

## Resolution (local experiment)

- **Sizes:** with the local 3840x2160 canvas, the view size function (`main+0x868214`) gives the scene targets 2560x1440 × `DM_RENDER_SCALE` (view scale 2/3 of the canvas): 3328x1864 at 1.3. The game draws only part of each target. The drawn size comes from the scene's dynamic resolution: `main+0x2da270` copies it each frame from a rect the game keeps per view (`main+0x2e0618` converts it to whole pixels). At 1.3 it moved between 1928x1080 and 3328x1864 and stayed mostly at 1928x1080 (watch on that size, 2026-12-15). At 1.0 it drew 1600x896 of 2560x1440.
- **What drives it:** the GPU time the game reads from its timestamp reports. With `DM_NVN_GPU_TS=submission` (all reports in a submission share one time) it drew the full 3328x1864 at 1.3, and the frame time was steadier than with the default segment times: p95 17.5–17.7 ms against 21.6–25.6 ms, p50 16.6 ms in both (M4 Max, from frame 6600). So the default timestamps make the game read its GPU work as longer than its budget. Why is not found.
- **Not it:** the Switch 1 version's dynamic multiplier in the view size function (`[x7]` entries of 0x588 bytes, factor at +0x28) is off in this version (flag +0x1c bit 0 clear), so the local "dynamic resolution only at 1.0" stub never runs.
- **Measured with `DM_NVN_GPU_TS=submission`** (M4 Max, 78–95% idle before each run, the survey route from a copy of the player's save, 170 s each, 2026-12-15):

  | Render scale | Drawn size | GPU p50 / p95 | Frame time in play |
  |---|---|---|---|
  | 1.0 | 2560x1440 | 9.4 / 10.5 ms | 60 fps, p95 17.6–17.8 ms after frame 6300 |
  | 1.3 | 3328x1864 | 10.8 / 11.1 ms | 60 fps to frame 8700, then p95 33–34 ms |
  | 1.5 | 3840x2160 | 13.5 / 14.0 ms | 30 fps throughout, from the title on |

- **The 30 fps steps are the game's own:** it sets present interval 2 itself (`main+0x2c1e2a8`), 10 times at 1.0, 9 at 1.3 and 3 at 1.5, where it stayed at 2.
- **What it decides from:** `main+0x2c1e114` turns two times into frames at 60 Hz (×60 / the 31.25 MHz tick, plus margins 0.05 and 0.02), takes the larger, and steps to interval 2 when that reaches one frame. Both are written at `main+0x2c1dfc0`: `[obj+0x130]` is the main thread's frame work up to its end-of-frame calls (`main+0x395478`), and `[obj+0x138]` is the time until its wait on the GPU returns.
- **The frame work includes a GPU wait.** Every frame the main thread waits (nvnSyncWait) on the fence of the submission it just made, as Breath of the Wild does, so the GPU time lands in the frame work. Measured with `DM_NVN_WAITS=1` and probes at `main+0x2c1dfc4`:

  | Render scale | Frame work (game's own) | Of it, waiting for the GPU | GPU busy |
  |---|---|---|---|
  | 1.0 | 12.8 ms | 4.0 ms | 9.4 ms |
  | 1.5 | 17.4 ms | 9.3 ms | 13.5 ms |

  The host's submit (translation, about 6 ms) already overlaps the GPU through segmented submission, so at 1.5 the frame is GPU-bound in a serial chain: about 2 ms of game work, then the GPU's 13.5 ms with the submit inside it, then the next frame. 17.4 ms is over the 16.7 ms frame, so the step to 30 is the game's true reading of the GPU time it was given.
- **Where the GPU time went at 1.5: the G-buffer pass was split about 20 times a frame.** The material and tree pixel shaders (`ad71818eb0cb6bef` and about 100 others, `material.Product.140` and `tree.Product.140`) store a constant per-object flag (1 or 2) into a storage buffer, and the game puts a barrier (`ORDER_FRAGMENTS | INVALIDATE_TEXTURE`, bits 0x12 or 0x33) between such draws. The host ended the render pass at each of those barriers, so the 4K targets (4–5 colors and depth) were stored and loaded again each time: 3.5 GB of attachment traffic a frame, with a GPU idle gap of 280–460 µs at each split.
- **Checked before keeping the pass:** with counters in the host over 9,300 frames at 1.5 (311,327 barriers kept, 1.81 million later draws checked), no draw after a kept barrier read the written buffers, and every write went to a storage buffer the host could name. The only later draws that bound them were other flag writers (constant stores, no loads). Two runs are not pixel-identical even with the same build (2.3–2.9 million of 8.3 million pixels differ between two unchanged runs), so a picture comparison cannot prove this; the check is on what each draw binds.
- **The rule now** (`nvn_mtl.m`, `g_swr`): such a barrier keeps the pass while every write so far went to a named storage buffer, and the pass ends right before the first later draw that binds any of that memory (storage, uniform, vertex, index or indirect buffers), or binds memory the host cannot place. It is off unless `DM_NVN_SWRITE_KEEP=1` is set (this game's env.txt), until it is tested on other games. Same route, same copy of the save, 120 s each, M4 Max over 90% idle (2026-12-15):

  | Render scale | GPU p50 before / with the rule | Frame time p50 before / with the rule |
  |---|---|---|
  | 1.3 | 10.3–10.8 / 9.3–9.9 ms | 16.7 / 16.7 ms |
  | 1.5 | 13.4 / 11.6 ms | 33.3 (30 fps) / 16.7 ms (60 fps) |

  At 1.5 one window of 300 frames had a p95 of 33.7 ms; the rest stayed at 17.2–17.5 ms. No `[RED]` lines in any run.

## Files and shaders

- The shader split finds 56,834 shaders. With chain `3d18ff34249f` the build translated 56,644 and lost none without a failure. 190 failed:
  - Resolved: 185 effect shaders used double precision, which the translator lacked: F2F to and from F64 (`0x310`), and DADD, DMUL and DFMA in operand forms 1, 3 and 5 (`0x229`/`0x629`, `0x228`/`0xa28`, `0x22b`/`0x62b`/`0xa2b`). They read c1 constants as double pairs, and every instruction is RN, unguarded and without modifiers. All 37 shaders the game failed to load in play are among them, including `Npc_Zelda_Torch`, `Demo910_Torch`, `DgnObj_IvyBurn`, `EftLoc_MiasmaAppearance` and six `material.Product.140` vertex shaders, which were the missing torch, fire and miasma effects. Since [Ampere 64-bit float ALU](../../../docs/reference/shaders.md#ampere-64-bit-float-alu-f2f-0x110-dadd-dmul-dfma-dsetp-frnd-f2i--i2f) (#3696), they translate, lowered to FP32 as on Switch 1, and the effects render (2026-12-04, below).
  - Resolved: 5 roulibr compute shaders from `roulibr_nvn.dat`. 4 of them (`738a7ae40b71def4`, `ab432a6f2ceb2edb`, `32a8e9fb72b6396c`, `37263a996082ba77`) failed with "more deferred register writes pending at once than shadow registers" ([More deferred writes at once than shadow registers](../../../docs/reference/shaders.md#more-deferred-writes-at-once-than-shadow-registers)), and the fifth, `f5aa4f8bf92f407b`, on `I2F.F32.U64.RP` from a constant buffer pair (`c[1][0]`), because `AI2f64` took only a register pair (the 64-bit integer `I2F` source forms of [Ampere 64-bit float ALU](../../../docs/reference/shaders.md#ampere-64-bit-float-alu-f2f-0x110-dadd-dmul-dfma-dsetp-frnd-f2i--i2f)). All 74 of the archive's compute shaders translate since. None of the movie's 13 shaders is among them, and no game log has asked for them.
- The pre-rendered cutscenes are VP9 1920×1080 movies. Their 13 upscaling shaders are in `Lib/Rouleau/rouleau_resource-legacy.Nin_Ounce_NVN2.sarc.zs`, which the split reads since [roulibr networks without the NDVE wrapper](../../../docs/reference/shaders.md#roulibr-networks-without-the-ndve-wrapper).
- Most RomFS files are zstd with dictionaries (`Pack/ZsDic.pack.zs`), as on Switch 1.

## Mac run

Build with `scripts/build_ipa_from_nsp.py <NUP folder> --platform mac`. The script collects the NRO from the RomFS and rewrites it with the other modules (before `nro_collect.py` read `Pack/ZsDic.pack.zs`, it captured the NRO with a boot). The script prints the launch command at the end. The game autosaves often: choose Continue rather than replaying the prologue.

## Testing

- 2026-12-03, Apple M3 Max, macOS 27.2.1, provisional profile with the keys above. Played through the prologue. The opening pre-rendered cutscene plays (before the split fix it was black). In the cutscene run the game presented at 60 Hz (300-frame samples at p99 16.67 to 50 ms) with peak memory 5,960 MiB. Fire and torch effects were missing (the FP64 shaders above). That run printed 40 `[RED]` lines: 39 for shaders that failed to translate, and one `program has no vertex shader`.
- 2026-12-04, same Mac, built on main `0dfd81e44` with #3696 (chain `b30997c1d3d3`). Torches, fire and miasma render. A clean run from a new file played the prologue to the opening cutscene. The game kept 60 Hz throughout, at 300-frame samples: frame time p50 16.66 ms (at most 16.71), p95 17.42 ms (at most 26.47), interval p99 17.86 ms (20.31 at the 90th percentile, one sample at 51.95). Peak memory was 5,898 MiB in play and 6,379 MiB in the cutscene. The cutscene runs at 30 Hz, its movie's rate: the decoder kept real time (20.00 s of pictures in 20.00 s). The run printed no `[RED]` lines in about 36,000 frames. The sword-hit and enemy sounds, which seemed missing in the first run, play. Its input was recorded with `DM_REC` for the regress route.
- 2026-12-06, Apple M2 Pro (10 cores), macOS 27.2.1, the same route by script from a scratch save: the title, the first save and the whole of the prologue's cutscene, no `[RED]` line. A build of main `efdac60a0a3c`: 60 fps before the movie; in the movie GPU p50 59.7-60.8 ms a frame (19 windows of 300 frames) and each 20.00 s of pictures in 36.3-38.1 s, about 16 pictures a second. Main `7f791a84152a` with the movie network by the host: in the movie GPU p50 23.6-23.7 ms a frame in 15 of 22 windows (29.7-32.3 in three), frame time p50 33.3 ms, 0-4 frames dropped in each window but the last, and the ten blocks in 20.02 20.00 20.00 20.50 20.02 22.40 21.42 20.00 20.00 20.00 s: the movie's rate, its most detailed scenes a little long. Under `DM_NDVE_ENGINE=check` the game's dispatches and the host's run side by side, and a block takes 44-47 s.
- The iPhone and iPad are untested. The 12.9 GB reservation (`mem_reserve`) needs an entitlement that raises iOS's address-space limit, as [Kirby and the Forgotten Land's Switch 2 Edition](../04004D300C5AE001/README.md) describes.

## Open

- Whether any movie or resolution uses the 5 roulibr compute shaders that failed to translate until the two entries above; none of the movie's 13 shaders is among them, and no game log has asked for them.
- Whether the scene before the opening cutscene was too dark only because of the missing effect shaders. Not rechecked since they render.

## Found on this game

- [A game started from the Mac GUI ends at its first Bluetooth request](../../../docs/reference/services.md#a-game-started-from-the-mac-gui-ends-at-its-first-bluetooth-request): with Switch 2 controllers on, started from the GUI on an M4 Max ([issue #3799](https://github.com/seedds/nxnative/issues/3799)).
- [Dictionary-compressed `.nro.zs` modules are missed by `nro_collect.py`](../../../docs/reference/packing.md#dictionary-compressed-nrozs-modules-are-missed-by-nro_collectpy): `.nro/libPorterDll.Nin_Ounce_NVN2.nro.zs` is compressed with `zs.zsdic` from `Pack/ZsDic.pack.zs`. `nro_collect.py` collects it in about two seconds, and the bytes are those of the NRO a capture boot writes (SHA-256 `db9b23be…a49c`), so this game no longer needs that boot.
- [The NRO capture booted before the heap check](../../../docs/reference/memory.md#the-nro-capture-booted-before-the-heap-check): the NSP script now runs a provisional profile's heap check before the NRO capture boot.
- [roulibr networks without the NDVE wrapper](../../../docs/reference/shaders.md#roulibr-networks-without-the-ndve-wrapper): the movie shaders in the Rouleau archive.
- [Ampere 64-bit float ALU](../../../docs/reference/shaders.md#ampere-64-bit-float-alu-f2f-0x110-dadd-dmul-dfma-dsetp-frnd-f2i--i2f) (#3696): the FP64 effect shaders.
- [More deferred writes at once than shadow registers](../../../docs/reference/shaders.md#more-deferred-writes-at-once-than-shadow-registers), and the 64-bit integer `I2F` source forms of [Ampere 64-bit float ALU](../../../docs/reference/shaders.md#ampere-64-bit-float-alu-f2f-0x110-dadd-dmul-dfma-dsetp-frnd-f2i--i2f): the 5 compute shaders of the movie upscaler's archive that failed to translate; all 74 translate.
- [Translated HMMA network shaders scatter wrong values](../../../docs/reference/shaders.md#translated-hmma-network-shaders-scatter-wrong-values): the second layer of the prologue's cutscene's upscaler, run offline on a captured frame, is wrong in 12 of 12 runs as translated and in 0 of 154 with both barriers ordering device memory.
- [The NDVE movie network by the host](../../../docs/reference/shaders.md#the-ndve-movie-network-by-the-host): the prologue's cutscene's movie network, the library's second model. On an M2 Pro 60 ms of GPU a frame as translated dispatches, 23.7 ms by the host ([Frame rate](#frame-rate)).
