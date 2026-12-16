# 쇼츠 채널 운영 구조

여러 유튜브 쇼츠 채널을 같은 엔진으로 만든다. 채널 목록은 [`channels.json`](channels.json).

| 채널 | 상태 | 스킬 | 작업 폴더 |
|---|---|---|---|
| 풍수야 놀자 | 운영 중 | `.claude/skills/fengshui-shorts` | `fengshui_shorts/` |
| 사이다 스토리 | 시험 운영 | `.claude/skills/cider-story-shorts` | `cider_story/` |
| 웃긴 사연 | 준비 중 (첫 편 대본 완료) | `.claude/skills/funny-story-shorts` | `funny_story/` |

## 관리 시트
[쇼츠 채널 관리](https://docs.google.com/spreadsheets/d/1ylJ7orhHJGM05udAq-KSYEJZj8hzagWm5iMtLBpzYhA/edit) (구글 시트). `회차` 탭은 편마다 한 줄(상태 드롭다운: 대본, 제작, 검토, 완료, 보류, 업로드),
`채널 요약` 탭은 상태별 편수와 이번 달 크레딧을 수식으로 보여 준다.
- 새 편을 만들면 `회차` 탭 맨 아래에 한 줄 추가하고, 상태가 바뀌면 그 줄의 상태를 바꾼다.
- 표 전체를 다시 뽑을 때: `python3 shorts_core/status_rows.py` (채널, 회차, 제목, 상태, 길이, 업로드 제목, 글자 수, 점수, 폴더).
- 크레딧(`채널 요약` J열)은 각 채널 `credits_log.json` 의 이번 달 값을 적는다.

## 구조
- **공통 엔진** `shorts_core/core.py` — 영상·효과음 내려받기, 크레딧 기록, STT 자막 보정, 문장 경계 자르기, 자막·제목·음량 처리.
  모든 채널이 똑같이 쓰는 부분이라 한 곳에서만 고친다.
- **채널 스킬** `.claude/skills/<채널>/` — 대본 규칙, 목소리, BGM, 마무리 문구, 화면 구성처럼 채널마다 다른 부분.
  `scripts/shorts_core.py` 는 공통 엔진의 복사본이다(스킬을 따로 묶어도 혼자 돌아가게).
- **마케터 검토** `.claude/skills/shorts-marketer-review` — 모든 채널 공통. 제작이 끝난 편을 점검·수정하고 `검토.md`, `review.json`(상태: 대본 → 제작 → 검토 → 완료 → 업로드)을 남긴 뒤 드라이브로 전달한다.
- **작업 폴더** `<work_dir>/episodes/NN_제목/` — 한 편의 대본(episode.json), 완성 영상, 업로드.txt.

## 공통 엔진을 고칠 때
1. `shorts_core/core.py` 를 고친다(복사본은 직접 고치지 않는다).
2. `python3 shorts_core/sync.py` 로 모든 채널 스킬에 복사한다.
3. 커밋 전 `python3 shorts_core/sync.py --check` 로 복사본이 맞는지 확인한다.
4. 풍수 스킬을 바꿨다면 `fengshui_shorts/fengshui-shorts.skill` 도 다시 묶는다.

## 크레딧
ElevenLabs 계정 하나를 모든 채널이 나눠 쓴다. 각 채널은 자기 `credits_log.json` 에 기록하고,
예산(월 27,000)은 **모든 채널 합계**로 확인한다. 합계가 넘으면 나레이션 생성 전에 멈춘다.

## 새 채널 여는 순서
1. `channels.json` 에 채널을 추가한다(id, 이름, 스킬 폴더, 작업 폴더, 드라이브 폴더).
2. 가장 비슷한 채널 스킬을 복사해 새 스킬을 만든다(사연형은 `cider-story-shorts`, 정보형은 `fengshui-shorts`).
   SKILL.md 의 이름·설명·고정 설정, 제작 스크립트 맨 위 설정(목소리, BGM, 마무리 문구)만 바꾼다.
3. `python3 shorts_core/sync.py` 로 공통 엔진을 복사한다.
4. 작업 폴더를 만들고(`episodes/`, `credits_log.json`, `.gitignore`) 첫 편을 만든다.
