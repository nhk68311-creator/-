#!/usr/bin/env python3
"""shorts_core/core.py(원본)를 각 채널 스킬의 scripts/shorts_core.py 로 복사한다.

    python3 shorts_core/sync.py          # 복사
    python3 shorts_core/sync.py --check  # 복사본이 원본과 다르면 실패(커밋 전 확인용)

복사 대상은 channels.json 의 각 채널 "skill" 폴더다.
"""
import json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEADER = "# 자동 복사본 — 직접 고치지 마세요. 원본: 저장소 shorts_core/core.py, 갱신: python3 shorts_core/sync.py\n"


def main():
    check = "--check" in sys.argv
    body = HEADER + open(os.path.join(ROOT, "shorts_core", "core.py"), encoding="utf-8").read()
    channels = json.load(open(os.path.join(ROOT, "channels.json"), encoding="utf-8"))["channels"]
    bad = []
    for ch in channels:
        dst = os.path.join(ROOT, ch["skill"], "scripts", "shorts_core.py")
        if not os.path.isdir(os.path.dirname(dst)):
            continue      # 아직 스킬이 없는 채널(계획 중)
        cur = open(dst, encoding="utf-8").read() if os.path.exists(dst) else None
        if cur == body:
            continue
        if check:
            bad.append(dst)
        else:
            open(dst, "w", encoding="utf-8").write(body)
            print("갱신:", os.path.relpath(dst, ROOT))
    if bad:
        sys.exit("원본과 다른 복사본: " + ", ".join(os.path.relpath(b, ROOT) for b in bad)
                 + "\n→ python3 shorts_core/sync.py 를 돌리세요.")
    print("공통 엔진 복사본 확인 완료" if check else "완료")


if __name__ == "__main__":
    main()
