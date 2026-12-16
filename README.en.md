<p align="center">
  <img src="assets/editstyle-timeline.svg" width="100%" alt="editstyle — a two-second reaction shot with a 112% punch-in and a 1.1-second caption">
</p>

<p align="center">
  <strong>Keep the pacing and caption choices you made on the last cut.</strong><br>
  <a href="README.ko.md">한국어</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#11-presets">Presets</a> ·
  <a href="skills/editstyle/SKILL.md">Skill</a>
  <br>
  <a href="https://github.com/mindsurf0176/editstyle/releases/tag/v0.3.0">v0.3.0</a> ·
  <a href="https://github.com/mindsurf0176/editstyle/releases/download/v0.3.0/editstyle-skill.zip">Download the skill ZIP</a>
</p>

**editstyle** stores editing decisions in one Markdown file. For an interview, you might keep the pause before a difficult answer and cut only when the speaker finishes a thought. Write that once in [`EDITSTYLE.md`](examples/calm-interview.editstyle.md), then share it with an editor or ask Codex or Claude to plan the next cut.

The core CLI runs locally without a model, API key or editor. Applying the plan requires your approval and a connected tool that supports the requested edits.

## Quick start

**With an agent** — Copy [the complete skill folder](skills/editstyle/) to `~/.agents/skills/editstyle/` for Codex or `~/.claude/skills/editstyle/` for Claude Code. Provide your style document and try this prompt. Python and MCP are optional for this workflow.

> Read the attached EDITSTYLE.md. Mark the pauses we can shorten and the breaths we should keep. Give me timestamps and leave the timeline untouched.

**With the CLI** — Try this example with Python 3.10 or later. You don't need footage.

```bash
git clone https://github.com/mindsurf0176/editstyle.git
cd editstyle
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
editstyle plan-effects muhan-sangsa-reaction --start-sec 12 --end-sec 14
```

### Inside a two-second reaction shot

The command prints the JSON proposal illustrated in the banner. The [reaction preset](editstyle/presets/muhan-sangsa-reaction.md) uses hand-authored trial values.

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

## 11 presets

| Footage | Styles to try |
| --- | --- |
| Vertical clips | [Shorts Punchy](editstyle/presets/shorts-punchy.md) · [Shorts / Reels](editstyle/presets/shorts-reels.md) |
| Narration and conversation | [Narrated Clean](editstyle/presets/narrated-clean.md) · [Podcast Clip](editstyle/presets/podcast-clip.md) · [Tech Review](editstyle/presets/tech-review.md) |
| Slower scenes | [Cinematic Calm](editstyle/presets/cinematic-calm.md) · [Cinematic](editstyle/presets/cinematic.md) |
| Everyday footage | [Vlog Casual](editstyle/presets/vlog-casual.md) · [Cooking Show](editstyle/presets/cooking-show.md) |
| Music and reactions | [Music Video](editstyle/presets/music-video.md) · [Muhan Sangsa Reaction](editstyle/presets/muhan-sangsa-reaction.md) |

Each preset includes a [structured profile](skills/editstyle/references/profile.md) for pacing, transitions, motion, captions, audio and framing. In your own file, specify only the settings you've chosen. The validator leaves omitted fields alone.

## Build a personal library

Use a local video you have permission to analyze. Install FFmpeg and ffprobe first.

```bash
editstyle draft reference.mp4 --name "Interview" -o reference-style.md
```

The draft records possible scene changes in the first **120 seconds** and adds silence and loudness observations when available. Check the timestamps against the footage before turning observations into rules. Flashes and camera motion can look like cuts. The draft stays outside your library until you add it. It omits the video and its local path.

Try the bundled interview example to create a project brief and export an exact copy of the original style.

```bash
editstyle library add examples/calm-interview.editstyle.md --id calm-interview
editstyle library list
editstyle library brief calm-interview --goal "Keep the context of each answer" -o brief.md
editstyle library export calm-interview -o shared-editstyle.md
```

Start from a blank template with `editstyle library new "My vlog" -o my-vlog.md`. Styles live in `~/.editstyle/styles/` by default. Set `EDITSTYLE_HOME` to change the location. Replacing an existing ID requires `--replace`.

## Connect your tools

- **Montic and OpenFilm** — Follow the [timeline guide](skills/editstyle/references/montic.md) to plan in seconds for `film.html`. Keep locked tracks intact and review the result on a derived timeline.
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

[Experimental companion](docs/COMPANION.md) · [Premiere and Resolve extensions](docs/PLUGINS.md) · [Legacy CutAI](docs/LEGACY_CUTAI.md) · [License](LICENSE)
