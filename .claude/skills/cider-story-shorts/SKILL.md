---
name: cider-story-shorts
description: '사이다 스토리(통쾌한 직장·일상 사연) 유튜브 쇼츠·릴스(1080x1920, 60초 미만)를 주제 하나로 끝까지 자동 제작한다 — 직접 창작한 사연 대본(후킹→갈등→반전→통쾌한 결말, 약 450자 이내), 줄마다 목소리가 다른 ElevenLabs 나레이션(메인 Jisoo, 상사·대표 역 별도 목소리), 메신저 말풍선·메일 카드 + 어두운 분위기 영상 + 큰 단어 팝업 자막, Mixkit 무료 BGM, 점검(음량·끝소리·자막 시간), 업로드 글(창작·AI 목소리 표시 포함). 풍수 채널 "풍수야 놀자"와는 별개 채널이다. 사용자가 "사이다 썰", "사이다 쇼츠", "통쾌한 사연", "직장 복수 썰", "다음 사연", "주제 ○○ 사연으로" 처럼 사연형 쇼츠를 요청하면 이 스킬을 쓴다. 풍수 주제는 fengshui-shorts 를 쓴다.'
---

# 사이다 스토리 쇼츠 자동 제작

채널 콘셉트: **직접 창작한 통쾌한 사연**(속이 뻥 뚫리는 되갚기). 풍수 채널 스킬(`fengshui-shorts`)과 **공통 엔진**(`scripts/shorts_core.py`, 원본은 저장소 `shorts_core/core.py`)을 함께 쓴다. 공통 엔진은 복사본을 고치지 말고 원본을 고친 뒤 `python3 shorts_core/sync.py` 를 돌린다(저장소 `CHANNELS.md`).
작업 폴더는 `cider_story/`(풍수 채널은 `fengshui_shorts/`), 크레딧 기록은 `cider_story/credits_log.json` 별도지만 월 예산 27,000 은 모든 채널 합계로 확인한다.

## 반드시 지킬 것
1. 사연은 **전부 직접 창작**. 실제 커뮤니티 글을 가져오거나 베끼지 않는다.
2. 인물·회사·지역은 가상. 실존 인물·특정 기업을 떠올리게 하는 내용 금지.
3. 업로드 글에 **"창작 이야기이며 AI 목소리를 사용했습니다"**.
4. 복수는 통쾌하게 되갚는 수준(기록·실력·정당한 절차). 위험한 방법·폭력 묘사 금지.
5. 60초 미만(약 450자 이내). AI 영상 생성은 쓰지 않는다.
6. 목소리: 메인(나레이션·주인공)은 **Jisoo**(사용자 지시로 풍수 채널과 같은 목소리), 팀장·상사 `boss`=Jaeyoon, 대표·어른 `ceo`=Deok pal. **한 줄에는 한 사람만**(대사와 나레이션이 섞이면 줄을 나눈다). 인물마다 자막 기본색이 다르다(나레이션 흰색, 주인공 연두, 팀장 연한 빨강, 대표 연한 파랑).
7. **음성을 만들기 전에 대본을 확정한다.** 줄 단위로 캐시되므로 고친 줄만 크레딧이 들지만, 같은 요청으로 나레이션을 반복 호출하지 않는다.
8. 소리는 들을 수 없다. 음량·끝소리는 수치로만 확인하고 "들어 봤다"고 말하지 않는다.
9. 비밀번호·API 키는 채팅으로 받지 않는다. PR은 사용자가 요청할 때만.

## 고정 설정 (scripts/make_story.py 맨 위)
| 항목 | 값 |
|---|---|
| 나레이션 | ElevenLabs `eleven_v3`, 속도 1.08, 줄마다 생성·캐시, 줄 끝에 `" ..."` 를 붙여 끝소리 잘림 방지(자막은 무시) |
| 자막 | STT(scribe)로 줄마다 실제 말한 시간으로 보정, 문장 경계는 실제로 조용한 지점에서 자름. 단어 1~2개 팝업, 핵심어 노란색 |
| 음량 | 목소리별 −16 LUFS 로 맞춘 뒤 전체 −16 LUFS(영상 전체 약 −15~−16) |
| BGM | 기본 Mixkit **Echoes**(출처 표기 불필요). 곡 처음부터 그대로(자르거나 잇지 않음), 나레이션보다 약 8dB 아래, 끝 1.5초만 페이드. 저작권이 불명확한 곡·유튜브 영상에서 소리 추출 금지 |
| 마무리 문구(고정) | "속이 뻥 뚫리셨다면, 구독과 좋아요 부탁드려요!" |
| 화면 | 어두운 분위기 영상(Mixkit/Pixabay) + 메신저 판·말풍선·메일 카드 + 큰 자막 + 상단 제목 + 하단 진행 바 |

## 준비 확인
`ffmpeg`(libass), Python 3 + Pillow + numpy, ElevenLabs(클라우드는 프록시가 키를 넣어 줌, 로컬은 `ELEVENLABS_API_KEY`), 네트워크 `api.elevenlabs.io`, `mixkit.co`, `assets.mixkit.co`(Pixabay 쓸 때 `pixabay.com`, `PIXABAY_API_KEY`).
`WORK` = 저장소의 `cider_story/`, `SKILL` = 이 폴더. 한 편 = `WORK/episodes/NN_제목/`.

## 순서
1. **대본**: `references/writing_guide.md` 를 읽고 `assets/episode_example.json` 을 복사해 `WORK/episodes/NN_제목/episode.json` 작성. 글자 수(450 이하)와 구조를 점검하고 확정.
2. **장면 영상**: `python3 SKILL/scripts/find_clips.py WORK/episodes/NN_제목/candidates "night office" ...` → 시트 이미지를 **직접 보고** 장면별 `clip`(Mixkit 숫자 ID 또는 `pxID`, `ID@시작초`) 선택.
3. **제작**: `python3 -I SKILL/scripts/make_story.py WORK/episodes/NN_제목/episode.json` (나레이션 → STT 보정 → 편집 → BGM). 결과 `output` 파일과 `build/`.
4. **점검**: `scripts/preview.py 영상 시트.png 12` 로 프레임 확인(제목·말풍선 넘침·자막 위치), 음량 `ffmpeg -af ebur128`, 마지막 소리 구간 RMS/무음, **완성 음성을 STT 로 다시 인식해 자막 시작 시간과 비교**(오차 0.15초 이내 목표), 60초 미만 확인.
5. **업로드.txt**: `assets/upload_example.txt` 형식(제목, 설명+AI 표시, 해시태그, 고정 댓글).
6. **드라이브**: 저장소 맨 위 `DRIVE_SYNC.md` 대로 `G:\내 드라이브\사이다스토리\NN_제목\` 에 영상(24MB 이하)·`업로드.txt`·`검토.md` 를 저장한다.
7. **보고**: 제목, 길이, 쓴 크레딧, 아쉬운 점, 다음 단계 질문 한 줄.

## 제작 다음: 마케터 검토
제작이 끝나면 에피소드 폴더에 `review.json` 을 `{"status": "검토"}` 로 만들고, `shorts-marketer-review` 스킬로 검토를 넘긴다(마케터 스레드가 있으면 그 스레드에 에피소드 폴더 경로를 보낸다). 최종 완료 자료 전달(드라이브 업로드)은 검토 단계에서 한다. 관리 시트(`channels.json` 의 `management_sheet`) `회차` 탭에 이 편을 상태 `검토`로 한 줄 추가한다.

## episode.json 요약
- 최상단: `hook_title`(`"1줄\\N2줄"`), `gap`, `voice_speed`, `output`, `bgm`, `bgm_name`, `intro_pad`, `fast_cuts_until`(기본 6: 이 줄 번호까지 줄마다 휙 소리), `chat_groups[]`(`{title}`: 메신저 판).
- `lines[]`: `{text, clip, voice?(narr|me|boss|ceo), highlight?[], chat_group?, chat?[], mode?(mood|bright), pause?, sfx?[]}`.
  - **첫 줄은 "○○한 사연!!" 소개 문장**(예: "내 성과를 가로챈 팀장이, 발표에서 무너진 사연!!"). 풍수 채널처럼 `"sfx":["file:느낌표.mp3"]`, `"zoomin":true`, `"shake":true`, `clip` 은 사람 클로즈업 3컷 몽타주. `느낌표.mp3` 는 `cider_story/sfx/` 에 있다.
  - **`clip` 은 줄마다 하나**(한마디마다 영상 교체). 3초가 넘는 줄은 목록 `["23117@0.5","4809@1"]` 으로 2컷 이상. 직접 만든 이미지(말풍선·카드)가 없는 줄일수록 컷을 자주 바꾼다.
  - `chat_group`: 같은 번호 줄들 동안 메신저 판이 떠 있고(영상 컷이 바뀌어도 이어짐), `chat` 항목 `{who: other|me|sys, name?, text, title?, delay?}` 이 줄 시작에 떠오른다. 판 하나에 말풍선 3~4개까지(넘치면 경고 → 그룹을 나눈다).
  - `sfx`: `whoosh`, `pop`(말풍선 줄 기본), `bell`, `dung`/`doong`(반전), `file:느낌표.mp3`.
- BGM: `"bgm": "file:이름.mp3"` 이면 `cider_story/music/이름.mp3` 를 쓴다(없으면 기본곡 Echoes 로 대신하고 경고).

## 알려진 한계
- 잘난체(Jalnan) 글꼴은 공백 글자가 없어 Pillow 말풍선에는 Black Han Sans 를 쓴다. 상단 제목은 libass 가 처리한다.
- 목소리 3개 조합의 어색함은 소리로 확인할 수 없다. 사용자가 들어 보고 `VOICES` 를 바꾼다.

> **자막 전 구간 확인(필수, 2026-12-17 채널 주인 지적):** `build/subs.ass` 의 나레이션 자막 덩어리마다 가운데 시점 장면을 뽑아 한 장으로 붙여 보고, ① 단어가 중간에 쪼개지거나 "두 / 번"·"장롱 / 위"처럼 한 글자 어절이 홀로 떨어진 곳 ② 화면 가장자리에서 잘리거나 넘치는 곳이 없는지 하나씩 확인한다. 편집기(`shorts_core.chunks`)는 띄어쓰기(어절) 단위로만 나누고 한 글자 어절은 뒤 어절과 묶는다. 확인한 장면 사진은 `자막점검.jpg` 로 결과와 함께 전달한다.
