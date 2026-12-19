# Reference inventory (upstream 0106c9e6, bob source version 0.1.3)

Generated with `python3 scripts/verify.py --inventory`; notes added by hand.

Summary
- `bob version` -> `bob 0.1.3` (src/cli.rt VERSION); `bob spec` -> SPEC raw string in src/lang.rt (exact).
- Numeric geometry references exist only for the 32 bench/tasks (+ bench/steps/pegboard_2, same script as
  tasks/pegboard): bench/results/blender.json `bob_self` (watertight, components, genus, full-precision volume)
  and `check.bob` (Bob's GLB read back in Blender: bbox size in float32, welded V and triangle count).
  **These were written by bob 0.1.0 (sha256 687c7988...), not by the 0.1.3 in dist/ (d3d0ffe9...).**
- bench/cases: property references from each `# check:` line (bench/fuzz.py semantics), no V/F/vol numbers.
  `check: all *` and `check: sculta X` also compare against Sculta (not available): that part is missing.
- bench/regress: known upstream bugs, expected to fail (XFAIL); no numbers.
- Renders: docs/render_compare/bob_raw.png (scene.pipe, 640x480 64 spp, older build) and the white furnace
  (examples/furnace_test.pipe: flat sRGB 188, from its comment). cases 42/47/48/49 check y4m size / luma.
- No reference at all: 18 of 19 examples (V, F, WT, NM, B, g, vol, bbox and pictures), bench/steps except
  pegboard_2, bench/photoreal, docs/render_compare/equal_time. README's mug output has no script; README's
  plate.pipe has no output.
- The official binary dist/bob-linux-x86_64 is in the upstream tree but only runs on x86-64 Linux (Rosetta is
  known to give wrong results). `scripts/verify.py --bob <linux bob> --capture DIR [--render-smoke]` on such a
  machine records a full reference that `--ref DIR` then compares field by field.

Extra cases (verify/extra/, ours)
- issue34_{a,b,c}.pipe: scripts copied verbatim from github.com/bndrwe/bob issue #34; expected values in
  verify/extra/expected.json are the issue's qemu-x86_64 numbers (official bob 0.1.0 binary). Compared
  bit-exact. b: V F T WT B NM C g vol area; c: V F T WT C g vol (issue gives no area/B/NM for c);
  a: issue gives no numbers, so only a closed unit cube (WT C g vol=1) is checked.
- readme_plate.pipe: the README plate example; the issue gives only watertight, components 1, genus 5.

External downloads (not run)
- examples/textures/fetch.sh: 6 JPEGs from raw.githubusercontent.com/mrdoob/three.js/dev/examples/textures/
  (hardwood2_{diffuse,bump,roughness}, brick_{diffuse,bump,roughness}), converted to .hdr by tools/totex.py
  (needs PIL). Used by examples/photo_textures.pipe only.
- bench/photoreal/fetch_hdr.sh: 7 .hdr maps (three.js examples/textures/equirectangular/). Used by
  examples/hdri_lighting.pipe, examples/wear_and_dirt.pipe, bench/photoreal/{closeup,interior}.pipe,
  docs/render_compare/equal_time/{cup,interior}.pipe.
- Eval works without them; only rendering fails ("can't read the picture"), reported as SKIP.

Per file
```
bob version ref: 0.1.3 (src/cli.rt); bob spec ref: src/lang.rt SPEC (5088 chars)
file                                                   geometry reference | other reference | external assets
verify/extra/issue34_a.pipe                            verify/extra/expected.json (issue #34, bob 0.1.0 under QEMU), bit-exact: p: WT C g vol | none | -
verify/extra/issue34_b.pipe                            verify/extra/expected.json (issue #34, bob 0.1.0 under QEMU), bit-exact: p: V F T WT B NM C g vol area | none | -
verify/extra/issue34_c.pipe                            verify/extra/expected.json (issue #34, bob 0.1.0 under QEMU), bit-exact: p: V F T WT C g vol | none | -
verify/extra/readme_plate.pipe                         verify/extra/expected.json (issue #34, bob 0.1.0 under QEMU), bit-exact: plate: WT C g | none | -
examples/alpine_valley.pipe                            none | none | -
examples/animation.pipe                                none | none | -
examples/camera_lens.pipe                              none | none | -
examples/emissive_lights.pipe                          none | none | -
examples/furnace_test.pipe                             none | render: flat sRGB 188 (comment) | -
examples/hdri_lighting.pipe                            none | none | bench/photoreal/hdr/venice_sunset_1k.hdr
examples/interior_table.pipe                           none | none | -
examples/material_spheres.pipe                         none | none | -
examples/night_skyline.pipe                            none | none | -
examples/outdoor_sun_sky.pipe                          none | none | -
examples/photo_textures.pipe                           none | none | examples/textures/hardwood2_diffuse.hdr, examples/textures/hardwood2_roughness.hdr, examples/textures/hardwood2_bump.hdr, examples/textures/brick_diffuse.hdr, examples/textures/brick_roughness.hdr, examples/textures/brick_bump.hdr
examples/physical_sky_sunset.pipe                      none | none | -
examples/rounded_edges.pipe                            none | none | -
examples/shader_showcase.pipe                          none | none | -
examples/studio_product.pipe                           none | none | -
examples/terrain_alpine.pipe                           none | none | -
examples/terrain_mountains.pipe                        none | none | -
examples/threejs_scene.pipe                            none | none | -
examples/wear_and_dirt.pipe                            none | none | bench/photoreal/hdr/pedestrian_overpass_1k.hdr
bench/tasks/arched_bridge.pipe                         blender.json (bob 0.1.0): WT C g vol bbox-size; V/T Blender-welded (soft) | timing: results/blender.json | -
bench/tasks/beveled_enclosure.pipe                     blender.json (bob 0.1.0): WT C g vol bbox-size; V/T Blender-welded (soft) | timing: results/blender.json | -
bench/tasks/bolt.pipe                                  blender.json (bob 0.1.0): WT C g vol bbox-size; V/T Blender-welded (soft) | timing: results/blender.json | -
bench/tasks/chess_pawn.pipe                            blender.json (bob 0.1.0): WT C g vol bbox-size; V/T Blender-welded (soft) | timing: results/blender.json | -
bench/tasks/cone_funnel.pipe                           blender.json (bob 0.1.0): WT C g vol bbox-size; V/T Blender-welded (soft) | timing: results/blender.json | -
bench/tasks/crossed_cyls.pipe                          blender.json (bob 0.1.0): WT C g vol bbox-size; V/T Blender-welded (soft) | timing: results/blender.json | -
bench/tasks/cup_holder.pipe                            blender.json (bob 0.1.0): WT C g vol bbox-size; V/T Blender-welded (soft) | timing: results/blender.json | -
bench/tasks/dice.pipe                                  blender.json (bob 0.1.0): WT C g vol bbox-size; V/T Blender-welded (soft) | timing: results/blender.json | -
bench/tasks/flange_plate.pipe                          blender.json (bob 0.1.0): WT C g vol bbox-size; V/T Blender-welded (soft) | timing: results/blender.json | -
bench/tasks/gear_blank.pipe                            blender.json (bob 0.1.0): WT C g vol bbox-size; V/T Blender-welded (soft) | timing: results/blender.json | -
bench/tasks/hex_nut.pipe                               blender.json (bob 0.1.0): WT C g vol bbox-size; V/T Blender-welded (soft) | timing: results/blender.json | -
bench/tasks/hollow_cube.pipe                           blender.json (bob 0.1.0): WT C g vol bbox-size; V/T Blender-welded (soft) | timing: results/blender.json | -
bench/tasks/keycap.pipe                                blender.json (bob 0.1.0): WT C g vol bbox-size; V/T Blender-welded (soft) | timing: results/blender.json | -
bench/tasks/knob.pipe                                  blender.json (bob 0.1.0): WT C g vol bbox-size; V/T Blender-welded (soft) | timing: results/blender.json | -
bench/tasks/l_bracket.pipe                             blender.json (bob 0.1.0): WT C g vol bbox-size; V/T Blender-welded (soft) | timing: results/blender.json | -
bench/tasks/lens_cap.pipe                              blender.json (bob 0.1.0): WT C g vol bbox-size; V/T Blender-welded (soft) | timing: results/blender.json | -
bench/tasks/mirrored_bracket.pipe                      blender.json (bob 0.1.0): WT C g vol bbox-size; V/T Blender-welded (soft) | timing: results/blender.json | -
bench/tasks/pedestal_bowl.pipe                         blender.json (bob 0.1.0): WT C g vol bbox-size; V/T Blender-welded (soft) | timing: results/blender.json | -
bench/tasks/pegboard.pipe                              blender.json (bob 0.1.0): WT C g vol bbox-size; V/T Blender-welded (soft) | timing: results/blender.json | -
bench/tasks/pipe_elbow.pipe                            blender.json (bob 0.1.0): WT C g vol bbox-size; V/T Blender-welded (soft) | timing: results/blender.json | -
bench/tasks/pipe_tee.pipe                              blender.json (bob 0.1.0): WT C g vol bbox-size; V/T Blender-welded (soft) | timing: results/blender.json | -
bench/tasks/shelled_box.pipe                           blender.json (bob 0.1.0): WT C g vol bbox-size; V/T Blender-welded (soft) | timing: results/blender.json | -
bench/tasks/slotted_block.pipe                         blender.json (bob 0.1.0): WT C g vol bbox-size; V/T Blender-welded (soft) | timing: results/blender.json | -
bench/tasks/spool.pipe                                 blender.json (bob 0.1.0): WT C g vol bbox-size; V/T Blender-welded (soft) | timing: results/blender.json | -
bench/tasks/step_block.pipe                            blender.json (bob 0.1.0): WT C g vol bbox-size; V/T Blender-welded (soft) | timing: results/blender.json | -
bench/tasks/stepped_shaft.pipe                         blender.json (bob 0.1.0): WT C g vol bbox-size; V/T Blender-welded (soft) | timing: results/blender.json | -
bench/tasks/subdiv_blob.pipe                           blender.json (bob 0.1.0): WT C g vol bbox-size; V/T Blender-welded (soft) | timing: results/blender.json | -
bench/tasks/subdiv_mug.pipe                            blender.json (bob 0.1.0): WT C g vol bbox-size; V/T Blender-welded (soft) | timing: results/blender.json | -
bench/tasks/table_frame.pipe                           blender.json (bob 0.1.0): WT C g vol bbox-size; V/T Blender-welded (soft) | timing: results/blender.json | -
bench/tasks/torus_link.pipe                            blender.json (bob 0.1.0): WT C g vol bbox-size; V/T Blender-welded (soft) | timing: results/blender.json | -
bench/tasks/vent_panel.pipe                            blender.json (bob 0.1.0): WT C g vol bbox-size; V/T Blender-welded (soft) | timing: results/blender.json | -
bench/tasks/washer.pipe                                blender.json (bob 0.1.0): WT C g vol bbox-size; V/T Blender-welded (soft) | timing: results/blender.json | -
bench/cases/00_identical_boxes.pipe                    none | check: all * (wt + identities/invariance; Sculta part missing) | -
bench/cases/01_identical_cyl_chain.pipe                none | check: all * (wt + identities/invariance; Sculta part missing) | -
bench/cases/02_touch_face.pipe                         none | check: all * (wt + identities/invariance; Sculta part missing) | -
bench/cases/03_touch_edge.pipe                         none | check: all * (wt + identities/invariance; Sculta part missing) | -
bench/cases/04_touch_vertex.pipe                       none | check: all * (wt + identities/invariance; Sculta part missing) | -
bench/cases/05_inside.pipe                             none | check: all * (wt + identities/invariance; Sculta part missing) | -
bench/cases/06_inside_tangent.pipe                     none | check: all * (wt + identities/invariance; Sculta part missing) | -
bench/cases/07_coplanar_tops.pipe                      none | check: all * (wt + identities/invariance; Sculta part missing) | -
bench/cases/08_sliver_1e-6.pipe                        none | check: all * (wt + identities/invariance; Sculta part missing) | -
bench/cases/09_cone_apex_on_face.pipe                  none | check: all * (wt + identities/invariance; Sculta part missing) | -
bench/cases/10_coaxial_cyl_segs.pipe                   none | check: all * (wt + identities/invariance; Sculta part missing) | -
bench/cases/11_cyl_half_seg_rot.pipe                   none | check: all * (wt + identities/invariance; Sculta part missing) | -
bench/cases/12_tiny_scale.pipe                         none | check: all * (wt + identities/invariance; Sculta part missing) | -
bench/cases/13_large_scale.pipe                        none | check: all * (wt + identities/invariance; Sculta part missing) | -
bench/cases/14_bevel_cyl12_rot.pipe                    none | check: all * (wt + identities/invariance; Sculta part missing) | -
bench/cases/15_bevel_array_rim.pipe                    none | check: all * (wt + identities/invariance; Sculta part missing) | -
bench/cases/16_sphere_rings2.pipe                      none | check: all * (wt + identities/invariance; Sculta part missing) | -
bench/cases/17_mirror_diamond_edge.pipe                none | check: all * (wt + identities/invariance; Sculta part missing) | -
bench/cases/18_cone_array_vertex.pipe                  none | check: all * (wt + identities/invariance; Sculta part missing) | -
bench/cases/19_shell_then_cut.pipe                     none | check: all * (wt + identities/invariance; Sculta part missing) | -
bench/cases/20_nested_comprehension.pipe               none | check: crash p; comment: p has 7 components | -
bench/cases/21_segs_out_of_range.pipe                  none | check: all * (wt + identities/invariance; Sculta part missing) | -
bench/cases/22_counts_out_of_range.pipe                none | check: all * (wt + identities/invariance; Sculta part missing) | -
bench/cases/23_sphere_torus_rings.pipe                 none | check: all * (wt + identities/invariance; Sculta part missing) | -
bench/cases/24_tube_mitre.pipe                         none | check: all * (wt + identities/invariance; Sculta part missing) | -
bench/cases/25_mm_scale_weld.pipe                      none | check: all * (wt + identities/invariance; Sculta part missing) | -
bench/cases/26_bevel_slanted_vertical.pipe             none | check: all * (wt + identities/invariance; Sculta part missing) | -
bench/cases/27_bevel_concave_untouched.pipe            none | check: all * (wt + identities/invariance; Sculta part missing) | -
bench/cases/28_radial_axis_x.pipe                      none | check: all * (wt + identities/invariance; Sculta part missing) | -
bench/cases/29_extrude2d_reversed_z.pipe               none | check: all * (wt + identities/invariance; Sculta part missing) | -
bench/cases/30_bevel_width_clamp.pipe                  none | check: all * (wt + identities/invariance; Sculta part missing) | -
bench/cases/31_inspect_bad_obj.pipe                    none | check: error inspect (expected clean error) | -
bench/cases/32_hdri_huge_header.pipe                   none | check: error render (expected clean error) | bench/cases/32_hdri_huge_header.pipe
bench/cases/33_far_from_origin.pipe                    none | check: crash * | -
bench/cases/34_render_huge_size.pipe                   none | check: error render (expected clean error) | -
bench/cases/35_shader_far_scale.pipe                   none | check: renders * | -
bench/cases/36_tjunction_spike.pipe                    none | check: wt U_t | -
bench/cases/37_bevel_concave_fill.pipe                 none | check: sculta C (Sculta missing; wt/crash only) | -
bench/cases/38_missing_texture.pipe                    none | check: error render (expected clean error) | bench/cases/no_such_texture.hdr
bench/cases/39_anim_zero_frames.pipe                   none | check: error render (expected clean error) | -
bench/cases/40_anim_negative_frames.pipe               none | check: error render (expected clean error) | -
bench/cases/41_anim_huge_frames.pipe                   none | check: error render (expected clean error) | -
bench/cases/42_anim_y4m_length.pipe                    none | check: y4m 330 | -
bench/cases/43_revolve_smooth_normals.pipe             none | check: normals * | -
bench/cases/44_render_unknown_view.pipe                none | check: error eval (expected clean error) | -
bench/cases/45_render_unknown_tonemap.pipe             none | check: error eval (expected clean error) | -
bench/cases/46_render_huge_spp.pipe                    none | check: error render (expected clean error) | -
bench/cases/47_bevel_short_neighbour.pipe              none | check: sculta B (Sculta missing; wt/crash only) | -
bench/cases/47_render_alpha_passthrough.pipe           none | check: luma 240..255 | -
bench/cases/48_bevel_no_loose_sliver.pipe              none | check: sculta B (Sculta missing; wt/crash only) | -
bench/cases/48_render_alpha_zero_emit.pipe             none | check: luma 0..0 | -
bench/cases/49_quarter_turn_exact.pipe                 none | check: wt R | -
bench/cases/49_render_alpha_light_mis.pipe             none | check: luma 150..180 | -
bench/cases/50_near_miss_warns.pipe                    none | check: warns 1 | -
bench/cases/51_near_miss_quiet.pipe                    none | check: warns 0 | -
bench/cases/52_bevel_intersect_rot.pipe                none | check: wt A | -
bench/cases/53_intersect_bevel_sphere.pipe             none | check: wt A | -
bench/cases/54_expr_deep_parens.pipe                   none | check: error eval (expected clean error) | -
bench/cases/55_expr_deep_chain.pipe                    none | check: error eval (expected clean error) | -
bench/cases/56_shell_thin_face_union.pipe              none | check: wt A | -
bench/cases/57_bevel_fill_slit_translate.pipe          none | check: inv_t A | -
bench/regress/crash-add_shell-box-s43.pipe             none | check: crash *; known upstream bug (XFAIL) | -
bench/regress/crash-bevel_cut_rot-box_cyl-s128.pipe    none | check: crash *; known upstream bug (XFAIL) | -
bench/regress/crash-bevel_mirror-box_sphere-s191.pipe  none | check: crash *; known upstream bug (XFAIL) | -
bench/regress/crash-cut_shell-box_cyl-s49.pipe         none | check: crash *; known upstream bug (XFAIL) | -
bench/regress/wt-B-add_shell-box_cyl_sphere-s151.pipe  none | check: wt B; known upstream bug (XFAIL) | -
bench/regress/wt-B-mirror_radial_shell-box-s59.pipe    none | check: wt B; known upstream bug (XFAIL) | -
bench/regress/wt-D-none-cyl-s320.pipe                  none | check: wt D; known upstream bug (XFAIL) | -
bench/steps/gear_blank_0.pipe                          none | timing: results/steps.json | -
bench/steps/gear_blank_1.pipe                          none | timing: results/steps.json | -
bench/steps/gear_blank_2.pipe                          none | timing: results/steps.json | -
bench/steps/pegboard_0.pipe                            none | timing: results/steps.json | -
bench/steps/pegboard_1.pipe                            none | timing: results/steps.json | -
bench/steps/pegboard_2.pipe                            same script as bench/tasks/pegboard.pipe -> blender.json | timing: results/steps.json | -
bench/steps/pipe_tee_0.pipe                            none | timing: results/steps.json | -
bench/steps/pipe_tee_1.pipe                            none | timing: results/steps.json | -
bench/steps/pipe_tee_2.pipe                            none | timing: results/steps.json | -
bench/steps/pipe_tee_3.pipe                            none | timing: results/steps.json | -
bench/photoreal/closeup.pipe                           none | none | bench/photoreal/hdr/venice_sunset_1k.hdr
bench/photoreal/interior.pipe                          none | none | bench/photoreal/hdr/san_giuseppe_bridge_2k.hdr
bench/photoreal/landscape.pipe                         none | none | -
bench/photoreal/product.pipe                           none | none | -
bench/photoreal/street.pipe                            none | none | -
docs/render_compare/scene.pipe                         none | render: bob_raw.png 640x480 (PSNR) | -
docs/render_compare/equal_time/cup.pipe                none | none | ../../../bench/photoreal/hdr/venice_sunset_1k.hdr
docs/render_compare/equal_time/interior.pipe           none | none | ../../../bench/photoreal/hdr/san_giuseppe_bridge_2k.hdr
docs/render_compare/equal_time/still.pipe              none | none | -

142 files: 37 with numeric geometry reference, 116 with any reference, 26 with none
```
