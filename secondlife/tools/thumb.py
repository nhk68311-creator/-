import sys, math, random
import cv2, numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops

FONT = sys.argv[3]
src, out = sys.argv[1], sys.argv[2]
W, H = 1920, 1080

# ---------- 1) 화질 보정 ----------
bgr0 = cv2.imread(src)
dn = cv2.fastNlMeansDenoisingColored(bgr0, None, 3, 3, 5, 15)
# 벽: 압축 얼룩을 눌러서 매끈하게 + 미세 입자
wall = cv2.bilateralFilter(dn, 9, 28, 9)
wall = cv2.GaussianBlur(wall, (0, 0), 1.6)
wall = np.clip(wall.astype(np.float32) + np.random.default_rng(3).normal(0, 2.0, wall.shape), 0, 255).astype(np.uint8)
# 인물: 윤곽·디테일 선명하게
sub = dn
for sig, amt in ((2.2, 0.9), (1.0, 0.7), (0.6, 0.5)):
    bl = cv2.GaussianBlur(sub, (0, 0), sig)
    sub = cv2.addWeighted(sub, 1 + amt, bl, -amt, 0)
subj = np.zeros((H, W), np.uint8)
cv2.fillPoly(subj, [np.array([(520, 495), (700, 480), (850, 560), (850, 700), (1000, 780), (1010, 1080), (420, 1080), (440, 880), (540, 760), (520, 600)], np.int32)], 255)
subj = cv2.GaussianBlur(subj, (0, 0), 22).astype(np.float32)[..., None] / 255
bgr = (sub * subj + wall * (1 - subj)).astype(np.uint8)
lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
l, a_, b_ = cv2.split(lab)
l = cv2.createCLAHE(clipLimit=1.4, tileGridSize=(3, 3)).apply(l)
bgr = cv2.cvtColor(cv2.merge([l, a_, b_]), cv2.COLOR_LAB2BGR)
hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV).astype(np.float32)
hsv[..., 1] = np.clip(hsv[..., 1] * (1.12 * subj[..., 0] + 1.3 * (1 - subj[..., 0])), 0, 255)
hsv[..., 2] = np.clip(hsv[..., 2] * (1.06 * subj[..., 0] + 0.93 * (1 - subj[..., 0])), 0, 255)
bgr = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)
base = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)).convert("RGB")

# ---------- 2) 배경 연출 (얼굴·마이크 영역은 건드리지 않음) ----------
protect = Image.new("L", (W, H), 0)
pd = ImageDraw.Draw(protect)
pd.ellipse((520, 470, 900, 800), fill=255)            # 얼굴
pd.polygon([(820, 690), (990, 760), (990, 850), (850, 800)], fill=255)  # 마이크·손
protect = protect.filter(ImageFilter.GaussianBlur(30))
free = ImageChops.invert(protect)

# 비네팅 + 중앙(인물) 쪽 밝은 빛
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
d = np.sqrt(((xx - 740) / 1100) ** 2 + ((yy - 640) / 800) ** 2)
vig = np.clip(1.0 - 0.55 * np.clip(d - 0.35, 0, 1), 0.45, 1)[..., None]
arr = np.asarray(base).astype(np.float32) * vig
base = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))

# 집중선(만화 효과)
lines = Image.new("RGBA", (W, H), (0, 0, 0, 0))
ld = ImageDraw.Draw(lines)
rnd = random.Random(7)
cx, cy = 760, 640
for _ in range(190):
    ang = rnd.uniform(0, 2 * math.pi)
    r0 = rnd.uniform(560, 900)
    r1 = r0 + rnd.uniform(380, 900)
    wd = rnd.uniform(0.006, 0.02)
    p0 = (cx + math.cos(ang) * r0, cy + math.sin(ang) * r0)
    p1 = (cx + math.cos(ang - wd) * r1, cy + math.sin(ang - wd) * r1)
    p2 = (cx + math.cos(ang + wd) * r1, cy + math.sin(ang + wd) * r1)
    ld.polygon([p0, p1, p2], fill=(15, 10, 10, rnd.randint(150, 235)))
base = Image.alpha_composite(base.convert("RGBA"), lines)

# 주황 불꽃 입자
sp = Image.new("RGBA", (W, H), (0, 0, 0, 0))
sd = ImageDraw.Draw(sp)
for _ in range(70):
    x = rnd.uniform(0, W); y = rnd.uniform(0, H)
    if 440 < x < 1000 and 470 < y < 880: continue
    L = rnd.uniform(6, 26); a = rnd.uniform(0, math.pi)
    col = rnd.choice([(255, 190, 60), (255, 140, 30), (255, 230, 120)])
    sd.line((x, y, x + math.cos(a) * L, y + math.sin(a) * L), fill=col + (235,), width=rnd.choice([2, 3]))
glow = sp.filter(ImageFilter.GaussianBlur(5))
sp = Image.alpha_composite(glow, sp)
base = Image.alpha_composite(base, sp)

# ---------- 3) 글자 ----------
def font(sz): return ImageFont.truetype(FONT, sz)

def grad(size, top, bottom):
    w, h = size
    t = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    top = np.array(top, np.float32); bottom = np.array(bottom, np.float32)
    a = top * (1 - t) + bottom * t
    return Image.fromarray(np.broadcast_to(a, (h, w, 3)).astype(np.uint8))

def text_layer(parts, sz, strokes, shadow=(0, 10), tilt=0, pad=60):
    """parts: [(text, top_rgb, bottom_rgb)] 한 줄에 색을 달리해 이어붙임. strokes: [(굵기,색)] 바깥 → 안."""
    f = font(sz)
    widths = [f.getlength(t) for t, _, _ in parts]
    sp = sz * 0.10
    tw = int(sum(widths) + sp * (len(parts) - 1))
    th = int(sz * 1.25)
    cw, ch = tw + pad * 2, th + pad * 2
    full = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    x = pad
    for (t, top, bot), wpart in zip(parts, widths):
        m_fill = Image.new("L", (cw, ch), 0)
        ImageDraw.Draw(m_fill).text((x, pad), t, font=f, fill=255)
        # 그림자
        sh = Image.new("L", (cw, ch), 0)
        ImageDraw.Draw(sh).text((x + shadow[0], pad + shadow[1]), t, font=f, fill=255, stroke_width=strokes[0][0])
        sh = sh.filter(ImageFilter.GaussianBlur(7))
        full.paste(Image.new("RGBA", (cw, ch), (0, 0, 0, 200)), (0, 0), sh)
        for wd, col in strokes:
            m = Image.new("L", (cw, ch), 0)
            ImageDraw.Draw(m).text((x, pad), t, font=f, fill=255, stroke_width=wd)
            full.paste(Image.new("RGBA", (cw, ch), col + (255,)), (0, 0), m)
        g = grad((cw, ch), top, bot).convert("RGBA")
        # 글자 높이 안에서만 그라데이션이 걸리도록 위치 보정
        gy = grad((cw, th), top, bot).convert("RGBA")
        gl = Image.new("RGBA", (cw, ch), (0, 0, 0, 0)); gl.paste(gy, (0, pad))
        full.paste(gl, (0, 0), m_fill)
        # 윗면 하이라이트
        hl = Image.new("L", (cw, ch), 0)
        ImageDraw.Draw(hl).text((x, pad - 3), t, font=f, fill=255)
        hl = ImageChops.subtract(m_fill, ImageChops.offset(hl, 0, 5)).filter(ImageFilter.GaussianBlur(1.2))
        full.paste(Image.new("RGBA", (cw, ch), (255, 255, 255, 120)), (0, 0), hl)
        x += wpart + sp
    if tilt: full = full.rotate(tilt, resample=Image.BICUBIC, expand=True)
    return full

def put(canvas, layer, x, y):
    canvas.alpha_composite(layer, (int(x), int(y)))

BLACK = (12, 8, 8)
# (1) 고음의벽 — 돌 질감 느낌: 회색→적갈색 + 금테
l1 = text_layer([("고음의벽", (228, 224, 216), (142, 52, 40))], 280,
                [(22, (40, 12, 10)), (15, (235, 170, 60)), (9, (95, 30, 24))], tilt=2)
# (2) 목잡이 발성!
l2 = text_layer([("목잡이 ", (255, 244, 110), (255, 176, 0)), ("발성!", (255, 120, 40), (225, 20, 10))], 200,
                [(20, BLACK), (11, (255, 255, 255)), (8, BLACK)], tilt=-2)
# (3) 이노래 건드린 죄!
l3 = text_layer([("이노래 ", (255, 255, 255), (205, 205, 215)), ("건드린 죄!", (255, 70, 55), (200, 0, 0))], 185,
                [(22, BLACK), (12, (255, 255, 255)), (9, BLACK)], tilt=-1.5)

canvas = base.copy()
put(canvas, l1, 20, 10)
put(canvas, l2, W - l2.width - 20, 330)
put(canvas, l3, 60, H - l3.height + 48)
canvas.convert("RGB").save(out, quality=93, subsampling=0, optimize=True)
print(canvas.size, l1.size, l2.size, l3.size)
