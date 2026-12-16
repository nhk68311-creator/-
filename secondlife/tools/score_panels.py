"""악보 사진(6장) → 4마디 단위 줄을 잘라 '지금 치는 곳' 패널 PNG 만들기
사용: python score_panels.py <악보원본 폴더> <클립계획.json> <출력 폴더> <글꼴>"""
import sys, json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

SRC, PLAN, OUT, FONT = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4]
OUT.mkdir(parents=True, exist_ok=True)
# 줄(행) 위치: (이미지번호, 위, 아래) — 줄 번호 0~17 (행 순서)
BANDS = {1: [(41, 169), (215, 337), (382, 504)], 2: [(22, 144), (189, 311), (357, 479)],
         3: [(14, 136), (182, 304), (349, 471)], 4: [(15, 137), (182, 304), (350, 472)],
         5: [(28, 150), (212, 318), (363, 485)], 6: [(13, 135), (180, 302), (368, 490)]}
ROWS = [(i, a, b) for i in range(1, 7) for a, b in BANDS[i]]
PW = 1800
f = lambda sz: ImageFont.truetype(FONT, sz)


def legend(d, x, y):
    """× 하이햇 / ⊗ 오픈 하이햇 / ● 킥·스네어·탐"""
    d.line((x, y, x + 20, y + 20), fill="white", width=3); d.line((x + 20, y, x, y + 20), fill="white", width=3)
    d.text((x + 30, y - 4), "하이햇", font=f(26), fill="white")
    x += 130
    d.ellipse((x - 4, y - 4, x + 24, y + 24), outline="white", width=3)
    d.line((x + 2, y + 2, x + 18, y + 18), fill="white", width=3); d.line((x + 18, y + 2, x + 2, y + 18), fill="white", width=3)
    d.text((x + 34, y - 4), "오픈 하이햇", font=f(26), fill="white")
    x += 210
    d.ellipse((x, y + 2, x + 20, y + 22), fill="white")
    d.text((x + 30, y - 4), "킥/스네어/탐", font=f(26), fill="white")


for k, c in enumerate(json.loads(PLAN.read_text(encoding="utf-8"))["clips"], start=1):
    i, a, b = ROWS[c["row"]]
    im = Image.open(SRC / f"score_{i}.png").convert("RGB")
    crop = im.crop((c.get("x0", 0), max(0, a - 18), im.width, min(im.height, b + 8)))
    sc = min((PW - 24) / crop.width, 1.25)
    crop = crop.resize((int(crop.width * sc), int(crop.height * sc)), Image.LANCZOS)
    BH = 62
    H = BH + crop.height + 12
    pan = Image.new("RGBA", (PW, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(pan)
    d.rounded_rectangle((0, 0, PW - 1, H - 1), 18, fill=(20, 20, 20, 235), outline=(255, 60, 60, 255), width=5)
    d.text((22, 8), "지금 치는 곳", font=f(38), fill=(255, 221, 0, 255))
    bars = f"약 {c['bars']}"
    d.text((220, 8), bars, font=f(38), fill="white")
    d.text((220 + d.textlength(bars, font=f(38)) + 24, 14), f"- {c['desc']}", font=f(30), fill=(220, 220, 220, 255))
    legend(d, PW - 600, 20)
    pan.paste(crop, ((PW - crop.width) // 2, BH))
    pan.save(OUT / f"패널_{k:02d}.png")
    print(k, c["bars"], pan.size)
