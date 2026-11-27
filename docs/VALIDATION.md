# Validation — 2026-11-27

This release was exercised on FP Stru3D and separately on TDHM3D, RealSee3D real-world, and RealSee3D synthetic. The additional groups each have one inspected pilot scene. This is a functional pilot, not a dataset-wide accuracy benchmark.

**Production fidelity gate: not passed.** All six inspected scenes remain candidates. File handling, calibration checks and legible labels do not establish exact geometry. Do not treat the outputs as ground truth or start unattended dataset-wide conversion on the basis of this pilot.

## Additional dataset pilots

| Group | Scene | Input/final size | Metric evidence | Result |
| --- | --- | --- | --- | --- |
| TDHM3D | `00000-kfPV7w3FaU5_floor1` | 896 × 896 | Orthographic scale plus camera correspondence checks; ≈9.0 m traced width | Candidate: living/dining partition and connectivity differ; local geometry and object details need review |
| RealSee3D real-world | `scene_00001` | 4096 × 4096 | Same-scene render-log scale; ≈13.2 m traced width | Candidate: targeted repair removed duplicate WC, invented island and extra study furniture; scan gaps still leave geometry and object details unverified |
| RealSee3D synthetic | `synthetic_scene_00001` | 4096 × 4096 | Same-scene render-log scale; ≈20.5 m traced height | Candidate: main footprint agrees visually; side-table/armchair confusion repaired; small opening and bathroom-fixture details still need review |

Every pilot contains room/zone names. The three non-FP pilots contain sparse dimensions, with no footnotes or corner small print. Indoor images/panoramas were used for authorized semantic cross-checks, including the study labels; they were not supplied to the generator as spatial references.

The generated working images were 1254 × 1254. Full-canvas uniform resampling produced the input-matched final dimensions. In particular, the 4096 × 4096 outputs are **not native 4K-detail generations**. Originals were preserved and checked by SHA-256 during finalization.

RealSee render logs refer to intermediate pending output filenames. Raster dimensions and scale were checked, but the complete pending-to-final provenance cannot be established from the log alone. All displayed dimensions are image-traced approximations, not survey measurements.

Detailed redacted results: [validation-results.json](validation-results.json). Full prompts, images, source paths, intermediate variants and per-scene review JSON remain with the corresponding local dataset outputs and are not uploaded here.

## Earlier FP Stru3D pilot

Three scenes (`stru3d_00000`, `stru3d_00001`, `stru3d_00002`) were generated at 896 × 896 and kept as candidates because of footprint, opening and furnishing differences. The local export contains 3,001 overhead inputs. Its camera_plan metadata is now excluded as unreliable, so the earlier camera-based metric inventory is superseded. Room names were visual identifications rather than dataset semantic ground truth.

## Program checks

Nine tests pass: perspective measurement-plane correction, inconsistent calibration rejection, orthographic scale/length checks, RealSee log/raster matching, evidence handling when metrics are absent, input integrity, aspect-ratio rejection, output overwrite protection, candidate isolation after failed review, and exclusion of source/review commentary from visual prompts. Several assertions are grouped within each test.

Codex skill-format validation passes. Remote installation is tested separately before delivery. These checks verify the workflow mechanics; they do not turn the visual review assertions into automated geometry or semantics proofs.

## FP Stru3D metric correction

The FP Stru3D camera_plan export was subsequently identified by the user as
unreliable. All earlier camera-derived dimensions are withdrawn. The adapter
now ignores this directory and rejects the legacy fpstru3d_plane method. Without
independent trustworthy calibration, FP results must contain room names only,
with no dimension annotation. Internal JSON consistency never established
physical accuracy or RGB registration. Expanded visual validation is pending.
