---
name: fengshui-shorts
description: '풍수지리 채널용 유튜브 쇼츠·인스타 릴스(1080x1920, 25~30초)를 주제 하나로 끝까지 자동 제작한다 — 후킹 대본, ElevenLabs 나레이션(Jisoo 고정), Pixabay·Mixkit 무료 영상 선택, 단어 팝업 자막·잘난체 애니메이션 제목·효과음·BGM(Monkeys Spinning Monkeys 고정) 편집, 업로드 글까지. 사용자가 풍수 관련 주제(현관, 침실, 거실, 주방, 화장실, 재물운, 인테리어, 방향, 색깔, 식물, 거울, 이사 등)를 던지거나 "풍수 쇼츠", "다음 편", "오늘 영상", "주제 ○○" 처럼 쇼츠/릴스 제작을 요청하면 반드시 이 스킬을 쓴다. 주제만 짧게 말해도(예: "침실 풍수", "부엌 칼 풍수로 하나") 이 스킬을 쓴다.'
---

# 풍수지리 쇼츠 자동 제작

주제 하나를 받으면 **대본 → 나레이션 → 장면 선택 → 편집 → 점검 → 업로드 글 → 전달**까지 한 번에 끝낸다.
되묻지 말고 진행한다. 주제가 정말 없을 때만 주제 후보 5개를 제안하고 고르게 한다.

채널 설정은 채널 주인과 여러 번 고쳐서 확정한 것이라 바꾸지 않는다(바꾸라는 요청이 있을 때만).

## 고정 설정 (scripts/make_short.py 맨 위에 들어 있음)
| 항목 | 값 | 이유 |
|---|---|---|
| 목소리 | ElevenLabs **Jisoo** `iWLjl1zCuqXRkW6494ve`, 모델 `eleven_v3`, 속도 1.08 | 채널 주인이 고정 요청 |
| 배경음악 | **Monkeys Spinning Monkeys** (Kevin MacLeod, incompetech.com, CC BY 4.0 → **업로드 글에 출처 표기 필수**). **편집 마지막 단계에서 곡 처음부터 그대로** 깐다: 자르거나 이어 붙이지 않고, 말할 때 줄이지(덕킹) 않고, 고정 음량(나레이션보다 약 8dB 아래). 영상 끝 1.5초만 페이드 | 채널 주인이 지정. 덕킹·실시간 음량 조절은 "잘라 붙인 것 같다"고 해서 뺐다 |
| 영상 소스 | Pixabay(4K 우선, AI 생성 제외) + Mixkit 무료 영상 | **AI 영상 생성 금지** — 크레딧 소모가 커서 |
| 크레딧 | 하루 2편 × 30일 = 월 60편, 1편 대본 ≤ 300자 → 월 ≤ 18,000 | 나레이션만 크레딧을 쓴다 |
| 제목 | 여기어때 잘난체, 배경 없음, 흰 1줄 + 노란 큰 2줄, 튀어나옴 + 2초마다 두근 | |
| 자막 | Black Han Sans, 단어 1~2개씩 팝업, 핵심어 노란색 | |
| 편집 | 컷마다 줌 펀치 + 흰 플래시, 첫 문장 3컷 몽타주 + 흔들림, 01/02/03 번호(배경 없는 잘난체 노란 숫자 + POINT 라벨, 떨어지며 번쩍·흔들림), 효과음, 진행 바 | 초반 몰입 |

## 준비 확인 (처음 한 번)
- `ffmpeg`(libass 포함), Python 3
- 환경 변수 `PIXABAY_API_KEY` (없으면 Mixkit 만으로 진행하되 그렇다고 알린다)
- ElevenLabs 키: 클라우드 세션은 프록시가 넣어 준다. 로컬이면 `ELEVENLABS_API_KEY`
- 네트워크: `api.elevenlabs.io`, `pixabay.com`, `cdn.pixabay.com`, `mixkit.co`, `assets.mixkit.co`
- 작업 폴더: 저장소에 `fengshui_shorts/` 가 있으면 그곳, 없으면 현재 폴더에 `fengshui_shorts/` 를 만든다.
  그 아래 `episodes/NN_주제/` 가 한 편이다(NN = 기존 최대 번호 + 1, 두 자리).

아래에서 `SKILL` = 이 스킬 폴더 경로, `WORK` = 작업 폴더.

## 순서

### 1. 대본 쓰기
`references/writing_guide.md` 를 읽고 그 구조대로 `WORK/episodes/NN_주제/episode.json` 을 만든다.
형식은 `assets/episode_example.json` 을 그대로 따른다(현관 풍수 편 실제 설정).
- 이 단계에서는 `clip` 을 비워 두거나 검색어(`"q:front door"`)로 적어 둔다.
- 대본 길이를 세어 300자 이하인지 확인한다. 대본을 고칠 때마다 나레이션을 새로 만들어 크레딧이 들기 때문에, 음성을 만들기 전에 대본을 확정한다.

### 2. 장면 후보 보고 고르기
```bash
python3 SKILL/scripts/find_clips.py WORK/episodes/NN_주제/candidates "keyword 1" "keyword 2" ...
```
줄마다 1~2개 검색어(영어)로 한 번에 돌리고, 만들어진 PNG 를 **직접 열어 보고** 고른다.
윗줄이 Pixabay(`px아이디`), 아랫줄이 Mixkit(숫자 아이디)이다. 고르는 기준은 writing_guide 2절.
첫 줄은 서로 다른 영상 3개 목록(밝은 화면부터). 정한 아이디를 `clip` 에 넣는다.

### 3. 만들기
```bash
python3 SKILL/scripts/make_short.py WORK/episodes/NN_주제/episode.json
```
- 나레이션을 만들면 `나레이션 생성: N 크레딧 (이번 달 X/18000, Y편)` 이 찍힌다. 대본이 그대로면 다시 만들지 않는다(0 크레딧).
- 실패해도 나레이션 생성을 반복 호출하지 않는다(매번 크레딧). 오류 메시지를 보고 원인을 고친다.

### 4. 점검
```bash
python3 SKILL/scripts/preview.py WORK/episodes/NN_주제/<output>.mp4 /tmp/preview.png
```
이미지를 열어 본다. 첫 화면이 어둡거나, 주제와 안 맞는 장면, 로고·비트코인·외국 지폐가 크게 보이는 장면,
잘린 자막이 있으면 해당 `clip`/`start` 만 바꿔 3단계를 다시 돌린다(크레딧 0). 2번 넘게 반복하지 않는다.

### 5. 업로드 글
`WORK/episodes/NN_주제/업로드.txt` — `assets/upload_example.txt` 의 구역을 그대로 채운다(writing_guide 3절).

### 6. 저장·전달
- 저장소면 에피소드 폴더와 `WORK/credits_log.json` 을 커밋하고 푸시한다(`.cache/` 는 커밋하지 않음).
- 영상 파일을 사용자에게 보낸다(파일 전달 도구가 있으면 사용).
- 마지막 보고는 짧게: 제목, 길이, 쓴 크레딧과 이번 달 누계(X/18,000, Y/60편), 장면을 대체한 곳이 있으면 한 줄.

## 하루 2편을 한 번에 요청받으면
주제 2개를 각각 위 순서로 만든다. 후보 검색(2단계)은 두 편의 검색어를 한 번에 돌려도 된다.
