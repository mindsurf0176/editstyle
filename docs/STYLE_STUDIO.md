# Learning a reusable style

Run `editstyle learn movie.mp4 --name "Weekend" --montic /path/to/video-genex` to add a reference to your local library. Use `--stdout` to inspect the profile without saving. For public YouTube playback, pass the URL in place of the file. Add `--player-audio` for real-time capture with sound (up to one hour). Prefer a local source for repeatable comparisons.

Use `--gpu` for VideoToolbox on supported Macs and `--font-dir` for trusted local font candidates. A glyph match is an estimate. Set `EDITSTYLE_SCENES` to the compiled Montic scene helper for native scene and face measurements outside the app. Montic can reuse completed analysis chunks. `EDITSTYLE_CACHE_MB` defaults to 128 and accepts 16–512.

For optional local music separation, put the Python environment with Demucs and PyTorch first on PATH. Set `EDITSTYLE_DEMUCS` to the absolute path of `scripts/demucs-local.py` and `EDITSTYLE_MODELS` to a directory containing the trusted checkpoint `955717e8-8726e21a.th`. The helper checks the model digest. The default spectral method can confuse dialogue, percussion and effects. Profiles describe audio cues and omit the source soundtrack.

In Montic, select a saved style for each category you want to combine. Save the mix, apply it to a copy and render the same interval as your reference sample. Select the render for comparison. The measurements depend on scene content. Review any correction on a new copy before exporting again.

## Reading reference evidence

Newly learned styles can include a single JSON line under `## Observations`. Readers that only consume the original profile can ignore this section. Existing cached documents require a fresh analysis to gain this evidence.

- `scenes` contains up to 40 ranges with normalized start (`at`) and `end`, optional context in `kind`, mean RGB, grayscale brightness, contrast (standard deviation), saturation and the 5th and 95th luminance percentiles (`black`, `white`). Color measurements use 0–255 units. Strong changes split two-second windows. Temporal medians reduce sensitivity to isolated flashes.
- `fonts` lists at most five ranked local candidates. Scores combine glyph placement with bidirectional outline similarity. The scores are estimates and depend on recognized text and available fonts.
- `captions` reports average character and word counts, punctuation, laughter and Korean/Japanese polite-ending frequencies and median visible durations and gaps in seconds when available. Recognition uses visible captions. The analyzer discards recognized words. Tracking estimates are bounded by the two-second windows.
- `rules` counts sampled windows by inferred context. Zoom, pop and sticker rates range from zero to one. Scale represents the median detected zoom. A context match indicates co-occurrence only.
- `animations` references zero-based portable shot and decal indices. Each additional frame uses normalized local time `at` and the same indexed palette and transparent pixel format as the base decal. Recovery requires a tracked flat-color graphic. Changing silhouettes preserve the flat ink and remove surrounding video. Complex multicolor artwork, partial occlusion and rapid changes may be lost. Each graphic has at most three additional frames. Large documents prioritize the base profile over animation.
