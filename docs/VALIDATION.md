# Validation — 2026-11-27

As of v0.2.0, every dataset uses room labels only: no measurements, units,
area labels, scale bars, dimension lines, ticks or corner notes. Six existing
pilots were updated and another 12 cases were generated and visually inspected.
Historical metric versions are superseded; FP camera-derived values are withdrawn.

| Expanded group | Cases | Room labels visually passed | Full fidelity accepted |
| --- | ---: | ---: | ---: |
| FP Stru3D | 3 | 3 | 0 |
| TDHM3D | 3 | 0 | 0 |
| RealSee3D real-world | 3 | 3 | 0 |
| RealSee3D synthetic | 3 | 3 | 0 |

All 12 new cases passed the no-metric/no-corner-note visual check. This is a
purposive pilot, not random sampling and not a ground-truth accuracy benchmark.
Room-label passes are visual reviewer judgments; three difficult TDHM3D scenes
still have unresolved functional labels. No full-fidelity acceptance means
unresolved or failed geometry, openings or fixture checks, not zero useful content.
All 18 current outputs remain candidates; user review is pending separately.

Three new cases received one targeted retry each: FP entrance placement and
occupied bounds, a real-world invented bathtub, and a synthetic duplicate WC.
Local defects improved, but other fidelity issues remain. Repeated failures
include footprint expansion, furniture orientation/category changes, guessed
openings, perspective furniture faces, and scan artifacts converted to objects.
The skill records these as review gates rather than claiming prompt compliance
proves geometry. Nine helper tests pass, including rejection of all metric
evidence and old metric outputs, ignoring calibration, source hash integrity,
image size/aspect, non-overwrite behavior and rejection of failed promotion.

An offline source/result review page and JSON records were delivered locally.
It includes all 18 cases, separate user check states, image hashes, and JSON
export/import. Source images remain unchanged. Generated working images were
1254 × 1254, uniformly resampled to the original 896 or 4096 square canvas; this
does not create native 4K detail. No raw dataset images or private local paths
are published here. See validation-results.json for redacted per-scene checks.
