# 풍수지리 쇼츠 자동 제작기

`episode.json` 하나만 쓰면 무료 스톡 영상 + AI 나레이션 + 자막 + 배경음악으로 1080x1920 쇼츠를 만듭니다.

```bash
python3 make_short.py episodes/01_현관풍수/episode.json
```

## v2 다이나믹 편집
- 단어 1~2개씩 크게 튀어나오는 자막(키워드 노란색)
- 컷마다 줌 펀치 + 흰 플래시 전환, 첫 장면 흔들림
- 01/02/03 번호 배지 + 효과음(휙, 띵, 동전), 하단 진행 바
- 핵심 장면은 AI 영상(ElevenLabs → Kling 2.5 Turbo, 5초 1개 약 2,100 크레딧), 나머지는 Mixkit 무료 영상

## 처리 순서
1. **영상 소스**: 문장마다 지정한 Mixkit 영상 ID를 내려받음 (무료·상업적 이용 가능, 출처 표기 불필요)
2. **나레이션**: ElevenLabs TTS + 글자별 타임스탬프 (`voice_id`, `voice_speed`)
3. **쉼 압축**: 문장 사이 긴 침묵을 `gap`초로 줄임
4. **편집**: 세로 크롭 + 느린 패닝, 상단 타이틀, 문장별 자막(키워드 노란색), BGM 자동 덕킹, 음량 -14 LUFS

## episode.json 항목
| 키 | 설명 |
|---|---|
| `voice_id` / `model_id` / `voice_speed` | ElevenLabs 음성 설정 |
| `bgm`, `bgm_volume` | 배경음악 URL과 크기 |
| `hook_title` | 상단 고정 후킹 제목 (`\\N` = 줄바꿈) |
| `lines[]` | `text`(문장), `clip`(Mixkit 영상 ID 숫자 또는 `ai/파일.mp4`), `highlight`(노란색 단어), `start`(영상 시작초), `badge`(`01` 같은 번호 배지), `sfx`(`whoosh`/`pop`/`bell`/`coin`), `shake`(화면 흔들림) |

## 필요한 것
- ffmpeg (libass 포함), Python 3
- 네트워크: `mixkit.co`, `assets.mixkit.co`, `api.elevenlabs.io`
- 로컬 PC에서 돌릴 땐 환경변수 `ELEVENLABS_API_KEY`
- 폰트: `fonts/` (Noto Sans KR, Black Han Sans — OFL 무료 폰트)
