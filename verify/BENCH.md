# Bob native benchmark

- Machine: Apple M5 Pro, 18 cores, 48 GB, Darwin 27.2.0; bob 0.1.3 (copy of crate/target/release/bob); release profile (commit 84349cf, sha256 8c9b4e64553f)
- Date: 2026-12-19 19:02 (local); median of 21 runs after a warm-up (3 for renders), one process at a time; load average 12.16, 10.18, 6.55 at start, 19.49, 14.79, 9.24 at end; 195.6 s in all.
- Upstream figures: bench/results/blender.json and steps.json, Intel(R) Xeon(R) Processor @ 2.10GHz, 4 cores, Linux, bob 0.1.0, shared machine (load 1.45, 3.77, 6.55).
- **Different hardware, OS and Bob version: the up/ours ratios are a rough guide, not a like-for-like comparison.**
- spread = (p75 - p25) / median of the runs, a noise estimate per row.

Cold start (`bob version`): 2.50 ms (spread 9.5%), upstream 0.97 ms.

## Geometric means over 32 tasks (upstream time / ours; above 1 = we are faster)

- In-process modelling (`eval_ms`): **2.05x**
- Whole process (`eval --out x.glb`, wall): **0.91x**
- Noise: median spread 4.5%, worst 9.6%

### Smallest speed-up (eval_ms)

| task | eval_ms ours | upstream | up/ours | wall ms ours | upstream | up/ours |
|---|---|---|---|---|---|---|
| step_block | 0.130 | 0.201 | 1.55x | 2.44 | 1.19 | 0.49x |
| hollow_cube | 0.314 | 0.508 | 1.62x | 2.68 | 1.95 | 0.73x |
| table_frame | 0.147 | 0.260 | 1.77x | 2.55 | 1.64 | 0.64x |
| mirrored_bracket | 0.634 | 1.121 | 1.77x | 3.07 | 2.25 | 0.73x |
| l_bracket | 0.650 | 1.170 | 1.80x | 3.10 | 2.86 | 0.92x |

### Largest speed-up (eval_ms)

| task | eval_ms ours | upstream | up/ours | wall ms ours | upstream | up/ours |
|---|---|---|---|---|---|---|
| pipe_tee | 3.208 | 8.770 | 2.73x | 6.03 | 9.67 | 1.60x |
| pedestal_bowl | 0.077 | 0.204 | 2.66x | 2.57 | 1.41 | 0.55x |
| stepped_shaft | 0.090 | 0.237 | 2.64x | 2.59 | 2.53 | 0.98x |
| pipe_elbow | 1.215 | 3.183 | 2.62x | 3.99 | 5.02 | 1.26x |
| dice | 1.521 | 3.751 | 2.47x | 4.37 | 6.76 | 1.55x |

<details><summary>All tasks</summary>

| task | eval_ms | spread | upstream | up/ours | wall ms | spread | upstream | up/ours |
|---|---|---|---|---|---|---|---|---|
| arched_bridge | 0.285 | 4.3% | 0.516 | 1.81x | 2.68 | 6.7% | 1.67 | 0.62x |
| beveled_enclosure | 0.233 | 3.9% | 0.434 | 1.86x | 2.59 | 6.3% | 1.60 | 0.62x |
| bolt | 0.275 | 5.2% | 0.560 | 2.04x | 2.61 | 5.8% | 1.59 | 0.61x |
| chess_pawn | 1.626 | 2.4% | 3.708 | 2.28x | 4.64 | 3.4% | 7.12 | 1.53x |
| cone_funnel | 1.912 | 1.8% | 3.459 | 1.81x | 4.58 | 3.6% | 5.57 | 1.22x |
| crossed_cyls | 0.360 | 5.1% | 0.681 | 1.89x | 2.77 | 8.0% | 2.27 | 0.82x |
| cup_holder | 1.051 | 3.0% | 2.342 | 2.23x | 3.54 | 3.4% | 3.51 | 0.99x |
| dice | 1.521 | 4.9% | 3.751 | 2.47x | 4.37 | 3.1% | 6.76 | 1.55x |
| flange_plate | 1.631 | 6.1% | 3.203 | 1.96x | 4.15 | 2.9% | 5.07 | 1.22x |
| gear_blank | 1.969 | 5.2% | 3.671 | 1.86x | 4.55 | 3.6% | 5.74 | 1.26x |
| hex_nut | 0.414 | 3.5% | 0.806 | 1.95x | 2.83 | 5.2% | 2.33 | 0.82x |
| hollow_cube | 0.314 | 5.5% | 0.508 | 1.62x | 2.68 | 5.2% | 1.95 | 0.73x |
| keycap | 0.538 | 4.6% | 1.060 | 1.97x | 2.95 | 4.2% | 2.24 | 0.76x |
| knob | 1.448 | 2.2% | 3.258 | 2.25x | 4.01 | 4.0% | 5.26 | 1.31x |
| l_bracket | 0.650 | 2.7% | 1.170 | 1.80x | 3.10 | 6.6% | 2.86 | 0.92x |
| lens_cap | 1.127 | 2.6% | 2.636 | 2.34x | 3.64 | 3.3% | 4.38 | 1.20x |
| mirrored_bracket | 0.634 | 4.2% | 1.121 | 1.77x | 3.07 | 3.9% | 2.25 | 0.73x |
| pedestal_bowl | 0.077 | 7.5% | 0.204 | 2.66x | 2.57 | 7.7% | 1.41 | 0.55x |
| pegboard | 1.897 | 4.2% | 3.954 | 2.08x | 4.43 | 4.4% | 5.43 | 1.23x |
| pipe_elbow | 1.215 | 2.7% | 3.183 | 2.62x | 3.99 | 5.0% | 5.02 | 1.26x |
| pipe_tee | 3.208 | 3.9% | 8.770 | 2.73x | 6.03 | 3.2% | 9.67 | 1.60x |
| shelled_box | 0.100 | 6.1% | 0.189 | 1.89x | 2.48 | 5.4% | 1.73 | 0.70x |
| slotted_block | 0.397 | 2.4% | 0.834 | 2.10x | 2.84 | 6.1% | 2.38 | 0.84x |
| spool | 0.981 | 3.4% | 2.054 | 2.09x | 3.43 | 7.6% | 3.55 | 1.04x |
| step_block | 0.130 | 6.8% | 0.201 | 1.55x | 2.44 | 3.9% | 1.19 | 0.49x |
| stepped_shaft | 0.090 | 5.6% | 0.237 | 2.64x | 2.59 | 8.1% | 2.53 | 0.98x |
| subdiv_blob | 0.126 | 6.4% | 0.260 | 2.07x | 2.52 | 9.6% | 1.71 | 0.68x |
| subdiv_mug | 0.583 | 3.5% | 1.193 | 2.05x | 3.16 | 5.4% | 3.53 | 1.12x |
| table_frame | 0.147 | 3.0% | 0.260 | 1.77x | 2.55 | 8.3% | 1.64 | 0.64x |
| torus_link | 1.110 | 3.0% | 2.492 | 2.24x | 4.03 | 6.6% | 4.84 | 1.20x |
| vent_panel | 0.419 | 5.7% | 0.765 | 1.82x | 2.83 | 4.9% | 1.61 | 0.57x |
| washer | 0.559 | 3.6% | 1.107 | 1.98x | 2.96 | 6.1% | 2.86 | 0.97x |

</details>

## Step-by-step (eval + write GLB, whole process)

| step | wall ms | upstream | up/ours |
|---|---|---|---|
| gear_blank_0 (hub cylinder) | 2.42 | 1.07 | 0.44x |
| gear_blank_1 (add 16 teeth) | 4.21 | 4.06 | 0.96x |
| gear_blank_2 (cut the bore) | 4.60 | 5.32 | 1.15x |
| pipe_tee_0 (main pipe) | 2.46 | 1.30 | 0.53x |
| pipe_tee_1 (add branch) | 3.34 | 3.42 | 1.02x |
| pipe_tee_2 (cut main bore) | 4.52 | 6.80 | 1.51x |
| pipe_tee_3 (cut branch bore) | 5.95 | 11.59 | 1.95x |
| pegboard_0 (board) | 2.35 | 0.87 | 0.37x |
| pegboard_1 (drill row 1) | 3.09 | 2.90 | 0.94x |
| pegboard_2 (drill row 2) | 4.40 | 6.96 | 1.58x |

## Renders (whole process, PNG written)

Upstream publishes no per-scene render times; the only figure is docs/render_compare/README.md (~2.4 s for scene.pipe at 640x480, 16 spp, on a loaded 4-core machine).

| scene | settings | wall ms | spread |
|---|---|---|---|
| docs/render_compare/scene.pipe | size=(640, 480), spp=64, bounces=6, tonemap="none" (16 spp; upstream README ~2400 ms (loaded 4-core Xeon)) | 151 | 1.3% |
| examples/alpine_valley.pipe | size=(640, 400), spp=32, exposure=-0.3 (own size/spp) | 524 | 1.3% |
| examples/animation.pipe | size=(480, 360), spp=24 (own size/spp, frame 1 only) | 98 | 6.0% |
| examples/camera_lens.pipe | size=(640, 360), spp=64, tonemap="agx", lens=0.7 (own size/spp) | 297 | 2.4% |
| examples/emissive_lights.pipe | size=(640, 400), spp=128, bounces=8 (own size/spp) | 2366 | 1.9% |
| examples/furnace_test.pipe | size=(160, 120), spp=256, bounces=64, ground=false, denoise=false, ton (own size/spp) | 42 | 1.3% |
| examples/interior_table.pipe | size=(640, 480), spp=256, bounces=8, ground=false, exposure=1.0 (own size/spp) | 17985 | 3.9% |
| examples/material_spheres.pipe | size=(640, 360), spp=64, bounces=8 (own size/spp) | 645 | 1.2% |
| examples/night_skyline.pipe | size=(640, 400), spp=64 (own size/spp) | 443 | 1.0% |
| examples/outdoor_sun_sky.pipe | size=(640, 400), spp=64, bounces=6 (own size/spp) | 370 | 1.0% |
| examples/physical_sky_sunset.pipe | size=(640, 400), spp=32, exposure=0.5 (own size/spp) | 579 | 1.0% |
| examples/rounded_edges.pipe | size=(640, 360), spp=64, tonemap="agx" (own size/spp) | 433 | 1.3% |
| examples/shader_showcase.pipe | size=(640, 480), spp=128, bounces=6 (own size/spp) | 2329 | 4.1% |
| examples/studio_product.pipe | size=(640, 480), spp=128, bounces=8, ground=false (own size/spp) | 3782 | 0.3% |
| examples/terrain_alpine.pipe | size=(640, 400), spp=32 (own size/spp) | 454 | 2.2% |
| examples/terrain_mountains.pipe | size=(640, 400), spp=32 (own size/spp) | 448 | 1.9% |
| examples/threejs_scene.pipe | size=(640, 480), spp=64, bounces=6 (own size/spp) | 2045 | 1.8% |
| bench/photoreal/landscape.pipe | size=(960, 540), spp=96, bounces=6, ground=false, tonemap="agx" (own size/spp) | 4955 | 1.2% |
| bench/photoreal/product.pipe | size=(960, 540), spp=128, bounces=8, ground=false, tonemap="agx", roun (own size/spp) | 5231 | 0.8% |
| bench/photoreal/street.pipe | size=(960, 540), spp=128, bounces=6, ground=false, tonemap="agx" (own size/spp) | 4578 | 0.4% |


## Notes

- Load: the load average above is mostly Bob's own renders (a render uses every core; the tasks and
  steps run single-threaded first). Cross-check: two other full runs the same afternoon gave eval_ms
  2.01x / 2.04x and wall 0.88x / 0.89x geomeans, within 2% of this one.
- Whole-process wall time is dominated by process start on macOS: `bob version` takes 2.4-2.5 ms here
  against 0.97 ms on upstream's Linux box, so small tasks are slower end to end even though modelling is
  about 2x faster. The larger tasks (pipe_tee, dice, chess_pawn) are faster end to end too.
- Renders: upstream publishes no per-scene times. Every render here is byte-for-byte reproducible:
  two runs and threads=1/3/7 give identical PNGs (6 scenes at full size, 27 at 160x120; see
  `scripts/verify.py --determinism`).

## Build flags tried (scratch build dirs only, same sources)

| flags | binary | verify.py | eval_ms vs current (interleaved, 31 runs x 32 tasks) | renders |
|---|---|---|---|---|
| current release profile (opt 3, fat LTO, 1 CGU) | 898,096 B | 33 bit-identical / 4 within tolerance | 1 | 1 |
| `-C target-cpu=apple-m1` | byte-identical to current (the aarch64-apple-darwin default CPU is apple-m1) | same | same binary | same binary |
| `-C target-cpu=native` (apple-m5) | 901,408 B | 33 / 4; 684 eval fields and 67 smoke renders bit-identical to current | geomean 1.009 (0.9% slower), per task 0.98-1.04 | 0.994-1.009 |
| noise floor: current vs itself | | | geomean 1.000, per task 0.98-1.02 | 0.999-1.009 |

All three have the same 304 fused multiply-add instructions (from explicit mul_add in the sources),
so no flag adds FMA contraction. target-cpu=native gives no gain above noise and would tie the binary
to M5-class CPUs; recommendation: keep the current profile.
