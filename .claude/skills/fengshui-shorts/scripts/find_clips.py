#!/usr/bin/env python3
"""장면 후보 영상 찾기: 검색어마다 Pixabay(AI 생성 제외) + Mixkit 후보를 모아
ID가 적힌 썸네일 한 장(contact sheet)으로 만든다. 이걸 보고 episode.json 의 clip 을 고른다.

사용법:
  python3 find_clips.py <출력폴더> "front door" "money falling" ...
결과:
  <출력폴더>/<검색어>.png   행 1 = Pixabay 후보(px아이디), 행 2 = Mixkit 후보(숫자 아이디)
  <출력폴더>/candidates.json  후보 목록(아이디, 해상도, 길이, 태그)
"""
import json, os, re, subprocess, sys, urllib.parse, urllib.request

UA = {"User-Agent": "Mozilla/5.0"}   # Pixabay(Cloudflare)는 브라우저 UA가 없으면 403
N = 6
FONT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "fonts", "BlackHanSans.ttf")


def get(url, timeout=60):
    import time
    for i in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code != 429 or i == 5:
                raise
            time.sleep(40 * (i + 1))


def pixabay(q):
    key = os.environ.get("PIXABAY_API_KEY")
    if not key:
        return []
    url = "https://pixabay.com/api/videos/?" + urllib.parse.urlencode(
        {"key": key, "q": q, "per_page": 30, "safesearch": "true"})
    try:
        hits = json.loads(get(url)).get("hits", [])
    except Exception as e:
        print(f"Pixabay 실패({q}): {e}")
        return []
    out = []
    for h in hits:
        if "ai generated" in h.get("tags", ""):
            continue
        v = next((h["videos"][k] for k in ("large", "medium", "small") if h["videos"][k].get("url")), None)
        th = next((h["videos"][k]["thumbnail"] for k in ("medium", "small", "large", "tiny")
                   if h["videos"][k].get("thumbnail")), None)
        if v and th:
            out.append({"id": f"px{h['id']}", "w": v["width"], "h": v["height"],
                        "sec": h["duration"], "tags": h["tags"], "thumb": th})
        if len(out) >= N:
            break
    return out


def mixkit(q):
    slug = re.sub(r"\s+", "-", q.strip().lower())
    try:
        h = get(f"https://mixkit.co/free-stock-video/{slug}/").decode("utf-8", "ignore")
    except Exception:
        return []
    out, seen = [], set()
    for m in re.finditer(r"assets\.mixkit\.co/videos/(\d+)/\1-360\.mp4", h):
        i = m.group(1)
        if i in seen:
            continue
        seen.add(i)
        t = re.search(r"title[^>]*>\s*([^<]{5,80})<", h[m.start():m.start() + 3000])
        out.append({"id": int(i), "tags": t.group(1).strip() if t else "",
                    "thumb": f"https://assets.mixkit.co/videos/{i}/{i}-360.mp4"})
        if len(out) >= N:
            break
    return out


def tile(items, tmp, label_prefix):
    """후보 썸네일을 ID 라벨과 함께 가로로 붙인 한 줄 이미지."""
    files = []
    for k, it in enumerate(items):
        f = f"{tmp}_{label_prefix}{k}.png"
        src = it["thumb"]
        label = str(it["id"])
        vf = (f"scale=320:180:force_original_aspect_ratio=increase,crop=320:180,"
              f"drawtext=fontfile={FONT}:text='{label}':x=8:y=8:fontsize=28:"
              f"fontcolor=yellow:borderw=3:bordercolor=black")
        cmd = ["ffmpeg", "-v", "error", "-y"]
        if src.endswith(".mp4"):
            cmd += ["-ss", "1.5"]
        else:
            raw = f"{tmp}_raw{label_prefix}{k}.jpg"
            open(raw, "wb").write(get(src))
            src = raw
        r = subprocess.run(cmd + ["-i", src, "-frames:v", "1", "-vf", vf, f],
                           capture_output=True)
        if r.returncode == 0:
            files.append(f)
    return files


def main():
    out_dir, queries = sys.argv[1], sys.argv[2:]
    os.makedirs(out_dir, exist_ok=True)
    allc = {}
    for q in queries:
        px, mk = pixabay(q), mixkit(q)
        allc[q] = {"pixabay": [{k: v for k, v in x.items() if k != "thumb"} for x in px],
                   "mixkit": [{k: v for k, v in x.items() if k != "thumb"} for x in mk]}
        tmp = os.path.join(out_dir, "_" + re.sub(r"\W+", "_", q))
        rows = []
        for name, items in (("p", px), ("m", mk)):
            fs = tile(items, tmp, name)
            if not fs:
                continue
            row = f"{tmp}_row{name}.png"
            args = sum([["-i", f] for f in fs], [])
            fc = (f"{''.join(f'[{i}]' for i in range(len(fs)))}hstack={len(fs)},pad={320*N}:180"
                  if len(fs) > 1 else f"[0]pad={320*N}:180")
            subprocess.run(["ffmpeg", "-v", "error", "-y", *args, "-filter_complex", fc, row])
            rows.append(row)
        sheet = os.path.join(out_dir, re.sub(r"\W+", "_", q) + ".png")
        if rows:
            args = sum([["-i", r] for r in rows], [])
            fc = f"vstack={len(rows)}" if len(rows) > 1 else "null"
            subprocess.run(["ffmpeg", "-v", "error", "-y", *args, "-filter_complex", fc, sheet])
            print(f"{q}: Pixabay {len(px)}개, Mixkit {len(mk)}개 → {sheet}")
        else:
            print(f"{q}: 후보 없음")
        for f in os.listdir(out_dir):
            if f.startswith("_"):
                os.remove(os.path.join(out_dir, f))
    json.dump(allc, open(os.path.join(out_dir, "candidates.json"), "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
