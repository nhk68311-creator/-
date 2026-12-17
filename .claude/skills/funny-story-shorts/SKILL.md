---
name: funny-story-shorts
description: '웃긴 사연(직장·일상에서 벌어진 민망하고 웃긴 창작 사연) 유튜브 쇼츠·릴스(1080x1920, 60초 미만)를 주제 하나로 끝까지 자동 제작한다 — 직접 창작한 사연 대본(후킹→상황→실수·사고→수습 시도→빵 터지는 마지막 한 줄, 약 450자 이내), 줄마다 목소리가 다른 ElevenLabs 나레이션(메인 Jisoo, 상사 역 Jaeyoon), 메신저 말풍선 + 분위기 영상 + 큰 단어 팝업 자막, 브금대통령 BGM, 점검, 업로드 글(창작·AI 목소리 표시 포함). 사용자가 "웃긴 사연", "웃긴 썰", "웃긴 쇼츠", "민망한 썰", "웃긴 사연 다음 편", "웃긴 사연 ○○로" 처럼 웃음 위주의 사연 쇼츠를 요청하면 이 스킬을 쓴다. 통쾌한 되갚기 사연은 cider-story-shorts, 풍수 주제는 fengshui-shorts 를 쓴다.'
---

# 웃긴 사연 쇼츠 자동 제작

채널 콘셉트: **직접 창작한 웃긴 사연**(누구나 한 번쯤 겪을 법한 실수가 생각지 못한 방향으로 커지는 이야기).
사이다 스토리(`cider-story-shorts`)와 화면·제작 방식이 같고, 이야기의 목표만 다르다: 사이다는 "통쾌함", 웃긴 사연은 **마지막 한 줄에서 빵 터지는 것**.
공통 엔진은 `scripts/shorts_core.py`(원본: 저장소 `shorts_core/core.py`, 고칠 때는 원본을 고치고 `python3 shorts_core/sync.py`).
작업 폴더 `funny_story/`, 크레딧 기록 `funny_story/credits_log.json`(월 예산 27,000 은 모든 채널 합계).

## 반드시 지킬 것
1. 사연은 **전부 직접 창작**. 커뮤니티 글을 가져오거나 줄거리를 베끼지 않는다.
2. 인물·회사·지역은 가상. 실존 인물·특정 기업 금지.
3. 웃음은 **상황과 반전에서** 만든다. 외모·성별·지역·나이·장애를 놀리는 웃음, 누군가를 망신 주는 것으로 끝나는 이야기는 쓰지 않는다. 끝은 모두가 웃고 넘어가는 분위기로.
4. 업로드 글에 **"창작 이야기이며 AI 목소리를 사용했습니다"**.
5. 60초 미만(약 450자 이내). AI 영상 생성은 쓰지 않는다.
6. 목소리: 나레이션·주인공 **Jisoo**, 상사 `boss`=Jaeyoon, 어른 `ceo`=Deok pal. 한 줄에는 한 사람만.
7. **음성을 만들기 전에 대본을 확정한다.** 줄 단위 캐시라 고친 줄만 크레딧이 든다.
8. 소리는 들을 수 없다. 수치로만 확인하고 "들어 봤다"고 쓰지 않는다.

## 고정 설정 (scripts/make_funny.py 맨 위)
| 항목 | 값 |
|---|---|
| 나레이션 | ElevenLabs `eleven_v3`, 속도 1.08, 줄마다 생성·캐시 |
| BGM | 브금대통령 **Black Comedy** (`funny_story/music/브금대통령_BlackComedy.mp3`), 파일이 없으면 Mixkit Echoes |
| 마무리 | **말로 하는 구독·좋아요 멘트 없음.** 펀치라인으로 끝낸다(웃음 직후 끊어야 여운이 남고, 쇼츠가 처음으로 반복될 때 자연스럽다). 구독 유도는 업로드 글 설명·고정 댓글에서 한다 (채널 주인이 마케터 판단에 맡겨 결정, 2026-12-16) |
| 화면 | 사이다 스토리와 같음: 분위기 영상 + 메신저 판·말풍선 + 큰 자막 + 상단 제목 + 진행 바 |

## 순서
1. **대본**: `references/writing_guide.md` 를 읽고 `assets/episode_example.json` 을 복사해 `funny_story/episodes/NN_제목/episode.json` 작성(NN = 기존 최대 번호 + 1). 글자 수 450 이하, 마지막 직전 줄이 펀치라인인지 확인하고 확정.
2. **장면 영상**: `python3 SKILL/scripts/find_clips.py funny_story/episodes/NN_제목/candidates "office laughing" ...` → 시트 이미지를 **직접 보고** 줄마다 `clip` 선택.
3. **제작**: `python3 -I SKILL/scripts/make_funny.py funny_story/episodes/NN_제목/episode.json`
4. **점검**: `scripts/preview.py 영상 시트.png 12`, 음량 `ffmpeg -af ebur128`, 60초 미만.
5. **업로드.txt**: `assets/upload_example.txt` 형식.
6. **검토로 넘기기**: `review.json` 을 `{"status": "검토"}` 로 만들고 관리 시트(`channels.json` 의 `management_sheet`) `회차` 탭에 상태 `검토`로 한 줄 추가한 뒤 `shorts-marketer-review` 로 넘긴다.
7. **보고**: 제목, 길이, 쓴 크레딧, 아쉬운 점.

## episode.json
사이다 스토리와 같은 형식이다(`cider-story-shorts` SKILL.md 의 "episode.json 요약"). 첫 줄은 "○○한 사연!!" 소개 + `file:느낌표.mp3` + `zoomin` + `shake` + 사람 클로즈업 3컷, 반전 줄에는 `"sfx": ["pop","dung"]` 과 앞에 `pause` 0.3. **마지막 줄이 펀치라인**이고 그 뒤에 마무리 멘트를 붙이지 않는다.
자막만 다르게 보이게 하려면 줄에 `"sub_replace": {"일이,": "1이,"}` 처럼 적는다(대본 단어 → 화면 글자, 음성은 그대로라 크레딧 0).

> **자막 전 구간 확인(필수, 2026-12-17 채널 주인 지적):** `build/subs.ass` 의 나레이션 자막 덩어리마다 가운데 시점 장면을 뽑아 한 장으로 붙여 보고, ① 단어가 중간에 쪼개지거나 "두 / 번"·"장롱 / 위"처럼 한 글자 어절이 홀로 떨어진 곳 ② 화면 가장자리에서 잘리거나 넘치는 곳이 없는지 하나씩 확인한다. 편집기(`shorts_core.chunks`)는 띄어쓰기(어절) 단위로만 나누고 한 글자 어절은 뒤 어절과 묶는다. 확인한 장면 사진은 `자막점검.jpg` 로 결과와 함께 전달한다.
