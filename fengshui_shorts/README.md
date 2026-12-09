# 풍수지리 쇼츠 작업 폴더

제작 프로그램과 규칙은 스킬 `.claude/skills/fengshui-shorts/` 에 있습니다.
Claude Code 에서 **주제만 말하면**(예: "침실 풍수로 하나 만들어줘") 스킬이 대본 → 나레이션 → 장면 선택 → 편집 → 업로드 글까지 만듭니다.

- `episodes/NN_주제/` : 한 편 (episode.json, 완성 영상, 업로드.txt)
- `credits_log.json` : 월별 나레이션 크레딧 사용량 (월 18,000 / 60편 한도)
- `.cache/` : 내려받은 영상·음악 (커밋 안 함)

직접 돌릴 때:
```bash
python3 .claude/skills/fengshui-shorts/scripts/make_short.py fengshui_shorts/episodes/01_현관풍수/episode.json
```
