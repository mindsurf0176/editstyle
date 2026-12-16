<p align="center">
  <img src="assets/editstyle-timeline.svg" width="100%" alt="editstyle — 2초 리액션 컷에서 112%까지 확대하고 자막을 1.1초간 띄우는 편집 계획">
</p>

<p align="center">
  <strong>한 번 정한 컷의 호흡과 자막 규칙을 다음 영상에도.</strong><br>
  <a href="README.md">English</a> ·
  <a href="#바로-시작하기">시작하기</a> ·
  <a href="#프리셋-11종">프리셋</a> ·
  <a href="docs/STYLE_REBOOT.md">스킬과 MCP</a>
  <br>
  <a href="https://github.com/mindsurf0176/editstyle/releases/tag/v0.3.0">v0.3.0</a> ·
  <a href="https://github.com/mindsurf0176/editstyle/releases/download/v0.3.0/editstyle-skill.zip">스킬 ZIP 다운로드</a>
</p>

**editstyle**은 영상 편집 규칙을 [`EDITSTYLE.md`](examples/calm-interview.editstyle.md) 한 파일에 담습니다. “답변 전 잠깐의 침묵은 살리고, 생각이 끝나는 지점에서 자르기”처럼 적어 두세요. 다음 인터뷰를 편집할 때 편집자에게 건네거나 Codex·Claude에 읽혀 새 편집안을 만들 수 있습니다.

기본 CLI는 모델이나 API 키 없이 로컬에서 실행됩니다. **편집안만 만들 때는 편집기 연결도 필요 없습니다.** 실제 타임라인에 적용할 때는 해당 기능을 지원하는 편집 도구와 사용자 승인이 필요합니다.

## 바로 시작하기

**먼저 스타일을 읽어 보려면** [내레이션 프리셋](editstyle/presets/narrated-clean.md)을 열어 보세요. 호흡을 남기는 기준과 자막 한 줄의 글자 수를 확인할 수 있습니다.

**에이전트에서 쓰려면** [스킬 폴더](skills/editstyle/) 전체를 [설치 안내](docs/STYLE_REBOOT.md#1-스킬만-사용하기)에 따라 복사하세요. 직접 쓴 스타일 문서와 스킬만으로도 시작할 수 있습니다.

> 첨부한 EDITSTYLE.md를 읽고 이 인터뷰에서 줄여도 될 침묵과 남겨야 할 숨을 구분해 줘. 근거가 되는 시간대를 적고, 아직 타임라인은 바꾸지 마.

**직접 실행하려면** Python 3.10 이상에서 다음 명령을 사용하세요. 아래 예제는 영상 파일 없이 실행할 수 있습니다.

```bash
git clone https://github.com/mindsurf0176/editstyle.git
cd editstyle
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
editstyle plan-effects muhan-sangsa-reaction --start-sec 12 --end-sec 14
```

### 2초짜리 리액션 컷의 편집안

위 명령은 배너에 그린 편집안을 JSON으로 출력합니다. [리액션 프리셋](editstyle/presets/muhan-sangsa-reaction.md)의 시간과 확대율은 직접 설정한 시험값입니다.

| 시간 | 제안하는 연출 |
| --- | --- |
| **12.00 → 12.16초** | 얼굴을 중심으로 기존 크기의 100%에서 112%까지 확대합니다. |
| **12.12 → 13.22초** | 하단 중앙에 상황 자막을 1.10초 동안 표시합니다. 문구는 장면에 맞게 직접 정합니다. |
| **12.16 → 14.00초** | 컷이 끝날 때까지 확대율을 유지합니다. |

<details>
<summary><strong>프레임 단위로 계산하거나 여러 컷 중 하나를 고르려면</strong></summary>

```bash
editstyle plan-effects muhan-sangsa-reaction \
  --start-frame 100 --end-frame 140 --fps 30000/1001

editstyle plan-scenes muhan-sangsa-reaction \
  examples/muhan-sangsa-scene-target.json \
  --pattern reply-pause-reaction --allow-trial
```

첫 명령은 100~139프레임에 맞춘 [효과 계획](skills/editstyle/references/effects.md)을 만듭니다. 두 번째 명령은 [가상 발화와 컷 정보](examples/muhan-sangsa-scene-target.json)를 읽고 대답 직후의 리액션 컷을 찾습니다. `--allow-trial`은 아직 검증하지 않은 [장면 규칙](skills/editstyle/references/scenes.md)을 이번 계획에 한해 허용합니다.

</details>

## 프리셋 11종

| 영상 | 먼저 열어 볼 스타일 |
| --- | --- |
| 짧은 세로 영상 | [Shorts Punchy](editstyle/presets/shorts-punchy.md) · [Shorts / Reels](editstyle/presets/shorts-reels.md) |
| 설명과 대화 | [Narrated Clean](editstyle/presets/narrated-clean.md) · [Podcast Clip](editstyle/presets/podcast-clip.md) · [Tech Review](editstyle/presets/tech-review.md) |
| 여운을 남기는 장면 | [Cinematic Calm](editstyle/presets/cinematic-calm.md) · [Cinematic](editstyle/presets/cinematic.md) |
| 일상과 요리 | [Vlog Casual](editstyle/presets/vlog-casual.md) · [Cooking Show](editstyle/presets/cooking-show.md) |
| 음악과 리액션 | [Music Video](editstyle/presets/music-video.md) · [무한상사 리액션](editstyle/presets/muhan-sangsa-reaction.md) |

각 프리셋의 [`Profile` 블록](skills/editstyle/references/profile.md)에는 컷 간격, 전환, 모션, 자막, 오디오, 화면 설정을 숫자와 선택값으로 기록합니다. 직접 만든 문서에서는 정한 항목만 적어도 됩니다. 검증기는 생략한 값을 임의로 채우지 않습니다.

## 내 스타일 만들기

### 레퍼런스 영상에서 초안 뽑기

사용 권한이 있는 로컬 영상과 FFmpeg를 준비하세요. `ffprobe`도 있으면 해상도와 스트림 정보를 함께 확인할 수 있습니다.

```bash
editstyle draft reference.mp4 --name "인터뷰 초안" -o reference-style.md
```

처음 **최대 120초**에서 장면 변화 후보를 찾고, 오디오 분석이 가능하면 무음 구간 통계와 음량을 `Evidence`에 기록합니다. 빠른 움직임이나 플래시도 컷으로 잡힐 수 있습니다. 영상을 보면서 후보를 확인한 뒤, 반복해서 쓸 규칙만 `Rhythm`에 옮기세요. 초안은 자동으로 보관되지 않으며 원본 영상과 로컬 경로도 문서에 들어가지 않습니다.

### 스타일을 저장하고 다음 영상에 쓰기

```bash
editstyle library add examples/calm-interview.editstyle.md --id calm-interview
editstyle library list "인터뷰"
editstyle library brief calm-interview --goal "3분 인터뷰에서 답변의 맥락 살리기" -o brief.md
editstyle library export calm-interview -o shared-editstyle.md
```

`brief.md`는 이번 영상의 편집 지침이고, `shared-editstyle.md`는 다른 작업에서도 쓸 수 있는 원문입니다. 빈 양식으로 시작하려면 `editstyle library new "내 브이로그" -o my-vlog.md`를 실행하세요.

기본 보관함은 `~/.editstyle/styles/`입니다. `EDITSTYLE_HOME`으로 위치를 바꿀 수 있으며, 같은 ID의 스타일은 `--replace`를 지정해야 교체됩니다.

## 편집기와 연결하기

- **Montic · OpenFilm** — [연동 안내](skills/editstyle/references/montic.md)에 따라 `film.html`의 초 단위 시간에 맞춰 계획합니다. 원본과 잠긴 트랙을 보존하고 새 타임라인에서 결과를 확인하세요.
- **Codex · Claude** — `python -m pip install '.[mcp]'` 후 [읽기 전용 MCP 도구 10개](docs/STYLE_REBOOT.md#mcp-설정)를 연결하면 프리셋과 개인 보관함을 조회하고 편집안을 계산할 수 있습니다. 이 서버는 영상을 전송하거나 편집기를 조작하지 않습니다.
- **다른 편집기** — [편집기 연결 예시](docs/STYLE_REBOOT.md#3-기존-편집기-연결과-함께-사용하기)를 참고하세요. 도구마다 지원하는 효과가 다릅니다. 적용하지 못한 항목은 편집 지침으로 남기세요.

<details>
<summary><strong>개발 환경과 스킬 ZIP 빌드</strong></summary>

```bash
uv sync --extra app --extra mcp --extra dev
uv run python -m unittest tests.test_style_bridge tests.test_style_library \
  tests.test_effects tests.test_scenes tests.test_profile \
  tests.test_reference_draft tests.test_skill_bundle
uv run python scripts/build-skill.py
```

`dist/skills/editstyle-skill.zip`에 스킬, 템플릿, 연동 문서, 프리셋 11종이 들어갑니다. 전체 검사 항목은 [CI 설정](.github/workflows/ci.yml)에서 확인할 수 있습니다.

</details>

[실험용 보조앱](docs/COMPANION.md) · [Premiere·Resolve 확장](docs/PLUGINS.md) · [이전 프로젝트 CutAI](docs/LEGACY_CUTAI.md) · [라이선스](LICENSE)
