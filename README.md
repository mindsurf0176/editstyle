<p align="center">
  <img src="assets/editstyle-header.svg" width="100%" alt="EditStyle — Video editing rules in Markdown">
</p>

<p align="center">
  <a href="https://github.com/mindsurf0176/editstyle/releases/download/v0.3.0/editstyle-skill.zip"><strong>Download skill ZIP</strong></a> ·
  <a href="#11-presets">11 presets</a> ·
  <a href="#try-the-cli">CLI</a> ·
  <a href="#connect-your-editor">MCP</a> ·
  <a href="README.ko.md">한국어</a>
</p>

**EditStyle** saves your editing choices in one [`EDITSTYLE.md`](examples/calm-interview.en.editstyle.md) file. Give it to another editor or ask Codex or Claude to plan the next cut with the same pacing, captions and sound.

## One style, many interviews

A pause can mean the interviewer is still setting up, or the guest is choosing their words. Tell your editor which one to keep.

> **Rhythm**<br>
> Trim the wait after a question, but keep a short pause when the speaker is thinking. Cut at the end of a thought. Keep breaths within a sentence.
>
> **Subtitles**<br>
> Caption the full answer. Break lines at phrase boundaries.
>
> **Audio**<br>
> Keep the voice and room tone. Leave out music.

[Read the full example](examples/calm-interview.en.editstyle.md) · [Start with a blank template](skills/editstyle/assets/EDITSTYLE.template.md)

## Use the skill

1. [Download the skill ZIP](https://github.com/mindsurf0176/editstyle/releases/download/v0.3.0/editstyle-skill.zip) and unzip it. Keep the entire `editstyle` folder together.
2. Place the folder in `~/.agents/skills/` for **Codex** or `~/.claude/skills/` for **Claude Code**. You should see `editstyle/SKILL.md` inside that directory.
3. Attach your style file and a timestamped transcript, then ask your agent to review the cut.

> Use EditStyle to find three pauses I could trim and one worth keeping. Quote the words on either side of each pause, include timestamps and explain your choices. Leave the timeline untouched.

The [skill](skills/editstyle/SKILL.md) works without Python or MCP. To apply a proposal, connect an editor that supports the changes and approve the edit.

## 11 presets

| Footage | Styles to try |
| --- | --- |
| Vertical clips | [Shorts Punchy](editstyle/presets/shorts-punchy.md) · [Shorts / Reels](editstyle/presets/shorts-reels.md) |
| Narration and conversation | [Narrated Clean](editstyle/presets/narrated-clean.md) · [Podcast Clip](editstyle/presets/podcast-clip.md) · [Tech Review](editstyle/presets/tech-review.md) |
| Slower scenes | [Cinematic Calm](editstyle/presets/cinematic-calm.md) · [Cinematic](editstyle/presets/cinematic.md) |
| Everyday footage | [Vlog Casual](editstyle/presets/vlog-casual.md) · [Cooking Show](editstyle/presets/cooking-show.md) |
| Music and reactions | [Music Video](editstyle/presets/music-video.md) · [Muhan Sangsa Reaction](editstyle/presets/muhan-sangsa-reaction.md) |

Each preset includes a [structured profile](skills/editstyle/references/profile.md) for pacing, transitions, motion, captions, audio and framing. In your own file, specify only the settings you've chosen. The validator leaves omitted fields alone.

## Try the CLI

Plan a two-second reaction shot locally with Python 3.10 or later. This example needs no footage, model, API key or connected editor.

```bash
git clone https://github.com/mindsurf0176/editstyle.git
cd editstyle
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
editstyle plan-effects muhan-sangsa-reaction --start-sec 12 --end-sec 14
```

The CLI prints a JSON proposal using the [reaction preset](editstyle/presets/muhan-sangsa-reaction.md). Its timing and scale are trial settings you can adjust.

![A reaction shot from 12 to 14 seconds with a 112% punch-in and a 1.10-second caption](assets/editstyle-timeline.svg)

| Time | Proposed edit |
| --- | --- |
| **12.00 → 12.16 s** | Zoom from 100% to 112% of the current scale, anchored on the subject’s face. |
| **12.12 → 13.22 s** | Show a lower-center caption for 1.10 seconds. Supply your own text for this shot. |
| **12.16 → 14.00 s** | Hold the new scale to the end of the shot. |

<details>
<summary><strong>Plan in frames or pick a reaction from reviewed shots</strong></summary>

```bash
editstyle plan-effects muhan-sangsa-reaction \
  --start-frame 100 --end-frame 140 --fps 30000/1001

editstyle plan-scenes muhan-sangsa-reaction \
  examples/muhan-sangsa-scene-target.json \
  --pattern reply-pause-reaction --allow-trial
```

The first command plans [effects](skills/editstyle/references/effects.md) for frames 100 through 139. The second uses [sample annotations](examples/muhan-sangsa-scene-target.json) to select a reaction after a reply. The `--allow-trial` flag opts into a [candidate scene rule](skills/editstyle/references/scenes.md) for this run.

</details>

## Build a personal library

Use a local video you have permission to analyze. Install FFmpeg and ffprobe first.

```bash
editstyle draft reference.mp4 --name "Interview" -o reference-style.md
editstyle draft reference.mp4 --name "Travel" --auto-vlog -o travel.md
```

Prefer extracting from the Montic timeline when available. For rendered video, install `python -m pip install '.[match]'` from this checkout and provide FFmpeg and Tesseract with Korean and English data. Point the command below to a trusted Montic library. It samples up to 40 shots in the first 120 seconds for eight bundled title styles, four stickers, brief zooms and pop sounds. It cannot recover external fonts or original effect files.

```sh
editstyle draft reference.mp4 --match-library /path/to/packages/openfilm/library --name Travel -o matched.md
```

#### Inspect frames and audio

```sh
editstyle draft reference.mp4 --name Travel --match-library /path/to/packages/openfilm/library \
  --analysis-dir review --font-dir /path/to/trusted-fonts --include-graphics -o travel-review.md
```

Use a new review folder. It receives `analysis.json`, candidate transparent PNGs and, when audio is present, three approximate WAV stems for dialogue, music and effects. Review locally. PNGs can retain background pixels and sounds can bleed between stems.

The first 120 seconds supply up to 40 shots. Title and camera motion use up to three seconds per shot at 12 fps. Fades, dissolves, brightness, contrast and saturation are estimates. Optional `--font-dir` compares light caption glyphs with up to 64 trusted font files. Install the selected family on the editing machine. Omit `--include-graphics` to keep new silhouettes out of the portable profile. Import the Markdown into Montic and preview a copy.

For a clean Montic project with matching cuts, words and music, refine the profile against the reference at 30 fps. Use normal-speed cuts of 1.3–30 seconds and a stage up to 1920 pixels per side. Supply a trusted Montic source checkout with its dependencies and Playwright Chromium installed. Refinement omits the global grade to avoid grading the same footage twice.

```sh
python -m editstyle.refine --video reference.mp4 --project clean-project --style travel-review.md \
  --montic /path/to/video-genex --output refined.md
```


In Montic Studio with vlog support, import `travel.md` to review fonts and motion for editable titles, stickers, zooms and sound accents on a copy. Suggestions use visual-change intervals. The tool does not extract fonts or sound samples.

The draft records possible scene changes in the first **120 seconds** and adds silence and loudness observations when available. Check the timestamps against the footage before turning observations into rules. Flashes and camera motion can look like cuts. The draft stays outside your library until you add it. It omits the video and its local path.

Try the bundled interview example to create a project brief and export an exact copy of the original style.

```bash
editstyle library add examples/calm-interview.en.editstyle.md --id calm-interview
editstyle library list
editstyle library brief calm-interview --goal "Keep the context of each answer" -o brief.md
editstyle library export calm-interview -o shared-editstyle.md
```

Start from a blank template with `editstyle library new "My vlog" -o my-vlog.md`. Styles live in `~/.editstyle/styles/` by default. Set `EDITSTYLE_HOME` to change the location. Replacing an existing ID requires `--replace`.

## Connect your editor

- **[Montic](https://github.com/mindsurf0176/montic-releases) and OpenFilm** — Follow the [timeline guide](skills/editstyle/references/montic.md) to plan in seconds for `film.html`. Keep locked tracks intact and review the result on a derived timeline.
- **MCP** — Install with `python -m pip install '.[mcp]'` and register `editstyle-mcp` as a stdio server. Its [10 read-only tools](editstyle/mcp_server.py) retrieve styles and plan edits. The server never sends video or operates your editor.
- **Other editors** — Check what the connected tool supports. Follow the [handoff guide](skills/editstyle/references/editor-handoff.md) to report which changes you verified and which remain proposals.

<details>
<summary><strong>Development and skill packaging</strong></summary>

```bash
uv sync --extra app --extra mcp --extra dev
uv run python -m unittest tests.test_style_bridge tests.test_style_library \
  tests.test_effects tests.test_scenes tests.test_profile \
  tests.test_reference_draft tests.test_skill_bundle
uv run python scripts/build-skill.py
```

The resulting `dist/skills/editstyle-skill.zip` includes the skill, template, reference guides and all 11 presets. See [CI](.github/workflows/ci.yml) for the full test matrix.

</details>

[Experimental companion](docs/COMPANION.md) · [Premiere and Resolve extensions](docs/PLUGINS.md) · [Legacy CutAI](docs/LEGACY_CUTAI.md) · [MIT license](LICENSE) · [Release notes](https://github.com/mindsurf0176/editstyle/releases/tag/v0.3.0)

## Save a reusable video style

In Montic, open **Edit Styles**, choose a video or paste a public YouTube link, and save it. In another project, select the saved entry in your library, review the applicable effects and apply to a new timeline. The original clip is not required. Caption looks use the target's existing editable text or WebVTT. A flattened caption in the target cannot be replaced automatically.

The CLI writes a new profile to the shared personal library on every run.

```sh
editstyle learn ./reference.mp4
editstyle learn 'https://youtu.be/Dnzc3SZLWIk' --montic ../video-genex
```

Use the matching Montic and EditStyle source checkouts side by side. In EditStyle, install the match extra in `.venv` with `uv venv` and `uv pip install -e '.[match]'`. Set `EDITSTYLE_SOURCE` and `EDITSTYLE_PYTHON` to trusted paths for a different checkout or interpreter. Local decoding requires FFmpeg and ffprobe. Public playback uses Chrome and the Montic Playwright dependencies, up to one hour. Install Tesseract with Korean and English data for font matching. Profiles contain estimated visual settings and may include pixel cutouts, plus the file stem or video ID. Temporary media is removed after analysis. Audio, transcripts and proprietary plugin data are excluded. Check the cutouts before sharing a style.

## Sample a public YouTube reference

Install the EditStyle `match` extra, Chrome and the Node dependencies in a trusted Montic checkout. From the EditStyle checkout, run

```sh
editstyle youtube 'https://youtu.be/OA4HJCyNl0g' --montic ../video-genex -o diary.md
```

Import the Markdown into Montic and preview on a copy with existing text clips. The signed-out player samples up to eight six-second windows. Inspect the evidence timestamps before accepting estimates. Playback restrictions can prevent analysis. Unsampled edits, original fonts, layers and audio cannot be recovered this way.

### Scan the full timeline

```sh
editstyle youtube 'https://youtu.be/OA4HJCyNl0g' --continuous --montic ../video-genex -o full.md
```

Use this mode for videos up to one hour when a short sample misses reactions. Two signed-out Chrome pages scan 24-second sections at about four frames per second. Keep temporary disk space available alongside the output. The report includes actual sample intervals and possible cuts. Montic maps up to 40 ordered treatments onto existing shots. Check the result before export. Short flashes may fall between samples, and camera motion may resemble an edit. Target words, edit points and audio stay in place.

### Inspect frames and separate audio

Use a new output directory for each reference. Install the match extra, Korean and English Tesseract language data, Chrome and the Montic checkout dependencies. Use `--montic` if the checkout is elsewhere.

```sh
editstyle youtube 'https://youtu.be/OA4HJCyNl0g' --precision-dir tracks --target-shots 55 -o detail.md
```

Precision mode scans the entire video by default. Use `--start` and `--seconds` for a range of at least one second. Long scans checkpoint roughly every 40 seconds. Retry an interrupted capture with the same arguments to reuse completed sections. The Markdown selects up to 40 treatments by default, or specify `--target-shots` (3–128). Detailed observations stay in `tracks/sections`. Use `--font-dir` to add up to 64 trusted local font files. Keep the signed-out player accessible. Unavailable audio, ads or stalled playback can interrupt capture. This mode runs separately from `--continuous`.

YouTube analysis estimates a camcorder opening from repeated recording lights and corner labels in the first minute. Montic rebuilds the PLAY/REC display and running timecode with stickers enabled, scaling the opening to the target edit. It also estimates the dominant dark strip behind white lower captions. Editable lower titles use the measured position, size, padding and opacity. WebVTT uses the caption track settings for color, background, size and position. These estimates do not recover original graphics or tape noise.

For paired photo cutouts in the bottom corners of a browser-style opening, the profile stores portrait slots. With stickers enabled, Montic on macOS samples local MOV, MP4 or M4V clips on the target timeline and fills up to two slots with monochrome cutouts. Missing portraits stay empty. Check for repeated or unintended people. The analysis folder retains reference PNGs and the derived project embeds the selected portraits.

Import the Markdown on a copy of the target timeline. Each two-second window supplies one treatment. The opening analysis can span six seconds. The profile includes compact indexed sticker pixels and measured motion, so inspect it before sharing. Font files and recognized words are omitted. Only a clear font match is applied. A target machine needs the selected font.

The output directory contains transparent PNG cutouts when detected, `measurements.json` with observed timestamps, gaps, tracking scores and font candidates, plus stereo `music.wav`, `effects.wav` and `dialogue.wav`. These are spectral estimates. Percussion, voices and effects can bleed into each other. Audition the tracks separately. Applying the style keeps target audio. Camera motion, occlusion and dropped frames limit tracking. Montic interpolates supported position and scale keys and preserves existing clip animations.
