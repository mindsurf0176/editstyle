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

## 2026-12-17 · Montic 브이로그 프로필 초안
- 사용자 요청 — EditStyle로 브이로그 장식을 자동 적용.
- 에이전트 판단 — 기존 초안 동작을 지키기 위해 --auto-vlog를 추가했다. 화면 변화 후보의 간격으로 분위기와 장식 간격을 제안하고 원본 폰트나 소리를 추출한 것으로 오인하지 않도록 설명했다.
- 변경 파일 — editstyle/profile.py, editstyle/reference.py, tests/test_profile.py, skills/editstyle/SKILL.md와 references/profile.md, README 3개.
- 확인 — 프로젝트별 SSD 가상환경에서 프로필·참조 영상·스킬·스타일과 호스트 연동 47개 통과. 로컬 16초 샘플 초안을 Montic 소스에서 적용하고 렌더링했다.
- 남은 일 — 패키지 발행은 하지 않았다.

## 2026-12-17 · 완성 영상의 내장 스타일 대조
- 사용자 요청 — 기존 영상의 효과와 폰트, 장식까지 복사.
- 에이전트 판단 — 화면 변화 간격만으로 꾸미기 요소를 알 수 없어 --match-library 모드를 추가했다. Tesseract와 글꼴 윤곽, 색상과 스티커 템플릿, 광학 흐름과 팝 파형을 로컬에서 비교한다. 원본 대사와 자산을 포함하지 않도록 제한된 장면 필드만 기록한다.
- 변경 파일 — editstyle/{match,profile,reference}.py, pyproject.toml, tests/{test_match,test_profile}.py, README 3개, skills/editstyle/SKILL.md와 references/profile.md.
- 확인 — Python 관련 검사 48개와 선택 기능 검사 2개, Ruff 통과. Montic 소스가 읽은 두 프로필을 Python에서도 확인했다. 합성한 강릉 샘플에서 MP4로 글자 스타일 8개, 스티커 4개, 팝 3개를 찾았다.
- 남은 일 — MP4 줌 4개와 팝 1개를 놓쳤다. 외부 자산과 모든 모션을 복원할 수 없다. 공개 패키지는 발행하지 않았다.

## 2026-12-17 · 완성 영상 정밀 분석
- 사용자 요청 — 기존 영상의 효과·글꼴·그래픽과 오디오, 전환과 색보정 분석.
- 에이전트 판단 — 기존 일반 분석을 유지하고 --analysis-dir을 지정할 때만 추가 계산과 민감할 수 있는 로컬 파일 저장을 수행한다. --font-dir은 밝은 자막을 로컬 후보와 비교하고 --include-graphics는 단색 실루엣만 전달한다. 장면마다 최대 3초를 12fps로 추적한다. 로컬 NumPy 분리로 추가 모델 없이 WAV를 생성한다.
- 변경 파일 — editstyle/{inspection,match,stems,reference,profile}.py, tests/{test_match,test_stems}.py, README 3개와 skills/editstyle/references/profile.md.
- 확인 — Python 48개와 추가 6개, Ruff 통과. 강릉 완성본에서 글자 스타일 8/8, 스티커 4/4, 줌과 팝 각 3/4. 합성 영상에서 AppleGothic, 보라색 도형과 2초 디졸브 확인. 별도 현장음·음악·팝 혼합 실험에서 세 WAV를 합한 최대 절대 오차 0.000046 미만. 개별 트랙에는 현장음이 섞였다.
- 남은 일 — 임의의 외부 자산과 원본 모션·색보정의 일치를 보장하지 않는다. 실제 청취와 배포는 하지 않았다.

## 2026-12-17 · 동일 소재 기반 스타일 보정
- 사용자 요청 — 편집 스타일을 완성본과 최대한 같게 재현.
- 에이전트 판단 — 카메라 움직임과 편집 줌을 구분하려고 완성 영상과 정렬된 원본 컷을 대조했다. 같은 음악을 제거한 잔차에서 팝을 찾고 실제 내장 자막 렌더 후보를 비교했다. 같은 영상에 색보정을 중복 적용하지 않도록 전체 색보정을 제거했다.
- 변경 파일 — editstyle/refine.py, tests/test_refine.py, README.md, README.en.md, README.ko.md.
- 확인 — 관련 단위 검사 8개, Ruff 통과. 기존 MP4 분석 프로필을 보정해 새 프로젝트에 적용한 결과 강릉 16초 예제의 480프레임과 오디오 및 파일 SHA-256이 모두 같았다.
- 남은 일 — 동일 컷·문구·음악을 사용한 단일 예제다. 임의의 영상이나 편집 전 소재가 없는 입력에 대한 재현율은 검증하지 않았다. 패키지 배포 전이다.

## 2026-12-17 · YouTube URL로 편집 스타일 추정
- 사용자 요청 — YouTube 영상 한 편에서 편집 스타일을 재현.
- 에이전트 판단 — 별도 원본 없이 공개 재생이 가능한 범위에서 시간대별로 분석하고 오탐을 검토할 수 있게 표본 시점을 기록했다.
- 변경 파일 — editstyle/{catalog,profile,youtube}.py, tests/test_youtube.py, README.md와 영문·한국어판, skills/editstyle/references/profile.md.
- 확인 — Python 테스트 58개, Ruff 통과. 실제 공개 영상에서 분석한 프로필을 Montic에 적용했다.
- 남은 일 — 분석하지 않은 구간의 효과와 원본 폰트·음원 복원은 지원하지 않는다.

## 2026-12-17 · YouTube 연속 분석 모드
- 사용자 요청 — 단일 영상에서 편집 스타일을 더 충실히 재현.
- 에이전트 판단 — 기존 빠른 모드를 보존하고 --continuous에 실제 시각 검증과 40개 대표 구간, 글자색 측정과 도입부 노출 비율을 추가했다. 노란 배경이 강조 자막으로 오인돼 지속되는 하단 글자를 우선했다.
- 변경 파일 — editstyle/{youtube,profile,inspection}.py, tests/test_youtube.py, README 3종, skills/editstyle/references/profile.md.
- 확인 — 공개 영상 표본 3453개를 148개 묶음으로 읽고 40개 구간으로 요약해 Montic에 적용. Python 61건과 Ruff 통과. CLI 연결은 모의 수집기로, 실제 수집과 분석은 각각 실행했다.
- 남은 일 — 가장 긴 관측 간격은 1.401초. 오디오와 원본 폰트 복원은 포함하지 않았다.

## 2026-12-17 · EditStyle 정밀 구간 분석
- 사용자 요청 — 유튜브 링크에서 폰트·스티커·분리 음원·모션을 함께 추출.
- 에이전트 판단 — 기존 연속 분석과 구분해 1~60초 선택 구간을 정밀 분석한다. 글꼴 오판을 줄이기 위해 후보 점수와 차이가 충분할 때만 지정한다. PNG와 3종 WAV는 검토용 폴더에 남기고 인식 문자열은 저장하지 않는다.
- 변경 파일 — editstyle/{youtube,precision,inspection,profile}.py, tests/test_precision.py, README 3종, skills/editstyle/references/profile.md.
- 확인 — 실제 공개 URL 16초 명령으로 462장, 2개 컷아웃과 스테레오 WAV 3개 생성. Python 64개, Ruff, 별도 AppleGothic 예제 식별 통과.
- 남은 일 — 실제 영상의 글꼴은 신뢰도가 낮아 미확정. STFT 분리 음원은 중첩될 수 있고 청취 평가는 하지 않았다.

## 2026-12-17 · YouTube 전체 정밀 분석과 컷별 적용
- 사용자 요청 — 60초 제한을 없애고 참고 영상 전체를 강릉 브이로그에 적용.
- 에이전트 판단 — 플레이어 지연으로 실제 수집이 끊겨 약 40초씩 재시도하고 측정이 끝난 구간을 재사용한다. 타임라인 크기를 맞추기 위해 모든 관측값을 구간별로 보관하고 적용할 자막과 모션만 시간순으로 선택한다. 마지막 검은 꼬리에 앞선 자막과 페이드를 보존한다.
- 변경 파일 — editstyle/{youtube,longform,precision,profile}.py, tests/test_longform.py, README 3종, skills/editstyle/references/profile.md. 전체 길이를 기본값으로 쓰고 대상 컷 수를 3~128개로 지정할 수 있게 했다.
- 확인 — 공개 영상 OA4HJCyNl0g 886.441초를 23개 구간으로 수집했다. 도입부는 공백이 짧은 재측정본을 채택했다. 실제 CLI에서 구간을 재사용해 26,235장, 444개 분석 구간, 55개 스타일과 각 886.441초 WAV 3개를 확인했다. Python 19개와 48개 통과 후 장편 테스트 2개를 추가해 해당 모듈 5개 재통과. Ruff와 git diff --check 통과.
- 남은 일 — 최대 관측 간격 0.43377초. 분리한 소리는 청취 검증하지 않았다. 글꼴 3개 구간은 후보 추정이며 나머지는 대체 글꼴이다. 배포하지 않았다.

## 2026-12-17 · 인물 스티커 위치를 담는 프로필
- 사용자 요청 — 대상 영상 얼굴로 스티커 자동 교체.
- 에이전트 판단 — 창형 도입부의 양쪽 사진 후보는 다른 영상에 얼굴이 복사되지 않도록 팔레트와 픽셀을 제거하고 위치와 portrait 표시만 저장한다. 원본 후보 PNG는 분석 확인용으로만 유지한다.
- 변경 파일 — editstyle/precision.py, editstyle/profile.py, tests/test_precision.py, README 3종과 skills/editstyle/references/profile.md.
- 확인 — 강릉 참고 영상의 23개 구간에서 재조합한 55컷 프로필에 portrait 두 개와 픽셀 미포함 확인. Python 17개 중 16개 통과, MCP 의존성으로 생략된 검사는 별도 환경에서 profile 8개 모두 통과. Ruff와 diff 검사 통과.
- 남은 일 — 창형 도입부의 사진 쌍 여부는 배치와 색상으로 추정한다. 공개 패키지는 배포하지 않았다.

## 2026-12-17 · EditStyle 캠코더와 자막 배경 자동 적용
- 사용자 요청 — 캠코더 효과와 자막 배경을 자동으로 추출하고 적용한다.
- 에이전트 판단 — 오탐을 줄이기 위해 반복되는 모서리 표시와 자막 테두리의 안팎 밝기를 측정하고 구간별 증거를 합쳤다.
- 변경 파일 — editstyle/{overlays,youtube,precision,longform,profile}.py, tests/test_{overlays,longform}.py, README 3종과 프로필 문서
- 확인 — Python 30건 중 29건 통과. MCP 의존성으로 건너뛴 검사도 별도 환경에서 통과했다. 추가 구간 병합 검사 포함 7건과 Ruff 통과.
- 남은 일 — 전체 렌더와 설치판 배포는 이번 범위에서 제외했다.

## 2026-12-17 · 링크와 파일에서 개인 편집 스타일 자동 저장
- 사용자 요청 — 링크나 영상을 넣어 편집 효과와 자막 모양을 개인 자산으로 저장하고 다른 영상에 다시 적용한다.
- 에이전트 판단 — 원본 의존성을 줄이기 위해 임시 프레임을 구간별 처리하고 시각적 특성만 저장했다. 실사 배경이 스티커로 잡혀 본편 그래픽은 고정 색상과 추적 근거가 있을 때만 남겼다.
- 변경 파일 — editstyle/{catalog,learn,precision,longform,overlays}.py, tests/test_learn.py, README 및 프로필 문서, 로컬 .venv 및 개인 보관함 gangneung-camcorder.md·travel-tape.md
- 확인 — 추출·프로필·MCP·스킬 묶음 검사 35건과 변경 분석기 Ruff 통과. 공개 링크에서 효과 미검출 시 빈 저장을 거부하고, 이전 공개 플레이어에서 확보한 3,130프레임으로 양성 경로를 확인했다.
- 남은 일 — 배포 요청이 없어 설치판 패키징과 공개 배포는 하지 않았다.

## 2026-12-17 · Montic v0.7.3 공증과 공개 배포
- 사용자 요청 — 스타일 보관함을 포함한 설치판 공증과 공개 배포.
- 에이전트 판단 — Vision 초기화 지연이 분석을 중단시켜 OCR 시간 초과 시 글꼴 추정만 생략하도록 처리했다. 소스 공개는 요청 범위에서 제외했다.
- 변경 파일 — editstyle/precision.py, tests/test_precision.py
- 확인 — Python 24건과 Ruff 통과. 번들 OCR 한국어 인식 확인.
- 남은 일 — 첫 실행 시 정확한 폰트 식별은 보장하지 않는다.

## 2026-12-17 · EditStyle 참조 영상 정밀 분석
- 사용자 요청 — 추천한 편집 스타일 개선 기능 구현.
- 에이전트 판단 — 긴 영상은 분석 구간을 재사용하고, 별도 모델이 없는 환경도 지원하도록 로컬 Demucs를 선택 기능으로 뒀다.
- 변경 파일 — editstyle/learn.py, longform.py, signals.py, scripts/demucs-local.py, tests/test_signals.py, docs/STYLE_STUDIO.md.
- 확인 — pytest 326건 통과, 2건 건너뜀. Ruff 통과. 로컬 4초 샘플에서 음원 분리 실행 확인.
- 남은 일 — 장시간 유튜브 실시간 캡처와 분리 음원 청취 검증은 하지 않았다.

## 2026-12-17 · 편집 스타일 장면별 측정과 동적 그래픽 복원
- 사용자 요청 — 색감, 글꼴, 움직이는 스티커와 자막 말투, 상황별 효과 분석을 개선한다.
- 에이전트 판단 — 원문 자막과 얼굴 정보를 보관하지 않도록 집계값과 시점만 내보내고 기존 프로필 호환을 위해 Observations 섹션을 추가했다. JPEG 경계 혼색은 내부 단색 기준으로 걸러낸다.
- 변경 파일 — editstyle/observations.py, precision.py, signals.py, longform.py, tests/test_observations.py, docs/STYLE_STUDIO.md.
- 확인 — 강릉 18초에서 15구간과 글꼴 후보 4개, 합성 JPEG에서 스티커 변화 2개를 추출하고 Montic 파서로 읽었다. 신규 테스트 5건과 수정 파일 Ruff 통과.
- 남은 일 — 글꼴 최고 점수 0.3264로 원본 확정은 어렵다. 복잡한 다색 스티커와 가림 복원은 검증하지 않았다. 전체 Ruff에서 기존 테스트 42건이 지적됐다.
- 확인 — 최종 전체 pytest 331건과 하위 검사 85건 통과, 2건 건너뜀, 경고 5건.


## 2026-12-18 · EditStyle 참조 추출기(signals·observations·precision·longform) 정밀도 개선
- 사용자 요청 — Montic EditStyle 엔진과 함께 Python 분석기의 추출 정밀도를 다듬는다.
- 에이전트 판단 — `signals.py`의 자간·그림자·행간 측정이 외곽 공백/단어 공백, `np.roll` 순환 래핑 및 잉크 픽셀 오집계, 단줄 한글 내부 공백에 오염되던 문제를 내부 문자 간격 필터·비순환 하단 그림자 대역(`shifted & ~ink`)·다줄 임계치로 수정했고, 고정 컷 임계값(`change > 32`)을 최근 프레임 기반 적응형 임계값(`24..42`)으로 바꿔 저대비 컷 누락을 줄였다. `observations.py`에서는 40개 초과 장면 축약 시 빈 문자열 `kind`가 유의미한 장면 라벨을 덮어쓰던 버그를 고치고 폰트 순위에 등장 횟수 기반 지지도 가중치를 넣었다. `precision.py`의 `trajectory()`에는 3프레임 중앙값 스파이크 필터를 추가했고, `longform.py`의 초기 `visual` 보정 범위(`0.70..1.35`)와 분모를 조정했다.
- 변경 파일 — `editstyle/{signals,observations,precision,longform}.py`, `tests/{test_signals,test_observations,test_precision}.py`, `WORKLOG.md`.
- 확인 — `.venv/bin/python -m unittest`로 분석기 테스트 11개 모듈 48건 통과(1건 skip: `match extra` 외부 조건). `pytest` 미설치로 구형 pytest 기반 테스트 파일은 실행하지 않았다.
- 남은 일 — 패키징된 Montic 앱에 반영하려면 `apps/desktop/scripts/bundle-editstyle.zsh`로 분석기 바이너리를 재번들해야 한다.


## 2026-12-18 · EditStyle 추출기 track_title·단문 자막·효과음·장면 패턴 보완
- 사용자 요청 — EditStyle 정밀도 개선과 보완을 이어서 진행한다.
- 에이전트 판단 — `inspection.py`의 `track_title()`이 절대 타임스탬프(`first[0] > 0.06`)를 0초 기준으로 비교해 영상 0.06초 이후 정적 자막이 `wipe`로 오분류되던 버그를 `first[0] - times[0] > 0.06`으로 고쳤고, `scale=1` 기준 마진(`+0.012`)을 두어 압축 노이즈로 인한 거짓 `stamp`/`pulse` 판정을 줄였다. `youtube.py`에서는 중앙 정렬된 2~3글자 한국어 강조 자막(`bw > 2.0 * bh`, 밀도 조건 보강)까지 감지하고, `emphasis()`가 같은 톤·위치의 정밀 `line()` 측정치를 덮어쓰지 않도록 했다. `signals.py`의 효과음 히트 검출에 0.3초 중앙값 기준선과 0.25초 불응기(refractory spacing)를 넣어 단일 팝음 중복 집계를 막았고, `observations.py`의 한국어 브이로그 장면 패턴을 Montic(`vlog-style.mjs`)과 맞췄다.
- 변경 파일 — `editstyle/{inspection,youtube,signals,observations}.py`, `tests/{test_precision,test_signals,test_observations}.py`, `WORKLOG.md`.
- 확인 — `.venv/bin/python -m unittest` 분석기 11개 모듈 49건 통과(1건 skip).
- 남은 일 — 패키징된 Montic 앱 반영 시 `bundle-editstyle.zsh` 재번들이 필요하다.


## 2026-12-18 · EditStyle 편집 효과 추출 파이프라인 대폭 확장
- 사용자 요청 — 참조 영상에서 편집 효과를 제대로 추출할 수 있게 개선한다.
- 에이전트 판단 — `precision.py`가 `track_title()`의 자막 모션(`stamp`/`rise`/`wipe`/`pulse`/`shrink`/`lift`/`fade-out`)을 `_`로 버리던 문제를 수정해 `trace`가 없을 때 그대로 보존하게 했다. `inspection.py`의 `camera()`에 1프레임 스텝 펀치인 줌(`style="punch-in"`)과 일정 방향 푸시인/풀아웃/수평 팬(`motionKind`/`motionScale`/`motionPanPx`) 검출을 추가하고 `youtube.py`·`precision.py`·`learn.py`·`longform.py`를 통해 `profile.motion`으로 연결했다. `signals.py`에는 6프레임 선형 혼합 디졸브 검출, 첫 평탄 구간에서 멈추는 페이드인/아웃 램프 검출, `phaseCorrelate` 기반 휩팬(`whip`) 검출, `dialogue`/`music` 스템 RMS 비교를 통한 실측 BGM 덕킹(`duck`)·음악 페이드·발화 무음 간격(`speechRatio`/`silenceGap`) 측정, 화면비(`aspect`)와 RGB 색편향(`rMean`/`gMean`/`bMean`) 집계를 추가해 `longform.py`의 `profile.{visual,transitions,motion,audio,pacing}`에 모두 반영했다.
- 변경 파일 — `editstyle/{precision,inspection,youtube,learn,signals,longform}.py`, `tests/{test_signals,test_precision}.py`, `WORKLOG.md`.
- 확인 — `.venv/bin/python -m unittest` 분석기 11개 모듈 51건 통과(1건 skip). 실제 `ffmpeg` 인코딩 MP4(9:16, 페이드인 0.5s, 펀치인 줌, 디졸브, 슬로우 푸시인, 페이드아웃 0.4s, 따뜻한 색감)를 `editstyle.learn.extract`로 추출해 `aspectRatio=9:16`, `hueDeg=-5.9`, `defaultCut=dissolve`, `dissolveSec=0.334`, `fadeInSec=0.4`, `fadeOutSec=0.4` 추출 및 Montic `readEditStyle()` 검증 통과.
- 남은 일 — 패키징된 `Montic.app` 반영 시 `bundle-editstyle.zsh` 재번들이 필요하다.


## 2026-12-18 · EditStyle 시네마틱 룩(레터박스·비네팅·그레인)·어두운 자막·BGM BPM 추출
- 사용자 요청 — 시네마틱 비주얼 효과, 어두운 자막 및 대표 자막 색 연동, BGM 비트(BPM) 추출을 구현한다.
- 에이전트 판단 — `profile.py` 스키마에 `visual.{letterbox,vignette,grain}`과 `screenText: "dark"`를 추가했다. `signals.py`의 `measure()`에서 대칭 상하 검정 바 비율(`letterbox`), 비레터박스 영역의 중앙 대비 4코너 명도 감쇠(`vignette`), 저기울기 평탄 영역의 고주파 잔차(`grain`)를 프레임 샘플링으로 추출하고, `sound()`에서는 `music.wav` 온셋 자기상관(포물선 보간, 70~160 BPM 정규화)으로 `bpm`을 추출한다. `youtube.py`의 `line()`/`measured_ink()`에 밝은 배경 위 어두운 자막(`dark`) 감지를 추가했고, `longform.py`가 측정된 대표 `textInk`를 `profile.captions.color`로, `bpm`을 `vlog.intervalSec` 박자 정렬로 연결하도록 확장했다.
- 변경 파일 — `editstyle/{profile,signals,youtube,longform}.py`, `tests/{test_signals,test_youtube}.py`, `WORKLOG.md`.
- 확인 — `.venv/bin/python -m unittest` 분석기 11개 모듈 53건 통과(1건 skip).
- 남은 일 — 패키징된 `Montic.app` 반영 시 `bundle-editstyle.zsh` 재번들이 필요하다.


## 2026-12-19 · EditStyle 전 요소 추출 고도화 (필러박스 가드·3존 색보정·타이포·컬러 필 박스·SFX 분류·zoomCut)
- 사용자 요청 — 참조 영상의 모든 편집 요소를 제대로 복제할 수 있도록 추출기를 정교하게 다듬는다.
- 에이전트 판단 — 세로 클립이 포함된 16:9 영상의 좌우 필러박스로 인한 비네팅 오탐을 막기 위해 `signals.py`에 좌우 필러박스 감지를 추가하고, 활성 영역 기준 3존 색보정(`warmth`, `tint`, `blackLift`, `shadowTint`, `highlightTint`)과 `blackLift` 오탐 방지 조건(`min_p02 >= 14`, `med_p02 <= 44`)을 구현했다. 자막 타이포그래피에서 실제 기울임(`italic` 전단각), 획 두께 기반 `fontWeight`, 외곽선 색(`strokeColor`), 수평 정렬(`align`)을 측정하고, `overlays.py`에 어두운 텍스트용 밝은/컬러 라운드 필 박스(`_light_strip`, `bg`/`radius`/`textColor`) 감지를 추가했다. `signals.py`에서 `effects.wav` 스펙트럼 기반 4종 SFX 분류(`pop`/`whoosh`/`chime`/`impact`)와 `zoomCut` 전환 감지를 구현하고 `youtube.py`/`precision.py`/`longform.py`/`profile.py`에 `zoomStyle: "punch-in"`과 전 신규 필드를 연결했다.
- 변경 파일 — `editstyle/{profile,signals,overlays,youtube,precision,longform}.py`, `tests/test_signals.py`, `WORKLOG.md`.
- 확인 — 분석기 `unittest` 11개 모듈 57건(56 통과, 1 `mcp<2` 건너뜀) 통과, 빌드용 Python(`release-0.7.3/venv/bin/python`) 컴파일·임포트 통과, 실영상 45초(`ref-45s.mp4`) 및 3.7초(`17.mp4`) 추출 프로필 검증 통과.
- 남은 일 — `pytest`/`fastapi`/`cutai` 의존 서버 테스트 모듈은 현재 `.venv`에 패키지가 없어 실행하지 않았다.


## 2026-12-20 · EditStyle 극한 퀄리티 추출 고도화 (유니버설 자막 감지·22종 모션·블룸·글로우·LUFS)
- 사용자 요청 — EditStyle 품질을 극한까지 끌어올린다.
- 에이전트 판단 — `editstyle/youtube.py`의 `line()`이 화면 상단 34%와 좌우 오프센터(`dx >= 0.12`) 및 파스텔 색 자막을 놓치던 한계를 해결해 `0.06 < center < 0.95`, `dx < 0.36`, 파스텔 고채도 자막까지 감지하도록 확장했다. `editstyle/inspection.py`의 `track_title()`이 `text.html` 내장 22종 모션(`pop`/`drop`/`slide-left`/`slide-right`/`fade`/`sink`/`float`/`shake` 등)을 판별하도록 고도화하고 `profile.py` 스키마를 Montic과 일치시켰다. `editstyle/signals.py`와 `longform.py`에 게이트 기반 통합 LUFS(`lufs` → `audio.targetLufs`), 하이라이트 할레이션/블룸(`bloom` → `visual.bloom`), 자막 발광(`glowColor` → `captions.glowColor`) 추출을 추가했다.
- 변경 파일 — `editstyle/{profile,youtube,inspection,signals,longform}.py`, `tests/test_signals.py`, `WORKLOG.md`.
- 확인 — 분석기 `unittest` 11개 모듈 58건(57 통과, 1 `mcp<2` 건너뜀) 통과, 빌드용 Python(`release-0.7.3/venv/bin/python`) 컴파일·임포트 통과, 45초 실제 브이로그 추출 검증 통과.
- 남은 일 — `pytest`/`fastapi`/`cutai` 의존 서버 테스트는 현재 `.venv`에 패키지가 없어 실행하지 않았다.


## 2026-12-20 · EditStyle 범용 링크·전 장르 색보정·프레임·단일 단어 자막·7종 SFX 추출 업그레이드
- 사용자 요청 — 어떤 영상이나 링크를 넣어도 모든 스타일·편집 스타일·효과를 카피할 수 있도록 분석기를 확장한다.
- 에이전트 판단 — `learn.py`에 `parse_public_url()`과 전역 IP 검증(`_verify_public_host`, 리다이렉트 재검증 포함)을 구현해 YouTube 외 주요 공개 영상 플랫폼(`yt-dlp` 제한 다운로드, YouTube는 실패 시 Playwright 자동 폴백)과 직접 HTTPS 영상 링크를 지원하도록 확장했다. `longform.py`의 `[0.7, 1.35]` 색보정 클램프를 `brightness 0.45~1.65`, `contrast 0.55~1.85`, `saturate 0~2.2`로 확장하고, `signals.py`에 크롭된 활성 영역 기준 `activeChroma` 순수 흑백 판정(H.264 압축 노이즈와 컬러 테두리에 영향받지 않음), 4면 `frameBorder`(둥근 모서리 포함), 4:3 `pillarbox`, 5점 `toneCurve`, `dipWhite`/`dipBlack` 컷 감지, 자막 상하 `gradient`, 7종 SFX(`pop`/`whoosh`/`chime`/`impact`/`click`/`ding`/`riser`) 분류를 추가했다. `youtube.py` `line()`은 `medianBlur(25)` 배경 게이트 기반 다중 스케일(`7x7`+`15x15`) top-hat/black-hat과 중앙 단일 단어 허용 조건을 결합해 굵은 쇼츠 자막을 감지하면서 밝은 배경 위 어두운 자막 오탐을 막았다. `profile.py` 스키마와 신규 `tests/test_universal_style.py`를 추가했다.
- 변경 파일 — `editstyle/{learn,profile,signals,longform,youtube}.py`, `tests/test_universal_style.py`, `WORKLOG.md`.
- 확인 — 분석기 `unittest` 12개 모듈 62건(61 통과, 1 `mcp<2` 건너뜀) 통과. 실전 멀티 장르(흑백+갤러리 프레임+Dip-to-White, 굵은 단일 단어 쇼츠+SFX) 및 공개 YouTube 링크(`jNQXAC9IVRw`) CLI 추출 검증 통과.
- 남은 일 — `pytest`/`fastapi`/`cutai` 의존 레거시 서버 테스트는 현재 `.venv`에 패키지가 없어 실행하지 않았다.


## 2026-12-20 · 실제 레퍼런스 4종 검증 기반 오탐·대비·그라데이션 보정
- 사용자 요청 — 다른 실제 레퍼런스 영상으로 EditStyle 추출 품질을 검증한다.
- 에이전트 판단 — 실제 영화(`DOLL HOUSE`)·다크 뮤직비디오·한국어 스피치 쇼츠 테스트에서 드러난 3가지 추출 결함을 수정했다: (1) 어두운 씬의 물고기·줄무늬 옷이 어두운 자막으로 오탐되던 문제를 `youtube.py`에서 `tone == "dark"` 시 국소 배경 `p85 >= 165` 조건으로 차단(영화 클립 오탐 `5→0` 제거), (2) 작은 노란 자막의 어두운 외곽선이 어두운 그라데이션으로 오인되던 문제를 `signals.py`에서 `h >= 24` 및 밝은 톤 상·하단 밝기(`>= 140`) 조건으로 보정, (3) 어두운 영화의 낮은 표준편차가 `contrast < 1`로 변환되어 블랙이 회색으로 들뜨던 문제를 `longform.py`에서 밝기 정규화 상대 대비(`eff_contrast`)로 해결했다(`DOLL HOUSE` 대비 `0.869 → 1.168`). 파스텔 자막 오탐 완화용 `color_pop` 게이트도 `youtube.py`에 추가했다.
- 변경 파일 — `editstyle/{youtube,signals,longform}.py`, `tests/test_universal_style.py`, `WORKLOG.md`.
- 확인 — Python 분석기 `unittest` 12개 모듈 63건 중 62 통과(1 `mcp<2` 스킵), 실전 레퍼런스 4종 추출·비교 검증 통과.
- 남은 일 — 수중 빛 반사 패턴이 강한 무자막 영상(`Dark Cinematic MV`)의 잔여 물결 오탐 억제는 OCR/문자 구조 판별 강화가 필요하다.


## 2026-12-20 · EditStyle OCR 신뢰도 기반 오탐 차단·단어 하이라이트·2존 자막·템포 추출 구현
- 사용자 요청 — OCR 자막 오탐 차단, `uppercase` 자동 추출, 단어별 키네틱 하이라이트, 상·하단 2존 자막, 편집 템포 추출을 구현한다.
- 에이전트 판단 — 실측 벤치마크에서 헤드리스 CLI 환경의 `montic-ocr`이 >6초 타임아웃되는 반면 로컬 `tesseract`가 0.21초로 동작하고, TSV 단어 신뢰도(`conf >= 45`)로 실제 자막(93~96)과 수중 물결 오탐(0~38)이 명확히 분리됨을 확인했다. `precision.py`에서 로컬 `tesseract` TSV 우선(없으면 번들 `montic-ocr` 폴백), `_is_readable_caption()` 노이즈 필터, `youtube.emphasis()` 경유 후보까지 포함한 OCR 게이트를 적용하고, 실제 인식된 라틴 대문자 비율로 `uppercase`를 기록(원문 미저장)하도록 구현했다. `signals.py`·`longform.py`·`profile.py`에 대칭형 단어 하이라이트(`wordHighlight`), 상·하단 2존 분리(`topStyle`), 보수적 템포(`pacing.playbackSpeed`)를 추가하고 `youtube.py` 단일 단어 최소 크기 기준(`bh/h >= 0.055`, `bw/w >= 0.08`)을 다듬었다.
- 변경 파일 — `editstyle/{precision,observations,signals,longform,profile,youtube}.py`, `tests/test_universal_style.py`, `WORKLOG.md`.
- 확인 — Python 분석기 `unittest` 12개 모듈 65건 중 64 통과(1 `mcp<2` 스킵). 실전 검증에서 `Dark Cinematic MV` 오탐 자막 `10 → 0` 완전 제거, `Korean Speech Short` 실제 노란 한글 자막(`#f8ee73`, `linePercent 92`) 유지, `Kinetic Dual Zone`에서 `uppercase: true` + `wordHighlight: "#faed2f"` + `topStyle` 자동 추출 확인.
- 남은 일 — `pytest`/`fastapi`/`cutai` 의존 레거시 서버 테스트는 현재 `.venv`에 패키지가 없어 실행하지 않았다.


## 2026-12-21 · EditStyle 프로 색감 통계(`visual.colorStats`) 및 자막 외곽선·정렬·어두운 잉크 정확도 보강
- 사용자 요청 — 색보정과 자막 복제 품질을 프로 수준으로 끌어올린다.
- 에이전트 판단 — 클립별 3D `.cube` LUT 합성에 필요한 레퍼런스의 정확한 지각 색 분포를 전달하기 위해 `signals.py`·`longform.py`·`profile.py`에 `visual.colorStats`(`labMean[3]`, `labStd[3]`, `lumaQ[7]`, `shadowRgb[3]`, `midRgb[3]`, `highRgb[3]`) 추출·집계·스키마 검증을 추가했다. 자막 외곽선이 안티앨리어싱 회색 경계(`#75746d`)로 탁하게 뽑히거나 굵은 검은 외곽선이 밝은 배경에서 `tone="dark"`로 오분류되던 문제를 수정하기 위해 `signals.py` 외곽 링(`dilate(5) & ~dilate(3)`) 최하/최상 사분위 샘플링과 `youtube.py` 밝은 내부 글리프 가드(박스 바깥 상·하단 띠 배경 휘도 비교)를 넣었다. 2색 키네틱 자막의 잘못된 좌측 정렬은 합집합 가로 폭 `[line_x0, line_x1]` 기준으로 바로잡았고, 어두운 잉크 자막(`#473e2d` 등)에 일러스트 배경 색이 `wordHighlight`/`gradient`/어두운 `strokeColor`로 오부착되지 않도록 `signals.py`와 `longform.py`에 톤 일관성 가드를 추가했다.
- 변경 파일 — `editstyle/profile.py`, `editstyle/signals.py`, `editstyle/longform.py`, `editstyle/youtube.py`, `tests/test_universal_style.py`, `WORKLOG.md`.
- 확인 — `.venv/bin/python3` 기반 unittest 13개 모듈 실행(`test_effects`, `test_learn`, `test_longform`, `test_match`, `test_overlays`, `test_precision`, `test_profile`, `test_signals`, `test_universal_style`, `test_youtube`, `test_observations`, `test_refine`, `test_stems`) 전부 통과(1건 `mcp<2` 스킵 포함), 최종 `longform.py` 수정 후 `test_longform`·`test_signals`·`test_universal_style`·`test_youtube` 29/29 재통과. 실전 레퍼런스 5종 신선 추출 및 Montic 3D LUT E2E 검증 통과. `pytest`/`fastapi` 의존 레거시 테스트는 미실행.
- 남은 일 — 없음(추출기 변경 및 테스트 완료).


## 2026-12-21 · EditStyle 5계열 서체 분류기(`captions.fontFamily`) 구현
- 사용자 요청 — 레퍼런스 자막 서체를 고딕/명조/손글씨/둥근체/디스플레이 5계열로 분류해 Montic 번들 오픈소스 폰트와 자동 매핑한다.
- 에이전트 판단 — `signals.py`에서 글리프 연결 요소의 획 두께(`thick`), 획 대비 변동계수(`stroke_cv`), 베이스라인 흔들림(`base_jitter`), 높이 변동계수(`h_cv`), 채움 밀도(`solid_med`)를 측정해 `gothic`/`serif`/`handwriting`/`rounded`/`display`를 분류하도록 추가했고, `longform.py`에서는 템플릿 매칭된 폰트명(`cue.font`) 매핑을 우선하고 없을 때 기하 분류 결과를 `captions.fontFamily`로 출력하도록 연결했다. `profile.py`에 5계열 허용 검증을 추가했다.
- 변경 파일 — `editstyle/profile.py`, `editstyle/signals.py`, `editstyle/longform.py`, `tests/test_universal_style.py`, `WORKLOG.md`.
- 확인 — `.venv/bin/python3` unittest(`test_longform`, `test_signals`, `test_universal_style`, `test_youtube`, `test_profile`) 38건 중 37건 통과(1건 `mcp<2` 스킵). `Montic.app` 번들 PyInstaller `editstyle` 바이너리로 `Game Trailer`(`handwriting`)·`Kinetic Dual`(`display`) 실영상 추출 확인.
- 남은 일 — 없음.


## 2026-12-21 · EditStyle 시맨틱 3영역 색감(`hueZones`) 및 비트 동기 컷 주기(`targetCutSec`/`beatSync`) 추출 구현
- 사용자 요청 — 3D LUT 영역 분리 그레이딩과 비트 기반 자동 재편집을 위한 레퍼런스 추출 기능을 보강한다.
- 에이전트 판단 — `signals.py`에서 유효 프레임의 CIELAB 픽셀을 `skyLab`(`b < -10, L > 22`), `foliageLab`(`a < -9, L > 15`), `warmLab`(`b > 14, a > -2, L > 22`) 3개 시맨틱 존(각 3% 이상 점유 시)으로 집계해 `colorStats.hueZones`로 출력하고, `longform.py`에서 구간 중앙값으로 병합했다. 또한 `longform.py`에서 `cuts >= 6`일 때 평균 컷 주기(`60 / cuts`)를 추출하고 `bpm`(60~200)·`cuts >= 10`이면 음악 박자 배수(`2/3/4/6/8/12/16`박)로 스냅해 `pacing.targetCutSec`과 `pacing.beatSync: true`를 출력하도록 추가했다. `profile.py`에 해당 스키마 검증을 반영했다.
- 변경 파일 — `editstyle/profile.py`, `editstyle/signals.py`, `editstyle/longform.py`, `tests/test_universal_style.py`, `WORKLOG.md`.
- 확인 — `.venv/bin/python3` unittest(`test_longform`, `test_signals`, `test_universal_style`, `test_youtube`, `test_profile`) 39건 중 38건 통과(1건 `mcp<2` 스킵). 최신 소스를 포함한 `Montic.app` Apple 공증 빌드 번들링 완료.
- 남은 일 — 없음.


## 2026-12-21 · EditStyle 스키마 확장 — `depthCaption`, `graphicTemplate`, `accentColor`
- 사용자 요청 — API Vision-LLM 스타일 디렉터와 피사체 뒤 자막·전용 모션그래픽 템플릿을 스키마에 정식 지원한다.
- 에이전트 판단 — `editstyle/profile.py`의 `_validate_captions`에 `depthCaption`(bool), `graphicTemplate`(`none`/`editorial-bar`/`glass-pill`/`magazine-hero`/`cinema-credit`/`kinetic-badge`), `accentColor`(`#rrggbb`) 검증을 추가해 Montic JS 파서와 1:1 스키마 정합성을 유지했다.
- 변경 파일 — `editstyle/profile.py`, `WORKLOG.md`.
- 확인 — `.venv/bin/python3 -m unittest tests.test_profile tests.test_universal_style -v` 통과(1건 `mcp<2` 스킵).
- 남은 일 — 없음.


## 2026-12-21 · URL 레퍼런스용 2×2 컨택트 시트 생성 (`EDITSTYLE_CONTACT_SHEET`)
- 사용자 요청 — YouTube·Reels·TikTok 등 URL 레퍼런스 분석 시에도 Vision-LLM 스타일 디렉터가 동작하도록 프레임 컨택트 시트를 출력한다.
- 에이전트 판단 — `editstyle/learn.py`에 `_save_contact_sheet_video`(ffmpeg 4시점 960×540 2×2)와 `_save_contact_sheet_frames`(브라우저 플레이어 폴백 시 OpenCV 2×2 스티치)를 추가해 `EDITSTYLE_CONTACT_SHEET` 환경변수가 지정된 경우 분석 도중 임시 컨택트 시트를 기록하도록 연결했다.
- 변경 파일 — `editstyle/learn.py`, `tests/test_universal_style.py`, `WORKLOG.md`.
- 확인 — `.venv/bin/python -m unittest discover -s tests -p "test_universal_style.py"` (11/11 통과), `test_learn.py` (5/5 통과).
- 남은 일 — 없음.


## 2026-12-22 · EditStyle 스키마 확장 — 프로 모션그래픽 템플릿 3종 추가
- 사용자 요청 — Montic EditStyle 현업 프로 6대 업그레이드와 함께 모션그래픽 템플릿 스키마를 확장한다.
- 에이전트 판단 — `editstyle/profile.py`의 `captions.graphicTemplate` 허용 목록에 `lower-third-pro`, `callout-arrow`, `chapter-slate` 3종을 추가해 Montic JS 파서(`plugins/film/lib/editstyle.mjs`, 총 8종)와 1:1 정합성을 맞췄다.
- 변경 파일 — `editstyle/profile.py`, `WORKLOG.md`.
- 확인 — `.venv/bin/python -m unittest discover -s tests -p "test_profile.py" -v` 및 `test_universal_style.py` 통과; 최신 `editstyle` 바이너리가 Apple 공증 `Montic.app`에 번들됨.
- 남은 일 — 없음.


## 2026-12-25 · FFmpeg 8 VFR 중복 PTS 크래시 수정 (`editstyle/signals.py`)

- **사용자 요청**: Montic EditStyle 4개 장르 교차 테스트 중 실제 유튜브 요리 쇼츠(`https://youtu.be/0cvI3iAk8Z0`, 333만 뷰) 학습 실패 원인 수정.
- **에이전트 판단**: `signals.py` 1083행의 `-fps_mode passthrough`가 VFR YouTube MP4의 중복 PTS를 `image2`/`mjpeg`(`fine-%d.jpg`) 인코더로 그대로 전달해 FFmpeg 8에서 `Invalid pts (1) <= last (1)` (`exit -22`)로 중단되는 것을 확인했다. `-fps_mode vfr` 및 `-vf ...,setpts=N`으로 수정해 프레임 드롭 없이 단조 증가 PTS를 보장하도록 변경했다.
- **변경 파일**: `editstyle/signals.py`, `WORKLOG.md`.
- **확인**: `py_compile` 통과, `montic style learn https://youtu.be/0cvI3iAk8Z0 --id test-kr-cooking --audio` 1분 19초 만에 정상 학습(`ok: true`, `test-kr-cooking.md` 생성) 확인. `editstyle` 전체 pytest 스위트 및 커밋·푸시는 실행하지 않음.
- **남은 일**: 10분 이상 장편 URL 학습 시간 단축 검토 및 변경분 커밋·푸시(요청 시).


## 2026-12-26 · 장편 URL 90초 연속 대표 구간 샘플링 추가 (`editstyle/learn.py`)

- **사용자 요청**: 10분 이상 장편 유튜브 URL 학습 시간 단축 및 EditStyle 변경분 커밋·푸시.
- **에이전트 판단**: `longform.compile_style`이 `records[-1]["interval"][1] - records[0]["interval"][0]`로 분당 컷·오버레이 밀도를 계산하므로, 비연속 샘플링 대신 연속 대표 구간 `[0, min(duration, EDITSTYLE_MAX_LEARN_SEC)]`(기본 `90초`, `0`이면 전체 스캔)을 반환하는 `_learn_intervals(duration)`을 `learn.py`에 추가해 밀도 왜곡 없이 학습 시간을 단축했다.
- **변경 파일**: `editstyle/learn.py`, `WORKLOG.md`.
- **확인**: `py_compile` 통과, 10분 45초 유튜브 브이로그(`https://youtu.be/a2UuCFM3aUs`, 이전 12분+ 미완료)를 `montic style learn`으로 `217s` 만에 학습 성공(`ok: true`, `dissolves: 10`, `center: 0.84`) 확인. 전체 pytest 스위트는 실행하지 않음.
- **남은 일**: 없음.
