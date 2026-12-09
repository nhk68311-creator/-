# 풍수지리 쇼츠 자동 제작기

`episode.json` 하나만 쓰면 무료 스톡 영상 + AI 나레이션 + 자막 + 배경음악으로 1080x1920 쇼츠를 만듭니다.

```bash
python3 make_short.py episodes/01_현관풍수/episode.json
```

## v2 다이나믹 편집
- 단어 1~2개씩 크게 튀어나오는 자막(키워드 노란색)
- 컷마다 줌 펀치 + 흰 플래시 전환, 첫 장면 흔들림
- 01/02/03 번호 배지 + 효과음(휙, 띵, 동전), 하단 진행 바
- 첫 문장은 `clip`에 영상을 여러 개 넣어 0.8~1초 컷 몽타주로 만든다(컷마다 휙 소리)
- 영상은 Pixabay + Mixkit 무료 영상 (AI 영상 생성 안 함 → 영상 비용 0)
  - Pixabay는 4K 원본이 많아 세로로 잘라도 선명함. 환경 변수 `PIXABAY_API_KEY` 필요
  - `q:검색어`는 Pixabay(관련도 순, 'ai generated' 태그 제외) → Mixkit 순으로 찾음

## 채널 고정 설정 (`make_short.py` 맨 위)
- 목소리: ElevenLabs **Jisoo** (`iWLjl1zCuqXRkW6494ve`), 모델 `eleven_v3` — 에피소드에서 바꾸지 않음
- 배경음악: Mixkit **Curiosity** (정보 전달형). 에피소드에서 `bgm`으로 바꿀 수 있음
- 크레딧 예산: 하루 2편 × 30일 = 월 60편, 1편 대본 최대 300자 → **월 최대 18,000 크레딧**
  - 대본이 바뀌지 않으면 음성을 다시 만들지 않음(0 크레딧)
  - 사용량은 `credits_log.json`에 월별로 기록, 예산을 넘으면 생성을 멈춤

## 처리 순서
1. **영상 소스**: 문장마다 지정한 Mixkit 영상 ID를 내려받음 (무료·상업적 이용 가능, 출처 표기 불필요)
2. **나레이션**: ElevenLabs TTS + 글자별 타임스탬프 (`voice_id`, `voice_speed`)
3. **쉼 압축**: 문장 사이 긴 침묵을 `gap`초로 줄임
4. **편집**: 세로 크롭 + 느린 패닝, 상단 타이틀, 문장별 자막(키워드 노란색), BGM 자동 덕킹, 음량 -14 LUFS

## episode.json 항목
| 키 | 설명 |
|---|---|
| `voice_speed` | 나레이션 속도 (기본 1.0) |
| `bgm`, `bgm_volume` | 배경음악 URL과 크기 |
| `hook_title` | 상단 고정 후킹 제목 (`\\N` = 줄바꿈) |
| `lines[]` | `text`(문장), `clip`(Mixkit 영상 ID 숫자, Pixabay `"px아이디"`, `"q:검색어"`, 파일 경로, 또는 이들의 목록 = 빠른 컷), `highlight`(노란색 단어), `start`(영상 시작초), `badge`(`01` 같은 번호 배지), `sfx`(`whoosh`/`pop`/`bell`/`coin`), `shake`(화면 흔들림) |

## 필요한 것
- ffmpeg (libass 포함), Python 3
- 네트워크: `pixabay.com`, `cdn.pixabay.com`, `mixkit.co`, `assets.mixkit.co`, `api.elevenlabs.io`
- 로컬 PC에서 돌릴 땐 환경변수 `ELEVENLABS_API_KEY`
- 폰트: `fonts/` — 제목 여기어때 잘난체(상업용 무료), 자막 Black Han Sans·Noto Sans KR(OFL)
