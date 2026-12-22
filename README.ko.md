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
editstyle draft reference.mp4 --name "Travel" --auto-vlog -o travel.md
```

몬틱 프로젝트가 있으면 타임라인에서 스타일을 추출하세요. 완성 영상만 있으면 이 저장소에서 `python -m pip install '.[match]'`로 추가 기능을 설치하고 FFmpeg와 Tesseract 한국어·영어 데이터를 준비하세요. 다음 명령에서 경로는 신뢰하는 몬틱 라이브러리 폴더로 바꾸세요. 앞 120초에서 최대 40개 장면을 분석해 내장 글자 스타일 8종과 스티커 4종, 짧은 줌과 팝 효과음 후보를 찾습니다. 외부 폰트나 원본 효과 파일은 복원하지 않습니다.

```sh
editstyle draft reference.mp4 --match-library /path/to/packages/openfilm/library --name Travel -o matched.md
```

#### 프레임과 오디오 분석

```sh
editstyle draft reference.mp4 --name Travel --match-library /path/to/packages/openfilm/library \
  --analysis-dir review --font-dir /path/to/trusted-fonts --include-graphics -o travel-review.md
```

새 폴더에 `analysis.json`, 투명 PNG 후보와 오디오가 있는 경우 대화·음악·효과음 WAV 3개를 저장합니다. PNG에는 원래 화면 일부가 남을 수 있고 각 WAV에 다른 소리가 섞일 수 있습니다. 파일은 로컬에서 검토하세요.

앞 120초에서 최대 40개 장면을 조사합니다. 장면마다 최대 3초를 초당 12프레임으로 샘플링해 글자 모션과 카메라 움직임을 추정합니다. 페이드·디졸브와 밝기·대비·채도는 편집 제안입니다. 선택 사항인 `--font-dir`은 최대 64개 글꼴 파일에서 밝은 자막의 후보를 비교합니다. 적용할 컴퓨터에도 해당 글꼴이 설치돼 있어야 합니다. `--include-graphics`를 생략하면 새 그래픽의 실루엣을 프로필에 넣지 않습니다. 몬틱에서 스타일을 가져온 후 복사본에서 확인하세요.

원본과 동일한 컷·문구·음악이 있는 무장식 몬틱 프로젝트를 갖고 있다면 아래 명령으로 화면과 소리를 대조할 수 있습니다. 영상은 30fps 기준으로 비교하며 각 컷은 정속 1.3~30초, 한 변 최대 1920픽셀입니다. `--montic`에는 의존성과 Playwright Chromium이 설치된 신뢰하는 몬틱 소스 폴더를 지정하세요. 보정본에서는 원본에 이미 있는 색감을 다시 적용하지 않도록 전체 색보정을 뺍니다.

```sh
python -m editstyle.refine --video reference.mp4 --project clean-project --style travel-review.md \
  --montic /path/to/video-genex --output refined.md
```


몬틱에서 `travel.md`를 가져오면 편집 가능한 텍스트의 글꼴과 모션, 스티커, 줌, 효과음을 미리 보고 복사본에 적용할 수 있습니다. 화면 변화 간격으로 추천한 설정이며 원본의 글꼴이나 소리를 추출하지 않습니다.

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

## 영상에서 내 스타일 만들기

Montic의 **편집 스타일**에서 영상을 선택하거나 공개 YouTube 링크를 붙여 넣고 **링크로 저장**을 누릅니다. 다른 프로젝트에서 **내 보관함**을 열고 스타일을 고른 뒤 적용 항목을 확인하고 **새 타임라인에 스타일 적용**을 누릅니다. 참조 영상은 다시 필요하지 않습니다. 자막 모양은 대상 프로젝트의 편집 가능한 텍스트나 WebVTT에 적용합니다. 화면에 이미 합쳐진 자막을 교체하거나 대사를 새로 만들지는 않습니다.

CLI에서도 실행할 때마다 개인 보관함에 새 스타일을 저장합니다.

```sh
editstyle learn ./reference.mp4
editstyle learn 'https://youtu.be/Dnzc3SZLWIk' --montic ../video-genex
```

Montic과 EditStyle 소스 폴더를 나란히 두고 EditStyle에서 `uv venv`와 `uv pip install -e '.[match]'`로 설치합니다. 경로가 다르면 신뢰하는 소스 폴더와 Python 경로를 `EDITSTYLE_SOURCE`, `EDITSTYLE_PYTHON`으로 지정합니다. 파일 분석에는 FFmpeg와 ffprobe가 필요합니다. 링크 분석은 Chrome과 Montic의 Playwright를 사용하며 1시간까지 지원합니다. 글꼴 비교에는 Tesseract와 한국어·영어 데이터가 필요합니다.

프로필에는 추정한 시각 효과와 파일명 또는 영상 ID가 들어갑니다. 스티커를 복원하면 해당 이미지 일부도 포함될 수 있어 공유 전에 확인하세요. 임시 영상은 분석 후 지웁니다. 음원, 대사, 원본 플러그인 설정은 저장하지 않습니다.

## 공개 유튜브 영상으로 스타일 만들기

EditStyle의 `match` 옵션과 Chrome을 설치하고 Montic 소스의 Node 의존성을 준비합니다. EditStyle 저장소에서 실행합니다.

```sh
editstyle youtube 'https://youtu.be/OA4HJCyNl0g' --montic ../video-genex -o diary.md
```

Montic에서 생성한 Markdown을 가져와 기존 자막이 있는 타임라인 사본에 적용합니다. 로그인 없이 재생 가능한 영상에서 최대 8개 구간을 6초씩 읽습니다. 분석한 시간대와 추정값을 확인하세요. 원본 폰트 파일, 레이어, 음원과 분석 구간 밖의 효과는 복원되지 않습니다.

### 전체 구간 분석

```sh
editstyle youtube 'https://youtu.be/OA4HJCyNl0g' --continuous --montic ../video-genex -o full.md
```

빠른 분석에서 강조 자막이 빠진다면 1시간 이내의 영상에 이 옵션을 사용합니다. 로그인하지 않은 Chrome 탭 두 개에서 24초 단위로 나눠 초당 약 4장을 읽습니다. 출력 폴더에 임시 프레임을 저장할 공간이 필요합니다. 보고서에서 실제 표본 간격과 화면 전환 후보를 확인할 수 있습니다. Montic은 최대 40개 구간의 스타일을 기존 컷에 맞춰 적용합니다. 짧은 효과가 누락되거나 카메라 움직임이 편집 효과로 감지될 수 있습니다. 대상 영상의 자막 문구와 컷 위치, 소리는 유지합니다.

### 프레임 정밀 분석과 음원 분리

새 출력 폴더 이름을 지정합니다. EditStyle의 match 옵션, Tesseract 한국어·영어 데이터, Chrome과 Montic 저장소의 의존성이 필요합니다. Montic 저장소 위치는 `--montic`으로 지정할 수 있습니다.

```sh
editstyle youtube 'https://youtu.be/OA4HJCyNl0g' --precision-dir tracks --target-shots 55 -o detail.md
```

기본값은 영상 전체입니다. 일부만 분석하려면 `--start`와 `--seconds`로 1초 이상을 지정하세요. 긴 영상은 약 40초마다 저장하고 수집이 중단되면 같은 명령으로 이어서 분석합니다. 구간별 측정값은 `tracks/sections`에 남고 프로필에는 기본 최대 40개까지 담습니다. `--target-shots`로 3~128개를 지정할 수 있습니다. `--font-dir`로 신뢰할 수 있는 로컬 폰트 파일을 최대 64개 추가할 수 있습니다. 로그인 없이 재생할 수 없는 영상, 오디오 접근 제한, 광고, 재생 정지 등으로 수집이 중단될 수 있습니다. `--continuous`와는 따로 실행합니다.

유튜브 영상의 첫 1분에 녹화 점과 모서리 표시가 반복되면 캠코더 도입부로 추정합니다. Montic에서 스티커를 켜면 편집본 길이에 맞춰 PLAY·REC와 움직이는 타임코드를 그립니다. 영상 전반에 흰 자막과 어두운 배경이 반복되면 하단 텍스트에 위치, 크기, 여백과 불투명도를 적용합니다. WebVTT에는 글자색, 배경색, 크기와 위치를 적용합니다. 원본 그래픽이나 테이프 노이즈까지 복원하지는 않습니다.

창 모양 도입부 양쪽에서 인물 사진으로 추정한 스티커는 프로필에 배치 정보만 남깁니다. macOS용 Montic에서 스티커 적용을 켜면 대상 타임라인의 로컬 MOV·MP4·M4V에서 얼굴을 최대 두 개 골라 흑백 스티커로 만듭니다. 찾지 못한 자리는 비웁니다. 같은 사람이나 다른 출연자가 선택될 수 있으니 확인하세요. 분석 폴더의 원본 후보 PNG와 적용한 프로젝트의 인물 이미지는 공유 전에 확인하세요.

Montic에서 Markdown을 타임라인 사본에 적용합니다. 2초 단위로 스타일을 정하고 도입부는 최대 6초까지 분석합니다. 프로필에 스티커 픽셀이 포함되므로 공유 전에 확인하세요. 인식한 문구와 폰트 파일은 저장하지 않습니다. 점수가 충분히 높고 후보 간 차이가 클 때만 폰트를 지정하며 대상 기기에 해당 폰트가 필요합니다.

출력 폴더에 복원한 투명 PNG, 프레임 시각과 누락·추적 점수·폰트 후보를 담은 `measurements.json`, `music.wav`, `effects.wav`, `dialogue.wav`가 생성됩니다. 세 음원은 주파수 분석 추정치라 타악기·목소리·효과음이 섞일 수 있습니다. 스타일 적용 시 대상 오디오는 유지합니다. 프레임 누락이나 가림이 있으면 위치와 확대 키 사이를 보간하며 기존 클립 애니메이션은 유지합니다.
