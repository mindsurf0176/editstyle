# Structured profile · version 1

Use a single `editstyle-profile` JSON fence inside a `## Profile` section. It stores explicit, validated numeric and preset parameters without filling missing fields with hidden defaults.

- `version`: integer `1`.
- `parameterOrigin`: `authored-trial-values`, `estimated-from-reference`, or `user-specified`.
- Include one or more optional groups; omit any field you have not observed or chosen:
  - `pacing`: `trimSilence` (boolean), `cutInternalSilence` (boolean), `noiseDb` (`-80` to `-10`), `minSilenceSec` (`0.05` to `10`), `padStartSec` (`0` to `2`), `padEndSec` (`0` to `2`), `internalGapSec` (`0` to `2`), `tailBreathSec` (`0` to `5`), `sceneGapSec` (`0` to `5`).
  - `transitions`: `fadeInSec` (`0` to `10`), `fadeOutSec` (`0` to `10`), `defaultCut` (`hard` | `dissolve`), `dissolveSec` (`0` to `5`).
  - `motion`: `stillMotion` (`none` | `auto` | `zoom-in` | `zoom-out` | `pan-left` | `pan-right`), `kenBurnsScale` (`[start, end]`, each `0.5` to `3.0`), `kenBurnsPanPx` (`0` to `300`).
  - `captions`: `enabled` (boolean), `preset` (`default` | `shorts-bold` | `clean-bottom` | `cinematic-soft` | `bold` | `clean` | `highlight`), `position` (`bottom` | `middle` | `top`), `linePercent` (`5` to `95`), `maxCharsLandscape` (`6` to `80`), `maxCharsPortrait` (`4` to `40`), `fontSizePx` (`16` to `120`), `fontWeight` (`100` to `900`), `color` (`#rgb` or `#rrggbb`), `background` (`none`, hex, or `rgb(...)` / `rgba(...)`).
  - `audio`: `targetLufs` (`-36` to `-6`), `bgmVolume` (`0` to `1`), `duckTo` (`0` to `1`), `fadeInSec` (`0` to `10`), `fadeOutSec` (`0` to `10`).
  - `visual`: `aspectRatio` (`9:16` | `16:9` | `1:1` | `4:5` | `3:4` | `preserve`), `framing` (`fill` | `fit`), `brightness` (`0.2` to `2.5`), `contrast` (`0.2` to `2.5`), `saturate` (`0` to `3.0`), `hueDeg` (`-180` to `180`).
  - `vlog` (Montic extension, all keys required): `mood` (`diary`, `playful`, `cinema`), `intervalSec` (2–30 seconds between accents), `stickers`, `zoom`, `sfx` (booleans). Use `editstyle draft VIDEO --auto-vlog --name NAME -o EDITSTYLE.md` when the user wants an automatic styling proposal. Review it in Montic before applying. Do not treat the mood or effect choices as measured properties.
  - Optional `vlog.shots` holds 1–40 entries in eligible video clip order. An empty object leaves a clip alone. Entries may include a bundled `art` with normalized vertical `center` and `height`, a bundled `mark` with normalized `mx`, `my`, `width`, an optional sticker height `mh` and `seconds`, a peak `scale` and a Boolean `pop`. Timeline extraction may also include the three text motion names `in`, `loop`, `out`. Explicit shot entries override mood scheduling.

  - Add `--analysis-dir NEW_FOLDER` to `--match-library` for motion traces, camera estimates, fade/dissolve and color proposals, local PNG candidates and approximate stereo stems. Use `--font-dir TRUSTED_FOLDER` for glyph comparison. A `font` names a local family with bundled fallback. Only use `--include-graphics` when the user wants graphic transfer. It may include a 32 by 32 one-bit `mask` with hex `ink` and `mark` set to `silhouette`. Never publish analysis media without approval.

## Sample a public YouTube reference

Install the EditStyle `match` extra, Chrome and the Node dependencies in a trusted Montic checkout. From the EditStyle checkout, run

```sh
editstyle youtube 'https://youtu.be/OA4HJCyNl0g' --montic ../video-genex -o diary.md
```

Import the Markdown into Montic and preview on a copy with existing text clips. The signed-out player samples up to eight six-second windows. Inspect the evidence timestamps before accepting estimates. Playback restrictions can prevent analysis. Unsampled edits, original fonts, layers and audio cannot be recovered this way.

A sampled vlog shot can specify `screenText` (white, red or yellow) with art and geometry, and `window` (boolean) for the built-in frame. Longer timelines reuse interior text treatments without repeating the frame or zoom. Empty slots retain the target. Optional `vlog.endFade` (0.05–2 seconds) affects only the last main video clip.

### Scan the full timeline

```sh
editstyle youtube 'https://youtu.be/OA4HJCyNl0g' --continuous --montic ../video-genex -o full.md
```

Use this mode for videos up to one hour when a short sample misses reactions. Two signed-out Chrome pages scan 24-second sections at about four frames per second. Keep temporary disk space available alongside the output. The report includes actual sample intervals and possible cuts. Montic maps up to 40 ordered treatments onto existing shots. Check the result before export. Short flashes may fall between samples, and camera motion may resemble an edit. Target words, edit points and audio stay in place.

Optional shot fields include `textInk` (six lowercase hex digits with `screenText`) and `reveal` (0.1 to 0.65 of the opening shot with `window: true`).

### Inspect frames and separate audio

Use a new output directory for each reference. Install the match extra, Korean and English Tesseract language data, Chrome and the Montic checkout dependencies. Use `--montic` if the checkout is elsewhere.

```sh
editstyle youtube 'https://youtu.be/OA4HJCyNl0g' --precision-dir tracks --target-shots 55 -o detail.md
```

Precision mode scans the entire video by default. Use `--start` and `--seconds` for a range of at least one second. Long scans checkpoint roughly every 40 seconds. Retry an interrupted capture with the same arguments to reuse completed sections. The Markdown selects up to 40 treatments by default, or specify `--target-shots` (3–128). Detailed observations stay in `tracks/sections`. Use `--font-dir` to add up to 64 trusted local font files. Keep the signed-out player accessible. Unavailable audio, ads or stalled playback can interrupt capture. This mode runs separately from `--continuous`.

## Save a reusable video style

In Montic, open **Edit Styles**, choose a video or paste a public YouTube link, and save it. In another project, select the saved entry in your library, review the applicable effects and apply to a new timeline. The original clip is not required. Caption looks use the target's existing editable text or WebVTT. A flattened caption in the target cannot be replaced automatically.

The CLI writes a new profile to the shared personal library on every run.

```sh
editstyle learn ./reference.mp4
editstyle learn 'https://youtu.be/Dnzc3SZLWIk' --montic ../video-genex
```

Use the matching Montic and EditStyle source checkouts side by side. In EditStyle, install the match extra in `.venv` with `uv venv` and `uv pip install -e '.[match]'`. Set `EDITSTYLE_SOURCE` and `EDITSTYLE_PYTHON` to trusted paths for a different checkout or interpreter. Local decoding requires FFmpeg and ffprobe. Public playback uses Chrome and the Montic Playwright dependencies, up to one hour. Install Tesseract with Korean and English data for font matching. Profiles contain estimated visual settings and may include pixel cutouts, plus the file stem or video ID. Temporary media is removed after analysis. Audio, transcripts and proprietary plugin data are excluded. Check the cutouts before sharing a style.

YouTube analysis estimates a camcorder opening from repeated recording lights and corner labels in the first minute. Montic rebuilds the PLAY/REC display and running timecode with stickers enabled, scaling the opening to the target edit. It also estimates the dominant dark strip behind white lower captions. Editable lower titles use the measured position, size, padding and opacity. WebVTT uses the caption track settings for color, background, size and position. These estimates do not recover original graphics or tape noise.

For paired photo cutouts in the bottom corners of a browser-style opening, the profile stores portrait slots. With stickers enabled, Montic on macOS samples local MOV, MP4 or M4V clips on the target timeline and fills up to two slots with monochrome cutouts. Missing portraits stay empty. Check for repeated or unintended people. The analysis folder retains reference PNGs and the derived project embeds the selected portraits.

Import the Markdown on a copy of the target timeline. Each two-second window supplies one treatment. The opening analysis can span six seconds. The profile includes compact indexed sticker pixels and measured motion, so inspect it before sharing. Font files and recognized words are omitted. Only a clear font match is applied. A target machine needs the selected font.

The output directory contains transparent PNG cutouts when detected, `measurements.json` with observed timestamps, gaps, tracking scores and font candidates, plus stereo `music.wav`, `effects.wav` and `dialogue.wav`. These are spectral estimates. Percussion, voices and effects can bleed into each other. Audition the tracks separately. Applying the style keeps target audio. Camera motion, occlusion and dropped frames limit tracking. Montic interpolates supported position and scale keys and preserves existing clip animations.

A `trace` point contains normalized time, horizontal and vertical stage offsets and scale. `panel` points hold time and opacity. A shot may include two `decals`, each with a normalized box, 15 RGB palette entries, 96×64 four-bit pixel indices (zero is transparent), and an optional trace. No external paths or scripts are accepted in these fields.
