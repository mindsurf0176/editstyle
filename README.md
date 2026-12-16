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
```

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
