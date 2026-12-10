#!/usr/bin/env python3
"""풍수야 놀자 배너 만들기 (2560x1440). 실행: python3 make_banner.py
유튜브는 기기에 따라 가운데 1546x423(세로 508~931) 영역만 보여주므로,
제목·부제·돈복 그림 일부를 그 안에 넣었다."""
import os
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops

HERE = os.path.dirname(os.path.abspath(__file__))
F = os.path.join(HERE, "..", "..", ".claude", "skills", "fengshui-shorts", "fonts", "JalnanGothic.otf")
K = 2                                   # 2배로 그린 뒤 줄여서 가장자리를 부드럽게
W, H = 2560 * K, 1440 * K
YEL, BLK, WHT = (255, 229, 0), (18, 18, 22), (255, 255, 255)

bg = Image.new("RGB", (W, H), YEL)
d = ImageDraw.Draw(bg)
for r in range(260, 2400, 230):          # 프로필과 같은 동심원
    d.ellipse((W / 2 - r * K / 1.2, H / 2 - r * K / 1.2, W / 2 + r * K / 1.2, H / 2 + r * K / 1.2),
              outline=(255, 200, 0), width=18)
img = bg.convert("RGBA")


def paste_rot(layer, cx, cy, ang):
    r = layer.rotate(ang, expand=True, resample=Image.BICUBIC)
    img.alpha_composite(r, (int(cx - r.width / 2), int(cy - r.height / 2)))


def drop_shadow(shape_fn, size, cx, cy, ang):
    sh = Image.new("RGBA", size, (0, 0, 0, 0))
    shape_fn(ImageDraw.Draw(sh))
    sh = sh.filter(ImageFilter.GaussianBlur(16)).rotate(ang, expand=True, resample=Image.BICUBIC)
    img.alpha_composite(sh, (int(cx - sh.width / 2), int(cy - sh.height / 2)))


def coin(cx, cy, r, squash=1.0, ang=0, text="복"):
    w = h = int(r * 2 + 60)
    L = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    g = ImageDraw.Draw(L)
    c = (w / 2, h / 2)
    rx, th = r * squash, r * 0.16
    drop_shadow(lambda s: s.ellipse((c[0] - rx, c[1] - r + th + 16, c[0] + rx, c[1] + r + th + 16),
                                    fill=(90, 60, 0, 80)), (w, h), cx, cy, ang)
    g.ellipse((c[0] - rx, c[1] - r + th, c[0] + rx, c[1] + r + th), fill=(176, 118, 0))            # 옆면
    g.ellipse((c[0] - rx, c[1] - r, c[0] + rx, c[1] + r), fill=(255, 205, 20), outline=(190, 130, 0), width=int(r * .07))
    g.ellipse((c[0] - rx * .82, c[1] - r * .82, c[0] + rx * .82, c[1] + r * .82),
              fill=(255, 226, 70), outline=(222, 160, 0), width=int(r * .05))
    g.ellipse((c[0] - rx * .62, c[1] - r * .66, c[0] + rx * .05, c[1] - r * .12), fill=(255, 244, 160))
    if squash > .45:                                                                                # 글자도 같이 눌러서 붙임
        t = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(t).text(c, text, font=ImageFont.truetype(F, int(r * .95)), fill=(196, 128, 0),
                               anchor="mm", stroke_width=int(r * .03), stroke_fill=(150, 95, 0))
        t = t.resize((max(2, int(w * squash)), h))
        L.alpha_composite(t, (int(c[0] - t.width / 2), 0))
    paste_rot(L, cx, cy, ang)


def bill(cx, cy, bw, ang):
    bh = int(bw * .5)
    w, h = bw + 60, bh + 60
    L = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    g = ImageDraw.Draw(L)
    x0 = y0 = 30
    drop_shadow(lambda s: s.rounded_rectangle((x0, y0 + 26, x0 + bw, y0 + bh + 26), radius=22, fill=(90, 60, 0, 80)),
                (w, h), cx, cy, ang)
    g.rounded_rectangle((x0, y0 + 10, x0 + bw, y0 + bh + 10), radius=22, fill=(60, 120, 70))       # 두께감
    g.rounded_rectangle((x0, y0, x0 + bw, y0 + bh), radius=22, fill=(150, 222, 150), outline=(70, 150, 90), width=8)
    g.rounded_rectangle((x0 + 20, y0 + 20, x0 + bw - 20, y0 + bh - 20), radius=14, outline=(90, 170, 110), width=5)
    cc, rr = (x0 + bw / 2, y0 + bh / 2), bh * .30
    g.ellipse((cc[0] - rr, cc[1] - rr, cc[0] + rr, cc[1] + rr), fill=(214, 246, 200), outline=(70, 150, 90), width=7)
    g.text(cc, "복", font=ImageFont.truetype(F, int(rr * 1.25)), fill=(60, 130, 80), anchor="mm")
    for ex, ey in [(x0 + 60, y0 + 55), (x0 + bw - 60, y0 + bh - 55)]:
        g.ellipse((ex - 22, ey - 22, ex + 22, ey + 22), outline=(70, 150, 90), width=5)
    for k in range(3):
        g.line((x0 + bw * .70, y0 + bh * .28 + k * 16, x0 + bw * .90, y0 + bh * .28 + k * 16), fill=(90, 170, 110), width=5)
        g.line((x0 + bw * .10, y0 + bh * .62 + k * 16, x0 + bw * .30, y0 + bh * .62 + k * 16), fill=(90, 170, 110), width=5)
    paste_rot(L, cx, cy, ang)


def sparkle(cx, cy, s):
    ImageDraw.Draw(img).polygon([(cx, cy - s), (cx + s * .22, cy - s * .22), (cx + s, cy), (cx + s * .22, cy + s * .22),
                                 (cx, cy + s), (cx - s * .22, cy + s * .22), (cx - s, cy), (cx - s * .22, cy - s * .22)], fill=WHT)


def mirror(x):
    return 1 - x


# ── 양옆 큰 더미 (데스크톱·TV 에서 보임) ──
left_bills = [(0.085, 0.74, 300, -24), (0.17, 0.80, 330, 12), (0.045, 0.40, 280, 20)]
left_coins = [(0.12, 0.62, 120, 1, 0), (0.21, 0.69, 100, .9, 12), (0.07, 0.89, 110, 1, -8),
              (0.255, 0.86, 95, .8, 8), (0.17, 0.50, 90, .55, -20), (0.30, 0.60, 80, .35, 25)]
for x, y, b, a in left_bills:
    bill(W * x, H * y, int(b * K), a); bill(W * mirror(x), H * y, int(b * K), -a)
for x, y, r, sq, a in left_coins:
    coin(W * x, H * y, r * K, sq, a); coin(W * mirror(x), H * y, r * K, sq, -a)

# ── 모바일에서도 보이는 가운데 띠(세로 0.35~0.65) 안의 돈복 ──
safe_bills = [(0.222, 0.58, 230, -14)]
safe_coins = [(0.236, 0.47, 88, 1, 0), (0.262, 0.64, 70, .85, 10), (0.205, 0.50, 62, .5, -20)]
for x, y, b, a in safe_bills:
    bill(W * x, H * y, int(b * K), a); bill(W * mirror(x), H * y, int(b * K), -a)
for x, y, r, sq, a in safe_coins:
    coin(W * x, H * y, r * K, sq, a); coin(W * mirror(x), H * y, r * K, sq, -a)

# ── 위쪽 흩날리는 동전과 반짝이 ──
for x, y, r, sq, a in [(0.255, 0.20, 70, .9, 10), (0.36, 0.15, 50, .5, 20), (0.30, 0.30, 56, .7, -10)]:
    coin(W * x, H * y, r * K, sq, a); coin(W * mirror(x), H * y, r * K, sq, -a)
for x, y, s in [(0.33, 0.27, 44), (0.40, 0.86, 36), (0.27, 0.44, 30), (0.5, 0.15, 34), (0.12, 0.30, 40), (0.40, 0.08, 28),
                (0.36, 0.40, 26), (0.45, 0.88, 30)]:
    sparkle(W * x, H * y, s * K); sparkle(W * mirror(x), H * y, s * K)

# ── 글자: 제목은 프로필처럼 흰 글씨 + 검은 테두리, 부제는 그림자 없이 선명하게 ──
d = ImageDraw.Draw(img)


def words(cx, cy, text, size, fill, stroke, shadow=False, gap=.32):
    f = ImageFont.truetype(F, size)
    gp = int(size * gap)
    ws = text.split()
    wd = [d.textlength(w, font=f) for w in ws]
    x = cx - (sum(wd) + gp * (len(ws) - 1)) / 2
    for w, l in zip(ws, wd):
        if shadow:
            d.text((x + 10, cy + 12), w, font=f, fill=(120, 90, 0, 255), anchor="lm", stroke_width=stroke)
        d.text((x, cy), w, font=f, fill=fill, anchor="lm", stroke_width=stroke, stroke_fill=BLK)
        x += l + gp


words(W / 2, 690 * K, "풍수야 놀자", int(185 * K), WHT, int(14 * K), shadow=True)
words(W / 2, 842 * K, "하루 30초, 우리집 돈복 올리는 풍수 꿀팁", int(58 * K), BLK, 0)

img.convert("RGB").resize((2560, 1440), Image.LANCZOS).save(os.path.join(HERE, "banner.png"))
print("ok")
