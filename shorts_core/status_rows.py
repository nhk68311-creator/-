#!/usr/bin/env python3
"""모든 채널의 회차 현황을 표(JSON)로 뽑는다. 관리 시트(구글 시트 '회차' 탭)를 새로 채울 때 쓴다.

    python3 shorts_core/status_rows.py > /tmp/rows.json

열: 채널, 회차, 제목, 상태, 길이(초), 업로드 제목, 대본 글자 수, 마케터 점수(평균), 폴더
상태는 에피소드 폴더의 review.json 의 status 를 쓰고, 없으면 영상이 있으면 '제작', 대본만 있으면 '대본'.
"""
import glob, json, os, re, subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def upload_title(path):
    if not os.path.exists(path):
        return ""
    lines = open(path, encoding="utf-8").read().splitlines()
    for i, l in enumerate(lines):
        if "쇼츠 제목" in l and i + 1 < len(lines):
            return lines[i + 1].strip()
    return ""


def length(mp4):
    try:
        return round(float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                                           "csv=p=0", mp4], capture_output=True, text=True).stdout), 1)
    except ValueError:
        return None


def main():
    rows = []
    for ch in json.load(open(os.path.join(ROOT, "channels.json"), encoding="utf-8"))["channels"]:
        for ep in sorted(glob.glob(os.path.join(ROOT, ch["work_dir"], "episodes", "*", "episode.json"))):
            d = os.path.dirname(ep)
            folder = os.path.basename(d)
            m = re.match(r"(\d+)_(.*)", folder)
            no, title = (int(m.group(1)), m.group(2)) if m else (None, folder)
            e = json.load(open(ep, encoding="utf-8"))
            chars = sum(len(l.get("text", "")) for l in e.get("lines", []))
            mp4 = os.path.join(d, e.get("output", "")) if e.get("output") else ""
            if not (mp4 and os.path.exists(mp4)):
                found = glob.glob(os.path.join(d, "*.mp4"))
                mp4 = found[0] if found else ""
            rv = os.path.join(d, "review.json")
            review = json.load(open(rv, encoding="utf-8")) if os.path.exists(rv) else {}
            status = review.get("status") or ("제작" if mp4 else "대본")
            sc = review.get("scores") or {}
            score = round(sum(sc.values()) / len(sc), 1) if sc else None
            rows.append([ch["name"], no, title, status, length(mp4) if mp4 else None,
                         upload_title(os.path.join(d, "업로드.txt")), chars, score,
                         os.path.relpath(d, ROOT)])
    print(json.dumps(rows, ensure_ascii=False))


if __name__ == "__main__":
    main()
