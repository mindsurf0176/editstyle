# WORKLOG

## 2026-12-09 · Montic 연동용 editstyle-profile 스키마·초 단위 플래닝·에이전트 플러그인 확장

- **사용자 요청**: `editstyle`을 Montic(`video-genex`)에 쓸 수 있도록 개선·보완한다. 작업 전 미커밋 변경분을 먼저 정리한 뒤 B안(단기 `EDITSTYLE.md` 어댑터 + 장기 `editstyle` 구조화 스키마·초 단위 플래닝·OpenFilm/Montic 플러그인 호환)으로 진행한다.
- **에이전트 판단**:
  - 작업 전 기존 미커밋 작업 22건을 점검 후 커밋(`c082528`)해 기준선을 분리했다.
  - 기존 `editstyle`의 정밀 프레임 기반 `plan-effects`/`plan-scenes`는 Premiere 등 프레임 단위 편집기 호환을 위해 유지하고, 초 단위 타임라인(`film.html`)을 쓰는 Montic을 위해 `plan_effects_seconds`·`plan_scenes_seconds`와 `--start-sec`/`--end-sec`, 읽기 전용 MCP 도구 `editstyle_plan_effects_seconds`·`editstyle_plan_scenes_seconds`를 병렬 추가했다.
  - 사람용 서술(`## Rhythm`, `## Visual`, `## Audio`, `## Subtitles` 등)만으로는 Montic 파이프라인·Studio UI가 값을 추정해야 하므로 `## Profile` 아래 `editstyle-profile` JSON 블록 스키마(`editstyle/profile.py`)를 도입하고, 허용 키·범위·hex/rgb/rgba 색상·중복 키를 엄격 검증하되 누락 필드에 기본값을 임의로 채우지 않도록 했다.
  - 기존 프리셋 8종(`cinematic`, `cooking-show`, `muhan-sangsa-reaction`, `music-video`, `podcast-clip`, `shorts-reels`, `tech-review`, `vlog-casual`)에 `## Profile`을 보강하고, Montic 핵심 프리셋 3종(`shorts-punchy`, `narrated-clean`, `cinematic-calm`)을 추가해 두 저장소가 같은 11종 프리셋을 공유하도록 구성했다.
  - `reference.py`의 `draft` 명령은 FFmpeg/ffprobe가 있을 때만 무음 구간(`silencedetect=-36dB:d=0.35`)·음량(`ebur128`) 관측치를 `## Evidence`에 fail-soft로 보강하며 파일명·로컬 경로 노출과 `## Profile` 임의 생성은 금지했다.
  - Agent Plugin 1.0 및 OpenFilm/Montic 스킬 로더와 호환되도록 `plugin.json`, `skills/editstyle/openfilm.json`, `references/{profile,montic}.md`를 추가했고, OpenFilm `skillFileProblems`의 비라틴 문자 검사를 통과하도록 `SKILL.md` 내 한국어 예시를 백틱으로 감쌌다.
- **변경 파일**:
  - 신규: `editstyle/profile.py`, `editstyle/presets/{shorts-punchy,narrated-clean,cinematic-calm}.md`, `plugin.json`, `skills/editstyle/openfilm.json`, `skills/editstyle/references/{profile,montic}.md`, `tests/test_profile.py`, `WORKLOG.md`
  - 수정: `editstyle/{catalog,effects,library,mcp_server,reference,scenes}.py`, `editstyle/presets/{cinematic,cooking-show,muhan-sangsa-reaction,music-video,podcast-clip,shorts-reels,tech-review,vlog-casual}.md`, `skills/editstyle/SKILL.md`, `scripts/build-skill.py`, `MANIFEST.in`, `.github/workflows/ci.yml`, `tests/{test_skill_bundle,test_style_bridge}.py`
- **확인**:
  - `.venv/bin/ruff check ...` 통과(오류 0건).
  - `.venv/bin/python -m unittest tests.test_style_bridge tests.test_style_library tests.test_effects tests.test_scenes tests.test_profile tests.test_reference_draft tests.test_skill_bundle -v` (55 tests 통과).
  - `.venv/bin/python scripts/build-skill.py` (`dist/skills/editstyle-skill.zip` 재생성) 및 OpenFilm `checkPlugin('/Users/minseo/orca/projects/editStyle')`(`errors: []`, `warnings: []`, `skillFileProblems` 0건) 통과.
  - `git diff --check` 공백 오류 없음. 원격 `git push`는 수행하지 않음.
- **남은 일**:
  - `feature/reference-draft` 브랜치 Stage 1 변경분 커밋 및 필요 시 Montic·실제 촬영 레퍼런스 추가 검증.

## 2026-12-13 · EditStyle 개선분 공개와 README 개편

- 사용자 요청 — EditStyle 개선분을 GitHub에 반영하고 현재 기능과 사용법에 맞춰 README를 새로 구성한다.
- 에이전트 판단 — 공개 기본 브랜치가 두 기능 커밋 뒤에 있어 기존 이력을 보존한 채 반영한다. 실제 효과 계획의 시간과 확대율로 배너를 구성해 영상 없이 같은 결과를 재현할 수 있게 했다. 한국어 안내를 유지하고 영문 안내를 추가했다.
- 변경 파일 — README.md, README.en.md, assets/editstyle-timeline.svg에 예제와 프리셋 탐색 경로를 넣었다. MANIFEST.in에 영문 문서와 배너를 포함해 소스 배포본에서도 열리도록 했다. docs/STYLE_REBOOT.md와 docs/SKILL_QA.md에 프리셋 11종과 읽기 전용 MCP 도구 10개를 반영했다.
- 확인 — Ruff, Python 74건, JavaScript 6건, 스킬 ZIP과 개발용 플러그인 빌드, wheel·소스 배포본 빌드 통과. 새 환경에서 두 언어의 README 예제를 실행하고 GitHub Markdown 렌더링을 Chromium 960px·390px에서 확인했다. 실제 편집기에서의 적용과 릴리스 배포는 진행하지 않았다.

## 2026-12-13 · GitHub Actions Node.js 20 경고 해소와 EditStyle v0.3.0 릴리스

- 사용자 요청 — CI와 릴리스의 Node.js 20 경고를 해결하고 최신 EditStyle을 GitHub에 정식 릴리스한다.
- 에이전트 판단 — 직전 정식 버전은 v0.2.0이고 Python 개발 버전은 0.3.0a3, 플러그인은 0.3.0이므로 v0.3.0으로 맞췄다. Actions는 Node.js 24 사용을 확인한 커밋에 고정했다. 패키지와 태그가 다르면 게시를 중단하고 스킬 사용자도 바로 받을 수 있게 ZIP과 체크섬을 포함했다.
- 변경 파일 — .github/workflows/ci.yml과 release.yml의 실행 환경 및 게시 절차, pyproject.toml·editstyle/__init__.py·uv.lock의 버전, README.md·README.en.md의 다운로드 링크와 RELEASE_NOTES_v0.3.0.md의 설치·업그레이드 안내.
- 확인 — uv 잠금 파일 검사, Ruff, Python 74건, JavaScript 6건, 버전 일치·불일치 검사, wheel·소스 배포본·스킬 ZIP 빌드, SHA-256 및 프리셋 11종 원문 대조, 변경분 비밀값 검사 통과. GitHub 게시 결과는 태그 생성 후 별도로 확인한다.

## 2026-12-16 · EditStyle 영어 기본 페이지와 타임라인 배너

- 사용자 요청 — GitHub 첫 화면을 영어로 개편했다.
- 에이전트 판단 — 처음 방문한 사람이 설치 전 편집 규칙을 직접 읽을 수 있도록 영문 인터뷰 예제를 상단에 배치했다. 기존 링크와 한국어 안내를 유지하고 소스 배포본에도 새 문서와 이미지를 넣었다.
- 변경 파일 — README.md, README.ko.md, README.en.md, assets/editstyle-header.svg, examples/calm-interview.en.editstyle.md, docs/STYLE_REBOOT.md, MANIFEST.in.
- 확인 — 공개 GitHub 1440·390·320px에서 이미지 2개와 본문 링크 대상, 페이지 폭을 확인했다. CLI 예제, 라이브러리 저장·지시서 생성·원본 대조, 관련 테스트 14개, 스킬 ZIP 해시, 소스 배포본 빌드가 통과했다. 새 버전은 발행하지 않았다.
